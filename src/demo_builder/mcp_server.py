"""Zero-dependency Python stdlib stdio MCP server for demo-builder."""

from __future__ import annotations

import base64
import contextlib
import json
import sys
import tempfile
from dataclasses import fields
from pathlib import Path
from typing import Any, TextIO

from . import __version__, cli, doctor, record_demo
from .compositor import CARD_ALIGNS, DEFAULT_CARD_DURATION, DEFAULT_PRESET, CardConfig

SERVER_NAME = "demo-builder-mcp"
SUPPORTED_PROTOCOL_VERSIONS: tuple[str, ...] = ("2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL_VERSION = "2025-03-26"

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
RESOURCE_NOT_FOUND = -32002

_MEDIA_OPTIONAL_NOTE = (
    "Narration and background music are optional. Synthesise missing clips with the fal.ai MCP server "
    "or place local .wav/.mp3 audio clips at the cache paths listed in this manifest."
)


class _JsonRpcError(Exception):
    """Structured JSON-RPC 2.0 error raised during request dispatch."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


def _references_dir() -> Path:
    """Locate the repository ``references/`` directory."""
    return Path(__file__).resolve().parents[2] / "references"


def _build_card_defaults() -> dict[str, Any]:
    """Return default title-card settings derived from ``CardConfig``."""
    defaults = {
        f.name: f.default
        for f in fields(CardConfig)
        if f.name not in {"title", "subtitle", "eyebrow", "logo", "font"}
    }
    defaults["preset"] = DEFAULT_PRESET
    defaults["duration"] = DEFAULT_CARD_DURATION
    defaults["aligns"] = sorted(CARD_ALIGNS)
    return defaults


def _tool_definitions() -> list[dict[str, Any]]:
    """Return MCP tool descriptors with JSON Schema ``inputSchema`` definitions."""
    return [
        {
            "name": "check_prerequisites",
            "description": (
                "Inspect local tool prerequisites (ffmpeg with drawtext, ffprobe, vhs, Playwright Chromium) "
                "and return structured diagnostics with install hints. Marks fal.ai MCP as optional."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "platform": {
                        "type": "string",
                        "description": "Optional OS override for install hints (darwin, linux, windows).",
                    },
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "validate_storyboard",
            "description": (
                "Validate a storyboard JSON object or file path offline (modes, scenes, frame presets, "
                "transitions, card config, terminal cadence, narration/music) without running recorders."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "storyboard_path": {
                        "type": "string",
                        "description": "Path to a storyboard JSON file.",
                    },
                    "storyboard": {
                        "type": "object",
                        "description": "Inline storyboard JSON object.",
                    },
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "list_presets",
            "description": (
                "Return available frame presets, scene transitions, PiP corners, terminal typing cadences, "
                "narration defaults, and title card defaults."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
        {
            "name": "plan_media",
            "description": (
                "Return the deterministic SHA-256 media synthesis manifest for optional narration and "
                "background music cues (works with fal.ai MCP or local .wav/.mp3 clips)."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "storyboard_path": {
                        "type": "string",
                        "description": "Path to a storyboard JSON file.",
                    },
                    "storyboard": {
                        "type": "object",
                        "description": "Inline storyboard JSON object.",
                    },
                    "out_dir": {
                        "type": "string",
                        "description": "Output directory used to derive default narration cache path.",
                    },
                    "narration_dir": {
                        "type": "string",
                        "description": "Explicit directory for cached narration/music audio clips.",
                    },
                },
                "additionalProperties": False,
            },
        },
        {
            "name": "render_demo",
            "description": (
                "Render a storyboard to web-optimised MP4, optional WebM, poster PNG, and synced captions. "
                "Emits notifications/progress when progressToken is set and can return the poster PNG inline."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "storyboard_path": {
                        "type": "string",
                        "description": "Path to a storyboard JSON file.",
                    },
                    "storyboard": {
                        "type": "object",
                        "description": "Inline storyboard JSON object.",
                    },
                    "out_dir": {
                        "type": "string",
                        "description": "Directory for rendered video, poster, and caption files.",
                    },
                    "name": {
                        "type": "string",
                        "description": "Optional output filename stem (defaults to storyboard name).",
                    },
                    "no_webm": {
                        "type": "boolean",
                        "description": "Skip WebM transcode when true.",
                    },
                    "no_frame": {
                        "type": "boolean",
                        "description": "Disable ray.so-style presentation framing when true.",
                    },
                    "burn_captions": {
                        "type": "boolean",
                        "description": "Burn synced captions into output videos when true.",
                    },
                    "keep_tape": {
                        "type": "boolean",
                        "description": "Save generated VHS .tape file into out_dir (terminal mode).",
                    },
                    "include_poster_image": {
                        "type": "boolean",
                        "description": "Include the rendered poster PNG inline as a base64 image block.",
                    },
                    "narration_dir": {
                        "type": "string",
                        "description": "Optional directory for cached narration/music audio clips.",
                    },
                    "width": {"type": "integer", "description": "Optional viewport width override."},
                    "height": {"type": "integer", "description": "Optional viewport height override."},
                    "fps": {"type": "integer", "description": "Optional output FPS override."},
                    "crf": {"type": "integer", "description": "Optional H.264 CRF quality override."},
                    "poster_time": {
                        "type": "number",
                        "description": "Optional poster frame timestamp in seconds.",
                    },
                },
                "required": ["out_dir"],
                "additionalProperties": False,
            },
        },
    ]


def _resource_definitions() -> list[dict[str, Any]]:
    """Return MCP resource descriptors mapped to repository reference markdown files."""
    return [
        {
            "uri": "demo-builder://schema",
            "name": "Storyboard Schema Reference",
            "description": "Complete JSON schema and examples for demo-builder storyboards.",
            "mimeType": "text/markdown",
        },
        {
            "uri": "demo-builder://personae/writer",
            "name": "Writer Persona",
            "description": "Creative director guidelines for drafting launch-quality storyboards.",
            "mimeType": "text/markdown",
        },
        {
            "uri": "demo-builder://personae/editor",
            "name": "Editor Persona",
            "description": "Quality and pacing review rubric for tightening storyboards and renders.",
            "mimeType": "text/markdown",
        },
    ]


_RESOURCE_PATHS: dict[str, tuple[str, ...]] = {
    "demo-builder://schema": ("storyboard-schema.md",),
    "demo-builder://personae/writer": ("personae", "writer.md"),
    "demo-builder://personae/editor": ("personae", "editor.md"),
}


def _prompt_definitions() -> list[dict[str, Any]]:
    """Return MCP prompt descriptors for creative Writer and Editor passes."""
    return [
        {
            "name": "writer-pass",
            "description": "Draft a story-driven demo-builder storyboard JSON using the Writer persona.",
            "arguments": [
                {
                    "name": "brief",
                    "description": "Product feature, release note, or user brief to showcase.",
                    "required": False,
                },
                {
                    "name": "mode",
                    "description": "Optional target mode (browser, terminal, card, or multi-scene).",
                    "required": False,
                },
                {
                    "name": "duration_sec",
                    "description": "Optional target duration in seconds.",
                    "required": False,
                },
            ],
        },
        {
            "name": "editor-pass",
            "description": "Audit and tighten a draft storyboard JSON using the Editor persona rubric.",
            "arguments": [
                {
                    "name": "storyboard",
                    "description": "Draft storyboard JSON string to review.",
                    "required": False,
                },
                {
                    "name": "brief",
                    "description": "Optional original brief to check against.",
                    "required": False,
                },
            ],
        },
    ]


def _storyboard_source(arguments: dict[str, Any]) -> str:
    """Return a display label for the storyboard input argument."""
    if "storyboard" in arguments and arguments["storyboard"] is not None:
        return "inline"
    return str(arguments.get("storyboard_path") or "")


def _safe_temp_stem(raw_stem: str) -> str:
    """Normalise a storyboard stem into a safe single-segment temp filename stem."""
    candidate = Path(raw_stem).name
    if not candidate or candidate in {".", ".."}:
        return "demo"
    return candidate


def _load_storyboard_arg(arguments: dict[str, Any]) -> tuple[dict[str, Any], Path | None]:
    """Load a storyboard dict from either ``storyboard`` or ``storyboard_path``."""
    has_inline = "storyboard" in arguments and arguments["storyboard"] is not None
    has_path = "storyboard_path" in arguments and arguments["storyboard_path"] is not None

    if not has_inline and not has_path:
        raise _JsonRpcError(
            INVALID_PARAMS,
            "Provide either 'storyboard' (object) or 'storyboard_path' (string).",
        )
    if has_inline and has_path:
        raise _JsonRpcError(
            INVALID_PARAMS,
            "Provide only one of 'storyboard' or 'storyboard_path', not both.",
        )

    if has_inline:
        spec = arguments["storyboard"]
        if not isinstance(spec, dict):
            raise _JsonRpcError(INVALID_PARAMS, "'storyboard' must be a JSON object.")
        return spec, None

    raw_path = arguments["storyboard_path"]
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise _JsonRpcError(INVALID_PARAMS, "'storyboard_path' must be a non-empty string.")
    path = Path(raw_path)
    return _read_storyboard_file(path), path


def _read_storyboard_file(path: Path) -> dict[str, Any]:
    """Read and parse a storyboard JSON file, raising ValueError/OSError on failure."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Storyboard root must be a JSON object")
    return raw


