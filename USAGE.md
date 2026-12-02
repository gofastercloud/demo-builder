# Usage & Cookbooks

Copy-pasteable recipes for `demo-builder` storyboards, audio workflows, the `demo-builder` CLI, and the `demo-builder-mcp` stdio server. For the full field-by-field specification, see [references/storyboard-schema.md](references/storyboard-schema.md).

First check that local tools are ready:

```bash
demo-builder doctor
```

---

## Cookbook 1: Browser Walkthrough with Animated Cursor, Zoom & Highlight

Browser mode (`"mode": "browser"`, the default) drives Playwright Chromium deterministically against a live URL, injects a smooth Bezier animated cursor with click ripples, and composites synced `zoom` and `highlight` beats inside a `ray.so`-style frame (`catppuccin` by default).

> [!TIP]
> Serve static HTML over a local HTTP server (for example `python3 -m http.server 8765 --directory ./dist`) instead of `file://` URLs so fonts, relative assets, and WebGL behave identically to production.

Save as `browser-walkthrough.json`:

```json
{
  "name": "browser-walkthrough",
  "mode": "browser",
  "width": 1280,
  "height": 720,
  "poster_time": 2.4,
  "frame": {
    "preset": "catppuccin",
    "window_bar": true
  },
  "steps": [
    {
      "action": "goto",
      "url": "http://127.0.0.1:8765/",
      "wait_until": "networkidle",
      "after_ms": 600
    },
    {
      "action": "move",
      "selector": "#search-input",
      "steps": 18
    },
    {
      "action": "type",
      "selector": "#search-input",
      "text": "catppuccin",
      "delay": 55,
      "highlight": {
        "style": "callout",
        "color": "#94e2d5",
        "border_width": 3,
        "duration_ms": 1400
      }
    },
    {
      "action": "click",
      "selector": "#run-btn",
      "steps": 16,
      "after_ms": 1400,
      "zoom": {
        "selector": "#results-panel",
        "scale": 1.45,
        "ease_ms": 350,
        "duration_ms": 1800
      },
      "highlight": {
        "selector": "#results-panel",
        "style": "spotlight",
        "dim_opacity": 0.45,
        "duration_ms": 1800
      }
    }
  ]
}
```

Validate and render:

```bash
demo-builder validate browser-walkthrough.json
demo-builder record browser-walkthrough.json --out-dir ./out
```

This writes `./out/browser-walkthrough.mp4`, `./out/browser-walkthrough.webm`, and `./out/browser-walkthrough.png`.

---

## Cookbook 2: Terminal `vhs` Recording with Typing Cadences

Terminal mode (`"mode": "terminal"`) compiles your storyboard into a Charmbracelet `vhs` `.tape` script — no Playwright required. Use `hide`/`show` to run off-camera setup, `wait` with a regex `pattern` instead of arbitrary sleeps, and `cadence` for realistic typing rhythm:

| Cadence | Base speed | Behaviour |
|---|---|---|
| `smooth` | `35ms` | Crisp uniform typing with `90ms` breath pauses after shell operators (`&&`, `\|\|`, `\|`, `;`) |
| `brisk` | `22ms` | Fast, punchy typing for short CLI clips |
| `human` | `45ms` | Variable per-token speed (`30–65ms`) with micro-pauses after operators and punctuation |
| `typewriter` | `55ms` | Deliberate, slower cadence for emphasised commands |

Save as `terminal-demo.json`:

```json
{
  "name": "terminal-demo",
  "mode": "terminal",
  "poster_time": 2.2,
  "frame": {
    "preset": "midnight",
    "padding": 48,
    "radius": 16,
    "shadow": true
  },
  "terminal": {
    "theme": "Catppuccin Mocha",
    "font_size": 18,
    "window_bar": "Colorful",
    "cadence": "human",
    "shell": "zsh"
  },
  "steps": [
    { "action": "hide" },
    { "action": "type", "text": "export PS1='$ '", "enter": true },
    { "action": "ctrl", "key": "l" },
    { "action": "show" },
    { "action": "pause", "ms": 500 },
    {
      "action": "type",
      "text": "demo-builder doctor && demo-builder presets",
      "cadence": "smooth",
      "enter": true
    },
    { "action": "wait", "pattern": "Terminal typing cadences", "timeout": "10s" },
    { "action": "pause", "ms": 1400 }
  ]
}
```

Render and keep the generated `.tape` file alongside the video:

