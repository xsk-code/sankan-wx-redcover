#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow==11.3.0", "numpy==2.2.6"]
# ///
"""
Zero-setup entry point for 三看·微信红包封面助手 (sankan-wx-redcover).
Usage: uv run scripts/hb.py <subcommand> [options]
"""

from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from toolkit.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
