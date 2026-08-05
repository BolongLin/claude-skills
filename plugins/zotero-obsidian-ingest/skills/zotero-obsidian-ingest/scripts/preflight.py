#!/usr/bin/env python3
"""Thin PATH wrapper around the canonical ingest doctor command."""

from __future__ import annotations

import argparse
import shutil
import subprocess


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--vault", default="llm-wiki")
    args = parser.parse_args()
    zot = shutil.which("zot")
    if zot is None:
        parser.error("zot is not installed on PATH")
    return subprocess.run([zot, "--json", "ingest", "doctor", "--vault", args.vault], check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