def _require_optional_str(arguments: dict[str, Any], key: str) -> str | None:
    value = arguments.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise _JsonRpcError(INVALID_PARAMS, f"'{key}' must be a non-empty string.")
    return value


def _require_optional_bool(arguments: dict[str, Any], key: str) -> bool:
    value = arguments.get(key, False)
    if not isinstance(value, bool):
        raise _JsonRpcError(INVALID_PARAMS, f"'{key}' must be a boolean.")
    return value


def _require_optional_int(arguments: dict[str, Any], key: str) -> int | None:
    value = arguments.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise _JsonRpcError(INVALID_PARAMS, f"'{key}' must be an integer.")
    return value


def _require_optional_number(arguments: dict[str, Any], key: str) -> float | None:
    value = arguments.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _JsonRpcError(INVALID_PARAMS, f"'{key}' must be a number.")
    return float(value)


def _json_tool_result(payload: dict[str, Any], *, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
        "isError": is_error,
    }


def _collect_render_outputs(out_dir: Path, name: str) -> dict[str, dict[str, Any]]:
    """Collect existing rendered artefact paths and file sizes in ``out_dir``."""
    candidates = {
        "mp4": out_dir / f"{name}.mp4",
        "webm": out_dir / f"{name}.webm",
        "poster": out_dir / f"{name}.png",
        "vtt": out_dir / f"{name}.vtt",
        "srt": out_dir / f"{name}.srt",
        "tape": out_dir / f"{name}.tape",
    }
    outputs: dict[str, dict[str, Any]] = {}
    for key, path in candidates.items():
        if path.is_file():
            outputs[key] = {
                "path": str(path),
                "size_bytes": path.stat().st_size,
            }
    return outputs