```bash
demo-builder record terminal-demo.json --out-dir ./out --keep-tape
```

> [!TIP]
> Leave `frame.window_bar` at its default (`false`) when `terminal.window_bar` is `"Colorful"` so the frame does not add a second title bar.

---

## Cookbook 3: Pure-`ffmpeg` Title Cards & Multi-Scene `xfade` + PiP

Use `"mode": "card"` for pure-`ffmpeg` intro, chapter-slate, and outro cards (no browser or `vhs` required), and use `"scenes"` to stitch cards, terminal sessions, and browser walkthroughs with `xfade` transitions (`fade`, `wipeleft`, `wiperight`, `slideleft`, `slideright`, `smoothleft`, `smoothright`, `dissolve`, `zoomin`) and rounded Picture-in-Picture (`pip`) overlays.

> [!NOTE]
> Text-bearing cards (`title`, `subtitle`, `eyebrow`) require an `ffmpeg` build with `drawtext`/`libfreetype` (check with `demo-builder doctor`). Logo-only cards work without `drawtext`.

Save as `launch-reel.json`:

```json
{
  "name": "launch-reel",
  "frame": {
    "preset": "aurora",
    "padding": 48,
    "radius": 16,
    "shadow": true
  },
  "scenes": [
    {
      "mode": "card",
      "eyebrow": "RELEASE 0.2",
      "title": "Deterministic Product Demos",
      "subtitle": "Browser · Terminal · Pure-ffmpeg Cards",
      "logo": "assets/logo.png",
      "logo_height": 88,
      "duration": 2.4,
      "fade_in": 0.3,
      "transition": { "type": "fade", "duration": 0.45 }
    },
    {
      "mode": "terminal",
      "terminal": {
        "theme": "Catppuccin Mocha",
        "window_bar": "Colorful",
        "cadence": "brisk"
      },
      "steps": [
        { "action": "pause", "ms": 400 },
        { "action": "type", "text": "demo-builder validate launch-reel.json", "enter": true, "after_ms": 1200 }
      ],
      "transition": { "type": "smoothleft", "duration": 0.45 }
    },
    {
      "mode": "card",
      "card": {
        "eyebrow": "CHAPTER 02",
        "title": "Live UI + Terminal PiP",
        "subtitle": "Composite secondary streams in any corner",
        "duration_ms": 1800,
        "align": "left"
      },
      "transition": { "type": "slideleft", "duration": 0.4 }
    },
    {
      "mode": "browser",
      "steps": [
        { "action": "goto", "url": "http://127.0.0.1:8765/", "wait_until": "networkidle" },
        { "action": "click", "selector": "#deploy-btn", "after_ms": 1400 }
      ],
      "pip": {
        "mode": "terminal",
        "corner": "bottom-right",
        "scale": 0.32,
        "margin": 28,
        "radius": 12,
        "border_color": "#cdd6f4",
        "border_width": 2,
        "terminal": { "theme": "Catppuccin Mocha", "window_bar": null, "cadence": "brisk" },
        "steps": [
          { "action": "type", "text": "demo-builder presets", "enter": true, "after_ms": 1100 }
        ]
      },
      "transition": { "type": "fade", "duration": 0.4 }
    },
    {
      "mode": "card",
      "eyebrow": "TRY IT NOW",
      "title": "demo-builder.davebarton.cc",
      "subtitle": "MIT licenced · Zero runtime dependencies",
      "duration": 2.2,
      "fade_out": 0.4
    }
  ]
}
```

Render the full multi-scene reel:

```bash
demo-builder record launch-reel.json --out-dir ./out
```

When any scene uses `"mode": "card"` alongside a `frame`, `demo-builder` automatically sizes cards to the framed canvas and pre-frames live scenes so `xfade` transitions align seamlessly without double-framing.

---

## Cookbook 4: Silent vs Bring-Your-Own Audio vs Optional `fal.ai` OAuth MCP

Audio is **100% opt-in**. Choose whichever workflow fits your environment:

| Approach | Cloud / API Keys | How It Works |
|---|---|---|
| **Silent (default)** | None | Omit `narrate`, `narration`, and `music`. Produces crisp silent `MP4` / `WebM` / `PNG` ideal for autoplay docs loops. |
| **Bring-Your-Own (BYO) clips** | None (fully offline) | Add `step.narrate` / `music`, run `demo-builder plan-media`, and place your own `.wav`, `.mp3`, `.m4a`, or `.ogg` files at each `target_path` in the cache. |
| **`fal.ai` OAuth MCP** | Optional OAuth MCP (no `FAL_KEY`) | Connect the `fal.ai` OAuth MCP server in your agent client; the agent calls `plan_media`, synthesises missing entries into `target_path`, and skips cached clips on future runs. |

