"""Offline unit and protocol tests for the zero-dependency stdio MCP server."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from typing import Any

import pytest

from demo_builder import doctor, mcp_server, record_demo

_PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


def _run_session(requests: list[dict[str, Any] | str]) -> tuple[list[dict[str, Any]], str]:
    """Feed newline-delimited JSON-RPC messages through MCPServer and parse stdout lines."""
    raw_lines = [req if isinstance(req, str) else json.dumps(req) for req in requests]
    in_stream = io.StringIO("\n".join(raw_lines) + "\n")
    out_stream = io.StringIO()
    err_stream = io.StringIO()

    server = mcp_server.MCPServer(in_stream=in_stream, out_stream=out_stream, err_stream=err_stream)
    server.run()

    responses: list[dict[str, Any]] = []
    for line in out_stream.getvalue().splitlines():
        if line.strip():
            responses.append(json.loads(line))
    return responses, err_stream.getvalue()


def _sample_storyboard() -> dict[str, Any]:
    return {
        "name": "mcp-sample",
        "mode": "terminal",
        "frame": "catppuccin",
        "narration": {
            "model": "fal-ai/kokoro/american-english",
            "voice": "af_heart",
            "speed": 1.0,
        },
        "music": {
            "prompt": "subtle lo-fi ambient pad, no vocals",
            "duration_sec": 15,
        },
        "steps": [
            {"action": "type", "text": "echo hello", "narrate": "Run a quick command."},
            {"action": "enter"},
            {"action": "pause", "ms": 500},
        ],
    }


class TestLifecycleAndProtocol:
    """Verify JSON-RPC 2.0 framing, initialize negotiation, ping, and notifications."""

    @pytest.mark.parametrize("version", ["2024-11-05", "2025-03-26"])
    def test_initialize_negotiates_supported_protocol_version(self, version: str) -> None:
        responses, _ = _run_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": version,
                        "capabilities": {},
                        "clientInfo": {"name": "test-client", "version": "1.0"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized",
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "ping",
                },
            ]
        )
        assert len(responses) == 2

        init_resp = responses[0]
        assert init_resp["jsonrpc"] == "2.0"
        assert init_resp["id"] == 1
        result = init_resp["result"]
        assert result["protocolVersion"] == version
        assert result["serverInfo"]["name"] == "demo-builder-mcp"
        assert "tools" in result["capabilities"]
        assert "resources" in result["capabilities"]
        assert "prompts" in result["capabilities"]

        ping_resp = responses[1]
        assert ping_resp == {"jsonrpc": "2.0", "id": 2, "result": {}}

    def test_malformed_json_and_unknown_method_return_jsonrpc_errors(self) -> None:
        responses, _ = _run_session(
            [
                "{not valid json",
                {"jsonrpc": "2.0", "id": 9, "method": "does/not/exist"},
                {"jsonrpc": "1.0", "id": 10, "method": "ping"},
            ]
        )
        assert len(responses) == 3
        assert responses[0]["error"]["code"] == -32700
        assert responses[0]["id"] is None
        assert responses[1]["error"]["code"] == -32601
        assert responses[1]["id"] == 9
        assert responses[2]["error"]["code"] == -32600
        assert responses[2]["id"] == 10

    def test_main_uses_stdio_and_logs_only_to_stderr(self, monkeypatch: pytest.MonkeyPatch) -> None:
        in_stream = io.StringIO(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n")
        out_stream = io.StringIO()
        err_stream = io.StringIO()
        monkeypatch.setattr(mcp_server.sys, "stdin", in_stream)
        monkeypatch.setattr(mcp_server.sys, "stdout", out_stream)
        monkeypatch.setattr(mcp_server.sys, "stderr", err_stream)

        code = mcp_server.main([])
        assert code == 0
        lines = [line for line in out_stream.getvalue().splitlines() if line.strip()]
        assert len(lines) == 1
        assert json.loads(lines[0]) == {"jsonrpc": "2.0", "id": 1, "result": {}}
        assert "demo-builder-mcp" in err_stream.getvalue().lower()


class TestToolsListAndErrors:
    """Verify tools/list schemas and unknown-tool / invalid-params error handling."""

    def test_tools_list_exposes_all_five_tools_with_schemas(self) -> None:
        responses, _ = _run_session([{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}])
        tools = responses[0]["result"]["tools"]
        by_name = {tool["name"]: tool for tool in tools}
        assert set(by_name) == {
            "check_prerequisites",
            "validate_storyboard",
            "list_presets",
            "plan_media",
            "render_demo",
        }
        for tool in tools:
            assert isinstance(tool["description"], str) and tool["description"].strip()
            schema = tool["inputSchema"]
            assert schema["type"] == "object"
            assert isinstance(schema.get("properties"), dict)

    def test_unknown_tool_and_invalid_params_return_errors(self) -> None:
        responses, _ = _run_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "no_such_tool", "arguments": {}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "validate_storyboard", "arguments": {}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "render_demo", "arguments": {"storyboard": _sample_storyboard()}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": "not-an-object",
                },
            ]
        )
        assert [r["error"]["code"] for r in responses] == [-32602, -32602, -32602, -32602]


class TestToolsCall:
    """Verify all 5 MCP tools offline with mocked external dependencies."""

    def test_check_prerequisites_marks_fal_ai_optional(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake_report = {
            "ok": True,
            "platform": "darwin",
            "checks": {
                "ffmpeg": {"status": "ok", "ok": True, "required": True, "hint": None, "message": "ok"},
                "ffprobe": {"status": "ok", "ok": True, "required": True, "hint": None, "message": "ok"},
                "vhs": {
                    "status": "missing",
                    "ok": False,
                    "required": False,
                    "hint": "brew install vhs",
                    "message": "missing",
                },
                "playwright_chromium": {
                    "status": "missing",
                    "ok": False,
                    "required": False,
                    "hint": "uv run playwright install chromium",
                    "message": "missing",
                },
                "fal_ai_mcp": {
                    "status": "optional",
                    "ok": True,
                    "required": False,
                    "optional": True,
                    "message": "Optional: fal.ai MCP is only needed for AI narration and background music.",
                    "hint": "Configure fal.ai MCP.",
                },
            },
        }
        monkeypatch.setattr(doctor, "run_doctor", lambda platform=None: fake_report)

        responses, _ = _run_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "check_prerequisites", "arguments": {}},
                }
            ]
        )
        result = responses[0]["result"]
        assert result.get("isError", False) is False
        payload = json.loads(result["content"][0]["text"])
        assert payload["ok"] is True
        assert payload["checks"]["fal_ai_mcp"]["optional"] is True
        assert payload["checks"]["fal_ai_mcp"]["required"] is False
        assert payload["checks"]["vhs"]["hint"] == "brew install vhs"

    def test_validate_storyboard_inline_and_path(self, tmp_path: Path) -> None:
        sb = _sample_storyboard()
        sb_path = tmp_path / "demo.json"
        sb_path.write_text(json.dumps(sb), encoding="utf-8")

        bad_sb = {"mode": "terminal", "frame": "not-a-preset", "steps": [{"action": "enter"}]}

        responses, _ = _run_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "validate_storyboard", "arguments": {"storyboard": sb}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "validate_storyboard", "arguments": {"storyboard_path": str(sb_path)}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "validate_storyboard", "arguments": {"storyboard": bad_sb}},
                },
            ]
        )
        inline_payload = json.loads(responses[0]["result"]["content"][0]["text"])
        assert inline_payload["valid"] is True
        assert inline_payload["summary"]["mode"] == "terminal"
        assert inline_payload["summary"]["cues"] == 1
        assert inline_payload["summary"]["has_music"] is True

        path_payload = json.loads(responses[1]["result"]["content"][0]["text"])
        assert path_payload["valid"] is True
        assert path_payload["source"] == str(sb_path)

        bad_payload = json.loads(responses[2]["result"]["content"][0]["text"])
        assert bad_payload["valid"] is False
        assert "preset" in bad_payload["error"].lower()

    def test_validate_storyboard_checks_narration_options_and_missing_path(self, tmp_path: Path) -> None:
        bad_gap = {
            "name": "browser-gap",
            "mode": "browser",
            "narration": {"gap_ms": -10},
            "steps": [{"action": "pause", "ms": 200}],
        }
        missing_path = tmp_path / "does-not-exist.json"

        responses, _ = _run_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "validate_storyboard", "arguments": {"storyboard": bad_gap}},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "validate_storyboard",
                        "arguments": {"storyboard_path": str(missing_path)},
                    },
                },
            ]
        )
        gap_payload = json.loads(responses[0]["result"]["content"][0]["text"])
        assert gap_payload["valid"] is False
        assert "gap_ms" in gap_payload["error"]

        missing_payload = json.loads(responses[1]["result"]["content"][0]["text"])
        assert missing_payload["valid"] is False
        assert missing_payload["source"] == str(missing_path)

    def test_list_presets_includes_frame_cadences_and_card_defaults(self) -> None:
        responses, _ = _run_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "list_presets", "arguments": {}},
                }
            ]
        )
        payload = json.loads(responses[0]["result"]["content"][0]["text"])
        assert "catppuccin" in payload["frame_presets"]
        assert "smooth" in payload["cadences"]
        assert "card_defaults" in payload
        assert payload["card_defaults"]["duration"] == 2.5
        assert "center" in payload["card_defaults"]["aligns"]

    def test_plan_media_returns_manifest_with_optional_audio_note(self, tmp_path: Path) -> None:
        sb = _sample_storyboard()
        responses, _ = _run_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "plan_media",
                        "arguments": {
                            "storyboard": sb,
                            "out_dir": str(tmp_path),
                        },
                    },
                }
            ]
        )
        payload = json.loads(responses[0]["result"]["content"][0]["text"])
        assert payload["total"] == 1
        assert len(payload["cues"]) == 1
        cue_id = payload["cues"][0]["id"]
        assert len(cue_id) == 16
        int(cue_id, 16)  # Valid hex digest prefix
        assert payload["music"] is not None
        assert payload["optional"] is True
        note = payload["note"].lower()
        assert "optional" in note
        assert "fal.ai" in note
        assert ".wav" in note and ".mp3" in note

    def test_render_demo_emits_progress_returns_outputs_and_optional_poster(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        out_dir = tmp_path / "out"
        captured_argv: list[list[str]] = []

        def fake_record_main(argv: list[str] | None = None) -> int:
            assert argv is not None
            captured_argv.append(list(argv))
            # Deliberately print to stdout to verify MCP transport stays clean.
            print("noisy stdout line from recorder")
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "hero.mp4").write_bytes(b"fake-mp4-bytes")
            (out_dir / "hero.png").write_bytes(_PNG_HEADER)
            return 0

        monkeypatch.setattr(record_demo, "main", fake_record_main)

        responses, err_text = _run_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 42,
                    "method": "tools/call",
                    "params": {
                        "name": "render_demo",
                        "arguments": {
                            "storyboard": _sample_storyboard(),
                            "out_dir": str(out_dir),
                            "name": "hero",
                            "no_webm": True,
                            "no_frame": True,
                            "burn_captions": True,
                            "keep_tape": True,
                            "include_poster_image": True,
                        },
                        "_meta": {"progressToken": "tok-render-1"},
                    },
                }
            ]
        )

        # Progress notifications precede the final response.
        notifications = [msg for msg in responses if msg.get("method") == "notifications/progress"]
        assert len(notifications) >= 2
        assert all(n["params"]["progressToken"] == "tok-render-1" for n in notifications)

        final_resp = next(msg for msg in responses if msg.get("id") == 42)
        result = final_resp["result"]
        assert result.get("isError", False) is False
        assert len(result["content"]) == 2

        payload = json.loads(result["content"][0]["text"])
        assert payload["name"] == "hero"
        assert payload["outputs"]["mp4"]["path"] == str(out_dir / "hero.mp4")
        assert payload["outputs"]["mp4"]["size_bytes"] == len(b"fake-mp4-bytes")
        assert payload["outputs"]["poster"]["path"] == str(out_dir / "hero.png")

        image_block = result["content"][1]
        assert image_block["type"] == "image"
        assert image_block["mimeType"] == "image/png"
        assert base64.b64decode(image_block["data"]) == _PNG_HEADER

        assert len(captured_argv) == 1
        argv = captured_argv[0]
        assert "--out-dir" in argv and str(out_dir) in argv
        assert "--name" in argv and "hero" in argv
        assert "--no-webm" in argv
        assert "--no-frame" in argv
        assert "--burn-captions" in argv
        assert "--keep-tape" in argv
        assert "noisy stdout line from recorder" in err_text

    def test_render_demo_reports_error_when_recorder_fails(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(record_demo, "main", lambda argv=None: 1)

        responses, _ = _run_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {
                        "name": "render_demo",
                        "arguments": {
                            "storyboard": _sample_storyboard(),
                            "out_dir": str(tmp_path / "out"),
                        },
                    },
                }
            ]
        )
        result = responses[0]["result"]
        assert result["isError"] is True

    def test_render_demo_path_overrides_and_safe_inline_temp_name(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        sb_path = tmp_path / "demo.json"
        sb_path.write_text(json.dumps(_sample_storyboard()), encoding="utf-8")
        out_dir = tmp_path / "out"
        narration_dir = tmp_path / "cache"
        captured_argv: list[list[str]] = []

        def fake_record_main(argv: list[str] | None = None) -> int:
            assert argv is not None
            captured_argv.append(list(argv))
            out_dir.mkdir(parents=True, exist_ok=True)
            stem = "nested/clip" if "nested/clip" in argv else "mcp-sample"
            safe_stem = Path(stem).name
            (out_dir / f"{safe_stem}.mp4").write_bytes(b"mp4")
            return 0

        monkeypatch.setattr(record_demo, "main", fake_record_main)

        inline_sb = _sample_storyboard()
        inline_sb["name"] = "nested/clip"
        responses, _ = _run_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "render_demo",
                        "arguments": {
                            "storyboard_path": str(sb_path),
                            "out_dir": str(out_dir),
                            "narration_dir": str(narration_dir),
                            "width": 1440,
                            "height": 900,
                            "fps": 60,
                            "crf": 18,
                            "poster_time": 2.5,
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "render_demo",
                        "arguments": {
                            "storyboard": inline_sb,
                            "out_dir": str(out_dir),
                        },
                    },
                },
            ]
        )

        res1 = responses[0]["result"]
        assert res1["isError"] is False
        payload1 = json.loads(res1["content"][0]["text"])
        assert payload1["outputs"]["mp4"]["path"] == str(out_dir / "mcp-sample.mp4")
        assert payload1["outputs"]["mp4"]["size_bytes"] == len(b"mp4")
        argv1 = captured_argv[0]
        assert argv1[0] == str(sb_path)
        assert "--narration-dir" in argv1 and str(narration_dir) in argv1
        assert "--width" in argv1 and "1440" in argv1
        assert "--height" in argv1 and "900" in argv1
        assert "--fps" in argv1 and "60" in argv1
        assert "--crf" in argv1 and "18" in argv1
        assert "--poster-time" in argv1 and "2.5" in argv1

        res2 = responses[1]["result"]
        assert res2["isError"] is False
        inline_json_path = Path(captured_argv[1][0])
        assert inline_json_path.name == "clip.json"


class TestResourcesAndPrompts:
    """Verify MCP resources and creative persona prompts read repo reference files."""

    def test_resources_list_and_read(self) -> None:
        responses, _ = _run_session(
            [
                {"jsonrpc": "2.0", "id": 1, "method": "resources/list"},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "resources/read",
                    "params": {"uri": "demo-builder://schema"},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "resources/read",
                    "params": {"uri": "demo-builder://personae/writer"},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "resources/read",
                    "params": {"uri": "demo-builder://personae/editor"},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "resources/read",
                    "params": {"uri": "demo-builder://unknown"},
                },
            ]
        )
        resources = responses[0]["result"]["resources"]
        uris = {r["uri"] for r in resources}
        assert uris == {
            "demo-builder://schema",
            "demo-builder://personae/writer",
            "demo-builder://personae/editor",
        }

        schema_content = responses[1]["result"]["contents"][0]
        assert schema_content["uri"] == "demo-builder://schema"
        assert schema_content["mimeType"] == "text/markdown"
        assert "storyboard" in schema_content["text"].lower()

        writer_content = responses[2]["result"]["contents"][0]
        assert "writer" in writer_content["text"].lower()

        editor_content = responses[3]["result"]["contents"][0]
        assert "editor" in editor_content["text"].lower()

        assert "error" in responses[4]

    def test_prompts_list_and_get(self) -> None:
        responses, _ = _run_session(
            [
                {"jsonrpc": "2.0", "id": 1, "method": "prompts/list"},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "prompts/get",
                    "params": {
                        "name": "writer-pass",
                        "arguments": {"brief": "Showcase one-click deploy"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "prompts/get",
                    "params": {
                        "name": "editor-pass",
                        "arguments": {"storyboard": '{"mode": "terminal", "steps": []}'},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "prompts/get",
                    "params": {"name": "unknown-prompt"},
                },
            ]
        )
        prompts = responses[0]["result"]["prompts"]
        assert {p["name"] for p in prompts} == {"writer-pass", "editor-pass"}

        writer_msg = responses[1]["result"]["messages"][0]["content"]["text"]
        assert "Writer" in writer_msg
        assert "Showcase one-click deploy" in writer_msg

        editor_msg = responses[2]["result"]["messages"][0]["content"]["text"]
        assert "Editor" in editor_msg
        assert '"mode": "terminal"' in editor_msg

        assert responses[3]["error"]["code"] == -32602
