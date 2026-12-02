"""Environment diagnostics for demo-builder external tools and optional integrations."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

_FAL_MCP_CONFIG_PATHS: tuple[tuple[str, ...], ...] = (
    (".gemini", "antigravity", "mcp_config.json"),
    (".claude.json",),
    (".claude", "mcp.json"),
    (".codex", "config.toml"),
)

_PLAYWRIGHT_PROBE_CODE = (
    "from pathlib import Path; "
    "from playwright.sync_api import sync_playwright; "
    "p = sync_playwright().start(); "
    "path = p.chromium.executable_path; "
    "p.stop(); "
    "assert path and Path(path).exists(), f'Chromium binary missing: {path}'; "
    "print(path)"
)


def _normalise_platform(platform: str | None) -> str:
    raw = (platform or sys.platform).lower()
    if raw.startswith("darwin"):
        return "darwin"
    if raw.startswith("win"):
        return "win32"
    return "linux"


def _install_hint(tool: str, platform: str) -> str:
    os_name = _normalise_platform(platform)
    pw_hint = "Install browser support: uv pip install 'demo-builder[browser]' && playwright install chromium"
    hints: dict[str, dict[str, str]] = {
        "ffmpeg": {
            "darwin": "Install with Homebrew: brew install ffmpeg",
            "linux": "Install with your package manager (e.g. sudo apt install ffmpeg)",
            "win32": "Install with winget: winget install Gyan.FFmpeg",
        },
        "ffmpeg_drawtext": {
            "darwin": "Reinstall ffmpeg with libfreetype/drawtext support (brew install ffmpeg)",
            "linux": "Install an ffmpeg build compiled with libfreetype/drawtext support for title cards",
            "win32": (
                "Install a full ffmpeg build with libfreetype/drawtext support (winget install Gyan.FFmpeg)"
            ),
        },
        "ffprobe": {
            "darwin": "Bundled with ffmpeg: brew install ffmpeg",
            "linux": "Bundled with ffmpeg (e.g. sudo apt install ffmpeg)",
            "win32": "Bundled with ffmpeg: winget install Gyan.FFmpeg",
        },
        "vhs": {
            "darwin": "Install with Homebrew: brew install vhs",
            "linux": "Install Charmbracelet VHS (e.g. go install github.com/charmbracelet/vhs@latest)",
            "win32": "Install Charmbracelet VHS (winget install Charmbracelet.VHS or scoop install vhs)",
        },
        "playwright_chromium": {
            "darwin": pw_hint,
            "linux": pw_hint,
            "win32": pw_hint,
        },
    }
    return hints[tool][os_name]


def _run_probe(cmd: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None


def _first_line(text: str) -> str | None:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return None


def _check_ffmpeg(platform: str) -> dict[str, Any]:
    path = shutil.which("ffmpeg")
    if not path:
        return {
            "status": "missing",
            "ok": False,
            "required": True,
            "available": False,
            "path": None,
            "version": None,
            "drawtext": False,
            "message": "ffmpeg not found on PATH (required for encoding and compositing).",
            "hint": _install_hint("ffmpeg", platform),
        }

    version_proc = _run_probe([path, "-version"])
    version_out = version_proc.stdout if version_proc and version_proc.returncode == 0 else ""
    version = _first_line(version_out)

    filters_proc = _run_probe([path, "-hide_banner", "-filters"])
    filters_out = filters_proc.stdout if filters_proc and filters_proc.returncode == 0 else ""
    has_drawtext = "drawtext" in filters_out or "--enable-libfreetype" in version_out

    if not has_drawtext:
        return {
            "status": "warn",
            "ok": True,
            "required": True,
            "available": True,
            "path": path,
            "version": version,
            "drawtext": False,
            "message": (
                "ffmpeg found, but drawtext/libfreetype filter support was not detected "
                "(title cards need drawtext)."
            ),
            "hint": _install_hint("ffmpeg_drawtext", platform),
        }

    return {
        "status": "ok",
        "ok": True,
        "required": True,
        "available": True,
        "path": path,
        "version": version,
        "drawtext": True,
        "message": "ffmpeg found with drawtext/libfreetype support.",
        "hint": None,
    }


def _check_ffprobe(platform: str) -> dict[str, Any]:
    path = shutil.which("ffprobe")
    if not path:
        return {
            "status": "missing",
            "ok": False,
            "required": True,
            "available": False,
            "path": None,
            "version": None,
            "message": "ffprobe not found on PATH (required for media duration probing).",
            "hint": _install_hint("ffprobe", platform),
        }

    version_proc = _run_probe([path, "-version"])
    version_out = version_proc.stdout if version_proc and version_proc.returncode == 0 else ""
    return {
        "status": "ok",
        "ok": True,
        "required": True,
        "available": True,
        "path": path,
        "version": _first_line(version_out),
        "message": "ffprobe found.",
        "hint": None,
    }


def _check_vhs(platform: str) -> dict[str, Any]:
    path = shutil.which("vhs")
    if not path:
        return {
            "status": "missing",
            "ok": True,
            "required": False,
            "optional": True,
            "available": False,
            "path": None,
            "version": None,
            "message": "vhs not found on PATH (optional; required for terminal demos).",
            "hint": _install_hint("vhs", platform),
        }

    version_proc = _run_probe([path, "--version"])
    version_out = version_proc.stdout if version_proc and version_proc.returncode == 0 else ""
    return {
        "status": "ok",
        "ok": True,
        "required": False,
        "optional": True,
        "available": True,
        "path": path,
        "version": _first_line(version_out),
        "message": "vhs found.",
        "hint": None,
    }


def _check_playwright_chromium(platform: str) -> dict[str, Any]:
    proc = _run_probe([sys.executable, "-c", _PLAYWRIGHT_PROBE_CODE])
    if proc is not None and proc.returncode == 0:
        chrome_path = _first_line(proc.stdout)
        return {
            "status": "ok",
            "ok": True,
            "required": False,
            "optional": True,
            "available": True,
            "path": chrome_path,
            "message": "Playwright Chromium is installed and ready.",
            "hint": None,
        }

    return {
        "status": "missing",
        "ok": True,
        "required": False,
        "optional": True,
        "available": False,
        "path": None,
        "message": "Playwright Chromium not available (optional; required for browser demos).",
        "hint": _install_hint("playwright_chromium", platform),
    }


def _is_fal_server_name(name: str) -> bool:
    norm = name.strip().lower().replace("_", "-").replace(".", "-")
    return norm == "fal" or norm == "fal-ai" or norm.startswith("fal-") or norm.endswith("-fal")


def _entry_mentions_fal(entry: dict[str, Any]) -> bool:
    env = entry.get("env")
    if isinstance(env, dict) and str(env.get("FAL_KEY", "")).strip():
        return True
    args = entry.get("args")
    candidates = [entry.get("url"), entry.get("command")]
    if isinstance(args, list):
        candidates.extend(args)
    return any(
        isinstance(val, str) and ("fal.ai" in val.lower() or "fal-ai" in val.lower()) for val in candidates
    )


def _servers_dict_has_fal(servers: Any) -> bool:
    if not isinstance(servers, dict):
        return False
    for name, cfg in servers.items():
        if not isinstance(name, str):
            continue
        if isinstance(cfg, dict) and (cfg.get("disabled") is True or cfg.get("enabled") is False):
            continue
        if _is_fal_server_name(name):
            return True
        if isinstance(cfg, dict) and _entry_mentions_fal(cfg):
            return True
    return False


def _config_has_fal_mcp(path: Path) -> bool:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False

    try:
        data = tomllib.loads(raw) if path.suffix == ".toml" else json.loads(raw)
    except (json.JSONDecodeError, tomllib.TOMLDecodeError):
        return False

    if not isinstance(data, dict):
        return False

    for key in ("mcpServers", "mcp_servers", "servers"):
        if _servers_dict_has_fal(data.get(key)):
            return True

    projects = data.get("projects")
    if isinstance(projects, dict):
        return any(
            isinstance(project, dict) and _servers_dict_has_fal(project.get("mcpServers"))
            for project in projects.values()
        )

    return False


def _detect_fal_ai_mcp_source() -> str | None:
    if os.environ.get("FAL_KEY", "").strip():
        return "FAL_KEY"

    home = Path.home()
    for parts in _FAL_MCP_CONFIG_PATHS:
        cfg_path = home.joinpath(*parts)
        if _config_has_fal_mcp(cfg_path):
            return str(cfg_path)
    return None


def _check_fal_ai_mcp() -> dict[str, Any]:
    """Check whether FAL_KEY or a standard MCP config entry for fal.ai is present."""
    source = _detect_fal_ai_mcp_source()
    if source is not None:
        return {
            "status": "ok",
            "ok": True,
            "required": False,
            "optional": True,
            "available": True,
            "message": f"fal.ai MCP is configured ({source}).",
            "hint": None,
        }
    return {
        "status": "optional",
        "ok": True,
        "required": False,
        "optional": True,
        "available": False,
        "message": "Optional: fal.ai MCP is only needed for AI narration and background music.",
        "hint": "Configure the fal.ai MCP server in your coding agent to synthesise narration or music.",
    }


def run_doctor(*, platform: str | None = None) -> dict[str, Any]:
    """Check external dependencies and return a structured diagnostics report."""
    os_name = _normalise_platform(platform)
    checks = {
        "ffmpeg": _check_ffmpeg(os_name),
        "ffprobe": _check_ffprobe(os_name),
        "vhs": _check_vhs(os_name),
        "playwright_chromium": _check_playwright_chromium(os_name),
        "fal_ai_mcp": _check_fal_ai_mcp(),
    }
    required_ok = all(check["ok"] for check in checks.values() if check.get("required"))
    return {
        "ok": required_ok,
        "platform": os_name,
        "checks": checks,
    }


def format_doctor_report(report: dict[str, Any]) -> str:
    """Format a structured doctor report as a human-readable summary."""
    labels = {
        "ffmpeg": "ffmpeg",
        "ffprobe": "ffprobe",
        "vhs": "vhs (terminal demos)",
        "playwright_chromium": "Playwright Chromium (browser demos)",
        "fal_ai_mcp": "fal.ai MCP (AI narration & music)",
    }
    tag_map = {
        "ok": "OK",
        "warn": "WARN",
        "missing": "MISSING",
        "optional": "OPTIONAL",
    }

    lines = [f"demo-builder doctor ({report['platform']})", ""]
    checks: dict[str, dict[str, Any]] = report["checks"]
    for key, label in labels.items():
        check = checks[key]
        tag = tag_map.get(check["status"], check["status"].upper())
        detail = check["message"]
        if check.get("version"):
            detail = f"{detail} [{check['version']}]"
        elif check.get("path"):
            detail = f"{detail} ({check['path']})"
        lines.append(f"[{tag:8}] {label}: {detail}")
        if check.get("hint"):
            lines.append(f"           Hint: {check['hint']}")

    lines.append("")
    if report["ok"]:
        lines.append("Summary: core dependencies are ready.")
    else:
        lines.append("Summary: missing required dependencies (ffmpeg/ffprobe). See hints above.")
    return "\n".join(lines)
