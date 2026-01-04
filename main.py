#!/usr/bin/env python3
"""
Interactive menu for building and summarizing DNA reports.

Run with no arguments to get a menu.
Run with arguments to use the non-interactive CLI:
  - python main.py build
  - python main.py summarize
"""

from __future__ import annotations

from dna_report.menu import run


if __name__ == "__main__":
    raise SystemExit(run())
