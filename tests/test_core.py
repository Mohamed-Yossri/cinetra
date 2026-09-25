import json
from pathlib import Path
import pytest
from pydantic import ValidationError
from cinetra.contracts import SceneSpec, StyleContract, Storyboard
from cinetra.cli import digest, render_job
from cinetra.manim_backend import ManimRenderer, fallback

STYLE = StyleContract(width=640, height=360, fps=24)
SCENE = SceneSpec(
    id="test", title="A reliable fallback", prompt="Show a circle", duration=2
)


def test_contracts_reject_unsafe_or_paid_inputs():
    for change in ({"id": "../escape"}, {"estimated_cost_usd": 1}, {"duration": 0}):
        with pytest.raises(ValidationError):
            SceneSpec.model_validate(SCENE.model_dump() | change)
    with pytest.raises(ValidationError):
        StyleContract(width=641)
    with pytest.raises(ValidationError):
        Storyboard(scenes=(SCENE, SCENE))


def test_changed_storyboard_invalidates_approval(tmp_path):
    board = Storyboard(scenes=(SCENE,))
    (tmp_path / "approval.json").write_text(json.dumps({"sha256": digest(board)}))
    changed = board.model_copy(update={"style": STYLE})
    (tmp_path / "storyboard.json").write_text(changed.model_dump_json())
    with pytest.raises(ValueError, match="changed after approval"):
        render_job(tmp_path)


class FakeClient:
    def __init__(self, code):
        self.code = code
        self.requests = []

    def complete(self, prompt, **kwargs):
        self.requests.append(kwargs)
        return "Keep the diagram in frame." if kwargs.get("vision") else self.code


@pytest.mark.parametrize(
    "bad_code",
    [
        'from manim import *\nclass GeneratedScene(Scene):\n def construct(self):\n  raise ValueError("broken on purpose")',
        "from manim import *\nclass GeneratedScene(Scene):\n def construct(self):\n  self.wait(2)",
        "from manim import *\nclass GeneratedScene(Scene):\n def construct(self):\n  self.add(Circle().shift(RIGHT*8))\n  self.wait(2)",
    ],
)
def test_real_failures_reach_bounded_fallback(tmp_path, bad_code):
    client = FakeClient(bad_code)
    clip = ManimRenderer(tmp_path, client, attempts=2).render(SCENE, STYLE)
    assert clip.exists()
    report = json.loads((tmp_path / "test/report.json").read_text())
    assert report[-1]["fallback"] and report[-1]["status"] == "ok"
    assert len([r for r in report if "attempt" in r]) == 3
    if "raise ValueError" not in bad_code:
        assert any(r.get("vision") for r in client.requests)


def test_repair_success_avoids_fallback(tmp_path):
    class RepairClient(FakeClient):
        def complete(self, prompt, **kwargs):
            self.requests.append(kwargs)
            if kwargs.get("vision"):
                return "Replace the invalid scene."
            return (
                "invalid python" if len(self.requests) == 1 else fallback(SCENE, STYLE)
            )

    clip = ManimRenderer(tmp_path, RepairClient(""), attempts=2).render(SCENE, STYLE)
    report = json.loads((tmp_path / "test/report.json").read_text())
    assert clip.exists() and report[-1]["status"] == "ok" and not report[-1]["fallback"]


def test_sandbox_hides_keys_and_workspace(tmp_path, monkeypatch):
    from cinetra.manim_backend import sandbox_render

    monkeypatch.setenv("CINETRA_TEST_SECRET", "must-not-be-visible")
    code = """import os, socket
from pathlib import Path
assert not os.getenv("CINETRA_TEST_SECRET")
assert not os.getenv("NVIDIA_KEY")
assert not Path("/teamspace/studios/this_studio/README.md").exists()
s=socket.socket()
assert s.connect_ex(("1.1.1.1",443)) != 0
""" + fallback(SCENE, STYLE)
    (tmp_path / "scene.py").write_text(code)
    assert sandbox_render(tmp_path, STYLE).exists()


def test_static_partially_clipped_object_is_detected(tmp_path):
    client = FakeClient(
        "from manim import *\nclass GeneratedScene(Scene):\n def construct(self):\n  self.add(Circle().shift(RIGHT*6.5))\n  self.wait(2)"
    )
    ManimRenderer(tmp_path, client, attempts=1).render(SCENE, STYLE)
    report = json.loads((tmp_path / "test/report.json").read_text())
    assert "Out-of-bounds" in report[0]["error"]


def test_call_budget_stops_before_network(monkeypatch):
    from cinetra.nim import NIMClient

    monkeypatch.setenv("NVIDIA_KEY", "test-only")
    c = NIMClient(max_calls=0)
    with pytest.raises(RuntimeError, match="budget exhausted"):
        c.complete("hello")


def test_timeout_kills_detached_child(tmp_path):
    import os, sys, psutil
    from cinetra.process import run_logged

    code = 'import subprocess,sys,time; p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"],start_new_session=True); open("child.pid","w").write(str(p.pid)); time.sleep(60)'
    with pytest.raises(RuntimeError, match="lifetime"):
        run_logged(
            [sys.executable, "-c", code],
            cwd=tmp_path,
            env={"PATH": os.environ["PATH"]},
            log=tmp_path / "log",
            timeout=1,
        )
    pid = int((tmp_path / "child.pid").read_text())
    assert (
        not psutil.pid_exists(pid)
        or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    )


