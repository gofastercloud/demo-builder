"""Tests verifying the uplifted OSS documentation (README.md, USAGE.md, CONTRIBUTING.md)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from demo_builder import cli

ROOT = Path(__file__).resolve().parents[1]
OSS_DOCS = ("README.md", "USAGE.md", "CONTRIBUTING.md")


def _strip_code_and_urls(markdown: str) -> str:
    """Strip fenced code blocks, inline code spans, URLs, and LICENSE filename for prose checks."""
    text = re.sub(r"```.*?```", " ", markdown, flags=re.DOTALL)
    text = re.sub(r"`[^`]+`", " ", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\bLICENSE\b", " ", text)
    return text


def _extract_local_links(markdown: str) -> list[str]:
    """Return local link and image targets from a Markdown document."""
    without_fences = re.sub(r"```.*?```", "", markdown, flags=re.DOTALL)
    targets = re.findall(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", without_fences)
    targets += re.findall(r"(?<!!)\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", without_fences)
    targets += re.findall(r"""<(?:img|a)\b[^>]*?\b(?:src|href)=["']([^"']+)["']""", without_fences)
    local: list[str] = []
    for raw in targets:
        if raw.startswith(("http://", "https://", "mailto:", "#")):
            continue
        clean = raw.split("#", 1)[0].split("?", 1)[0]
        if clean:
            local.append(clean)
    return local


def test_readme_oss_uplift() -> None:
    readme = ROOT / "README.md"
    assert readme.is_file()
    text = readme.read_text(encoding="utf-8")
    lower = text.lower()

    # Brand artwork and live docs URL
    assert "assets/banner.jpg" in text
    assert "assets/logo.png" in text
    assert "https://demo-builder.davebarton.cc" in text

    # Shields / badges covering Python 3.12+, zero runtime deps, MIT licence, live docs
    assert "img.shields.io" in text
    assert "3.12" in text
    assert "MIT" in text
    assert "zero" in lower or "0 runtime" in lower

    # Quick-install instructions for all four runtimes
    for runtime in ("Claude Code", "Antigravity", "Codex", "uvx"):
        assert runtime in text, f"Expected {runtime!r} install instructions in README.md"

    # Feature table covering the five core capabilities
    for feature in (
        "Browser",
        "vhs",
        "Card",
        "Compositor",
        "Audio",
        "Captions",
    ):
        assert feature.lower() in lower, f"Expected {feature!r} in README.md feature table"

    # Explicit callout that fal.ai OAuth MCP is optional
    assert "fal.ai" in lower
    assert "optional" in lower
    assert ".wav" in text and ".mp3" in text
    assert "silent" in lower
    assert "zero cloud" in lower or "no cloud" in lower or "zero api" in lower


def test_usage_cookbooks_and_references() -> None:
    usage = ROOT / "USAGE.md"
    assert usage.is_file(), "Expected USAGE.md to exist"
    text = usage.read_text(encoding="utf-8")
    lower = text.lower()

    # Five required cookbook & reference topics
    for token in (
        "cursor",
        "zoom",
        "highlight",
        "vhs",
        "cadence",
        '"card"',
        "xfade",
        "pip",
        "silent",
        ".wav",
        ".mp3",
        "fal.ai",
        "duck",
        "demo-builder doctor",
        "demo-builder validate",
        "demo-builder presets",
        "demo-builder plan-media",
        "demo-builder record",
        "demo-builder-mcp",
        "check_prerequisites",
        "validate_storyboard",
        "list_presets",
        "plan_media",
        "render_demo",
        "demo-builder://schema",
        "demo-builder://personae/writer",
        "demo-builder://personae/editor",
        "writer-pass",
        "editor-pass",
    ):
        assert token.lower() in lower, f"Expected {token!r} in USAGE.md"

    # Every JSON storyboard example in USAGE.md must parse and pass schema validation
    json_blocks = re.findall(r"```json\n(.*?)```", text, flags=re.DOTALL)
    assert len(json_blocks) >= 4, "Expected at least 4 JSON cookbook examples in USAGE.md"
    for idx, block in enumerate(json_blocks):
        parsed = json.loads(block)
        if isinstance(parsed, dict) and any(k in parsed for k in ("mode", "scenes", "steps")):
            cli._validate_storyboard_spec(parsed)
        elif not isinstance(parsed, dict):
            raise AssertionError(f"JSON block {idx} in USAGE.md must be an object")


def test_contributing_guide() -> None:
    contrib = ROOT / "CONTRIBUTING.md"
    assert contrib.is_file(), "Expected CONTRIBUTING.md to exist"
    text = contrib.read_text(encoding="utf-8")

    for token in (
        "uv sync",
        "make verify",
        "tests/",
        "FRAME_PRESETS",
        "src/demo_builder/compositor.py",
        "Claude Code",
        "Antigravity",
        "Codex",
        "uvx --from . demo-builder-mcp",
    ):
        assert token in text, f"Expected {token!r} in CONTRIBUTING.md"


def test_oss_docs_internal_markdown_links_resolve() -> None:
    missing: list[tuple[str, str]] = []
    for name in OSS_DOCS:
        doc_path = ROOT / name
        assert doc_path.is_file(), f"Missing {name}"
        text = doc_path.read_text(encoding="utf-8")
        for target in _extract_local_links(text):
            resolved = (doc_path.parent / target).resolve()
            if not resolved.exists():
                missing.append((name, target))
    assert not missing, f"Broken internal markdown links: {missing}"


def test_oss_docs_australian_spelling() -> None:
    us_words = (
        "optimize",
        "optimized",
        "synthesizes",
        "synthesize",
        "synthesized",
        "color",
        "behavior",
        "license",
        "licensed",
    )
    violations: list[tuple[str, str]] = []
    for name in OSS_DOCS:
        text = (ROOT / name).read_text(encoding="utf-8")
        prose = _strip_code_and_urls(text).lower()
        for word in us_words:
            if re.search(rf"\b{word}\b", prose):
                violations.append((name, word))
    assert not violations, f"Found American spelling in prose: {violations}"
