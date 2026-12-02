"""Offline tests for the demo_builder package, doctor checks, and CLI subcommands."""

from __future__ import annotations

import json
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest

import demo_builder
import demo_builder.captions as pkg_captions
import demo_builder.compositor as pkg_compositor
import demo_builder.mcp_server as mcp_server
import demo_builder.narration as pkg_narration
import demo_builder.record_demo as pkg_record_demo
import demo_builder.vhs_compiler as pkg_vhs_compiler
from demo_builder import cli, doctor
from scripts import (
    captions as shim_captions,
)
from scripts import (
    compositor as shim_compositor,
)
from scripts import (
    narration as shim_narration,
)
from scripts import (
    record_demo as shim_record_demo,
)
from scripts import (
    vhs_compiler as shim_vhs_compiler,
)

ROOT = Path(__file__).resolve().parents[1]


def _completed(
    args: list[str],
    *,
    returncode: int = 0,
    stdout: str = "",
    stderr: str = "",
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=args, returncode=returncode, stdout=stdout, stderr=stderr)


class TestPackageAndShims:
    """Verify package metadata, placeholder entrypoints, and scripts/ shims."""

    def test_version_and_pyproject_metadata(self) -> None:
        assert demo_builder.__version__ == "0.2.0"
        data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        project = data["project"]
        assert project["version"] == "0.2.0"
        assert project["dependencies"] == []
        assert project["optional-dependencies"]["browser"] == ["playwright>=1.40"]
        assert project["scripts"]["demo-builder"] == "demo_builder.cli:main"
        assert project["scripts"]["demo-builder-mcp"] == "demo_builder.mcp_server:main"
        assert data["tool"]["pytest"]["ini_options"]["pythonpath"] == ["src", "."]

    def test_scripts_shims_alias_package_modules(self) -> None:
        assert shim_record_demo is pkg_record_demo
        assert shim_compositor is pkg_compositor
        assert shim_narration is pkg_narration
        assert shim_captions is pkg_captions
        assert shim_vhs_compiler is pkg_vhs_compiler

    def test_mcp_server_placeholder_entrypoint(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        # Keep existing test function name for precheck continuity after replacing the placeholder.
        import io

        monkeypatch.setattr(mcp_server.sys, "stdin", io.StringIO(""))
        code = mcp_server.main([])
        assert code == 0
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "demo-builder-mcp" in captured.err.lower()


@pytest.fixture(autouse=True)
def _isolate_fal_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    fake_home = tmp_path / "home"
    fake_home.mkdir(exist_ok=True)
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.setattr(Path, "home", lambda: fake_home)
    return fake_home


class TestDoctor:
    """Verify offline environment diagnostics and OS-specific install hints."""

    def test_all_tools_present_with_drawtext(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            doctor.shutil,
            "which",
            lambda name: f"/usr/local/bin/{name}" if name in {"ffmpeg", "ffprobe", "vhs"} else None,
        )

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            if cmd[0].endswith("ffmpeg") and "-version" in cmd:
                return _completed(cmd, stdout="ffmpeg version 7.1 --enable-libfreetype\n")
            if cmd[0].endswith("ffmpeg") and "-filters" in cmd:
                return _completed(cmd, stdout=" ... drawtext          V->V       Draw text on top of video\n")
            if cmd[0].endswith("ffprobe") and "-version" in cmd:
                return _completed(cmd, stdout="ffprobe version 7.1\n")
            if cmd[0].endswith("vhs") and "--version" in cmd:
                return _completed(cmd, stdout="vhs version v0.8.0\n")
            # Playwright Chromium probe
            return _completed(cmd, stdout="/cache/chromium/chrome\n")

        monkeypatch.setattr(doctor.subprocess, "run", fake_run)

        report = doctor.run_doctor(platform="darwin")
        assert report["ok"] is True
        assert report["platform"] == "darwin"

        checks = report["checks"]
        assert checks["ffmpeg"]["status"] == "ok"
        assert checks["ffmpeg"]["ok"] is True
        assert checks["ffmpeg"]["available"] is True
        assert checks["ffmpeg"]["drawtext"] is True
        assert checks["ffmpeg"]["path"] == "/usr/local/bin/ffmpeg"
        assert "7.1" in (checks["ffmpeg"]["version"] or "")

        assert checks["ffprobe"]["status"] == "ok"
        assert checks["ffprobe"]["ok"] is True
        assert checks["ffprobe"]["available"] is True

        assert checks["vhs"]["status"] == "ok"
        assert checks["vhs"]["ok"] is True
        assert checks["vhs"]["available"] is True
        assert checks["vhs"]["optional"] is True

        assert checks["playwright_chromium"]["status"] == "ok"
        assert checks["playwright_chromium"]["ok"] is True
        assert checks["playwright_chromium"]["available"] is True
        assert checks["playwright_chromium"]["optional"] is True
        assert checks["playwright_chromium"]["path"] == "/cache/chromium/chrome"

        assert checks["fal_ai_mcp"]["status"] == "optional"
        assert checks["fal_ai_mcp"]["ok"] is True
        assert checks["fal_ai_mcp"]["available"] is False
        assert checks["fal_ai_mcp"]["required"] is False
        assert checks["fal_ai_mcp"]["optional"] is True
        assert "fal.ai" in checks["fal_ai_mcp"]["message"].lower()

        text = doctor.format_doctor_report(report)
        assert "ffmpeg" in text
        assert "drawtext" in text
        assert "ffprobe" in text
        assert "vhs" in text
        assert "Playwright" in text
        assert "fal.ai" in text

    def test_ffmpeg_without_drawtext_reports_warning(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            doctor.shutil,
            "which",
            lambda name: f"/usr/bin/{name}" if name in {"ffmpeg", "ffprobe"} else None,
        )

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            if cmd[0].endswith("ffmpeg") and "-version" in cmd:
                return _completed(cmd, stdout="ffmpeg version 6.1\n")
            if cmd[0].endswith("ffmpeg") and "-filters" in cmd:
                return _completed(cmd, stdout=" ... scale             V->V       Scale the input video\n")
            if cmd[0].endswith("ffprobe") and "-version" in cmd:
                return _completed(cmd, stdout="ffprobe version 6.1\n")
            return _completed(cmd, returncode=1, stderr="ModuleNotFoundError: playwright")

        monkeypatch.setattr(doctor.subprocess, "run", fake_run)

        report = doctor.run_doctor(platform="linux")
        assert report["ok"] is True
        ffmpeg_check = report["checks"]["ffmpeg"]
        assert ffmpeg_check["status"] == "warn"
        assert ffmpeg_check["ok"] is True
        assert ffmpeg_check["available"] is True
        assert ffmpeg_check["drawtext"] is False
        assert "libfreetype" in (ffmpeg_check["hint"] or "").lower()

        vhs_check = report["checks"]["vhs"]
        assert vhs_check["status"] == "missing"
        assert vhs_check["required"] is False
        assert vhs_check["optional"] is True
        assert vhs_check["available"] is False
        assert vhs_check["ok"] is True

        pw_check = report["checks"]["playwright_chromium"]
        assert pw_check["status"] == "missing"
        assert pw_check["required"] is False
        assert pw_check["optional"] is True
        assert pw_check["available"] is False
        assert pw_check["ok"] is True

        assert report["checks"]["fal_ai_mcp"]["status"] == "optional"
        assert report["checks"]["fal_ai_mcp"]["available"] is False
        assert report["checks"]["fal_ai_mcp"]["ok"] is True

    @pytest.mark.parametrize(
        ("platform", "expected_ffmpeg_hint", "expected_vhs_hint"),
        [
            ("darwin", "brew install ffmpeg", "brew install vhs"),
            ("linux", "apt", "vhs"),
            ("win32", "winget", "vhs"),
        ],
    )
    def test_missing_tools_report_os_install_hints(
        self,
        monkeypatch: pytest.MonkeyPatch,
        platform: str,
        expected_ffmpeg_hint: str,
        expected_vhs_hint: str,
    ) -> None:
        monkeypatch.setattr(doctor.shutil, "which", lambda _name: None)
        monkeypatch.setattr(
            doctor.subprocess,
            "run",
            lambda cmd, **kwargs: _completed(cmd, returncode=1, stderr="not installed"),
        )

        report = doctor.run_doctor(platform=platform)
        assert report["ok"] is False
        assert report["checks"]["ffmpeg"]["status"] == "missing"
        assert report["checks"]["ffmpeg"]["ok"] is False
        assert report["checks"]["ffmpeg"]["available"] is False
        assert expected_ffmpeg_hint in (report["checks"]["ffmpeg"]["hint"] or "").lower()
        assert report["checks"]["ffprobe"]["status"] == "missing"
        assert report["checks"]["ffprobe"]["ok"] is False
        assert report["checks"]["ffprobe"]["available"] is False
        assert report["checks"]["vhs"]["status"] == "missing"
        assert report["checks"]["vhs"]["required"] is False
        assert report["checks"]["vhs"]["optional"] is True
        assert report["checks"]["vhs"]["available"] is False
        assert report["checks"]["vhs"]["ok"] is True
        assert expected_vhs_hint in (report["checks"]["vhs"]["hint"] or "").lower()
        assert report["checks"]["playwright_chromium"]["status"] == "missing"
        assert report["checks"]["playwright_chromium"]["required"] is False
        assert report["checks"]["playwright_chromium"]["optional"] is True
        assert report["checks"]["playwright_chromium"]["available"] is False
        assert report["checks"]["playwright_chromium"]["ok"] is True
        assert "playwright" in (report["checks"]["playwright_chromium"]["hint"] or "").lower()
        # fal.ai MCP is always optional and never causes failure
        assert report["checks"]["fal_ai_mcp"]["ok"] is True
        assert report["checks"]["fal_ai_mcp"]["available"] is False
        assert report["checks"]["fal_ai_mcp"]["status"] == "optional"

        text = doctor.format_doctor_report(report)
        assert expected_ffmpeg_hint in text.lower()
        assert "fal.ai" in text.lower()

    def test_fal_ai_mcp_detects_fal_key_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("FAL_KEY", "fal-test-secret")
        check = doctor._check_fal_ai_mcp()
        assert check["status"] == "ok"
        assert check["available"] is True
        assert check["ok"] is True
        assert check["required"] is False
        assert check["optional"] is True
        assert check["hint"] is None

    def test_fal_ai_mcp_ignores_blank_fal_key_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("FAL_KEY", "   ")
        check = doctor._check_fal_ai_mcp()
        assert check["status"] == "optional"
        assert check["available"] is False
        assert check["ok"] is True
        assert check["required"] is False
        assert check["optional"] is True

    @pytest.mark.parametrize(
        ("rel_path", "content"),
        [
            (
                ".gemini/antigravity/mcp_config.json",
                json.dumps({"mcpServers": {"fal-ai": {"command": "npx"}}}),
            ),
            (".claude.json", json.dumps({"mcpServers": {"fal": {"url": "https://mcp.fal.ai"}}})),
            (
                ".claude.json",
                json.dumps({"projects": {"/tmp/demo": {"mcpServers": {"fal-ai": {"command": "uvx"}}}}}),
            ),
            (".claude/mcp.json", json.dumps({"mcpServers": {"fal": {"command": "npx"}}})),
            (".codex/config.toml", '[mcp_servers.fal]\ncommand = "npx"\n'),
            (".codex/config.toml", '[mcp_servers."fal-ai"]\nurl = "https://mcp.fal.ai"\n'),
        ],
    )
    def test_fal_ai_mcp_detects_standard_config_files(
        self,
        _isolate_fal_environment: Path,
        rel_path: str,
        content: str,
    ) -> None:
        cfg = _isolate_fal_environment / rel_path
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text(content, encoding="utf-8")

        check = doctor._check_fal_ai_mcp()
        assert check["status"] == "ok"
        assert check["available"] is True
        assert check["ok"] is True
        assert check["required"] is False
        assert check["optional"] is True
        assert check["hint"] is None

    def test_fal_ai_mcp_handles_malformed_and_unreadable_configs_gracefully(
        self,
        _isolate_fal_environment: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        gemini_cfg = _isolate_fal_environment / ".gemini" / "antigravity" / "mcp_config.json"
        gemini_cfg.parent.mkdir(parents=True, exist_ok=True)
        gemini_cfg.write_text("{not-valid-json", encoding="utf-8")

        claude_cfg = _isolate_fal_environment / ".claude.json"
        claude_cfg.write_text(
            json.dumps({"mcpServers": {"default": {"command": "npx"}, "fal": {"disabled": True}}}),
            encoding="utf-8",
        )

        # Simulate an unreadable file (e.g. directory or permission error)
        claude_mcp = _isolate_fal_environment / ".claude" / "mcp.json"
        claude_mcp.parent.mkdir(parents=True, exist_ok=True)
        claude_mcp.mkdir()

        codex_cfg = _isolate_fal_environment / ".codex" / "config.toml"
        codex_cfg.parent.mkdir(parents=True, exist_ok=True)
        codex_cfg.write_text("not = [valid toml", encoding="utf-8")

        check = doctor._check_fal_ai_mcp()
        assert check["status"] == "optional"
        assert check["available"] is False
        assert check["ok"] is True
        assert check["required"] is False
        assert check["optional"] is True

        # Invalid UTF-8 bytes are also handled gracefully
        bad_utf8_cfg = _isolate_fal_environment / ".claude" / "mcp.json"
        claude_mcp.rmdir()
        bad_utf8_cfg.write_bytes(b"\xff\xfe\x00\x01")
        check_utf8 = doctor._check_fal_ai_mcp()
        assert check_utf8["status"] == "optional"
        assert check_utf8["available"] is False
        assert check_utf8["ok"] is True

        # A valid later config still succeeds when earlier configs are malformed/unreadable
        codex_cfg.write_text('[mcp_servers.fal-ai]\ncommand = "npx"\n', encoding="utf-8")
        check_after = doctor._check_fal_ai_mcp()
        assert check_after["status"] == "ok"
        assert check_after["available"] is True
        assert check_after["ok"] is True

        # PermissionError on read_text is also handled gracefully
        def raise_permission_error(self: Path, *args: Any, **kwargs: Any) -> str:
            raise PermissionError("denied")

        monkeypatch.setattr(Path, "read_text", raise_permission_error)
        check_perm = doctor._check_fal_ai_mcp()
        assert check_perm["status"] == "optional"
        assert check_perm["available"] is False
        assert check_perm["ok"] is True


class TestCliSubcommands:
    """Verify doctor, validate, presets, plan-media, record, and legacy CLI dispatch."""

    def test_cli_doctor_json_and_human(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setattr(
            doctor.shutil,
            "which",
            lambda name: f"/usr/bin/{name}" if name in {"ffmpeg", "ffprobe"} else None,
        )

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            if cmd[0].endswith("ffmpeg") and "-version" in cmd:
                return _completed(cmd, stdout="ffmpeg version 7.0 --enable-libfreetype\n")
            if cmd[0].endswith("ffmpeg") and "-filters" in cmd:
                return _completed(cmd, stdout=" ... drawtext V->V\n")
            if cmd[0].endswith("ffprobe") and "-version" in cmd:
                return _completed(cmd, stdout="ffprobe version 7.0\n")
            return _completed(cmd, returncode=1)

        monkeypatch.setattr(doctor.subprocess, "run", fake_run)

        assert cli.main(["doctor", "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is True
        assert payload["checks"]["ffmpeg"]["drawtext"] is True
        assert payload["checks"]["ffmpeg"]["available"] is True
        assert payload["checks"]["vhs"]["status"] == "missing"
        assert payload["checks"]["vhs"]["ok"] is True
        assert payload["checks"]["vhs"]["available"] is False
        assert payload["checks"]["vhs"]["optional"] is True
        assert payload["checks"]["fal_ai_mcp"]["status"] == "optional"
        assert payload["checks"]["fal_ai_mcp"]["available"] is False
        assert payload["checks"]["fal_ai_mcp"]["ok"] is True

        assert cli.main(["doctor"]) == 0
        human = capsys.readouterr().out
        assert "ffmpeg" in human
        assert "fal.ai" in human

    def test_cli_doctor_returns_nonzero_when_required_missing(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setattr(doctor.shutil, "which", lambda _name: None)
        monkeypatch.setattr(
            doctor.subprocess,
            "run",
            lambda cmd, **kwargs: _completed(cmd, returncode=1),
        )

        assert cli.main(["doctor", "--json"]) == 1
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is False

    def test_cli_presets_json_and_human(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert cli.main(["presets", "--json"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert "catppuccin" in payload["frame_presets"]
        assert "midnight" in payload["frame_presets"]
        assert payload["default_frame_preset"] == pkg_compositor.DEFAULT_PRESET
        assert "fade" in payload["transitions"]
        assert "bottom-right" in payload["pip_corners"]
        assert "smooth" in payload["cadences"]
        assert "human" in payload["cadences"]

        assert cli.main(["presets"]) == 0
        human = capsys.readouterr().out
        assert "catppuccin" in human
        assert "smooth" in human
        assert "fade" in human

    def test_cli_validate_valid_storyboards(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        browser_sb = tmp_path / "browser.json"
        browser_sb.write_text(
            json.dumps({"name": "b", "steps": [{"action": "pause", "ms": 200}]}),
            encoding="utf-8",
        )
        assert cli.main(["validate", str(browser_sb)]) == 0
        assert "valid" in capsys.readouterr().out.lower()

        term_sb = tmp_path / "term.json"
        term_sb.write_text(
            json.dumps(
                {
                    "name": "t",
                    "mode": "terminal",
                    "steps": [{"action": "type", "text": "echo hi", "enter": True}],
                }
            ),
            encoding="utf-8",
        )
        assert cli.main(["validate", str(term_sb)]) == 0
        capsys.readouterr()

        card_sb = tmp_path / "card.json"
        card_sb.write_text(
            json.dumps({"name": "c", "mode": "card", "title": "Hello"}),
            encoding="utf-8",
        )
        assert cli.main(["validate", str(card_sb)]) == 0
        capsys.readouterr()

        multi_sb = tmp_path / "multi.json"
        multi_sb.write_text(
            json.dumps(
                {
                    "name": "m",
                    "frame": {"preset": "aurora"},
                    "scenes": [
                        {"mode": "card", "title": "Intro"},
                        {
                            "mode": "terminal",
                            "transition": {"type": "fade", "duration": 0.5},
                            "steps": [{"action": "type", "text": "ls", "enter": True}],
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
        assert cli.main(["validate", str(multi_sb)]) == 0

    @pytest.mark.parametrize(
        "bad_spec",
        [
            {"name": "empty-steps", "steps": []},
            {"name": "bad-mode", "mode": "vr", "steps": [{"action": "pause", "ms": 100}]},
            {"name": "bad-frame", "frame": {"preset": "neon-99"}, "steps": [{"action": "pause", "ms": 100}]},
            {"name": "empty-scenes", "scenes": []},
            {
                "name": "bad-transition",
                "scenes": [
                    {"mode": "card", "title": "A"},
                    {"mode": "card", "title": "B", "transition": {"type": "starwipe", "duration": 0.5}},
                ],
            },
        ],
    )
    def test_cli_validate_rejects_invalid_storyboards(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        bad_spec: dict[str, Any],
    ) -> None:
        sb = tmp_path / "bad.json"
        sb.write_text(json.dumps(bad_spec), encoding="utf-8")
        assert cli.main(["validate", str(sb)]) == 1
        assert capsys.readouterr().err.strip()

    def test_cli_validate_missing_file_and_bad_json(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        assert cli.main(["validate", str(tmp_path / "does-not-exist.json")]) == 1
        assert capsys.readouterr().err.strip()

        broken = tmp_path / "broken.json"
        broken.write_text("{not-json", encoding="utf-8")
        assert cli.main(["validate", str(broken)]) == 1
        assert capsys.readouterr().err.strip()

    def test_cli_plan_media_dispatches_and_outputs_manifest(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        sb = tmp_path / "narrated.json"
        sb.write_text(
            json.dumps({"steps": [{"action": "pause", "ms": 300, "narrate": "Hello world."}]}),
            encoding="utf-8",
        )
        out_dir = tmp_path / "out"

        assert cli.main(["plan-media", str(sb), "--out-dir", str(out_dir)]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["total"] == 1
        assert payload["missing_count"] == 1
        assert payload["narration_dir"] == str(out_dir / ".narration-cache")

        # Also works without explicit --out-dir
        assert cli.main(["plan-media", str(sb)]) == 0
        payload2 = json.loads(capsys.readouterr().out)
        assert payload2["total"] == 1

    def test_cli_record_and_legacy_dispatch(self, monkeypatch: pytest.MonkeyPatch) -> None:
        captured: list[list[str] | None] = []

        def fake_record_main(argv: list[str] | None = None) -> int:
            captured.append(argv)
            return 0

        monkeypatch.setattr(cli.record_demo, "main", fake_record_main)

        assert cli.main(["record", "demo.json", "--out-dir", "out", "--no-webm"]) == 0
        assert captured[-1] == ["demo.json", "--out-dir", "out", "--no-webm"]

        assert cli.main(["demo.json", "--out-dir", "out", "--no-frame"]) == 0
        assert captured[-1] == ["demo.json", "--out-dir", "out", "--no-frame"]

    def test_cli_version_and_help(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert cli.main(["--version"]) == 0
        assert "0.2.0" in capsys.readouterr().out

        assert cli.main(["--help"]) == 0
        help_out = capsys.readouterr().out
        for subcmd in ("doctor", "validate", "presets", "plan-media", "record"):
            assert subcmd in help_out
