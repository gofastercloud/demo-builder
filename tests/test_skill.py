"""Baseline structural checks for the demo-builder Agent Skill."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_skill_frontmatter_present() -> None:
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n")
    frontmatter = text.split("---\n", 2)[1]
    assert "name:" in frontmatter
    assert "description:" in frontmatter


def test_skill_documents_terminal_narration_and_captions() -> None:
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    for token in (
        "vhs",
        "--keep-tape",
        "--plan-narration",
        "--plan-media",
        "--no-frame",
        "--burn-captions",
        "fal.ai",
        '<track kind="captions"',
        "references/personae/writer.md",
        "references/personae/editor.md",
    ):
        assert token in text, f"Expected {token!r} in SKILL.md"


def test_personae_files_exist_and_cover_creative_workflow() -> None:
    writer = ROOT / "references" / "personae" / "writer.md"
    editor = ROOT / "references" / "personae" / "editor.md"
    assert writer.is_file(), "Expected references/personae/writer.md to exist"
    assert editor.is_file(), "Expected references/personae/editor.md to exist"

    writer_text = writer.read_text(encoding="utf-8").lower()
    for token in (
        "hook",
        "payoff",
        "narration",
        "zoom",
        "highlight",
        "pip",
        "scene",
        "music",
        "card",
        "slate",
    ):
        assert token in writer_text, f"Expected {token!r} in references/personae/writer.md"

    editor_text = editor.read_text(encoding="utf-8").lower()
    for token in ("pacing", "clutter", "zoom", "caption", "ducking", "poster", "card", "slate"):
        assert token in editor_text, f"Expected {token!r} in references/personae/editor.md"


def test_skill_documents_card_mode() -> None:
    text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    for token in (
        '"mode": "card"',
        "ffmpeg",
        "ray.so",
        "logo",
        "xfade",
        "drawtext",
        "libfreetype",
    ):
        assert token in text, f"Expected {token!r} in SKILL.md"


def test_storyboard_schema_exists_and_documents_modes_narration_captions() -> None:
    schema = ROOT / "references" / "storyboard-schema.md"
    assert schema.is_file()
    text = schema.read_text(encoding="utf-8")
    for token in (
        "steps",
        "mode",
        "terminal",
        '"card"',
        "narration",
        "captions",
        "pad_steps",
        "burn_in",
        "max_chars",
        "frame",
        "catppuccin",
        "zoom",
        "highlight",
        "scenes",
        "transition",
        "pip",
        "cadence",
        "music",
        "duck_db",
        "title",
        "subtitle",
        "eyebrow",
        "preset",
        "duration_ms",
        "logo_height",
        "align",
        "title_size",
        "subtitle_size",
        "eyebrow_size",
        "title_color",
        "subtitle_color",
        "eyebrow_color",
        "font",
        "fade_in",
        "fade_out",
        "narrate",
    ):
        assert token in text, f"Expected {token!r} in references/storyboard-schema.md"


def test_storyboard_schema_json_examples_are_valid() -> None:
    from scripts.compositor import resolve_card_config, resolve_frame_config
    from scripts.narration import extract_music
    from scripts.record_demo import _build_storyboard_plan, _parse_pip_config, _resolve_scene_transitions

    text = (ROOT / "references" / "storyboard-schema.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```json\n(.*?)```", text, flags=re.DOTALL)
    assert len(blocks) >= 4, "Expected terminal, narrated, studio polish, and card-framed JSON examples"
    parsed = [json.loads(block) for block in blocks]
    assert any(spec.get("mode") == "terminal" for spec in parsed)
    assert any("narration" in spec for spec in parsed)
    studio_specs = [spec for spec in parsed if "scenes" in spec and "music" in spec and "frame" in spec]
    assert studio_specs, "Expected a multi-scene studio polish JSON example with frame and music"
    card_multi_specs = [
        spec for spec in parsed if sum(1 for s in spec.get("scenes", []) if s.get("mode") == "card") >= 3
    ]
    assert card_multi_specs, (
        "Expected a multi-scene JSON example with intro, chapter slate, and outro card scenes"
    )

    for spec in parsed:
        resolve_frame_config(spec.get("frame"))
        extract_music(spec)
        _build_storyboard_plan(spec, ROOT / ".narration-cache")
        if spec.get("mode") == "card":
            resolve_card_config(spec)
        if "scenes" in spec:
            _resolve_scene_transitions(spec["scenes"])
            for scene in spec["scenes"]:
                if scene.get("mode") == "card":
                    resolve_card_config(scene)
                if isinstance(scene.get("pip"), dict):
                    _parse_pip_config(scene["pip"])


def test_readme_lists_terminal_and_narration_as_implemented() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Planned" not in text
    for token in ("vhs", "fal.ai", "captions", "ray.so", "writer", "editor", "music"):
        assert token in text.lower(), f"Expected {token!r} in README.md"


def test_all_scripts_parse_cleanly() -> None:
    scripts = sorted((ROOT / "scripts").glob("*.py"))
    assert scripts, "Expected Python scripts under scripts/"
    for script in scripts:
        src = script.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(script))
        assert isinstance(tree, ast.Module)


def test_artwork_assets_exist_and_have_valid_headers() -> None:
    logo = ROOT / "assets" / "logo.png"
    banner = ROOT / "assets" / "banner.jpg"
    assert logo.is_file(), "Expected assets/logo.png to exist"
    assert banner.is_file(), "Expected assets/banner.jpg to exist"

    logo_bytes = logo.read_bytes()
    banner_bytes = banner.read_bytes()
    assert len(logo_bytes) > 1024, "Expected non-trivial assets/logo.png"
    assert len(banner_bytes) > 1024, "Expected non-trivial assets/banner.jpg"
    assert logo_bytes.startswith(b"\x89PNG\r\n\x1a\n"), "assets/logo.png must be a valid PNG"
    assert banner_bytes.startswith(b"\xff\xd8\xff"), "assets/banner.jpg must be a valid JPEG"


def test_root_plugin_json_valid_for_antigravity_and_codex() -> None:
    manifest_path = ROOT / "plugin.json"
    assert manifest_path.is_file(), "Expected root plugin.json to exist"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["name"] == "demo-builder"
    assert isinstance(manifest["displayName"], str) and manifest["displayName"].strip()
    assert isinstance(manifest["version"], str) and re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"])
    assert isinstance(manifest["description"], str) and len(manifest["description"]) >= 20
    assert manifest["logo"] == "assets/logo.png"
    assert (ROOT / manifest["logo"]).is_file()

    author = manifest["author"]
    assert isinstance(author, (str, dict))
    if isinstance(author, dict):
        assert isinstance(author.get("name"), str) and author["name"].strip()

    assert isinstance(manifest["homepage"], str) and manifest["homepage"].startswith("https://")
    repo = manifest["repository"]
    if isinstance(repo, dict):
        assert isinstance(repo.get("url"), str) and repo["url"].startswith("https://")
    else:
        assert isinstance(repo, str) and repo.startswith("https://")

    prompts = manifest["suggestedPrompts"]
    assert isinstance(prompts, list) and len(prompts) == 3
    assert all(isinstance(p, str) and p.strip() for p in prompts)

    # Codex plugin fields
    assert manifest["skills"] == "./skills/"
    assert (ROOT / manifest["skills"]).is_dir()
    assert manifest["mcpServers"] == "./mcp_config.json"
    assert (ROOT / manifest["mcpServers"]).is_file()


def test_claude_plugin_and_marketplace_manifests() -> None:
    root_manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))

    claude_plugin_path = ROOT / ".claude-plugin" / "plugin.json"
    assert claude_plugin_path.is_file(), "Expected .claude-plugin/plugin.json to exist"
    claude_plugin = json.loads(claude_plugin_path.read_text(encoding="utf-8"))
    assert claude_plugin["name"] == "demo-builder"
    assert claude_plugin["version"] == root_manifest["version"]
    assert isinstance(claude_plugin["description"], str) and claude_plugin["description"].strip()
    assert claude_plugin["skills"] == "./skills/"
    assert claude_plugin["mcpServers"] == "./mcp_config.json"
    assert (ROOT / claude_plugin["mcpServers"]).is_file()

    marketplace_path = ROOT / ".claude-plugin" / "marketplace.json"
    assert marketplace_path.is_file(), "Expected .claude-plugin/marketplace.json to exist"
    marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
    assert isinstance(marketplace.get("name"), str) and marketplace["name"].strip()
    assert isinstance(marketplace.get("owner"), dict) and marketplace["owner"].get("name")
    plugins = marketplace.get("plugins")
    assert isinstance(plugins, list) and plugins
    entry = next((p for p in plugins if p.get("name") == "demo-builder"), None)
    assert entry is not None, "Expected demo-builder entry in .claude-plugin/marketplace.json"
    assert entry["source"] == "./"
    assert entry["version"] == root_manifest["version"]


def test_mcp_config_uses_shared_mcp_config_json() -> None:
    assert not (ROOT / ".mcp.json").exists(), "Do not create protected root .mcp.json; use mcp_config.json"

    cfg_path = ROOT / "mcp_config.json"
    assert cfg_path.is_file(), "Expected mcp_config.json to exist"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    servers = cfg.get("mcpServers")
    assert isinstance(servers, dict), "Expected mcpServers object in mcp_config.json"
    server = servers.get("demo-builder")
    assert isinstance(server, dict), "Expected demo-builder server in mcp_config.json"
    assert server["command"] == "uvx"
    expected_args = ["--from", "git+https://github.com/gofastercloud/demo-builder", "demo-builder-mcp"]
    assert server["args"] == expected_args

    usage_text = (ROOT / "USAGE.md").read_text(encoding="utf-8")
    assert '"--from", "git+https://github.com/gofastercloud/demo-builder", "demo-builder-mcp"' in usage_text
    assert '"--from", "demo-builder"' not in usage_text


def test_skill_copies_and_bundled_references_are_in_sync() -> None:
    root_skill = ROOT / "SKILL.md"
    bundled_skill = ROOT / "skills" / "demo-builder" / "SKILL.md"
    assert root_skill.is_file()
    assert bundled_skill.is_file(), "Expected skills/demo-builder/SKILL.md to exist"
    assert bundled_skill.read_text(encoding="utf-8") == root_skill.read_text(encoding="utf-8")

    for rel in (
        Path("storyboard-schema.md"),
        Path("personae") / "writer.md",
        Path("personae") / "editor.md",
    ):
        root_ref = ROOT / "references" / rel
        bundled_ref = ROOT / "skills" / "demo-builder" / "references" / rel
        assert bundled_ref.is_file(), f"Expected {bundled_ref} to exist"
        assert bundled_ref.read_text(encoding="utf-8") == root_ref.read_text(encoding="utf-8")


def test_skill_is_vendor_agnostic_and_leads_with_mcp_tools() -> None:
    for skill_path in (ROOT / "SKILL.md", ROOT / "skills" / "demo-builder" / "SKILL.md"):
        text = skill_path.read_text(encoding="utf-8")
        for token in (
            "check_prerequisites",
            "validate_storyboard",
            "list_presets",
            "plan_media",
            "render_demo",
            "mcp_config.json",
            "demo-builder",
            "scripts/record_demo.py",
            "uvx --from git+https://github.com/gofastercloud/demo-builder demo-builder-mcp",
            "uvx --from . demo-builder-mcp",
            "Claude Code",
            "Codex",
            "Antigravity",
            "optional",
            ".wav",
            ".mp3",
            "silent",
        ):
            assert token in text, f"Expected {token!r} in {skill_path}"
        assert ".mcp.json" not in text, f"Unexpected protected .mcp.json reference in {skill_path}"
        assert "uvx --from demo-builder" not in text, f"Stale PyPI --from demo-builder in {skill_path}"

        # MCP tools should be introduced before the CLI fallback section
        mcp_pos = text.index("check_prerequisites")
        cli_pos = text.index("scripts/record_demo.py")
        assert mcp_pos < cli_pos, f"Expected MCP tools before CLI fallback in {skill_path}"
