#!/usr/bin/env python3
"""Generate native plugin wrappers from release.json.

release.json is the single source of name, version, and description.
Each adapter below emits the schema its target accepts; fields are not blended.

Usage:
  scripts/build_wrappers.py           write generated files
  scripts/build_wrappers.py --check   fail if any generated file is stale
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTABLE_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"


def load_release() -> dict:
    release = json.loads((ROOT / "release.json").read_text(encoding="utf-8"))
    if release.get("schema") != "orchestrate-release-source/v1":
        sys.exit("release.json: unexpected schema")
    if len(release["packages"]) != 1:
        # Multi-package layouts need generated dist/ roots (see book ch. 14).
        sys.exit("release.json: this repository is a single-plugin layout")
    return release


def portable_manifest(release: dict, pkg: dict) -> dict:
    # Agent Plugins portable format: rejects unknown root properties, so no `skills` key.
    return {
        "$schema": PORTABLE_SCHEMA,
        "name": pkg["name"],
        "version": pkg["version"],
        "description": pkg["description"],
    }


def claude_plugin(release: dict, pkg: dict) -> dict:
    return {
        "name": pkg["name"],
        "version": pkg["version"],
        "description": pkg["description"],
        "author": {"name": release["publisher"]},
        "repository": f"https://github.com/{release['repository']}",
        "license": release["license"],
    }


def claude_marketplace(release: dict, pkg: dict) -> dict:
    return {
        "name": release["marketplace"],
        "description": release["marketplace_description"],
        "owner": {"name": release["publisher"]},
        "plugins": [
            {
                "name": pkg["name"],
                "source": "./",
                "description": pkg["description"],
            }
        ],
    }


def openai_marketplace(release: dict, pkg: dict) -> dict:
    return {
        "name": release["marketplace"],
        "interface": {"displayName": release["publisher"]},
        "plugins": [
            {
                "name": pkg["name"],
                "source": {"source": "local", "path": "./"},
                "policy": {
                    "installation": "AVAILABLE",
                    "authentication": "ON_INSTALL",
                },
                "category": pkg["category"],
            }
        ],
    }


ADAPTERS = {
    "plugin.json": portable_manifest,
    ".claude-plugin/plugin.json": claude_plugin,
    ".claude-plugin/marketplace.json": claude_marketplace,
    ".agents/plugins/marketplace.json": openai_marketplace,
}


def render(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail on stale files instead of writing")
    args = parser.parse_args()

    release = load_release()
    pkg = release["packages"][0]
    stale = []
    for rel, adapter in ADAPTERS.items():
        path = ROOT / rel
        expected = render(adapter(release, pkg))
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current == expected:
            continue
        if args.check:
            stale.append(rel)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8")
            print(f"wrote {rel}")

    if stale:
        print("stale generated files (run scripts/build_wrappers.py):", file=sys.stderr)
        for rel in stale:
            print(f"  {rel}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
