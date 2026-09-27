import hashlib
import json

import pytest

from cinetra.asset_staging import AssetStagingError, stage_assets, staged_assets
from cinetra.education import plan_lesson


SCRIPT = (
    "A community archive preserves letters and photographs from local families. "
    "Volunteers describe each collection, record its provenance, and help visitors "
    "understand how the material connects to the history of their town."
)


def image_plan():
    class Planner:
        def complete(self, prompt):
            return json.dumps({"beats": [{"visual_plan": {
                "kind": "image", "asset_query": "archive letters photographs"}}]})

    return plan_lesson(title="Our archive", subject="community archives", script=SCRIPT,
                       density="balanced", length="short", animated=True, client=Planner())


def test_staged_image_is_bound_to_approval_hash_and_reused(monkeypatch, tmp_path):
    plan = image_plan()
    calls = []

    def licensed(query, path, *, transparent=False):
        calls.append(query)
        path.write_bytes(b"validated image bytes")
        return {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "title": "Licensed archive"}

    monkeypatch.setattr("cinetra.asset_staging.licensed_image", licensed)
    first = stage_assets(plan, tmp_path, "a" * 64)
    assert first["beat-01"][0].read_bytes() == b"validated image bytes"
    assert stage_assets(plan, tmp_path, "a" * 64) == first
    assert calls == ["archive letters photographs"]
    assert staged_assets(plan, tmp_path, "b" * 64) is None
    first["beat-01"][0].write_bytes(b"tampered")
    assert staged_assets(plan, tmp_path, "a" * 64) is None


def test_missing_licensed_image_stops_before_approval(monkeypatch, tmp_path):
    monkeypatch.setattr("cinetra.asset_staging.licensed_image", lambda *args, **kwargs: None)
    with pytest.raises(AssetStagingError, match="beat-01"):
        stage_assets(image_plan(), tmp_path, "a" * 64)
