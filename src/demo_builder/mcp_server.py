"""Placeholder MCP server entrypoint for demo-builder."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    """Entrypoint for ``demo-builder-mcp`` until the MCP server is implemented."""
    _ = argv
    print(
        "demo-builder-mcp is not yet implemented; use `demo-builder` CLI subcommands instead.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
