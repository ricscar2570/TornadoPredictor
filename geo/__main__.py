from argparse import ArgumentParser
import json
from pathlib import Path

from .pipeline import snapshot, train
from .registry import rollback
from .map import render


def main():
    parser = ArgumentParser()
    parser.add_argument("mode", choices=["replay", "verify", "rollback"])
    parser.add_argument("--root", type=Path, default=Path(".local"))
    args = parser.parse_args()
    registry = args.root/"registry"
    if args.mode == "rollback":
        rollback(registry)
        return
    base = Path(__file__).parent.parent/"evidence"
    manifest = json.loads((base/"manifest.json").read_text())
    rows = json.loads((base/"counts.json").read_text())
    if args.mode == "verify":
        if snapshot(args.root/"raw", download=True) != (manifest, rows):
            raise ValueError("NOAA replay differs")
        print("NOAA MATCH", len(rows))
    version, report = train(registry, manifest, rows)
    render(args.root/"map.html", rows)
    print("RESEARCH RELEASE", version, json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
