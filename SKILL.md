---
name: demo-builder
description: Record polished, deterministic browser, terminal, and title-card product demo videos from declarative JSON storyboards using Playwright, vhs, ffmpeg, and optional narration/music, producing web-optimised MP4, WebM, poster PNG, and caption assets for landing pages, docs, and release notes. Use when the user asks to record a UI or terminal demo video, capture animated feature walkthroughs, or build video showcases for a website or README.
---

# Product Demo Recorder

A vendor-agnostic plugin and Agent Skill — works identically in **Claude Code**, **Codex**, **Antigravity**, and as a **standalone CLI**.

Turns a declarative JSON storyboard into crisp, studio-polished product demo videos (`<name>.mp4`, `<name>.webm`, and `<name>.png` poster, plus synced `<name>.vtt` and `<name>.srt` captions when narrated) using headless Chromium (Playwright), Charmbracelet `vhs`, and `ffmpeg`. Silent demos and bring-your-own (BYO) `.wav`/`.mp3` audio clips work first-class with zero API keys or cloud accounts; `fal.ai` OAuth MCP narration and background music are strictly optional.

- **Browser mode (`"mode": "browser"`, default):** runs deterministically against a live URL (local dev server or static file server) and injects a smooth animated cursor with click ripples so viewers can follow every interaction.
- **Terminal mode (`"mode": "terminal"`):** compiles the storyboard into a Charmbracelet `vhs` `.tape` script (defaulting to the Catppuccin Mocha theme with realistic typing cadences: `smooth`, `brisk`, `human`, `typewriter`) and renders a crisp terminal recording without Playwright.
- **Card mode (`"mode": "card"`):** renders pure-`ffmpeg` intro, outro, and chapter-slate cards over `ray.so`-style gradient presets (`catppuccin`, `midnight`, `sunset`, `aurora`, or `none`) with an optional logo PNG, multi-line typography, and seamless `xfade` transitions into and out of live footage.
- **Studio polish (`ffmpeg` compositor):** applies `ray.so`-style gradient presentation framing by default (`catppuccin`, `midnight`, `sunset`, `aurora`, or disabled via `--no-frame`), synced camera zooms and spotlight/callout highlights, and multi-scene `xfade` transitions with Picture-in-Picture (`pip`) overlays.
- **Narration, music & captions (optional):** works silent out of the box, accepts local BYO `.wav`/`.mp3`/`.m4a`/`.ogg` clips at the SHA-256 cache paths, or synthesises timed TTS voiceover cues and instrumental background music via the optional `fal.ai` OAuth MCP server (zero API keys). Automatically pads steps to match clip durations, ducks music beneath speech, emits synced WebVTT/SRT sidecars, and optionally burns captions into the video.

## MCP Tools (Primary Workflow)

When the `demo-builder` MCP server is connected (configured via `mcp_config.json` using `uvx --from git+https://github.com/gofastercloud/demo-builder demo-builder-mcp`), prefer these tools directly:

1. **`check_prerequisites`** — Inspect local `ffmpeg` (including `drawtext`/`libfreetype`), `ffprobe`, `vhs`, and Playwright Chromium availability with OS-specific install hints. Marks `fal.ai` MCP as optional.
2. **`list_presets`** — Return available `ray.so`-style frame presets, `xfade` scene transitions, PiP corners, terminal typing cadences, narration defaults, and title-card defaults.
3. **`validate_storyboard`** — Validate an inline `storyboard` JSON object or `storyboard_path` offline before running any recorder.
4. **`plan_media`** — Emit the deterministic SHA-256 media synthesis manifest for optional narration cues and background music. Works with both local BYO `.wav`/`.mp3` files and the optional `fal.ai` OAuth MCP server.
5. **`render_demo`** — Record, composite, mux audio/captions, and render `<name>.mp4`, `<name>.webm`, `<name>.png`, and `.vtt`/`.srt` sidecars. Supports `include_poster_image: true` for immediate visual inspection.

