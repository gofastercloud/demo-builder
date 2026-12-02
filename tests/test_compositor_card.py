"""Offline unit tests and ffmpeg smoke tests for the pure-ffmpeg card compositor."""

from __future__ import annotations

import math
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from compositor import (
    CARD_ALIGNS,
    DEFAULT_PRESET,
    FRAME_PRESETS,
    CardConfig,
    _build_gradient_source,
    _escape_drawtext,
    build_card_filter,
    resolve_card_config,
)

_LEADING_LABELS_RE = re.compile(r"^((?:\[[^\]]+\])+)")
_TRAILING_LABELS_RE = re.compile(r"((?:\[[^\]]+\])+)$")
_SINGLE_LABEL_RE = re.compile(r"\[([^\]]+)\]")


def _extract_graph_labels(segments: list[str]) -> tuple[list[str], list[str]]:
    """Return (consumed_labels, produced_labels) across filtergraph segments."""
    consumed: list[str] = []
    produced: list[str] = []
    for seg in segments:
        lead = _LEADING_LABELS_RE.match(seg)
        if lead:
            consumed.extend(_SINGLE_LABEL_RE.findall(lead.group(1)))
        trail = _TRAILING_LABELS_RE.search(seg)
        if trail:
            produced.extend(_SINGLE_LABEL_RE.findall(trail.group(1)))
    return consumed, produced


def _assert_label_integrity(
    segments: list[str],
    expected_inputs: set[str],
    expected_output: str,
) -> None:
    """Verify every internal label is produced once and consumed once."""
    assert segments and all(seg.strip() for seg in segments)
    consumed, produced = _extract_graph_labels(segments)
    assert len(produced) == len(set(produced)), f"Duplicate produced labels: {produced}"
    produced_set = set(produced)
    consumed_set = set(consumed)
    assert expected_output in produced_set
    assert expected_inputs <= consumed_set

    external_consumed = consumed_set - produced_set
    assert external_consumed == expected_inputs

    internal_labels = produced_set - {expected_output}
    for lbl in internal_labels:
        assert produced.count(lbl) == 1, f"Internal label {lbl!r} produced {produced.count(lbl)} times"
        assert consumed.count(lbl) == 1, f"Internal label {lbl!r} consumed {consumed.count(lbl)} times"


def _write_solid_png(path: Path, width: int, height: int, rgba: tuple[int, int, int, int]) -> None:
    """Write a minimal valid RGBA PNG file using only the Python standard library."""

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    raw_row = b"\x00" + bytes(rgba) * width
    raw = raw_row * height
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw))
        + _chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def _ffmpeg_has_drawtext() -> bool:
    """Return True when the ffmpeg binary on PATH includes the drawtext filter."""
    if shutil.which("ffmpeg") is None:
        return False
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-filters"],
        check=False,
        capture_output=True,
        text=True,
    )
    return re.search(r"^\s*\S+\s+drawtext\b", proc.stdout, re.MULTILINE) is not None


