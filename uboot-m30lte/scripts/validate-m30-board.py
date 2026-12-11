#!/usr/bin/env python3
"""CLI entry point for the host-only M30 overlay checks."""
import importlib.util
import sys
from pathlib import Path

MODULE = Path(__file__).with_name("m30_board.py")
spec = importlib.util.spec_from_file_location("m30_board", MODULE)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

if __name__ == "__main__":
    sys.exit(module.main())
