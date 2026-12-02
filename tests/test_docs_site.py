"""Tests for the GitHub Pages showcase site in docs/."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from demo_builder import cli, record_demo, vhs_compiler

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "docs"
ASSETS_DIR = ROOT / "assets"


class _AssetRefParser(HTMLParser):
    """Collect local src/href attributes and element IDs from an HTML document."""

    def __init__(self) -> None:
        super().__init__()
        self.refs: list[str] = []
        self.ids: set[str] = set()
        self.tags: set[str] = set()
        self._capture_id: str | None = None
        self._capture_depth = 0
        self.captured_text: dict[str, list[str]] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.add(tag)
        attr_map = dict(attrs)
        elem_id = attr_map.get("id")
        if elem_id:
            self.ids.add(str(elem_id))
            if elem_id == "storyboard-json":
                self._capture_id = str(elem_id)
                self._capture_depth = 1
                self.captured_text[self._capture_id] = []
        elif self._capture_id is not None:
            self._capture_depth += 1
        for key in ("src", "href", "poster"):
            val = attr_map.get(key)
            if val:
                self.refs.append(val)

    def handle_endtag(self, tag: str) -> None:
        if self._capture_id is not None:
            self._capture_depth -= 1
            if self._capture_depth <= 0:
                self._capture_id = None

    def handle_data(self, data: str) -> None:
        if self._capture_id is not None:
            self.captured_text[self._capture_id].append(data)


def _is_local_ref(ref: str) -> bool:
    return not ref.startswith(("http://", "https://", "#", "mailto:", "data:", "javascript:"))


def test_cname_and_nojekyll() -> None:
    cname = DOCS_DIR / "CNAME"
    assert cname.is_file(), "docs/CNAME must exist"
    assert cname.read_text(encoding="utf-8").strip() == "demo-builder.davebarton.cc"

    nojekyll = DOCS_DIR / ".nojekyll"
    assert nojekyll.is_file(), "docs/.nojekyll must exist"
    assert nojekyll.read_bytes() == b""


def test_copied_brand_assets_match_source() -> None:
    mascot = DOCS_DIR / "assets" / "mascot.png"
    banner = DOCS_DIR / "assets" / "banner.jpg"
    assert mascot.is_file(), "docs/assets/mascot.png must exist"
    assert banner.is_file(), "docs/assets/banner.jpg must exist"
    assert mascot.read_bytes() == (ASSETS_DIR / "logo.png").read_bytes()
    assert banner.read_bytes() == (ASSETS_DIR / "banner.jpg").read_bytes()


def test_index_html_required_sections_and_assets() -> None:
    index = DOCS_DIR / "index.html"
    assert index.is_file(), "docs/index.html must exist"
    html = index.read_text(encoding="utf-8")

    parser = _AssetRefParser()
    parser.feed(html)

    # Accessible landmarks
    for landmark in ("header", "nav", "main", "footer"):
        assert landmark in parser.tags, f"Missing <{landmark}> landmark in docs/index.html"

    # Required section IDs
    for section_id in ("demo", "modes", "pipeline", "mcp", "install"):
        assert section_id in parser.ids, f"Missing required section #{section_id}"

    # Required brand, sibling links, runtime tabs, and showcase media hooks
    for token in (
        'lang="en-AU"',
        "assets/mascot.png",
        "assets/banner.jpg",
        "assets/demos/demo-builder-showcase.webm",
        "assets/demos/demo-builder-showcase.mp4",
        "assets/demos/demo-builder-showcase.png",
        "assets/demos/demo-builder-showcase.vtt",
        "Claude Code",
        "Antigravity",
        "Codex",
        "CLI / uvx",
        "groundhog.davebarton.cc",
        "groundhog-agency",
        "demo-builder-mcp",
        "demo-builder doctor",
    ):
        assert token in html, f"Expected {token!r} in docs/index.html"

    # All local src/href/poster references (excluding future assets/demos/*) resolve on disk
    missing: list[str] = []
    for ref in parser.refs:
        if not _is_local_ref(ref):
            continue
        clean_ref = ref.split("?", 1)[0].split("#", 1)[0]
        if clean_ref.startswith("assets/demos/"):
            continue
        if not (DOCS_DIR / clean_ref).is_file():
            missing.append(clean_ref)
    assert not missing, f"Unresolved local assets in docs/index.html: {missing}"


def test_styles_tokens_and_reduced_motion() -> None:
    styles = DOCS_DIR / "styles.css"
    assert styles.is_file(), "docs/styles.css must exist"
    css = styles.read_text(encoding="utf-8")

    for token in (
        "--bg: #11111b",
        "--surface: #181825",
        "--surface-2: #1e1e2e",
        "--text: #cdd6f4",
        "--muted: #a6adc8",
        "#cba6f7",
        "#94e2d5",
        "#fab387",
        "Space Grotesk",
        "JetBrains Mono",
        "prefers-reduced-motion",
    ):
        assert token in css, f"Expected design token {token!r} in docs/styles.css"


def test_app_js_exists_and_handles_interactions() -> None:
    app_js = DOCS_DIR / "app.js"
    assert app_js.is_file(), "docs/app.js must exist"
    js = app_js.read_text(encoding="utf-8")
    assert "prefers-reduced-motion" in js
    assert "clipboard" in js


def test_embedded_storyboard_json_is_schema_valid() -> None:
    html = (DOCS_DIR / "index.html").read_text(encoding="utf-8")
    parser = _AssetRefParser()
    parser.feed(html)
    raw_json = "".join(parser.captured_text.get("storyboard-json", [])).strip()
    assert raw_json, "Expected #storyboard-json code block in docs/index.html"

    spec = json.loads(raw_json)
    summary = cli._validate_storyboard_spec(spec)
    assert summary["mode"] == "multi"
    assert summary["scenes"] == 3
    assert summary["cues"] >= 1
    assert summary["has_music"] is True

    record_demo.get_narration_options(spec)

    scenes = spec["scenes"]
    for idx, scene in enumerate(scenes):
        if isinstance(scene.get("pip"), dict):
            merged_scene = record_demo._build_scene_spec(spec, scene, idx)
            pip_spec = record_demo._build_scene_spec(merged_scene, scene["pip"], idx)
            assert pip_spec.get("steps"), "pip sub-scene must define steps"
            if pip_spec.get("mode") == "terminal":
                vhs_compiler.compile_tape_with_timings(pip_spec, "pip.mp4")

    browser_scene = next(s for s in scenes if s.get("mode") == "browser")
    actions = [step.get("action") for step in browser_scene["steps"]]
    assert actions[0] == "goto"
    assert "pause" in actions
    assert "wait" not in actions
    assert all(isinstance(step["zoom"], dict) for step in browser_scene["steps"] if "zoom" in step)


def test_unready_showcase_video_not_hidden_with_display_none() -> None:
    css = (DOCS_DIR / "styles.css").read_text(encoding="utf-8")
    match = re.search(r"\.demo-stage:not\(\.video-ready\)\s+video\s*\{([^}]*)\}", css, re.DOTALL)
    assert match is not None, "Expected .demo-stage:not(.video-ready) video rule in docs/styles.css"
    rule_body = match.group(1)
    assert "display: none" not in rule_body
    assert "opacity: 0" in rule_body
    assert "pointer-events: none" in rule_body
