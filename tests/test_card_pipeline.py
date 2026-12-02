"""Offline and real-ffmpeg pipeline tests for mode: card in record_demo.py and narration.py."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import narration, record_demo  # noqa: E402


def _write_tiny_png(path: Path, width: int = 8, height: int = 8) -> Path:
    """Write a valid minimal RGBA PNG file without external dependencies."""

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    raw_rows = b"".join(b"\x00" + b"\x38\xbd\xf8\xff" * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_rows))
        + _chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png_bytes)
    return path


def _make_fake_ffmpeg(calls: list[list[str]], *, duration: float = 10.0) -> Any:
    """Return a subprocess.run fake that records ffmpeg/vhs calls and creates dummy outputs."""

    def _fake_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd[0] == "ffprobe":
            return subprocess.CompletedProcess(cmd, 0, f"{duration}\n", "")
        if cmd[0] == "vhs":
            tape_path = Path(cmd[1])
            stem = tape_path.stem
            raw_mp4 = tape_path.parent / f"{stem}.raw.mp4"
            raw_mp4.write_bytes(b"RAW_MP4")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if cmd[0] == "ffmpeg":
            calls.append(list(cmd))
            out_file = Path(cmd[-1])
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_bytes(b"VIDEO_BYTES" * 128)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        raise AssertionError(f"Unexpected command: {cmd}")

    return _fake_run


class TestCardNarrationExtraction:
    """Verify narration cue extraction for mode: card storyboards and scenes."""

    def test_extract_cues_card_string_and_dict_narrate(self) -> None:
        str_spec: dict[str, Any] = {
            "mode": "card",
            "title": "Welcome",
            "narrate": "Hello from the intro card.",
            "narration": {"voice": "bm_george", "speed": 1.1},
        }
        cues = narration.extract_cues(str_spec)
        assert len(cues) == 1
        assert cues[0].text == "Hello from the intro card."
        assert cues[0].step_index == 0
        assert cues[0].at is None
        assert cues[0].voice == "bm_george"
        assert cues[0].speed == pytest.approx(1.1)

        dict_spec: dict[str, Any] = {
            "mode": "card",
            "title": "Outro",
            "narrate": {
                "text": "Visit our docs today.",
                "model": "fal-ai/custom-tts",
                "voice": "af_bella",
                "speed": 0.95,
                "at": 0.25,
            },
        }
        dict_cues = narration.extract_cues(dict_spec)
        assert len(dict_cues) == 1
        assert dict_cues[0].text == "Visit our docs today."
        assert dict_cues[0].step_index == 0
        assert dict_cues[0].model == "fal-ai/custom-tts"
        assert dict_cues[0].voice == "af_bella"
        assert dict_cues[0].speed == pytest.approx(0.95)
        assert dict_cues[0].at == pytest.approx(0.25)

    def test_extract_cues_card_invalid_narrate_raises(self) -> None:
        with pytest.raises(ValueError, match="narrate"):
            narration.extract_cues({"mode": "card", "title": "Bad", "narrate": {"text": "   "}})
        with pytest.raises(ValueError, match="narrate"):
            narration.extract_cues({"mode": "card", "title": "Bad", "narrate": 42})

    def test_plan_media_includes_single_and_multi_scene_card_cues(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        single_spec: dict[str, Any] = {
            "name": "single-card-plan",
            "mode": "card",
            "title": "Solo",
            "narration": {"voice": "af_heart"},
            "narrate": "Solo card narration.",
        }
        single_storyboard = tmp_path / "single.json"
        single_storyboard.write_text(json.dumps(single_spec), encoding="utf-8")
        out_dir = tmp_path / "out"
        narration_dir = tmp_path / "cache"

        rc_single = record_demo.main(
            [
                str(single_storyboard),
                "--out-dir",
                str(out_dir),
                "--narration-dir",
                str(narration_dir),
                "--plan-media",
            ]
        )
        assert rc_single == 0
        single_manifest = json.loads(capsys.readouterr().out)
        assert single_manifest["total"] == 1
        assert single_manifest["cues"][0]["text"] == "Solo card narration."
        assert single_manifest["cues"][0]["step_index"] == 0

        spec: dict[str, Any] = {
            "name": "card-plan",
            "narration": {"voice": "af_heart"},
            "scenes": [
                {"name": "intro", "mode": "card", "title": "Intro", "narrate": "Welcome aboard."},
                {
                    "name": "live",
                    "mode": "browser",
                    "steps": [{"action": "pause", "ms": 300, "narrate": "Look at this UI."}],
                },
                {
                    "name": "outro",
                    "mode": "card",
                    "title": "Thanks",
                    "narrate": {"text": "Try it now.", "speed": 1.05},
                },
            ],
        }
        storyboard = tmp_path / "story.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")

        rc = record_demo.main(
            [
                str(storyboard),
                "--out-dir",
                str(out_dir),
                "--narration-dir",
                str(narration_dir),
                "--plan-media",
            ]
        )
        assert rc == 0
        manifest = json.loads(capsys.readouterr().out)
        assert manifest["total"] == 3
        assert [c["text"] for c in manifest["cues"]] == [
            "Welcome aboard.",
            "Look at this UI.",
            "Try it now.",
        ]
        assert [c["step_index"] for c in manifest["cues"]] == [0, 0, 0]


class TestSingleSceneCardPipeline:
    """Verify standalone mode: card storyboards."""

    def test_single_scene_card_renders_at_viewport_and_skips_transcode_framing(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        spec: dict[str, Any] = {
            "name": "solo-card",
            "mode": "card",
            "width": 1280,
            "height": 720,
            "fps": 30,
            "frame": {"preset": "sunset"},
            "title": "Release 2.0",
            "subtitle": "Faster builds",
            "duration": 2.5,
        }
        storyboard = tmp_path / "solo.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")
        out_dir = tmp_path / "out"

        ffmpeg_calls: list[list[str]] = []
        monkeypatch.setattr(record_demo.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
        monkeypatch.setattr(record_demo.subprocess, "run", _make_fake_ffmpeg(ffmpeg_calls))

        rc = record_demo.main([str(storyboard), "--out-dir", str(out_dir), "--no-webm"])
        assert rc == 0
        # 1) card render, 2) mp4 transcode, 3) poster extraction
        assert len(ffmpeg_calls) == 3

        card_cmd = ffmpeg_calls[0]
        card_fc = card_cmd[card_cmd.index("-filter_complex") + 1]
        # Single-scene card renders at viewport (1280x720) and inherits frame preset (sunset)
        assert "s=1280x720" in card_fc
        assert "r='249+(236-249)*(X/W+Y/H)/2'" in card_fc
        assert "Release 2.0" in card_fc

        transcode_cmd = ffmpeg_calls[1]
        # Framing must be skipped in _transcode so card is never double-framed
        assert "-filter_complex" not in transcode_cmd

    def test_single_scene_card_narration_pads_duration(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        spec: dict[str, Any] = {
            "name": "narrated-card",
            "mode": "card",
            "width": 1280,
            "height": 720,
            "fps": 30,
            "title": "Welcome",
            "duration": 2.0,
            "narrate": "This narration lasts longer than two seconds.",
            "narration": {"pad_steps": True, "gap_ms": 500},
        }
        storyboard = tmp_path / "narrated.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")
        out_dir = tmp_path / "out"
        narration_dir = tmp_path / "cache"
        narration_dir.mkdir(parents=True, exist_ok=True)

        cue = narration.extract_cues(spec)[0]
        clip_path = narration_dir / f"{cue.id}.wav"
        clip_path.write_bytes(b"RIFF")

        def fake_probe(path: Path) -> float:
            if path.resolve() == clip_path.resolve():
                return 4.0
            return 4.5

        ffmpeg_calls: list[list[str]] = []
        monkeypatch.setattr(record_demo, "_probe_duration", fake_probe)
        monkeypatch.setattr(record_demo.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
        monkeypatch.setattr(record_demo.subprocess, "run", _make_fake_ffmpeg(ffmpeg_calls))

        rc = record_demo.main(
            [
                str(storyboard),
                "--out-dir",
                str(out_dir),
                "--narration-dir",
                str(narration_dir),
                "--no-webm",
            ]
        )
        assert rc == 0

        card_cmd = ffmpeg_calls[0]
        card_fc = card_cmd[card_cmd.index("-filter_complex") + 1]
        # max(2.0, 4.0 + 0.5) = 4.5s
        assert "d=4.5" in card_fc

        vtt = (out_dir / "narrated-card.vtt").read_text(encoding="utf-8")
        srt = (out_dir / "narrated-card.srt").read_text(encoding="utf-8")
        assert "00:00:00.000 --> 00:00:04.000" in vtt
        assert "00:00:00,000 --> 00:00:04,000" in srt

    def test_single_scene_card_pad_steps_false_keeps_configured_duration(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        spec: dict[str, Any] = {
            "name": "unpadded-card",
            "mode": "card",
            "width": 1280,
            "height": 720,
            "fps": 30,
            "title": "Quick Card",
            "duration": 2.0,
            "narrate": "Longer clip ignored for padding.",
            "narration": {"pad_steps": False, "gap_ms": 500},
        }
        storyboard = tmp_path / "unpadded.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")
        out_dir = tmp_path / "out"
        narration_dir = tmp_path / "cache"
        narration_dir.mkdir(parents=True, exist_ok=True)

        cue = narration.extract_cues(spec)[0]
        clip_path = narration_dir / f"{cue.id}.wav"
        clip_path.write_bytes(b"RIFF")

        ffmpeg_calls: list[list[str]] = []
        monkeypatch.setattr(record_demo, "_probe_duration", lambda _path: 4.0)
        monkeypatch.setattr(record_demo.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
        monkeypatch.setattr(record_demo.subprocess, "run", _make_fake_ffmpeg(ffmpeg_calls))

        rc = record_demo.main(
            [
                str(storyboard),
                "--out-dir",
                str(out_dir),
                "--narration-dir",
                str(narration_dir),
                "--no-webm",
            ]
        )
        assert rc == 0

        card_fc = ffmpeg_calls[0][ffmpeg_calls[0].index("-filter_complex") + 1]
        assert "d=2," in card_fc


class TestLogoResolutionAndErrors:
    """Verify relative logo resolution, missing-logo error, and missing-drawtext error."""

    def test_relative_logo_resolved_against_storyboard_dir(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        story_dir = tmp_path / "demos"
        logo_file = _write_tiny_png(story_dir / "assets" / "logo.png")
        spec: dict[str, Any] = {
            "name": "logo-card",
            "mode": "card",
            "logo": "assets/logo.png",
            "duration": 3.0,
        }
        storyboard = story_dir / "story.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")
        out_dir = tmp_path / "out"

        ffmpeg_calls: list[list[str]] = []
        monkeypatch.setattr(record_demo.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
        monkeypatch.setattr(record_demo.subprocess, "run", _make_fake_ffmpeg(ffmpeg_calls))

        rc = record_demo.main([str(storyboard), "--out-dir", str(out_dir), "--no-webm"])
        assert rc == 0

        card_cmd = ffmpeg_calls[0]
        assert "-loop" in card_cmd
        assert "1" in card_cmd
        assert "-t" in card_cmd
        assert "-i" in card_cmd
        assert str(logo_file.resolve()) in card_cmd

    def test_missing_logo_raises_file_not_found_before_ffmpeg(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        spec: dict[str, Any] = {
            "name": "missing-logo",
            "mode": "card",
            "logo": "does-not-exist.png",
        }
        storyboard = tmp_path / "story.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")

        ffmpeg_calls: list[list[str]] = []
        monkeypatch.setattr(record_demo.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
        monkeypatch.setattr(record_demo.subprocess, "run", _make_fake_ffmpeg(ffmpeg_calls))

        with pytest.raises(FileNotFoundError, match=r"does-not-exist\.png"):
            record_demo.main([str(storyboard), "--out-dir", str(tmp_path / "out"), "--no-webm"])
        assert ffmpeg_calls == []

    def test_missing_drawtext_filter_raises_actionable_runtime_error(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        spec: dict[str, Any] = {
            "name": "text-card",
            "mode": "card",
            "title": "Hello World",
        }
        storyboard = tmp_path / "story.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")

        def fake_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[bytes]:
            raise subprocess.CalledProcessError(
                1,
                cmd,
                stderr=(
                    b"[AVFilterGraph @ 0x1] No such filter: 'drawtext'\nError initializing complex filters."
                ),
            )

        monkeypatch.setattr(record_demo.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
        monkeypatch.setattr(record_demo.subprocess, "run", fake_run)

        with pytest.raises(RuntimeError) as exc_info:
            record_demo.main([str(storyboard), "--out-dir", str(tmp_path / "out"), "--no-webm"])
        msg = str(exc_info.value)
        assert "drawtext" in msg
        assert "libfreetype" in msg
        assert "brew install ffmpeg-full" in msg


class TestMultiSceneCardPipeline:
    """Verify intro -> browser -> slate -> terminal -> outro with xfade and zero double-framing."""

    def test_five_scene_card_and_live_pipeline_with_xfade_and_shifted_captions(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        spec: dict[str, Any] = {
            "name": "launch-reel",
            "width": 1280,
            "height": 720,
            "fps": 30,
            "frame": {"preset": "aurora", "padding": 48, "radius": 16, "shadow": True},
            "narration": {"voice": "af_heart", "pad_steps": True, "gap_ms": 250},
            "scenes": [
                {
                    "name": "intro",
                    "mode": "card",
                    "title": "Acme Launch",
                    "duration": 2.0,
                    "narrate": "Intro card line.",
                },
                {
                    "name": "web-ui",
                    "mode": "browser",
                    "transition": {"type": "fade", "duration": 0.5},
                    "steps": [{"action": "goto", "url": "http://localhost:8000", "narrate": "Browser line."}],
                },
                {
                    "name": "slate",
                    "mode": "card",
                    "preset": "midnight",
                    "eyebrow": "PART TWO",
                    "title": "CLI Workflow",
                    "duration": 2.0,
                    "transition": {"type": "wipeleft", "duration": 0.5},
                    "narrate": "Chapter slate line.",
                },
                {
                    "name": "cli",
                    "mode": "terminal",
                    "typing_speed": "50ms",
                    "transition": {"type": "fade", "duration": 0.5},
                    "steps": [
                        {"action": "type", "text": "acme deploy", "enter": True, "narrate": "Terminal line."}
                    ],
                },
                {
                    "name": "outro",
                    "mode": "card",
                    "title": "Get Started",
                    "duration": 2.5,
                    "transition": {"type": "fade", "duration": 0.5},
                    "narrate": "Outro card line.",
                },
            ],
        }
        storyboard = tmp_path / "reel.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")
        out_dir = tmp_path / "out"
        narration_dir = tmp_path / "cache"
        narration_dir.mkdir(parents=True, exist_ok=True)

        # Populate narration cache for all 5 scenes.
        plan = record_demo._build_storyboard_plan(spec, narration_dir)
        assert plan["total"] == 5
        cue_durations: dict[Path, float] = {}
        for entry in plan["cues"]:
            p = Path(entry["target_path"])
            p.write_bytes(b"RIFF")
            cue_durations[p.resolve()] = 1.0

        def fake_browser(scene_s: dict[str, Any], raw_dir: Path, **kwargs: Any) -> Path:
            if kwargs.get("step_starts_out") is not None:
                kwargs["step_starts_out"][0] = 0.0
            raw = raw_dir / f"{scene_s.get('name', 'browser')}.raw.webm"
            raw.write_bytes(b"WEBM")
            return raw

        def fake_probe(path: Path) -> float:
            resolved = path.resolve()
            if resolved in cue_durations:
                return cue_durations[resolved]
            if "scene_0" in path.name:
                return 2.0
            if "scene_1" in path.name:
                return 4.0
            if "scene_2" in path.name:
                return 2.0
            if "scene_3" in path.name:
                return 3.0
            if "scene_4" in path.name:
                return 2.5
            return 11.5  # total stitched duration: 2+4+2+3+2.5 - 4*0.5 = 11.5

        ffmpeg_calls: list[list[str]] = []
        monkeypatch.setattr(record_demo, "_record_browser", fake_browser)
        monkeypatch.setattr(record_demo, "_probe_duration", fake_probe)
        monkeypatch.setattr(record_demo.shutil, "which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr(record_demo.subprocess, "run", _make_fake_ffmpeg(ffmpeg_calls))

        rc = record_demo.main(
            [
                str(storyboard),
                "--out-dir",
                str(out_dir),
                "--narration-dir",
                str(narration_dir),
                "--no-webm",
            ]
        )
        assert rc == 0

        # Expected ffmpeg calls:
        # 0: intro card render (full-bleed 1376x816, inherits aurora)
        # 1: browser scene composite with aurora frame -> 1376x816
        # 2: chapter slate card render (full-bleed 1376x816, explicit midnight override)
        # 3: terminal scene composite with aurora frame -> 1376x816
        # 4: outro card render (full-bleed 1376x816, inherits aurora)
        # 5: xfade stitch at 1376x816
        # 6: final MP4 transcode (NO framing filter, only audio mixing)
        # 7: poster extraction
        assert len(ffmpeg_calls) == 8

        intro_fc = ffmpeg_calls[0][ffmpeg_calls[0].index("-filter_complex") + 1]
        assert "s=1376x816" in intro_fc
        # Aurora gradient (16, 185, 129) -> (99, 102, 241)
        assert "r='16+(99-16)*(X/W+Y/H)/2'" in intro_fc

        browser_frame_fc = ffmpeg_calls[1][ffmpeg_calls[1].index("-filter_complex") + 1]
        assert "1376x816" in browser_frame_fc
        assert "overlay=x=48:y=48:shortest=1" in browser_frame_fc

        slate_fc = ffmpeg_calls[2][ffmpeg_calls[2].index("-filter_complex") + 1]
        assert "s=1376x816" in slate_fc
        # Explicit midnight gradient (15, 23, 42) -> (30, 58, 138)
        assert "r='15+(30-15)*(X/W+Y/H)/2'" in slate_fc

        terminal_frame_fc = ffmpeg_calls[3][ffmpeg_calls[3].index("-filter_complex") + 1]
        assert "1376x816" in terminal_frame_fc
        assert "overlay=x=48:y=48:shortest=1" in terminal_frame_fc

        outro_fc = ffmpeg_calls[4][ffmpeg_calls[4].index("-filter_complex") + 1]
        assert "s=1376x816" in outro_fc
        assert "r='16+(99-16)*(X/W+Y/H)/2'" in outro_fc

        xfade_fc = ffmpeg_calls[5][ffmpeg_calls[5].index("-filter_complex") + 1]
        assert "scale=1376:816" in xfade_fc
        assert "pad=1376:816" in xfade_fc
        assert "xfade=transition=fade:duration=0.5:offset=1.5" in xfade_fc
        assert "xfade=transition=wipeleft:duration=0.5:offset=5" in xfade_fc

        final_fc = ffmpeg_calls[6][ffmpeg_calls[6].index("-filter_complex") + 1]
        # No double-framing in final transcode
        assert "gblur=sigma=16" not in final_fc
        assert "1376x816" not in final_fc

        # Shifted captions: scene starts are 0.0, 1.5, 5.0, 6.5, 9.0
        vtt = (out_dir / "launch-reel.vtt").read_text(encoding="utf-8")
        assert "00:00:00.000 --> 00:00:01.000" in vtt
        assert "Intro card line." in vtt
        assert "00:00:01.500 --> 00:00:02.500" in vtt
        assert "Browser line." in vtt
        assert "00:00:05.000 --> 00:00:06.000" in vtt
        assert "Chapter slate line." in vtt
        assert "00:00:06.500 --> 00:00:07.500" in vtt
        assert "Terminal line." in vtt
        assert "00:00:09.000 --> 00:00:10.000" in vtt
        assert "Outro card line." in vtt

        srt = (out_dir / "launch-reel.srt").read_text(encoding="utf-8")
        assert "00:00:00,000 --> 00:00:01,000" in srt
        assert "00:00:05,000 --> 00:00:06,000" in srt
        assert "00:00:09,000 --> 00:00:10,000" in srt

    def test_multi_scene_card_with_no_frame_renders_at_viewport_and_inherits_none_preset(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        spec: dict[str, Any] = {
            "name": "unframed-reel",
            "width": 1280,
            "height": 720,
            "fps": 30,
            "scenes": [
                {"name": "intro", "mode": "card", "title": "Intro", "duration": 2.0},
                {
                    "name": "live",
                    "mode": "browser",
                    "transition": {"type": "fade", "duration": 0.5},
                    "steps": [{"action": "pause", "ms": 200}],
                },
            ],
        }
        storyboard = tmp_path / "unframed.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")
        out_dir = tmp_path / "out"

        def fake_browser(_scene_s: dict[str, Any], raw_dir: Path, **_kwargs: Any) -> Path:
            raw = raw_dir / "live.raw.webm"
            raw.write_bytes(b"WEBM")
            return raw

        ffmpeg_calls: list[list[str]] = []
        monkeypatch.setattr(record_demo, "_record_browser", fake_browser)
        monkeypatch.setattr(record_demo, "_probe_duration", lambda _path: 2.0)
        monkeypatch.setattr(record_demo.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
        monkeypatch.setattr(record_demo.subprocess, "run", _make_fake_ffmpeg(ffmpeg_calls))

        rc = record_demo.main([str(storyboard), "--out-dir", str(out_dir), "--no-webm", "--no-frame"])
        assert rc == 0

        # 0: card render (1280x720, preset=none), 1: xfade (1280x720),
        # 2: final transcode (no framing), 3: poster
        assert len(ffmpeg_calls) == 4
        card_fc = ffmpeg_calls[0][ffmpeg_calls[0].index("-filter_complex") + 1]
        assert "color=c=#0f172a:s=1280x720:r=30:d=2,format=rgba" in card_fc

        xfade_fc = ffmpeg_calls[1][ffmpeg_calls[1].index("-filter_complex") + 1]
        assert "scale=1280:720" in xfade_fc

        assert "-filter_complex" not in ffmpeg_calls[2]


class TestRealFfmpegCardSmoke:
    """Real ffmpeg end-to-end smoke test: logo card -> xfade -> framed live clip -> xfade -> outro card."""

    def test_real_ffmpeg_logo_card_xfade_framed_live_and_outro_card(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        if shutil.which("ffmpeg") is None:
            return
        logo_path = _write_tiny_png(tmp_path / "logo.png", width=24, height=24)

        def _make_live_clip(path: Path) -> Path:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=#1e1e2e:s=160x90:d=1.8:r=15",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    str(path),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            return path

        spec: dict[str, Any] = {
            "name": "smoke-card-reel",
            "width": 160,
            "height": 90,
            "fps": 15,
            "poster_time": 0.4,
            "frame": {"preset": "catppuccin", "padding": 16, "radius": 8, "shadow": True},
            "scenes": [
                {
                    "name": "intro",
                    "mode": "card",
                    "logo": logo_path.name,
                    "logo_height": 24,
                    "duration": 1.4,
                },
                {
                    "name": "live",
                    "mode": "browser",
                    "transition": {"type": "fade", "duration": 0.4},
                    "steps": [{"action": "pause", "ms": 300}],
                },
                {
                    "name": "outro",
                    "mode": "card",
                    "logo": logo_path.name,
                    "logo_height": 24,
                    "preset": "midnight",
                    "duration": 1.4,
                    "transition": {"type": "fade", "duration": 0.4},
                },
            ],
        }
        storyboard = tmp_path / "smoke_card.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")
        out_dir = tmp_path / "out"

        def fake_browser(_scene_s: dict[str, Any], raw_dir: Path, **_kwargs: Any) -> Path:
            return _make_live_clip(raw_dir / "live.mp4")

        monkeypatch.setattr(record_demo, "_record_browser", fake_browser)

        rc = record_demo.main([str(storyboard), "--out-dir", str(out_dir), "--no-webm"])
        assert rc == 0

        mp4 = out_dir / "smoke-card-reel.mp4"
        poster = out_dir / "smoke-card-reel.png"
        assert mp4.is_file() and mp4.stat().st_size > 0
        assert poster.is_file() and poster.stat().st_size > 0

        if shutil.which("ffprobe") is not None:
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height",
                    "-of",
                    "csv=p=0:s=x",
                    str(mp4),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            # 160x90 + 2*16px padding => 192x122 (must not be double-framed to 224x154)
            assert probe.stdout.strip() == "192x122"


class TestCardPosterClampingAndFallback:
    """Verify poster_time clamping on short clips and 0.0s retry when no poster is produced."""

    def test_short_card_clamps_poster_time_to_duration_minus_tenth(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        spec: dict[str, Any] = {
            "name": "short-card",
            "mode": "card",
            "title": "Quick",
            "duration": 0.8,
        }
        storyboard = tmp_path / "short.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")
        out_dir = tmp_path / "out"

        ffmpeg_calls: list[list[str]] = []
        monkeypatch.setattr(record_demo.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
        monkeypatch.setattr(record_demo.subprocess, "run", _make_fake_ffmpeg(ffmpeg_calls, duration=0.8))

        rc = record_demo.main([str(storyboard), "--out-dir", str(out_dir), "--no-webm"])
        assert rc == 0

        poster_cmd = ffmpeg_calls[-1]
        ss_val = float(poster_cmd[poster_cmd.index("-ss") + 1])
        assert ss_val == pytest.approx(0.7)

    def test_multi_scene_card_and_terminal_keeps_non_browser_default_poster_time(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        spec: dict[str, Any] = {
            "name": "non-browser-reel",
            "scenes": [
                {"name": "intro", "mode": "card", "title": "Intro", "duration": 2.0},
                {
                    "name": "cli",
                    "mode": "terminal",
                    "transition": {"type": "fade", "duration": 0.5},
                    "steps": [{"action": "type", "text": "echo ok", "enter": True}],
                },
            ],
        }
        storyboard = tmp_path / "non_browser.json"
        storyboard.write_text(json.dumps(spec), encoding="utf-8")
        out_dir = tmp_path / "out"

        ffmpeg_calls: list[list[str]] = []
        monkeypatch.setattr(record_demo.shutil, "which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr(record_demo.subprocess, "run", _make_fake_ffmpeg(ffmpeg_calls, duration=10.0))

        rc = record_demo.main([str(storyboard), "--out-dir", str(out_dir), "--no-webm"])
        assert rc == 0

        poster_cmd = ffmpeg_calls[-1]
        ss_val = float(poster_cmd[poster_cmd.index("-ss") + 1])
        assert ss_val == pytest.approx(1.5)

    def test_transcode_retries_poster_at_zero_when_ffmpeg_produces_no_file(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        raw_video = tmp_path / "raw.mp4"
        raw_video.write_bytes(b"RAW")
        out_dir = tmp_path / "out"

        ffmpeg_calls: list[list[str]] = []

        def fake_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
            if cmd[0] == "ffprobe":
                return subprocess.CompletedProcess(cmd, 0, "2.0\n", "")
            if cmd[0] == "ffmpeg":
                ffmpeg_calls.append(list(cmd))
                out_file = Path(cmd[-1])
                out_file.parent.mkdir(parents=True, exist_ok=True)
                # Simulate ffmpeg producing no poster file on non-zero seek, succeeding at 0.0
                if out_file.suffix == ".png" and float(cmd[cmd.index("-ss") + 1]) > 0.0:
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                out_file.write_bytes(b"PNG_OR_MP4" * 16)
                return subprocess.CompletedProcess(cmd, 0, "", "")
            raise AssertionError(f"Unexpected command: {cmd}")

        monkeypatch.setattr(record_demo.shutil, "which", lambda _name: "/usr/bin/ffmpeg")
        monkeypatch.setattr(record_demo.subprocess, "run", fake_run)

        record_demo._transcode(
            raw_video,
            out_dir,
            "retry-demo",
            fps=30,
            crf=22,
            poster_time=1.5,
            webm=False,
        )

        poster_cmds = [c for c in ffmpeg_calls if Path(c[-1]).suffix == ".png"]
        assert len(poster_cmds) == 2
        assert float(poster_cmds[0][poster_cmds[0].index("-ss") + 1]) == pytest.approx(1.5)
        assert float(poster_cmds[1][poster_cmds[1].index("-ss") + 1]) == pytest.approx(0.0)
        assert (out_dir / "retry-demo.png").is_file()
