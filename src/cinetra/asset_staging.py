"""Resolve approved image scenes before a web render and reuse exact rasters."""

import hashlib
import json
from pathlib import Path

from .assets import licensed_image
from .education import LessonPlan


class AssetStagingError(ValueError):
    def __init__(self, beat_id: str):
        self.beat_id = beat_id
        super().__init__(f"Scene {beat_id} has no suitable licensed image")


def _image_beats(plan: LessonPlan):
    return [beat for beat in plan.beats if beat.visual_plan and beat.visual_plan.kind in {"image", "cutout"}]


def _valid_file(path: Path, expected: str) -> bool:
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 10_000_000:
        return False
    return hashlib.sha256(path.read_bytes()).hexdigest() == expected


def staged_assets(plan: LessonPlan, root: Path, approval_hash: str) -> dict | None:
    """Return verified (file, provenance) entries, or None when not yet staged."""
    folder = root / "staged-assets" / approval_hash
    manifest = folder / "manifest.json"
    if not manifest.is_file():
        return None
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        result = {}
        for beat in _image_beats(plan):
            entry = data[beat.id]
            if entry["query"] != beat.visual_plan.asset_query:
                return None
            path = folder / f"{beat.id}.img"
            source = entry["source"]
            if not _valid_file(path, source["sha256"]):
                return None
            result[beat.id] = (path, source)
        return result
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def stage_assets(plan: LessonPlan, root: Path, approval_hash: str) -> dict:
    """Fail before approval if any required image cannot be licensed and decoded."""
    existing = staged_assets(plan, root, approval_hash)
    if existing is not None:
        return existing
    folder = root / "staged-assets" / approval_hash
    folder.mkdir(parents=True, exist_ok=True)
    entries = {}
    for beat in _image_beats(plan):
        path = folder / f"{beat.id}.img"
        source = licensed_image(beat.visual_plan.asset_query, path,
                                transparent=beat.visual_plan.kind == "cutout")
        if source is None:
            raise AssetStagingError(beat.id)
        entries[beat.id] = {"query": beat.visual_plan.asset_query, "source": source}
    (folder / "manifest.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    result = staged_assets(plan, root, approval_hash)
    if result is None:
        raise ValueError("Staged image integrity check failed")
    return result
