# Status (clean — Spec #117 harness synced, 12/12 tickets shipped)

## Goal
- **Spec #2:** COMPLETE (5/5 merged, issue closed) — `vhs` terminal recording + `fal.ai` OAuth MCP narration & synced `.vtt`/`.srt` captions.
- **Spec #12:** COMPLETE (7/7 merged, issue closed) — `ray.so` default framing, synced zooms/highlights, `xfade` transitions, PiP, CLI typing cadence, `fal.ai` sidechain-ducked music, Writer/Editor skill personae.

## Shipped (`main` at `0996cbf`, `make verify` green: 186/186 pytest, ruff clean)
- Spec #2: #4 (PR #8), #3 (PR #9), #5 (PR #10), #6 (PR #21), #7 (PR #22).
- Spec #12: #13 (PR #20), #16 (PR #23), #14 (PR #24), #17 (PR #25), #15 (PR #26), #18 (PR #27), #19 (PR #28).
- Harness: upgraded to `groundhog-agency` Spec #117 (`install.py --check` reports `ok: no drift (claude, antigravity, codex)`; workspace migration clean; `.ws/` excluded).

## In flight
- Pending maintainer PR for protected-path Spec #117 harness files (`.agents/`, `.claude/`, `AGENTS.md`, `STATUS.md`).

## Waiting on you
- Commit, open PR, squash-merge, and pull `main` for the pending Spec #117 harness update.

## Next
- Backlog drained (0 open issues, 0 open PRs). Run `/spec <idea>` to plan the next milestone.