> **Local MCP development:** When developing from a local checkout instead of a published package, point your client's MCP server command to `uvx --from . demo-builder-mcp`.

## Prerequisites

- `ffmpeg` (and `ffprobe`) on `PATH` — text-bearing `"mode": "card"` scenes require `ffmpeg` built with `drawtext`/`libfreetype` (on macOS: `brew install ffmpeg-full`; logo-only cards work without `drawtext`)
- **Browser mode:** `uv` (runs Playwright in an ephemeral environment with `uv run --with playwright` — no repo dependencies needed) and Playwright Chromium installed once (`uv run --with playwright playwright install chromium`)
- **Terminal mode:** Charmbracelet `vhs` on `PATH` (e.g. `brew install vhs`) — Playwright is not required
- **Card mode:** pure `ffmpeg` — neither Playwright nor `vhs` is required
- **Narration & music (optional):** zero cloud accounts needed for silent demos or local BYO `.wav`/`.mp3` clips; optionally connect the `fal.ai` OAuth MCP server in your agent client for AI voiceover and music synthesis (no `FAL_KEY` or API keys required)

## Creative & Production Workflow (2-Pass)

Follow this four-stage pipeline when producing a demo from a product feature or user brief:

1. **Writer pass ([references/personae/writer.md](./references/personae/writer.md)):** Adopt the Writer persona to draft a tight, story-driven storyboard JSON with hook/build/payoff pacing, optional narration cues, `frame` preset, `zoom`/`highlight` beats, `scenes`/`pip` structure, terminal `cadence`, and an optional instrumental `music` prompt.
2. **Editor pass ([references/personae/editor.md](./references/personae/editor.md)):** Adopt the Editor persona to audit the draft JSON for pacing bloat, visual clutter, zoom framing, caption line wrapping, and audio ducking balance, then validate via `validate_storyboard` (or `demo-builder validate`).
3. **Optional media planning & synthesis (`plan_media` / `--plan-media`):** Skip this step for silent demos. For narrated or music-backed demos, call `plan_media` (or `demo-builder plan-media` / `--plan-media`) to get the SHA-256 manifest. For each entry with `"cached": false`, either drop a local BYO `.wav`/`.mp3` clip at `target_path` or synthesise it with the optional `fal.ai` OAuth MCP TTS/music tool.
4. **Render & post-draft review (`render_demo` / `demo-builder record`):** Render the video, inspect the `<name>.png` poster, captions, and file sizes (aim for `< 3–5 MB` per MP4), and run a quick Editor pass if anything needs tightening.

## CLI Fallback (`demo-builder` / `scripts/record_demo.py`)

When MCP tools are unavailable — or when running from a terminal or CI — use the installed `demo-builder` CLI or the legacy `scripts/record_demo.py` entrypoint (resolved relative to the repository root or legacy skill symlink).

### Package CLI (`demo-builder`)

```bash
demo-builder doctor
demo-builder presets
demo-builder validate <storyboard.json>
demo-builder plan-media <storyboard.json> --out-dir <output-folder>
demo-builder record <storyboard.json> --out-dir <output-folder>
```

### Legacy Script Fallback (`scripts/record_demo.py`)

Browser demo:

```bash
uv run --with playwright python3 <this-skill-dir>/scripts/record_demo.py \
  <storyboard.json> \
  --out-dir <output-folder>
```

Terminal demo (`vhs` mode, no Playwright needed):

```bash
python3 <this-skill-dir>/scripts/record_demo.py \
  <storyboard.json> \
  --out-dir <output-folder> \
  --keep-tape
```

### CLI Options

