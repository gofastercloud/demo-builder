![demo-builder banner](assets/banner.jpg)

<img src="assets/logo.png" alt="demo-builder mascot" width="108" align="right" />

# demo-builder

**Turn declarative JSON storyboards into studio-polished browser, terminal, and title-card product demo videos — locally, deterministically, and without cloud lock-in.**

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-cba6f7?style=flat-square&logo=python&logoColor=11111b)](pyproject.toml)
[![Zero Runtime Deps](https://img.shields.io/badge/runtime%20deps-0%20(stdlib)-94e2d5?style=flat-square)](pyproject.toml)
[![MIT Licence](https://img.shields.io/badge/licence-MIT-fab387?style=flat-square)](LICENSE)
[![Live Docs](https://img.shields.io/badge/docs-demo--builder.davebarton.cc-89b4fa?style=flat-square)](https://demo-builder.davebarton.cc)

`demo-builder` is a vendor-agnostic **Agent Skill**, zero-dependency **stdio MCP server** (`demo-builder-mcp`), and **CLI** (`demo-builder`) for **Claude Code**, **Antigravity**, **Codex**, and local/CI terminals. Every render outputs web-optimised `MP4` (H.264), `WebM` (VP9), a crisp poster `PNG`, and synced `.vtt`/`.srt` caption sidecars.

> [!NOTE]
> **`fal.ai` OAuth MCP is strictly optional.** Silent demos require zero audio setup, and bring-your-own local `.wav`, `.mp3`, `.m4a`, or `.ogg` clips work offline at the SHA-256 cache paths with **zero cloud accounts and zero API keys**.

---

## Quick Install

Pick your runtime, then run `demo-builder doctor` to verify `ffmpeg`, `ffprobe`, `vhs`, and Playwright Chromium.

| Runtime | Install Command | Notes |
|---|---|---|
| **Claude Code** | `claude plugin add https://github.com/gofastercloud/demo-builder` | Installs the skill and `demo-builder-mcp` via [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json) |
| **Antigravity** | `git clone https://github.com/gofastercloud/demo-builder.git ~/.gemini/config/skills/demo-builder` | Registers the Agent Skill; wire [`mcp_config.json`](mcp_config.json) for MCP tools |
| **Codex** | `git clone https://github.com/gofastercloud/demo-builder.git ~/.codex/skills/demo-builder` | Add MCP with `codex mcp add demo-builder -- uvx --from git+https://github.com/gofastercloud/demo-builder demo-builder-mcp` |
| **Standalone CLI (`uvx`)** | `uvx --from git+https://github.com/gofastercloud/demo-builder demo-builder doctor` | Zero-install CLI via [`uv`](https://docs.astral.sh/uv/); record immediately with `demo-builder record` |

---

## Features

| Capability | Engine & Highlights |
|---|---|
| **Browser** | Playwright Chromium with smooth Bezier animated cursor, click ripples, deterministic step pacing, and live or static HTTP targets ([`src/demo_builder/record_demo.py`](src/demo_builder/record_demo.py)) |
| **Terminal (`vhs`)** | Charmbracelet `vhs` compiler with Catppuccin Mocha defaults, `--keep-tape` export, `hide`/`show` preamble, and four typing cadences (`smooth`, `brisk`, `human`, `typewriter`) ([`src/demo_builder/vhs_compiler.py`](src/demo_builder/vhs_compiler.py)) |
| **Pure-`ffmpeg` Cards** | Intro, chapter-slate, and outro cards (`"mode": "card"`) over `ray.so` gradient presets (`catppuccin`, `midnight`, `sunset`, `aurora`, `none`) with optional logo PNG and full-bleed `xfade` alignment ([`src/demo_builder/compositor.py`](src/demo_builder/compositor.py)) |
| **Studio Compositor** | Default `ray.so`-style gradient frames (`--no-frame` to disable), synced `zoom` and `spotlight`/`callout` `highlight` beats, multi-scene `xfade` transitions, and rounded Picture-in-Picture (`pip`) overlays ([`src/demo_builder/compositor.py`](src/demo_builder/compositor.py)) |
| **Optional Audio & Captions** | Silent out of the box, BYO `.wav`/`.mp3` clips, or optional `fal.ai` OAuth MCP TTS voiceover & sidechain-ducked background music; SHA-256 clip caching, step padding, `.vtt`/`.srt` sidecars, and `--burn-captions` ([`src/demo_builder/narration.py`](src/demo_builder/narration.py), [`src/demo_builder/captions.py`](src/demo_builder/captions.py)) |

### Two-Pass Writer → Editor Creative Workflow

`demo-builder` pairs deterministic rendering with a structured creative review loop:

1. **Writer pass** ([`references/personae/writer.md`](references/personae/writer.md) / MCP prompt `writer-pass`): turns a product brief into a hook → build → payoff storyboard JSON.
2. **Editor pass** ([`references/personae/editor.md`](references/personae/editor.md) / MCP prompt `editor-pass`): audits pacing bloat, visual clutter, zoom framing, caption wrapping, and music ducking before final render.

---

## Documentation & Next Steps

- **[USAGE.md](USAGE.md)** — Copy-pasteable cookbooks (browser cursor/zoom/highlight, terminal `vhs` cadences, pure-`ffmpeg` cards & multi-scene `xfade` + PiP, silent vs BYO vs `fal.ai` audio) plus the full `demo-builder` CLI and `demo-builder-mcp` reference.
- **[references/storyboard-schema.md](references/storyboard-schema.md)** — Complete storyboard JSON field reference.
- **[CONTRIBUTING.md](CONTRIBUTING.md)** — Local `uv sync` dev setup, `make verify`, test suite layout, adding frame presets or compositor effects, and testing the plugin locally across Claude Code, Antigravity, and Codex.
- **[Live Showcase](https://demo-builder.davebarton.cc)** — Interactive showcase, storyboard inspector, and install switcher.

---

MIT licenced — see [LICENSE](LICENSE).
