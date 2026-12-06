#!/usr/bin/env python3
"""Shows what TIRIAS can use on THIS computer. Read only: no recording, no changes, nothing sent anywhere.

  python scripts/scan.py              report, and a comparison with the last scan
  python scripts/scan.py --no-save    do not remember this scan
  python scripts/scan.py --json       machine-readable output
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from tirias.probe import RealSystem, compare, load_scan, recommend, report, save_scan, scan, to_state


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    system = RealSystem()
    findings = scan(system)
    state = to_state(findings)
    previous = load_scan()
    if args.json:
        print(json.dumps(state, indent=2))
    else:
        print(report(findings, recommend(system.ram_gb(), system.cpu_threads())))
        change = compare(previous, state)
        if change["first_scan"]:
            print("\nThis is the first scan on this computer.")
        elif change["gained"] or change["lost"]:
            print("\nSince the last scan:")
            if change["gained"]:
                print("  newly usable:", ", ".join(change["gained"]))
            if change["lost"]:
                print("  no longer usable:", ", ".join(change["lost"]))
        else:
            print("\nNothing changed since the last scan.")
    if not args.no_save:
        save_scan(None, findings)


if __name__ == "__main__":
    main()