- `--name <stem>`: override output filename stem (defaults to storyboard `name` or filename stem)
- `--width <px>` / `--height <px>`: viewport or terminal size (default `1280x720`)
- `--fps <n>`: output framerate (default `30`)
- `--crf <n>`: H.264 quality factor (default `22`, lower is sharper/larger)
- `--no-webm`: skip VP9 WebM transcode (faster when only MP4 is needed)
- `--no-frame`: disable the default `ray.so`-style gradient presentation frame
- `--poster-time <sec>`: timestamp for poster PNG capture (default `1.5` or storyboard `poster_time`)
- `--headed`: run visible browser window for debugging (browser mode)
- `--keep-tape`: save the generated `vhs` `.tape` file into `--out-dir` (terminal mode)
- `--plan-media` (alias `--plan-narration`): print the SHA-256 cached narration and music synthesis manifest as JSON and exit without recording
- `--narration-dir <dir>`: directory for cached narration and music audio clips (default `<out-dir>/.narration-cache`)
- `--burn-captions`: burn synced captions into the output MP4/WebM using `ffmpeg`'s `subtitles` filter

## Optional Audio Workflow (BYO Clips or `fal.ai` OAuth MCP)

Silent demos require no audio setup at all. When a storyboard includes inline `step.narrate` cues, `narration.cues`, or a top-level `music` track, use this two-step workflow so clips are cached by SHA-256 hash:

1. **Plan media assets:** call the `plan_media` MCP tool, or run:

```bash
python3 <this-skill-dir>/scripts/record_demo.py \
  <storyboard.json> \
  --out-dir <output-folder> \
  --plan-media
```

2. **Supply missing clips (zero API keys):** inspect the JSON manifest:
   - **Bring-your-own audio (offline, zero accounts):** place any local `.wav`, `.mp3`, `.m4a`, or `.ogg` recording at each entry's `target_path` (matching the stem or extension).
   - **Optional `fal.ai` OAuth MCP synthesis:** for each entry in `cues` with `"cached": false`, call the `fal.ai` OAuth MCP TTS tool using `model`, `voice`, `speed`, and `text`, and save the audio to `target_path`. If `music` is non-null and `"cached": false`, call the `fal.ai` OAuth MCP music generation tool using `model`, `prompt`, and `duration_sec`, and save the track to `music.target_path`.
   - Cached entries are automatically skipped on subsequent runs.
3. **Record, composite, mux, and caption:** call `render_demo` (or re-run `demo-builder record` / `record_demo.py`, adding `--burn-captions` for burned-in subtitles or `--no-frame` for raw unframed video). The recorder probes clip durations, pads steps so speech never overlaps, ducks background music beneath narration, muxes audio into `<name>.mp4` and `<name>.webm`, and writes synced `<name>.vtt` and `<name>.srt` sidecars.

## Target Preparation & Embedding

- **Browser demos of static HTML:** start a local HTTP server (e.g. `python3 -m http.server 8765 --directory <dir>`) rather than `file://` URLs so fonts, WebGL textures, and relative assets behave identically to production.
- **Embed cleanly in HTML:**

Silent autoplay loop:

```html
<video autoplay loop muted playsinline poster="assets/demos/hero.png">
  <source src="assets/demos/hero.webm" type="video/webm">
  <source src="assets/demos/hero.mp4" type="video/mp4">
</video>
```

Narrated demo with synced WebVTT captions:

```html
<video controls playsinline poster="assets/demos/cli-demo.png">
  <source src="assets/demos/cli-demo.webm" type="video/webm">
  <source src="assets/demos/cli-demo.mp4" type="video/mp4">
  <track kind="captions" src="assets/demos/cli-demo.vtt" srclang="en" label="English" default>
</video>
```

## References

- [references/personae/writer.md](./references/personae/writer.md): Writer persona for turning product briefs into story-driven storyboard JSON.
- [references/personae/editor.md](./references/personae/editor.md): Editor persona for reviewing storyboard JSON, posters, frames, and captions before final render.
- [references/storyboard-schema.md](./references/storyboard-schema.md): full storyboard JSON schema for browser/terminal/card modes, `frame` presets, `zoom`/`highlight` effects, multi-scene `scenes`/`transition`/`pip`, terminal `cadence`, `narration`, `music`, `captions`, and working examples.
