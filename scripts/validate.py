#!/usr/bin/env python3
"""Repository-level structural checks for skills/.

Supplements the reference validator (skills-ref) with this repository's rules.
Format validity is one layer of evidence; it says nothing about agent behavior.

Usage:
  scripts/validate.py            check structure; report TODO markers as warnings
  scripts/validate.py --release  also fail on TODO markers
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"

STANDARD_FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
REQUIRED_FIELDS = {"name", "description"}
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
RESOURCE_RE = re.compile(r"\b((?:references|scripts|assets)/[A-Za-z0-9._/-]+)")
MAX_ENTRY_LINES = 500  # Repository budget, not a universal host limit.


class UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys instead of silently overwriting."""


def _construct_mapping(loader: UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(None, None, f"duplicate key: {key!r}", key_node.start_mark)
        seen.add(key)
    return loader.construct_mapping(node, deep=deep)


UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


def split_frontmatter(text: str) -> tuple[str, str]:
    if not text.startswith("---\n"):
        raise ValueError("SKILL.md must start with a '---' frontmatter fence")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError("SKILL.md frontmatter is not closed")
    return text[4:end], text[end + 5 :]


def check_skill(skill_dir: Path, release_version: str | None, errors: list[str], warnings: list[str]) -> None:
    label = skill_dir.relative_to(ROOT).as_posix()
    entry = skill_dir / "SKILL.md"
    if not entry.is_file():
        errors.append(f"{label}: missing SKILL.md")
        return

    text = entry.read_text(encoding="utf-8")
    try:
        raw, body = split_frontmatter(text)
        meta = yaml.load(raw, Loader=UniqueKeyLoader)
    except (ValueError, yaml.YAMLError) as exc:
        errors.append(f"{label}: {exc}")
        return
    if not isinstance(meta, dict):
        errors.append(f"{label}: frontmatter is not a mapping")
        return

    for field in sorted(REQUIRED_FIELDS - meta.keys()):
        errors.append(f"{label}: missing required field '{field}'")
    for field in sorted(meta.keys() - STANDARD_FIELDS):
        errors.append(f"{label}: non-standard field '{field}' (use a sidecar or generated variant)")
    if "allowed-tools" in meta:
        warnings.append(f"{label}: 'allowed-tools' is experimental; test its semantics on every claimed host")

    name = meta.get("name")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name) or len(name) > 64:
        errors.append(f"{label}: name must be 1-64 lowercase ASCII alphanumerics and single hyphens")
    elif name != skill_dir.name:
        errors.append(f"{label}: name '{name}' does not match folder '{skill_dir.name}'")

    desc = meta.get("description")
    if not isinstance(desc, str) or not desc.strip():
        errors.append(f"{label}: description must be a nonempty string")
    elif len(desc) > 1024:
        errors.append(f"{label}: description exceeds 1024 characters ({len(desc)})")

    compat = meta.get("compatibility")
    if compat is not None and (not isinstance(compat, str) or len(compat) > 500):
        errors.append(f"{label}: compatibility must be a string of at most 500 characters")

    metadata = meta.get("metadata", {})
    if not isinstance(metadata, dict):
        errors.append(f"{label}: metadata must be a mapping")
        metadata = {}
    for key, value in metadata.items():
        if not isinstance(key, str) or not isinstance(value, str):
            errors.append(f"{label}: metadata {key!r} must be a quoted string (got {type(value).__name__})")
    if release_version is not None and metadata.get("version") != release_version:
        errors.append(f"{label}: metadata.version {metadata.get('version')!r} != release.json {release_version!r}")

    if text.count("\n") + 1 > MAX_ENTRY_LINES:
        errors.append(f"{label}: SKILL.md exceeds repository budget of {MAX_ENTRY_LINES} lines")

    for ref in sorted(set(RESOURCE_RE.findall(body))):
        ref = ref.rstrip(".")
        target = (skill_dir / ref).resolve()
        if not target.is_relative_to(skill_dir.resolve()):
            errors.append(f"{label}: resource '{ref}' escapes the skill folder")
        elif not target.exists():
            errors.append(f"{label}: referenced resource '{ref}' does not exist")

    for path in sorted(skill_dir.rglob("*")):
        if path.is_symlink() and not path.resolve().is_relative_to(skill_dir.resolve()):
            errors.append(f"{label}: symlink '{path.relative_to(skill_dir)}' points outside the skill folder")
        if path.is_file() and path.suffix in {".md", ".yaml", ".yml"} and "TODO" in path.read_text(encoding="utf-8"):
            warnings.append(f"{label}: unresolved TODO in {path.relative_to(skill_dir).as_posix()}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--release", action="store_true", help="treat TODO markers as errors")
    args = parser.parse_args()

    release = json.loads((ROOT / "release.json").read_text(encoding="utf-8"))
    declared = {s: p["version"] for p in release["packages"] for s in p["skills"]}
    present = {p.name for p in SKILLS.iterdir() if p.is_dir()} if SKILLS.is_dir() else set()

    errors: list[str] = []
    warnings: list[str] = []
    for missing in sorted(declared.keys() - present):
        errors.append(f"release.json declares skill '{missing}' but skills/{missing} does not exist")
    for undeclared in sorted(present - declared.keys()):
        errors.append(f"skills/{undeclared} is not declared in release.json")
    for name in sorted(present):
        check_skill(SKILLS / name, declared.get(name), errors, warnings)

    if args.release:
        errors.extend(warnings)
        warnings = []
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    for e in errors:
        print(f"error: {e}", file=sys.stderr)
    if errors:
        return 1
    print(f"ok: {len(present)} skill(s) valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