Save a narrated + music-backed storyboard as `narrated-demo.json`:

```json
{
  "name": "narrated-demo",
  "mode": "terminal",
  "frame": "sunset",
  "narration": {
    "model": "fal-ai/kokoro/american-english",
    "voice": "af_heart",
    "speed": 1.0,
    "pad_steps": true,
    "gap_ms": 250
  },
  "music": {
    "prompt": "warm minimal lo-fi synth underscore, 96 bpm, no vocals",
    "volume": 0.18,
    "duck_db": -12.0,
    "fade_in": 1.0,
    "fade_out": 1.5,
    "duration_sec": 20
  },
  "captions": {
    "burn_in": false,
    "max_chars": 48
  },
  "steps": [
    {
      "action": "type",
      "text": "demo-builder validate narrated-demo.json",
      "enter": true,
      "narrate": "Validate your storyboard offline before spending render time."
    },
    {
      "action": "pause",
      "ms": 900,
      "narrate": "Captions and music ducking stay locked to every step."
    }
  ]
}
```

### Step 1: Plan the SHA-256 media manifest

```bash
demo-builder plan-media narrated-demo.json --out-dir ./out
```

This prints a JSON manifest listing each cue's SHA-256 cache key, `target_path` (under `./out/.narration-cache/` by default), and `"cached": false | true`, plus the optional `music` entry.

### Step 2: Supply audio clips (BYO or `fal.ai` MCP)

- **BYO offline audio:** copy or record your own `.wav`, `.mp3`, `.m4a`, or `.ogg` clip to the exact `target_path` (matching the SHA-256 filename stem).
- **Optional `fal.ai` OAuth MCP:** ask your agent to synthesise every uncached entry in `cues` (and `music` if present) and save to its `target_path`.

### Step 3: Render, mux, duck, and caption

```bash
demo-builder record narrated-demo.json --out-dir ./out --burn-captions
```

When speech clips and `music` are both present, `demo-builder` probes clip durations, pads steps (`pad_steps: true`) so cues never overlap, ducks the music beneath speech via `ffmpeg`'s `sidechaincompress`, muxes audio into `MP4`/`WebM`, and writes synced `narrated-demo.vtt` and `narrated-demo.srt` sidecars (plus optional burned-in subtitles via `--burn-captions`).

### Embedding in HTML

Silent autoplay loop:

```html
<video autoplay loop muted playsinline poster="assets/demos/hero.png">
  <source src="assets/demos/hero.webm" type="video/webm">
  <source src="assets/demos/hero.mp4" type="video/mp4">
</video>
```

Narrated video with WebVTT captions:

```html
<video controls playsinline poster="assets/demos/narrated-demo.png">
  <source src="assets/demos/narrated-demo.webm" type="video/webm">
  <source src="assets/demos/narrated-demo.mp4" type="video/mp4">
  <track kind="captions" src="assets/demos/narrated-demo.vtt" srclang="en" label="English" default>
</video>
```

---

## `demo-builder` CLI Reference

Run via `demo-builder <command>` (or `uvx --from git+https://github.com/gofastercloud/demo-builder demo-builder <command>`). Passing a storyboard directly (`demo-builder storyboard.json --out-dir ./out`) is supported as shorthand for `demo-builder record`.

| Command | Usage | Description |
|---|---|---|
| `doctor` | `demo-builder doctor [--json]` | Inspect `ffmpeg` (including `drawtext`/`libfreetype`), `ffprobe`, `vhs`, Playwright Chromium, and optional `fal.ai` MCP status with OS-specific install hints. |
| `validate` | `demo-builder validate <storyboard.json>` | Validate storyboard structure, modes, scenes, `frame` presets, `xfade` transitions, `card` config, terminal cadences, and narration/music offline. |
| `presets` | `demo-builder presets [--json]` | Print built-in `ray.so` frame presets, scene transitions, PiP corners, terminal cadences, and narration defaults. |
| `plan-media` | `demo-builder plan-media <storyboard.json> [--out-dir DIR] [--narration-dir DIR]` | Emit the SHA-256 cached narration and background music synthesis manifest as JSON without recording. |
| `record` | `demo-builder record <storyboard.json> --out-dir DIR [options]` | Record browser, terminal, or card scenes, composite effects/frames, mux audio, write captions, and output `.mp4`, `.webm`, and `.png`. |

