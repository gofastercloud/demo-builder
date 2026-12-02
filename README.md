![demo-builder banner](assets/banner.jpg)

<img src="assets/logo.png" alt="demo-builder mascot" width="108" align="right" />

# demo-builder

Record browser walkthroughs, terminal sessions, and title cards from declarative JSON storyboards. Everything renders locally with deterministic timing and no cloud accounts required.

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-cba6f7?style=flat-square&logo=python&logoColor=11111b)](pyproject.toml)
[![Zero Runtime Deps](https://img.shields.io/badge/runtime%20deps-0%20(stdlib)-94e2d5?style=flat-square)](pyproject.toml)
[![MIT Licence](https://img.shields.io/badge/licence-MIT-fab387?style=flat-square)](LICENSE)
[![Live Docs](https://img.shields.io/badge/docs-demo--builder.davebarton.cc-89b4fa?style=flat-square)](https://demo-builder.davebarton.cc)

`demo-builder` ships as an Agent Skill, a zero-dependency stdio MCP server (`demo-builder-mcp`), and a CLI (`demo-builder`) for Claude Code, Antigravity, Codex, and local or CI shells. Each render produces web-optimised `MP4` (H.264), `WebM` (VP9), a poster `PNG`, and synced `.vtt`/`.srt` caption files.

> [!NOTE]
> `fal.ai` OAuth MCP is optional. Silent demos need no audio setup, and local `.wav`, `.mp3`, `.m4a`, or `.ogg` clips work offline at the SHA-256 cache paths with zero cloud accounts and zero API keys.

## Quick install

Choose your runtime, then run `demo-builder doctor` to check `ffmpeg`, `ffprobe`, `vhs`, and Playwright Chromium.

| Runtime | Install command | Notes |
|---|---|---|
| Claude Code | `claude plugin add https://github.com/gofastercloud/demo-builder` | Installs the skill and `demo-builder-mcp` via [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json) |
| Antigravity | `git clone https://github.com/gofastercloud/demo-builder.git ~/.gemini/config/skills/demo-builder` | Registers the Agent Skill; wire [`mcp_config.json`](mcp_config.json) for MCP tools |
| Codex | `git clone https://github.com/gofastercloud/demo-builder.git ~/.codex/skills/demo-builder` | Add MCP with `codex mcp add demo-builder -- uvx --from git+https://github.com/gofastercloud/demo-builder demo-builder-mcp` |
| Standalone CLI (`uvx`) | `uvx --from git+https://github.com/gofastercloud/demo-builder demo-builder doctor` | Runs via [`uv`](https://docs.astral.sh/uv/) without a global install; record with `demo-builder record` |

## Features

| Capability | Details |
|---|---|
| Browser | Playwright Chromium with Bezier animated cursor, click ripples, deterministic step pacing, and live or static HTTP targets ([`src/demo_builder/record_demo.py`](src/demo_builder/record_demo.py)) |
| Terminal (`vhs`) | Charmbracelet `vhs` compiler with Catppuccin Mocha defaults, `--keep-tape` export, `hide`/`show` preamble, and four typing cadences (`smooth`, `brisk`, `human`, `typewriter`) ([`src/demo_builder/vhs_compiler.py`](src/demo_builder/vhs_compiler.py)) |
| Pure-`ffmpeg` cards | Intro, chapter, and outro cards (`"mode": "card"`) over `ray.so` gradient presets (`catppuccin`, `midnight`, `sunset`, `aurora`, `none`) with optional logo PNG and full-bleed `xfade` alignment ([`src/demo_builder/compositor.py`](src/demo_builder/compositor.py)) |
| Compositor | Default `ray.so`-style gradient frames (`--no-frame` to disable), synced `zoom` and `spotlight`/`callout` `highlight` beats, multi-scene `xfade` transitions, and rounded Picture-in-Picture (`pip`) overlays ([`src/demo_builder/compositor.py`](src/demo_builder/compositor.py)) |
| Optional audio and captions | Silent by default, local `.wav`/`.mp3` clips, or optional `fal.ai` OAuth MCP TTS voiceover and sidechain-ducked background music; SHA-256 clip caching, step padding, `.vtt`/`.srt` sidecars, and `--burn-captions` ([`src/demo_builder/narration.py`](src/demo_builder/narration.py), [`src/demo_builder/captions.py`](src/demo_builder/captions.py)) |

### Writer and editor passes

You can split storyboard authoring into two passes using the bundled personae:

1. The writer pass ([`references/personae/writer.md`](references/personae/writer.md), MCP prompt `writer-pass`) turns a product brief into a structured storyboard JSON with a hook, build, and payoff.
2. The editor pass ([`references/personae/editor.md`](references/personae/editor.md), MCP prompt `editor-pass`) trims pacing bloat and checks visual clutter, zoom framing, caption wrapping, and music ducking before the final render.

## Documentation

- [USAGE.md](USAGE.md): cookbooks for browser cursor, zoom, and highlight, terminal `vhs` cadences, pure-`ffmpeg` cards with multi-scene `xfade` and PiP, audio options (silent, local clips, or `fal.ai`), plus the `demo-builder` CLI and `demo-builder-mcp` reference.
- [references/storyboard-schema.md](references/storyboard-schema.md): full storyboard JSON field reference.
- [CONTRIBUTING.md](CONTRIBUTING.md): local `uv sync` setup, `make verify`, test suite layout, adding frame presets or compositor effects, and testing the plugin across Claude Code, Antigravity, and Codex.
- [Project site](https://demo-builder.davebarton.cc): rendered demo video, storyboard inspector, and install switcher.

Released under the MIT licence. See [LICENSE](LICENSE).