def test_limiter_spaces_requests_per_model(monkeypatch):
    from cinetra import nim

    now = [0.0]
    monkeypatch.setattr(nim.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(
        nim.time, "sleep", lambda seconds: now.__setitem__(0, now[0] + seconds)
    )
    limiter = nim.ModelLimiter(rpm=40)
    limiter.acquire()
    limiter.acquire()
    limiter.acquire()
    assert now[0] == 3.0


def test_transient_provider_error_retries_and_counts_calls(monkeypatch):
    import httpx
    from types import SimpleNamespace
    from openai import RateLimitError
    from cinetra import nim

    monkeypatch.setenv("NVIDIA_KEY", "test-only")
    monkeypatch.setattr(nim.time, "sleep", lambda _: None)
    monkeypatch.setattr(nim.ModelLimiter, "acquire", lambda self: None)
    client = nim.NIMClient(max_calls=2)
    count = [0]

    def create(**kwargs):
        count[0] += 1
        if count[0] == 1:
            response = httpx.Response(
                429, request=httpx.Request("POST", "https://example.invalid")
            )
            raise RateLimitError("rate limited", response=response, body=None)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="fixed"))]
        )

    monkeypatch.setattr(client.client.chat.completions, "create", create)
    assert client.complete("test") == "fixed"
    assert client.calls == 2


def test_explicit_template_is_not_reported_as_repair_fallback(tmp_path):
    scene = SCENE.model_copy(update={"mode": "template"})
    ManimRenderer(tmp_path).render(scene, STYLE)
    report = json.loads((tmp_path / "test/report.json").read_text())
    assert report[-1]["template"] is True
    assert report[-1]["fallback"] is False


def test_generated_symlinks_cannot_redirect_parent_writes(tmp_path):
    victim = tmp_path / "host-file.txt"
    victim.write_text("private host data")
    code = (
        "import pathlib\n"
        f"pathlib.Path('/work/render.log').symlink_to({str(victim)!r})\n"
        f"pathlib.Path('/work/clip.mp4').symlink_to({str(victim)!r})\n"
    ) + fallback(SCENE, STYLE)
    output = ManimRenderer(tmp_path / "renders", FakeClient(code), attempts=1).render(SCENE, STYLE)
    assert output.exists()
    assert victim.read_text() == "private host data"
    assert (tmp_path / "renders/test/attempt-1/sandbox/render.log").is_symlink()
    report = json.loads((tmp_path / "renders/test/report.json").read_text())
    assert report[-1]["status"] == "ok" and not report[-1]["fallback"]


@pytest.mark.parametrize("ancestor", [False, True])
def test_sandbox_artifact_copy_rejects_symlinks(tmp_path, ancestor):
    from cinetra.media import copy_sandbox_file

    root = tmp_path / "sandbox"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "clip.mp4").write_bytes(b"private data")
    if ancestor:
        (root / "media").symlink_to(outside, target_is_directory=True)
        source = root / "media/clip.mp4"
    else:
        source = root / "clip.mp4"
        source.symlink_to(outside / "clip.mp4")
    destination = tmp_path / "copied.mp4"
    with pytest.raises(RuntimeError, match="unsafe|regular"):
        copy_sandbox_file(source, root, destination, limit=1024)
    assert not destination.exists()


def test_sandbox_artifact_copy_rejects_oversized_files(tmp_path):
    from cinetra.media import copy_sandbox_file

    root = tmp_path / "sandbox"
    root.mkdir()
    source = root / "clip.mp4"
    source.write_bytes(b"x" * 33)
    with pytest.raises(RuntimeError, match="bounded regular"):
        copy_sandbox_file(source, root, tmp_path / "copied.mp4", limit=32)


def test_generated_media_cannot_be_a_host_file_playlist(tmp_path):
    from cinetra.media import probe

    # It must be rejected as a non-MP4 before any demuxer can follow a file or
    # URL reference. Inspection itself has a fresh no-network/filesystem jail.
    source = tmp_path / "raw.mp4"
    source.write_text("#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\nfile:///etc/passwd\n#EXT-X-ENDLIST\n")
    with pytest.raises(RuntimeError, match="moov atom|Invalid data"):
        probe(source, isolated=True)


def test_render_process_cannot_consume_parent_shell_input():
    import sys
    from cinetra.process import run_captured

    result = run_captured([sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))"], timeout=2)
    assert result.returncode == 0 and result.stdout.strip() == "''"


def test_run_captured_bounds_untrusted_stdout(tmp_path):
    import os
    import sys
    from cinetra.process import run_logged

    log = tmp_path / "render.log"
    with pytest.raises(RuntimeError, match="output exceeded"):
        run_logged(
            [sys.executable, "-c", "import sys; sys.stdout.write('x' * 2000000)"],
            cwd=tmp_path, env={"PATH": os.environ["PATH"]}, log=log, timeout=5,
        )
    assert log.stat().st_size < 1024