### `record` Options

| Flag | Default | Description |
|---|---|---|
| `--out-dir DIR` | *(required)* | Output directory for rendered `.mp4`, `.webm`, `.png`, `.vtt`, `.srt`, and optional `.tape`. |
| `--name STEM` | Storyboard `name` or file stem | Override output filename stem. |
| `--width PX` / `--height PX` | `1280` / `720` | Override viewport or terminal dimensions. |
| `--fps N` | `30` | Override output framerate. |
| `--crf N` | `22` | H.264 CRF quality factor (lower is sharper and larger). |
| `--poster-time SEC` | `1.5` | Timestamp (seconds) for poster PNG capture. |
| `--no-webm` | `false` | Skip VP9 `.webm` transcode for faster local iterations. |
| `--no-frame` | `false` | Disable the default `ray.so`-style gradient frame. |
| `--headed` | `false` | Show the Chromium window while recording browser mode. |
| `--keep-tape` | `false` | Save the generated `vhs` `.tape` file into `--out-dir`. |
| `--plan-media` / `--plan-narration` | `false` | Print the media manifest JSON and exit without recording. |
| `--narration-dir DIR` | `<out-dir>/.narration-cache` | Override cache directory for narration and music audio clips. |
| `--burn-captions` | `false` | Burn synced captions into the output video via `ffmpeg`'s `subtitles` filter. |

> [!NOTE]
> The legacy script entrypoint `python3 scripts/record_demo.py <storyboard.json> --out-dir DIR` forwards directly to `demo_builder.record_demo` and accepts all `record` flags above.

---

## `demo-builder-mcp` Server Reference

`demo-builder-mcp` is a zero-dependency Python stdlib JSON-RPC 2.0 MCP server over `stdio`, pre-configured in [`mcp_config.json`](mcp_config.json):

```json
{
  "mcpServers": {
    "demo-builder": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/gofastercloud/demo-builder", "demo-builder-mcp"]
    }
  }
}
```

When running from a local repository checkout, use `uvx --from . demo-builder-mcp`.

### Tools

| Tool | Inputs | Returns |
|---|---|---|
| `check_prerequisites` | `platform?` (`darwin`, `linux`, `windows`) | Diagnostic JSON for `ffmpeg` (`drawtext`), `ffprobe`, `vhs`, Playwright Chromium, and optional `fal.ai` MCP. |
| `validate_storyboard` | `storyboard` (object) **or** `storyboard_path` (string) | Validation result (`valid`, `source`, `summary` or `error`) without launching recorders. |
| `list_presets` | *(none)* | Frame presets, transitions, PiP corners, typing cadences, narration defaults, and `card_defaults`. |
| `plan_media` | `storyboard` or `storyboard_path`, `out_dir?`, `narration_dir?` | SHA-256 media synthesis manifest with `optional: true` note for BYO or `fal.ai` MCP clips. |
| `render_demo` | `out_dir` *(required)*, `storyboard` or `storyboard_path`, `name?`, `no_webm?`, `no_frame?`, `burn_captions?`, `keep_tape?`, `include_poster_image?`, `narration_dir?`, `width?`, `height?`, `fps?`, `crf?`, `poster_time?` | Output file paths & byte sizes (`mp4`, `webm`, `poster`, `vtt`, `srt`, `tape`), `notifications/progress` updates when `progressToken` is set, and optional inline base64 poster PNG. |

### Resources

| URI | Description |
|---|---|
| `demo-builder://schema` | Complete storyboard JSON schema ([`references/storyboard-schema.md`](references/storyboard-schema.md)). |
| `demo-builder://personae/writer` | Writer persona guidelines ([`references/personae/writer.md`](references/personae/writer.md)). |
| `demo-builder://personae/editor` | Editor persona audit rubric ([`references/personae/editor.md`](references/personae/editor.md)). |

### Prompts

| Prompt | Arguments | Purpose |
|---|---|---|
| `writer-pass` | `brief?`, `mode?`, `duration_sec?` | Draft a story-driven storyboard JSON using the Writer persona. |
| `editor-pass` | `storyboard?`, `brief?` | Audit and tighten a draft storyboard JSON using the Editor persona rubric. |
