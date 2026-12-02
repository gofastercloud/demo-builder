# Contributing to `demo-builder`

Thanks for helping improve `demo-builder`. This guide covers local development, test organisation, extending the `ffmpeg` compositor, and testing the plugin locally across **Claude Code**, **Antigravity**, and **Codex**.

---

## Local Development Setup

Requires **Python 3.12+** and [`uv`](https://docs.astral.sh/uv/). Runtime code has **zero third-party dependencies** (only the Python standard library); `pytest` and `ruff` live in the `dev` dependency group, and `playwright` is an optional extra (`browser`).

```bash
git clone https://github.com/gofastercloud/demo-builder.git
cd demo-builder
uv sync
```

Verify your environment and external binaries (`ffmpeg` with `drawtext`/`libfreetype`, `ffprobe`, optional `vhs`, optional Playwright Chromium):

```bash
uv run demo-builder doctor
```

---

## Running Checks (`make verify`)

Run the full lint, format, and test suite before opening a pull request:

```bash
make verify
```

`Makefile` targets:

| Target | Command | Purpose |
|---|---|---|
| `make verify` | `uv run ruff format --check .`, `uv run ruff check .`, `uv run pytest -q` | Gate run before every PR |
| `make fmt` | `uv run ruff format .`, `uv run ruff check --fix .` | Auto-format and fix lint issues |
| `make test` | `uv run pytest -q` | Run the unit and pipeline test suite |

---

## Codebase & Test Layout

All runtime logic lives under `src/demo_builder/`, while `scripts/` holds backwards-compatible forwarding shims for legacy skill invocations.

```text
src/demo_builder/
├── cli.py           # Top-level CLI (doctor, validate, presets, plan-media, record)
├── compositor.py    # ray.so frames, zoom/highlight, xfade, PiP, pure-ffmpeg cards
├── captions.py      # WebVTT (.vtt) and SubRip (.srt) cue wrapping and rendering
├── doctor.py        # External binary and optional MCP prerequisite checks
├── mcp_server.py    # Zero-dependency JSON-RPC 2.0 stdio MCP server
├── narration.py     # SHA-256 cue/music manifests and timeline placement
├── record_demo.py   # Playwright browser runner, muxing, and orchestration
└── vhs_compiler.py  # Charmbracelet vhs .tape compiler and typing cadences
```

Tests under [`tests/`](tests/) map directly to each subsystem and contract:

| Test file | Coverage |
|---|---|
| [`tests/test_doctor_and_cli.py`](tests/test_doctor_and_cli.py) | `demo-builder doctor`, `validate`, `presets`, `plan-media`, `record` dispatch |
| [`tests/test_mcp_server.py`](tests/test_mcp_server.py) | `demo-builder-mcp` JSON-RPC tools, resources, prompts, and progress notifications |
| [`tests/test_compositor_frame.py`](tests/test_compositor_frame.py) | `ray.so` gradient framing, `FrameConfig`, padding, rounded corners, window bar |
| [`tests/test_compositor_effects.py`](tests/test_compositor_effects.py) | `build_zoom_filter`, `build_highlight_filter`, easing, and region clamping |
| [`tests/test_compositor_scenes.py`](tests/test_compositor_scenes.py) | Multi-scene `xfade` transitions and Picture-in-Picture (`pip`) overlays |
| [`tests/test_compositor_card.py`](tests/test_compositor_card.py) | `CardConfig`, `resolve_card_config`, and `build_card_filter` |
| [`tests/test_card_pipeline.py`](tests/test_card_pipeline.py) | End-to-end card rendering, alignment, and full-bleed multi-scene `xfade` sizing |
| [`tests/test_vhs.py`](tests/test_vhs.py) & [`tests/test_vhs_cadence.py`](tests/test_vhs_cadence.py) | `vhs` `.tape` compilation and typing cadence profiles |
| [`tests/test_narration.py`](tests/test_narration.py) & [`tests/test_narration_pipeline.py`](tests/test_narration_pipeline.py) | SHA-256 caching, step padding, and timeline sync |
| [`tests/test_music_ducking.py`](tests/test_music_ducking.py) | Background music looping, fade-in/out, and `sidechaincompress` ducking |
| [`tests/test_captions.py`](tests/test_captions.py) | Caption wrapping, `.vtt`/`.srt` generation, and `--burn-captions` |
| [`tests/test_wow_pipeline.py`](tests/test_wow_pipeline.py) | Integrated multi-feature rendering pipeline tests |
| [`tests/test_skill.py`](tests/test_skill.py) | Plugin manifests, `SKILL.md` / `skills/` sync, artwork, and schema examples |
| [`tests/test_docs_site.py`](tests/test_docs_site.py) & [`tests/test_docs_oss.py`](tests/test_docs_oss.py) | Showcase site assets/HTML/storyboard and OSS docs/link/spelling checks |

> [!IMPORTANT]
> [`tests/test_skill.py`](tests/test_skill.py) enforces that [`SKILL.md`](SKILL.md) and [`skills/demo-builder/SKILL.md`](skills/demo-builder/SKILL.md) — as well as [`references/`](references/) and [`skills/demo-builder/references/`](skills/demo-builder/references/) — stay byte-for-byte identical. Whenever you edit skill instructions or reference docs, update both copies.

---

## Adding Frame Presets or Compositor Effects

### Adding a New `ray.so` Frame Preset

1. Add the RGB gradient stop pair `(top_left_rgb, bottom_right_rgb)` to `FRAME_PRESETS` in [`src/demo_builder/compositor.py`](src/demo_builder/compositor.py). Both `FrameConfig` framing and `"mode": "card"` backgrounds read from `FRAME_PRESETS`, and [`src/demo_builder/cli.py`](src/demo_builder/cli.py) (`_build_presets_payload`) exposes it automatically to `demo-builder presets` and `list_presets`.
2. Document the new preset in [`references/storyboard-schema.md`](references/storyboard-schema.md) (and [`skills/demo-builder/references/storyboard-schema.md`](skills/demo-builder/references/storyboard-schema.md)).
3. Add unit tests in [`tests/test_compositor_frame.py`](tests/test_compositor_frame.py) and [`tests/test_compositor_card.py`](tests/test_compositor_card.py), then run `make verify`.

### Adding a Compositor Effect

1. Define a frozen dataclass configuration and deterministic filtergraph builder in [`src/demo_builder/compositor.py`](src/demo_builder/compositor.py) (following the pattern of `ZoomEvent` / `build_zoom_filter`, `HighlightEvent` / `build_highlight_filter`, `PipConfig` / `build_pip_filter`, or `CardConfig` / `build_card_filter`). Keep filter expressions pure, finite-checked, and `yuv420p`-even-dimension safe.
2. Wire extraction and timeline scheduling into [`src/demo_builder/record_demo.py`](src/demo_builder/record_demo.py), and validate any new storyboard keys offline in `_validate_storyboard_spec` inside [`src/demo_builder/cli.py`](src/demo_builder/cli.py).
3. If the effect exposes new preset enums or defaults, include them in `cli._build_presets_payload()` (which also feeds the `list_presets` MCP tool in [`src/demo_builder/mcp_server.py`](src/demo_builder/mcp_server.py)).
4. Add unit tests under `tests/test_compositor_effects.py` (or `tests/test_compositor_scenes.py`), update [`references/storyboard-schema.md`](references/storyboard-schema.md) (and its copy in `skills/demo-builder/references/`), and run `make verify`.

---

## Testing the Plugin Locally Across Agent Runtimes

Before releasing, validate the local checkout across all supported plugin/MCP hosts:

### 1. Smoke-test the stdio MCP server directly

```bash
uvx --from . demo-builder-mcp
```

Or run `uv run demo-builder doctor --json` and `uv run demo-builder presets --json` to confirm entrypoints resolve from the local checkout.

### 2. Claude Code

Verify the marketplace and plugin manifests ([`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json), and [`mcp_config.json`](mcp_config.json)), and install from your local directory:

```bash
claude plugin add /path/to/demo-builder
```

For local MCP testing without waiting for a PyPI release, point your local MCP entry to:

```bash
uvx --from . demo-builder-mcp
```

### 3. Antigravity

Symlink your local checkout into the Antigravity skills directory so edits reflect immediately, and register the local MCP command from [`plugin.json`](plugin.json) / [`mcp_config.json`](mcp_config.json):

```bash
ln -s /path/to/demo-builder ~/.gemini/config/skills/demo-builder
```

Configure the `demo-builder` MCP server to run `uvx --from /path/to/demo-builder demo-builder-mcp` (or `uvx --from . demo-builder-mcp` when launched from the repo root), then ask Antigravity to run `check_prerequisites` and `list_presets`.

### 4. Codex

Symlink the skill directory and register the local stdio MCP server:

```bash
ln -s /path/to/demo-builder ~/.codex/skills/demo-builder
codex mcp add demo-builder -- uvx --from /path/to/demo-builder demo-builder-mcp
```

Start a fresh Codex session and verify that `demo-builder` appears in the skill list and `check_prerequisites` / `validate_storyboard` respond cleanly.
