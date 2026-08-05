#!/usr/bin/env python3
"""Thin PATH wrapper around canonical manifest verification."""

from __future__ import annotations

import argparse
import shutil
import subprocess


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest_id")
    args = parser.parse_args()
    zot = shutil.which("zot")
    if zot is None:
        parser.error("zot is not installed on PATH")
    return subprocess.run([zot, "--json", "ingest", "verify", args.manifest_id], check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
