"""Command-line interface for demo-builder."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__, doctor, record_demo
from .compositor import (
    DEFAULT_PRESET,
    FRAME_PRESETS,
    PIP_CORNERS,
    TRANSITION_TYPES,
    resolve_card_config,
    resolve_frame_config,
)
from .narration import (
    DEFAULT_MODEL,
    DEFAULT_MUSIC_MODEL,
    DEFAULT_SPEED,
    DEFAULT_VOICE,
    extract_music,
)
from .vhs_compiler import CADENCE_PRESETS, compile_tape_with_timings

SUBCOMMANDS: frozenset[str] = frozenset({"doctor", "validate", "presets", "plan-media", "record"})


def _build_presets_payload() -> dict[str, Any]:
    frame_presets: dict[str, Any] = {}
    for name, stops in FRAME_PRESETS.items():
        if stops is None:
            frame_presets[name] = None
        else:
            frame_presets[name] = [list(stops[0]), list(stops[1])]

    cadences: dict[str, dict[str, Any]] = {
        name: {
            "base_ms": preset.base_ms,
            "breath_pause_ms": preset.breath_pause_ms,
            "variable_speeds": preset.variable_speeds,
        }
        for name, preset in CADENCE_PRESETS.items()
    }

    return {
        "default_frame_preset": DEFAULT_PRESET,
        "frame_presets": frame_presets,
        "transitions": sorted(TRANSITION_TYPES),
        "pip_corners": sorted(PIP_CORNERS),
        "cadences": cadences,
        "narration_defaults": {
            "model": DEFAULT_MODEL,
            "voice": DEFAULT_VOICE,
            "speed": DEFAULT_SPEED,
            "music_model": DEFAULT_MUSIC_MODEL,
        },
    }


def _format_presets_human(payload: dict[str, Any]) -> str:
    lines = ["Frame presets:"]
    default_preset = payload["default_frame_preset"]
    for name, stops in payload["frame_presets"].items():
        suffix = " (default)" if name == default_preset else ""
        desc = "disabled / plain canvas" if stops is None else f"RGB {tuple(stops[0])} -> {tuple(stops[1])}"
        lines.append(f"  - {name}{suffix}: {desc}")

    lines.append("")
    lines.append("Scene transitions:")
    lines.append("  " + ", ".join(payload["transitions"]))

    lines.append("")
    lines.append("PiP corners:")
    lines.append("  " + ", ".join(payload["pip_corners"]))

    lines.append("")
    lines.append("Terminal typing cadences:")
    for name, cfg in payload["cadences"].items():
        extras: list[str] = []
        if cfg["breath_pause_ms"]:
            extras.append(f"breath={cfg['breath_pause_ms']}ms")
        if cfg["variable_speeds"]:
            extras.append("variable speed")
        detail = f"{cfg['base_ms']}ms base" + (f" ({', '.join(extras)})" if extras else "")
        lines.append(f"  - {name}: {detail}")

    return "\n".join(lines)


def _cmd_doctor(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="demo-builder doctor",
        description="Check external tools (ffmpeg, ffprobe, vhs, Playwright Chromium, optional fal.ai MCP).",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print diagnostics as JSON")
    args = parser.parse_args(argv)

    report = doctor.run_doctor()
    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        print(doctor.format_doctor_report(report))
    return 0 if report["ok"] else 1


def _cmd_presets(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="demo-builder presets",
        description="List built-in frame presets, scene transitions, PiP corners, and terminal cadences.",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print presets as JSON")
    args = parser.parse_args(argv)

    payload = _build_presets_payload()
    if args.as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(_format_presets_human(payload))
    return 0


def _validate_storyboard_spec(spec: Any) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("Storyboard root must be a JSON object")

    frame_cfg = resolve_frame_config(spec.get("frame"))
    music = extract_music(spec)
    plan = record_demo._build_storyboard_plan(spec, Path(".narration-cache"))

    if spec.get("scenes") is not None:
        raw_scenes = spec["scenes"]
        if not isinstance(raw_scenes, list) or not raw_scenes:
            raise ValueError("Storyboard has no scenes")
        scene_specs = [record_demo._build_scene_spec(spec, s, i) for i, s in enumerate(raw_scenes)]
        record_demo._resolve_scene_transitions(scene_specs)
        for idx, s_spec in enumerate(scene_specs):
            s_mode = s_spec.get("mode", "browser")
            if s_mode not in ("browser", "terminal", "card"):
                raise ValueError(f"Unknown storyboard mode in scene {idx}: {s_mode!r}")
            if s_mode != "card" and not (s_spec.get("steps") or []):
                raise ValueError(f"Scene {idx} has no steps")
            if s_mode == "card":
                resolve_card_config(s_spec, default_preset=frame_cfg.preset)
            elif s_mode == "terminal":
                compile_tape_with_timings(s_spec, "preview.mp4")
            if isinstance(s_spec.get("pip"), dict):
                record_demo._parse_pip_config(s_spec["pip"])
        return {
            "mode": "multi",
            "scenes": len(scene_specs),
            "cues": plan["total"],
            "has_music": music is not None,
        }

    mode = spec.get("mode", "browser")
    if mode not in ("browser", "terminal", "card"):
        raise ValueError(f"Unknown storyboard mode: {mode!r}")
    steps = spec.get("steps") or []
    if mode != "card" and not steps:
        raise ValueError("Storyboard has no steps")
    if mode == "card":
        resolve_card_config(spec, default_preset=frame_cfg.preset)
    elif mode == "terminal":
        compile_tape_with_timings(spec, "preview.mp4")
    return {
        "mode": mode,
        "steps": len(steps),
        "cues": plan["total"],
        "has_music": music is not None,
    }


def _cmd_validate(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="demo-builder validate",
        description="Validate a storyboard JSON file offline without recording.",
    )
    parser.add_argument("storyboard", type=Path, help="Path to storyboard JSON file")
    args = parser.parse_args(argv)

    try:
        raw_text = args.storyboard.read_text(encoding="utf-8")
        spec = json.loads(raw_text)
        summary = _validate_storyboard_spec(spec)
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if summary["mode"] == "multi":
        unit_desc = f"{summary['scenes']} scene(s)"
    else:
        unit_desc = f"mode={summary['mode']}, {summary['steps']} step(s)"
    music_desc = "yes" if summary["has_music"] else "no"
    print(f"Valid storyboard: {args.storyboard} ({unit_desc}, cues={summary['cues']}, music={music_desc})")
    return 0


def _cmd_plan_media(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="demo-builder plan-media",
        description="Print narration and background music synthesis manifest as JSON.",
    )
    parser.add_argument("storyboard", type=Path, help="Path to storyboard JSON file")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("."),
        help="Output directory used to derive default narration cache path (default: .)",
    )
    parser.add_argument(
        "--narration-dir",
        type=Path,
        default=None,
        help="Directory for cached narration audio clips (default: <out-dir>/.narration-cache)",
    )
    args = parser.parse_args(argv)

    forward = [str(args.storyboard), "--out-dir", str(args.out_dir), "--plan-media"]
    if args.narration_dir is not None:
        forward.extend(["--narration-dir", str(args.narration_dir)])
    return record_demo.main(forward)


def _format_top_help() -> str:
    return "\n".join(
        [
            "usage: demo-builder <command> [options]",
            "       demo-builder <storyboard.json> --out-dir DIR [options]",
            "",
            "Commands:",
            "  record       Record a browser, terminal, or title-card demo video",
            "  plan-media   Print narration and music synthesis manifest as JSON",
            "  validate     Validate a storyboard JSON file offline",
            "  doctor       Check ffmpeg, ffprobe, vhs, Playwright Chromium, and optional fal.ai MCP",
            "  presets      List frame presets, scene transitions, PiP corners, and typing cadences",
            "",
            "Options:",
            "  -h, --help   Show this help message and exit",
            "  --version    Show package version and exit",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    """Top-level CLI entrypoint for ``demo-builder``."""
    args = list(sys.argv[1:] if argv is None else argv)

    if not args or args[0] in ("-h", "--help"):
        print(_format_top_help())
        return 0

    if args[0] == "--version":
        print(f"demo-builder {__version__}")
        return 0

    command = args[0]
    rest = args[1:]
    if command == "doctor":
        return _cmd_doctor(rest)
    if command == "validate":
        return _cmd_validate(rest)
    if command == "presets":
        return _cmd_presets(rest)
    if command == "plan-media":
        return _cmd_plan_media(rest)
    if command == "record":
        return record_demo.main(rest)

    # Backwards-compatible invocation: demo-builder <storyboard.json> --out-dir ...
    return record_demo.main(args)


if __name__ == "__main__":
    raise SystemExit(main())