def _assert_valid_png_dimensions(path: Path, expected_w: int, expected_h: int) -> None:
    """Verify a rendered file is a valid PNG with expected IHDR dimensions."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (expected_w, expected_h)


# ---------------------------------------------------------------------------
# Shared gradient source helper
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("preset", ["catppuccin", "midnight", "sunset", "aurora"])
def test_build_gradient_source_active_presets_with_and_without_duration(preset: str) -> None:
    no_dur = _build_gradient_source(1280, 720, 30, preset)
    assert "color=c=black:s=1280x720:r=30,format=rgba,geq=" in no_dur
    assert ":d=" not in no_dur

    with_dur = _build_gradient_source(1280, 720, 30, preset, duration=2.5)
    assert "color=c=black:s=1280x720:r=30:d=2.5,format=rgba,geq=" in with_dur


def test_build_gradient_source_none_preset_renders_dark_slate() -> None:
    src = _build_gradient_source(1280, 720, 30, "none", duration=3.0)
    assert src == "color=c=#0f172a:s=1280x720:r=30:d=3,format=rgba"
    assert "geq=" not in src


def test_build_gradient_source_validates_inputs() -> None:
    with pytest.raises(ValueError):
        _build_gradient_source(0, 720, 30, "catppuccin")
    with pytest.raises(ValueError):
        _build_gradient_source(1280, -1, 30, "catppuccin")
    with pytest.raises(ValueError):
        _build_gradient_source(1280, 720, 0, "catppuccin")
    with pytest.raises(ValueError):
        _build_gradient_source(1280, 720, 30, "unknown-preset")
    with pytest.raises(ValueError):
        _build_gradient_source(1280, 720, 30, "catppuccin", duration=0.0)
    with pytest.raises(ValueError):
        _build_gradient_source(1280, 720, 30, "catppuccin", duration=math.nan)


# ---------------------------------------------------------------------------
# CardConfig validation & defaults
# ---------------------------------------------------------------------------


def test_card_config_defaults_and_frozen() -> None:
    cfg = CardConfig(title="Hello World")
    assert cfg.title == "Hello World"
    assert cfg.subtitle is None
    assert cfg.eyebrow is None
    assert cfg.logo is None
    assert cfg.preset == DEFAULT_PRESET
    assert cfg.duration > 0
    assert cfg.align == "center"
    assert cfg.logo_height > 0
    assert cfg.title_size > cfg.subtitle_size >= 13
    assert cfg.eyebrow_size >= 13
    assert cfg.fade_in == 0.0
    assert cfg.fade_out == 0.0
    assert frozenset({"center", "left"}) == CARD_ALIGNS

    with pytest.raises(AttributeError):
        cfg.title = "Mutated"  # type: ignore[misc]


@pytest.mark.parametrize("preset", sorted(FRAME_PRESETS))
def test_card_config_accepts_all_frame_presets(preset: str) -> None:
    cfg = CardConfig(title="Title", preset=preset)
    assert cfg.preset == preset


def test_card_config_requires_at_least_one_content_field() -> None:
    with pytest.raises(ValueError, match="content"):
        CardConfig()
    with pytest.raises(ValueError, match="content"):
        CardConfig(title="   ", subtitle="", eyebrow=None, logo="  ")

    # Each single content field on its own is valid.
    assert CardConfig(title="Title").title == "Title"
    assert CardConfig(subtitle="Sub").subtitle == "Sub"
    assert CardConfig(eyebrow="Chapter 1").eyebrow == "Chapter 1"
    assert CardConfig(logo="logo.png").logo == "logo.png"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"title": "T", "preset": "vaporwave"},
        {"title": "T", "duration": 0.0},
        {"title": "T", "duration": -1.5},
        {"title": "T", "duration": math.nan},
        {"title": "T", "duration": math.inf},
        {"title": "T", "logo_height": 0},
        {"title": "T", "logo_height": -10},
        {"title": "T", "title_size": 0},
        {"title": "T", "subtitle_size": -4},
        {"title": "T", "eyebrow_size": 0},
        {"title": "T", "align": "right"},
        {"title": "T", "title_color": "red;drawbox=0"},
        {"title": "T", "subtitle_color": "#gggggg"},
        {"title": "T", "eyebrow_color": ""},
        {"title": "T", "fade_in": -0.1},
        {"title": "T", "fade_out": -0.5},
        {"title": "T", "fade_in": math.nan},
        {"title": "T", "fade_out": math.inf},
        {"title": "T", "duration": 1.0, "fade_in": 0.6, "fade_out": 0.6},
        {"title": "T", "duration": True},
        {"title": "T", "logo_height": False},
        {"title": "T", "title_size": True},
        {"title": "T", "fade_in": True},
    ],
)
def test_card_config_validation_errors(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        CardConfig(**kwargs)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# resolve_card_config
# ---------------------------------------------------------------------------


def test_resolve_card_config_flat_and_nested_precedence() -> None:
    flat = resolve_card_config(
        {
            "title": "Intro",
            "subtitle": "Fast walkthrough",
            "duration_ms": 3500,
            "align": "left",
        },
        default_preset="aurora",
    )
    assert flat.title == "Intro"
    assert flat.subtitle == "Fast walkthrough"
    assert flat.duration == pytest.approx(3.5)
    assert flat.preset == "aurora"
    assert flat.align == "left"

    nested_override = resolve_card_config(
        {
            "title": "Flat Title",
            "subtitle": "Flat Sub",
            "preset": "sunset",
            "duration_ms": 5000,
            "card": {
                "title": "Nested Title",
                "duration": 2.0,
                "fade_in": 0.3,
                "fade_out": 0.4,
            },
        },
        default_preset="midnight",
    )
    assert nested_override.title == "Nested Title"
    assert nested_override.subtitle == "Flat Sub"
    assert nested_override.preset == "sunset"
    assert nested_override.duration == pytest.approx(2.0)
    assert nested_override.fade_in == pytest.approx(0.3)
    assert nested_override.fade_out == pytest.approx(0.4)


def test_resolve_card_config_nested_duration_ms_overrides_flat_duration() -> None:
    cfg = resolve_card_config(
        {
            "title": "Chapter 2",
            "duration": 4.0,
            "card": {
                "duration_ms": 1800,
                "preset": "midnight",
            },
        }
    )
    assert cfg.duration == pytest.approx(1.8)
    assert cfg.preset == "midnight"


def test_resolve_card_config_passthrough_and_invalid_inputs() -> None:
    original = CardConfig(title="Direct", preset="midnight")
    assert resolve_card_config(original) is original

    # Null optional JSON values fall back cleanly to defaults.
    with_nulls = resolve_card_config(
        {
            "title": "Nullable JSON",
            "preset": None,
            "align": None,
            "logo_height": None,
            "title_size": None,
            "subtitle_size": None,
            "eyebrow_size": None,
            "title_color": None,
            "subtitle_color": None,
            "eyebrow_color": None,
            "font": "   ",
            "fade_in": None,
            "fade_out": None,
        },
        default_preset="aurora",
    )
    assert with_nulls.preset == "aurora"
    assert with_nulls.align == "center"
    assert with_nulls.logo_height == 96
    assert with_nulls.font is None
    assert with_nulls.fade_in == 0.0

    with pytest.raises(ValueError):
        resolve_card_config("not-a-mapping")
    with pytest.raises(ValueError):
        resolve_card_config({"title": "T", "card": "not-a-mapping"})
    with pytest.raises(ValueError):
        resolve_card_config({"title": "T", "duration": True})
    with pytest.raises(ValueError):
        resolve_card_config({"title": "T", "logo_height": True})


# ---------------------------------------------------------------------------
# _escape_drawtext
# ---------------------------------------------------------------------------


def test_escape_drawtext_escapes_all_special_characters() -> None:
    raw = r"100% fast: it's [v2, v3]; C:\demo"
    escaped = _escape_drawtext(raw)
    assert escaped == r"100\% fast\: it" + "'\\\\\\''" + r"s \[v2\, v3\]\; C\:\\demo"

    # Backslash must be escaped first so subsequent escapes are not double-escaped.
    assert _escape_drawtext("\\:") == "\\\\\\:"
    assert _escape_drawtext("plain text 123") == "plain text 123"


# ---------------------------------------------------------------------------
# build_card_filter
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("preset", ["catppuccin", "midnight", "sunset", "aurora", "none"])
def test_build_card_filter_all_presets_and_scrim(preset: str) -> None:
    cfg = CardConfig(
        eyebrow="CHAPTER 01",
        title="Deterministic Demos",
        subtitle="Zero-flake browser & terminal capture",
        preset=preset,
        duration=3.0,
    )
    segments = build_card_filter("vcard", 1280, 720, 30, cfg)
    graph = ";".join(segments)

    if preset == "none":
        assert "color=c=#0f172a:s=1280x720:r=30:d=3" in graph
        assert "geq=" not in graph
    else:
        assert "color=c=black:s=1280x720:r=30:d=3" in graph
        assert "geq=" in graph

    assert "drawbox=x=0:y=0:w=iw:h=ih:color=black@0.22:t=fill" in graph
    assert graph.count("drawtext=") == 3
    assert "CHAPTER 01" in graph
    assert "Deterministic Demos" in graph
    assert "Zero-flake browser & terminal capture" in graph
    _assert_label_integrity(segments, set(), "vcard")


def test_build_card_filter_guarantees_even_dimensions() -> None:
    cfg = CardConfig(title="Odd Size", duration=2.0)
    segments = build_card_filter("[vcard]", 1279, 719, 30, cfg)
    graph = ";".join(segments)
    assert "s=1280x720" in graph
    _assert_label_integrity(segments, set(), "vcard")


def test_build_card_filter_logo_only_omits_drawtext() -> None:
    cfg = CardConfig(logo="brand.png", logo_height=88, preset="midnight", duration=2.0)
    segments = build_card_filter("vout", 1280, 720, 30, cfg, logo_input_label="1:v")
    graph = ";".join(segments)

    assert "drawtext=" not in graph
    assert "scale=-1:88" in graph
    assert "overlay=" in graph
    _assert_label_integrity(segments, {"1:v"}, "vout")


def test_build_card_filter_combined_logo_and_multiline_text_alignment() -> None:
    center_cfg = CardConfig(
        logo="brand.png",
        logo_height=96,
        eyebrow="RELEASE 2.0",
        title="Build Demos\nIn Seconds",
        subtitle="Playwright + VHS + ffmpeg",
        align="center",
        font="Inter",
        fade_in=0.3,
        fade_out=0.4,
        duration=3.0,
    )
    center_segs = build_card_filter("vout", 1280, 720, 30, center_cfg, logo_input_label="[0:v]")
    center_graph = ";".join(center_segs)

    assert "scale=-1:96" in center_graph
    assert "overlay=x=(W-w)/2:" in center_graph
    # 1 eyebrow + 2 title lines + 1 subtitle = 4 drawtext filters
    assert center_graph.count("drawtext=") == 4
    assert "x=(w-text_w)/2" in center_graph
    assert "font='Inter'" in center_graph
    assert "fontfile=" not in center_graph
    assert "fade=t=in:st=0:d=0.3" in center_graph
    assert "fade=t=out:st=2.6:d=0.4" in center_graph
    _assert_label_integrity(center_segs, {"0:v"}, "vout")

    left_cfg = CardConfig(
        logo="brand.png",
        title="Left Aligned",
        align="left",
        font="/usr/share/fonts/Inter-Bold.ttf",
        duration=2.0,
    )
    left_segs = build_card_filter("vout", 1280, 720, 30, left_cfg, logo_input_label="0:v")
    left_graph = ";".join(left_segs)

    assert "overlay=x=(W-w)/2:" not in left_graph
    assert "x=(w-text_w)/2" not in left_graph
    assert "fontfile='/usr/share/fonts/Inter-Bold.ttf'" in left_graph
    _assert_label_integrity(left_segs, {"0:v"}, "vout")


def test_build_card_filter_invalid_dimensions_or_fps_raise() -> None:
    cfg = CardConfig(title="Valid")
    with pytest.raises(ValueError):
        build_card_filter("vout", 0, 720, 30, cfg)
    with pytest.raises(ValueError):
        build_card_filter("vout", 1280, -10, 30, cfg)
    with pytest.raises(ValueError):
        build_card_filter("vout", 1280, 720, 0, cfg)
    with pytest.raises(ValueError):
        build_card_filter("vout", 1280, 720, math.nan, cfg)
    with pytest.raises(ValueError):
        build_card_filter("vout", 1280, 720, True, cfg)


def test_build_card_filter_multi_card_internal_labels_do_not_collide() -> None:
    intro = build_card_filter("c_intro", 1280, 720, 30, CardConfig(logo="a.png"), logo_input_label="0:v")
    outro = build_card_filter("c_outro", 1280, 720, 30, CardConfig(logo="b.png"), logo_input_label="1:v")
    combined = intro + outro
    _, produced_intro = _extract_graph_labels(intro)
    _, produced_outro = _extract_graph_labels(outro)
    assert set(produced_intro).isdisjoint(set(produced_outro))
    assert len(combined) == 6


# ---------------------------------------------------------------------------
# Real ffmpeg smoke tests
# ---------------------------------------------------------------------------


def test_ffmpeg_smoke_gradient_and_logo_png_render(tmp_path: Path) -> None:
    logo_path = tmp_path / "logo.png"
    _write_solid_png(logo_path, 64, 64, (255, 255, 255, 255))
    out_png = tmp_path / "card_frame.png"

    cfg = CardConfig(
        logo=str(logo_path),
        logo_height=48,
        preset="aurora",
        duration=1.0,
        fade_in=0.2,
        fade_out=0.2,
    )
    segments = build_card_filter("vcard", 320, 180, 10, cfg, logo_input_label="0:v")
    _assert_label_integrity(segments, {"0:v"}, "vcard")

    none_cfg = CardConfig(logo=str(logo_path), logo_height=48, preset="none", duration=0.5)
    none_segments = build_card_filter("vnone", 320, 180, 10, none_cfg, logo_input_label="0:v")
    _assert_label_integrity(none_segments, {"0:v"}, "vnone")

    if shutil.which("ffmpeg") is None:
        return

    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-hide_banner",
        "-y",
        "-i",
        str(logo_path),
        "-filter_complex",
        ";".join(segments),
        "-map",
        "[vcard]",
        "-ss",
        "0.5",
        "-frames:v",
        "1",
        str(out_png),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    assert out_png.exists()
    _assert_valid_png_dimensions(out_png, 320, 180)

    # Verify full multi-frame duration renders cleanly (10 frames at 10fps for 1.0s)
    # and fade-in / fade-out produce distinct frames from the midpoint.
    md5_cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-hide_banner",
        "-i",
        str(logo_path),
        "-filter_complex",
        ";".join(segments),
        "-map",
        "[vcard]",
        "-f",
        "framemd5",
        "-",
    ]
    proc = subprocess.run(md5_cmd, check=True, capture_output=True, text=True)
    frame_lines = [line for line in proc.stdout.splitlines() if line and not line.startswith("#")]
    assert len(frame_lines) == 10
    assert frame_lines[0].split(",")[-1] != frame_lines[5].split(",")[-1]

    none_png = tmp_path / "none_card.png"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-hide_banner",
            "-y",
            "-i",
            str(logo_path),
            "-filter_complex",
            ";".join(none_segments),
            "-map",
            "[vnone]",
            "-frames:v",
            "1",
            str(none_png),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    _assert_valid_png_dimensions(none_png, 320, 180)


def test_ffmpeg_smoke_drawtext_card_render(tmp_path: Path) -> None:
    out_png = tmp_path / "text_card.png"
    cfg = CardConfig(
        eyebrow="CHAPTER 01",
        title="Demo Builder's: 100%",
        subtitle="Fast, deterministic [video] cards",
        preset="catppuccin",
        duration=1.0,
        fade_in=0.2,
    )
    segments = build_card_filter("vcard", 320, 180, 10, cfg)
    _assert_label_integrity(segments, set(), "vcard")
    graph = ";".join(segments)
    assert "expansion=none" in graph

    y_positions = [int(m) for m in re.findall(r"drawtext=[^;]+?:y=(\d+)", graph)]
    assert len(y_positions) == 3
    assert y_positions[0] < y_positions[1] < y_positions[2]

    if shutil.which("ffmpeg") is not None:
        # Verify ffmpeg's filtergraph parser accepts _escape_drawtext output verbatim.
        raw_special = r"100% fast: it's [v2, v3]; C:\demo"
        escaped_special = _escape_drawtext(raw_special)
        probe_graph = f"color=c=black:s=64x64:d=0.1,metadata=mode=add:key=k:value='{escaped_special}'[v]"
        probe = subprocess.run(
            ["ffmpeg", "-v", "debug", "-filter_complex", probe_graph, "-map", "[v]", "-f", "null", "-"],
            check=True,
            capture_output=True,
            text=True,
        )
        assert f"Setting 'value' to value '{raw_special}'" in probe.stderr

    if not _ffmpeg_has_drawtext():
        return

    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-hide_banner",
        "-y",
        "-filter_complex",
        graph,
        "-map",
        "[vcard]",
        "-frames:v",
        "1",
        str(out_png),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    assert out_png.exists()
    _assert_valid_png_dimensions(out_png, 320, 180)