class MCPServer:
    """Newline-delimited JSON-RPC 2.0 MCP server over stdio."""

    def __init__(
        self,
        *,
        in_stream: TextIO | None = None,
        out_stream: TextIO | None = None,
        err_stream: TextIO | None = None,
    ) -> None:
        self._in = in_stream if in_stream is not None else sys.stdin
        self._out = out_stream if out_stream is not None else sys.stdout
        self._err = err_stream if err_stream is not None else sys.stderr

    def _log(self, message: str) -> None:
        print(f"[{SERVER_NAME}] {message}", file=self._err, flush=True)

    def _send(self, payload: dict[str, Any]) -> None:
        self._out.write(json.dumps(payload, separators=(",", ":")) + "\n")
        self._out.flush()

    def _send_result(self, req_id: Any, result: dict[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "id": req_id, "result": result})

    def _send_error(self, req_id: Any, code: int, message: str, data: Any = None) -> None:
        error_obj: dict[str, Any] = {"code": code, "message": message}
        if data is not None:
            error_obj["data"] = data
        self._send({"jsonrpc": "2.0", "id": req_id, "error": error_obj})

    def _send_progress(
        self,
        token: str | int | None,
        progress: float,
        total: float,
        message: str,
    ) -> None:
        if token is None:
            return
        self._send(
            {
                "jsonrpc": "2.0",
                "method": "notifications/progress",
                "params": {
                    "progressToken": token,
                    "progress": progress,
                    "total": total,
                    "message": message,
                },
            }
        )

    def run(self) -> None:
        """Process newline-delimited JSON-RPC messages until EOF."""
        for raw_line in self._in:
            line = raw_line.strip()
            if not line:
                continue
            self._handle_line(line)

    def _handle_line(self, line: str) -> None:
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            self._send_error(None, PARSE_ERROR, f"Parse error: {exc}")
            return

        if not isinstance(message, dict):
            self._send_error(None, INVALID_REQUEST, "JSON-RPC request must be an object.")
            return

        req_id = message.get("id")
        is_notification = "id" not in message

        if message.get("jsonrpc") != "2.0":
            if not is_notification:
                self._send_error(req_id, INVALID_REQUEST, "Unsupported jsonrpc version; expected '2.0'.")
            return

        method = message.get("method")
        if not isinstance(method, str) or not method:
            if not is_notification:
                self._send_error(req_id, INVALID_REQUEST, "Request 'method' must be a non-empty string.")
            return

        params = message.get("params")
        if is_notification or method.startswith("notifications/"):
            self._handle_notification(method, params)
            return

        try:
            with contextlib.redirect_stdout(self._err):
                result = self._dispatch(method, params)
        except _JsonRpcError as exc:
            self._send_error(req_id, exc.code, exc.message, exc.data)
        except Exception as exc:  # pragma: no cover - defensive fallback
            self._log(f"internal error in {method}: {exc}")
            self._send_error(req_id, INTERNAL_ERROR, f"Internal error: {exc}")
        else:
            self._send_result(req_id, result)

    def _handle_notification(self, method: str, params: Any) -> None:
        _ = params
        if method == "notifications/initialized":
            self._log("client initialised")

    def _dispatch(self, method: str, params: Any) -> dict[str, Any]:
        if method == "initialize":
            return self._handle_initialize(params)
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": _tool_definitions()}
        if method == "tools/call":
            return self._handle_tools_call(params)
        if method == "resources/list":
            return {"resources": _resource_definitions()}
        if method == "resources/read":
            return self._handle_resources_read(params)
        if method == "prompts/list":
            return {"prompts": _prompt_definitions()}
        if method == "prompts/get":
            return self._handle_prompts_get(params)
        raise _JsonRpcError(METHOD_NOT_FOUND, f"Method not found: {method}")

    def _handle_initialize(self, params: Any) -> dict[str, Any]:
        if params is not None and not isinstance(params, dict):
            raise _JsonRpcError(INVALID_PARAMS, "initialize params must be an object.")
        requested = params.get("protocolVersion") if isinstance(params, dict) else None
        version = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else DEFAULT_PROTOCOL_VERSION
        return {
            "protocolVersion": version,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"subscribe": False, "listChanged": False},
                "prompts": {"listChanged": False},
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "version": __version__,
            },
            "instructions": (
                "Use check_prerequisites, list_presets, validate_storyboard, plan_media, and render_demo "
                "to author, validate, and record deterministic browser, terminal, and title-card demos."
            ),
        }

    def _handle_tools_call(self, params: Any) -> dict[str, Any]:
        if not isinstance(params, dict):
            raise _JsonRpcError(INVALID_PARAMS, "tools/call params must be an object.")

        name = params.get("name")
        if not isinstance(name, str) or not name:
            raise _JsonRpcError(INVALID_PARAMS, "tools/call requires a non-empty string 'name'.")

        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise _JsonRpcError(INVALID_PARAMS, "tools/call 'arguments' must be an object.")

        meta = params.get("_meta")
        progress_token: str | int | None = None
        if isinstance(meta, dict):
            raw_token = meta.get("progressToken")
            if isinstance(raw_token, (str, int)) and not isinstance(raw_token, bool):
                progress_token = raw_token

        if name == "check_prerequisites":
            return self._tool_check_prerequisites(arguments)
        if name == "validate_storyboard":
            return self._tool_validate_storyboard(arguments)
        if name == "list_presets":
            return self._tool_list_presets(arguments)
        if name == "plan_media":
            return self._tool_plan_media(arguments)
        if name == "render_demo":
            return self._tool_render_demo(arguments, progress_token=progress_token)

        raise _JsonRpcError(INVALID_PARAMS, f"Unknown tool: {name}")

    def _tool_check_prerequisites(self, arguments: dict[str, Any]) -> dict[str, Any]:
        platform = _require_optional_str(arguments, "platform")
        report = doctor.run_doctor(platform=platform)
        return _json_tool_result(report)

    def _tool_validate_storyboard(self, arguments: dict[str, Any]) -> dict[str, Any]:
        source = _storyboard_source(arguments)
        try:
            spec, _ = _load_storyboard_arg(arguments)
            summary = cli._validate_storyboard_spec(spec)
            record_demo.get_narration_options(spec)
        except _JsonRpcError:
            raise
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            return _json_tool_result({"valid": False, "source": source, "error": str(exc)})

        return _json_tool_result({"valid": True, "source": source, "summary": summary})

    def _tool_list_presets(self, arguments: dict[str, Any]) -> dict[str, Any]:
        _ = arguments
        payload = cli._build_presets_payload()
        payload["card_defaults"] = _build_card_defaults()
        return _json_tool_result(payload)

    def _tool_plan_media(self, arguments: dict[str, Any]) -> dict[str, Any]:
        out_dir_str = _require_optional_str(arguments, "out_dir")
        narration_dir_str = _require_optional_str(arguments, "narration_dir")

        try:
            spec, _ = _load_storyboard_arg(arguments)
            out_dir = Path(out_dir_str) if out_dir_str is not None else Path(".")
            narration_dir = (
                Path(narration_dir_str) if narration_dir_str is not None else out_dir / ".narration-cache"
            )
            plan = record_demo._build_storyboard_plan(spec, narration_dir)
        except _JsonRpcError:
            raise
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            return _json_tool_result({"error": str(exc)}, is_error=True)

        manifest = dict(plan)
        manifest["optional"] = True
        manifest["note"] = _MEDIA_OPTIONAL_NOTE
        return _json_tool_result(manifest)

    def _tool_render_demo(
        self,
        arguments: dict[str, Any],
        *,
        progress_token: str | int | None,
    ) -> dict[str, Any]:
        out_dir_str = _require_optional_str(arguments, "out_dir")
        if out_dir_str is None:
            raise _JsonRpcError(INVALID_PARAMS, "render_demo requires a non-empty string 'out_dir'.")

        name = _require_optional_str(arguments, "name")
        narration_dir = _require_optional_str(arguments, "narration_dir")
        no_webm = _require_optional_bool(arguments, "no_webm")
        no_frame = _require_optional_bool(arguments, "no_frame")
        burn_captions = _require_optional_bool(arguments, "burn_captions")
        keep_tape = _require_optional_bool(arguments, "keep_tape")
        include_poster_image = _require_optional_bool(arguments, "include_poster_image")
        width = _require_optional_int(arguments, "width")
        height = _require_optional_int(arguments, "height")
        fps = _require_optional_int(arguments, "fps")
        crf = _require_optional_int(arguments, "crf")
        poster_time = _require_optional_number(arguments, "poster_time")

        try:
            spec, sb_path = _load_storyboard_arg(arguments)
        except _JsonRpcError:
            raise
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            return _json_tool_result({"error": str(exc)}, is_error=True)

        out_dir = Path(out_dir_str)
        self._send_progress(progress_token, 0, 3, "Preparing storyboard")

        with tempfile.TemporaryDirectory(prefix="demo-builder-mcp-") as tmp_dir:
            if sb_path is None:
                stem = _safe_temp_stem(name or str(spec.get("name") or "demo"))
                effective_path = Path(tmp_dir) / f"{stem}.json"
                effective_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")
            else:
                effective_path = sb_path

            resolved_name = name or str(spec.get("name") or effective_path.stem)
            argv: list[str] = [str(effective_path), "--out-dir", str(out_dir)]
            if name is not None:
                argv.extend(["--name", name])
            if narration_dir is not None:
                argv.extend(["--narration-dir", narration_dir])
            if no_webm:
                argv.append("--no-webm")
            if no_frame:
                argv.append("--no-frame")
            if burn_captions:
                argv.append("--burn-captions")
            if keep_tape:
                argv.append("--keep-tape")
            if width is not None:
                argv.extend(["--width", str(width)])
            if height is not None:
                argv.extend(["--height", str(height)])
            if fps is not None:
                argv.extend(["--fps", str(fps)])
            if crf is not None:
                argv.extend(["--crf", str(crf)])
            if poster_time is not None:
                argv.extend(["--poster-time", str(poster_time)])

            self._send_progress(progress_token, 1, 3, f"Rendering demo '{resolved_name}'")
            try:
                with (
                    contextlib.redirect_stdout(self._err),
                    contextlib.redirect_stderr(self._err),
                ):
                    exit_code = record_demo.main(argv)
            except (Exception, SystemExit) as exc:
                self._log(f"render_demo failed: {exc}")
                return _json_tool_result({"error": str(exc)}, is_error=True)

        if exit_code != 0:
            return _json_tool_result(
                {"error": f"record_demo exited with status {exit_code}", "exit_code": exit_code},
                is_error=True,
            )

        outputs = _collect_render_outputs(out_dir, resolved_name)
        self._send_progress(progress_token, 3, 3, "Render complete")

        payload: dict[str, Any] = {
            "name": resolved_name,
            "out_dir": str(out_dir),
            "outputs": outputs,
        }
        content: list[dict[str, Any]] = [{"type": "text", "text": json.dumps(payload, indent=2)}]

        if include_poster_image and "poster" in outputs:
            poster_bytes = Path(outputs["poster"]["path"]).read_bytes()
            content.append(
                {
                    "type": "image",
                    "mimeType": "image/png",
                    "data": base64.b64encode(poster_bytes).decode("ascii"),
                }
            )

        return {"content": content, "isError": False}

    def _handle_resources_read(self, params: Any) -> dict[str, Any]:
        if not isinstance(params, dict):
            raise _JsonRpcError(INVALID_PARAMS, "resources/read params must be an object.")
        uri = params.get("uri")
        if not isinstance(uri, str) or not uri:
            raise _JsonRpcError(INVALID_PARAMS, "resources/read requires a non-empty string 'uri'.")

        rel_parts = _RESOURCE_PATHS.get(uri)
        if rel_parts is None:
            raise _JsonRpcError(RESOURCE_NOT_FOUND, f"Unknown resource URI: {uri}")

        file_path = _references_dir().joinpath(*rel_parts)
        if not file_path.is_file():
            raise _JsonRpcError(RESOURCE_NOT_FOUND, f"Resource file missing: {file_path}")

        text = file_path.read_text(encoding="utf-8")
        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "text/markdown",
                    "text": text,
                }
            ]
        }

    def _handle_prompts_get(self, params: Any) -> dict[str, Any]:
        if not isinstance(params, dict):
            raise _JsonRpcError(INVALID_PARAMS, "prompts/get params must be an object.")
        name = params.get("name")
        if not isinstance(name, str) or not name:
            raise _JsonRpcError(INVALID_PARAMS, "prompts/get requires a non-empty string 'name'.")

        raw_args = params.get("arguments")
        if raw_args is None:
            raw_args = {}
        if not isinstance(raw_args, dict):
            raise _JsonRpcError(INVALID_PARAMS, "prompts/get 'arguments' must be an object.")

        if name == "writer-pass":
            persona_path = _references_dir() / "personae" / "writer.md"
            description = "Draft a story-driven demo-builder storyboard JSON using the Writer persona."
            sections = [persona_path.read_text(encoding="utf-8").strip()]
            if raw_args.get("brief"):
                sections.append(f"## Product Brief\n\n{raw_args['brief']}")
            if raw_args.get("mode"):
                sections.append(f"## Target Mode\n\n{raw_args['mode']}")
            if raw_args.get("duration_sec"):
                sections.append(f"## Target Duration\n\n{raw_args['duration_sec']} seconds")
            prompt_text = "\n\n".join(sections)
        elif name == "editor-pass":
            persona_path = _references_dir() / "personae" / "editor.md"
            description = "Audit and tighten a draft storyboard JSON using the Editor persona rubric."
            sections = [persona_path.read_text(encoding="utf-8").strip()]
            if raw_args.get("brief"):
                sections.append(f"## Original Brief\n\n{raw_args['brief']}")
            if raw_args.get("storyboard"):
                sections.append(f"## Draft Storyboard JSON\n\n```json\n{raw_args['storyboard']}\n```")
            prompt_text = "\n\n".join(sections)
        else:
            raise _JsonRpcError(INVALID_PARAMS, f"Unknown prompt: {name}")

        return {
            "description": description,
            "messages": [
                {
                    "role": "user",
                    "content": {"type": "text", "text": prompt_text},
                }
            ],
        }


def main(argv: list[str] | None = None) -> int:
    """Entrypoint for ``demo-builder-mcp`` serving JSON-RPC 2.0 over stdio."""
    _ = argv
    server = MCPServer(in_stream=sys.stdin, out_stream=sys.stdout, err_stream=sys.stderr)
    server._log(f"starting stdio server v{__version__}")
    server.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
