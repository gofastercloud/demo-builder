"""Backwards-compatible shim forwarding to :mod:`demo_builder.vhs_compiler`."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parents[1] / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import demo_builder.vhs_compiler as _impl  # noqa: E402

sys.modules[__name__] = _impl
