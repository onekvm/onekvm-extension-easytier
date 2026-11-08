#!/usr/bin/env python3
"""Check and optionally update the pinned EasyTier source release."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
RECIPE = ROOT / "oe-recipes/recipes-onekvm/easytier/onekvm-extension-easytier_1.0.0.bb"
UPSTREAM_REPO = "https://github.com/EasyTier/EasyTier.git"
UPSTREAM_API = "https://api.github.com/repos/EasyTier/EasyTier/releases/latest"
TAG_PREFIX = "v"
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")


def latest_version() -> str:
    override = os.environ.get("UPSTREAM_VERSION")
    if override:
        return override.removeprefix(TAG_PREFIX)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "onekvm-easytier-version-check"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(UPSTREAM_API, headers=headers), timeout=30) as response:
        tag = json.load(response).get("tag_name", "")
    version = tag.removeprefix(TAG_PREFIX)
    if not version:
        raise RuntimeError("GitHub did not return the latest EasyTier tag")
    return version


def release_commit(version: str) -> str:
    override = os.environ.get("UPSTREAM_SRCREV")
    if override:
        return override
    tag = f"refs/tags/{TAG_PREFIX}{version}"
    result = subprocess.run(
        ["git", "ls-remote", UPSTREAM_REPO, tag, f"{tag}^{{}}"],
        check=True,
        capture_output=True,
        text=True,
    )
    refs = {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0] for line in result.stdout.splitlines()}
    return refs.get(f"{tag}^{{}}") or refs.get(tag) or _missing_tag(version)


def _missing_tag(version: str) -> str:
    raise RuntimeError(f"EasyTier release tag {TAG_PREFIX}{version} was not found")


def current_revision() -> str:
    text = RECIPE.read_text()
    match = re.search(r'(?m)^SRCREV_easytier\s*=\s*"([0-9a-f]{40})"\s*$', text)
    if not match:
        raise RuntimeError("could not parse SRCREV_easytier")
    return match.group(1)


def set_github_output(name: str, value: str) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"{name}={value}\n")


def update(commit: str) -> None:
    text = RECIPE.read_text()
    updated, count = re.subn(
        r'(?m)^(SRCREV_easytier\s*=\s*")[0-9a-f]{40}("\s*)$',
        rf"\g<1>{commit}\g<2>",
        text,
        count=1,
    )
    if count != 1:
        raise RuntimeError("could not update SRCREV_easytier")
    RECIPE.write_text(updated)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update", action="store_true", help="update the recipe before checking")
    args = parser.parse_args()

    latest = latest_version()
    if not VERSION_RE.fullmatch(latest):
        raise RuntimeError(f"unsupported EasyTier version {latest!r}")
    commit = release_commit(latest)
    current = current_revision()
    problems = [] if current == commit else [f"SRCREV_easytier is {current}, expected {commit}"]
    if problems and args.update:
        update(commit)
        current = current_revision()
        problems = [] if current == commit else ["updated source revision did not verify"]

    print(f"EasyTier release: {latest} ({commit})")
    print(f"Pinned source: {current}")
    set_github_output("version", latest)
    if problems:
        for problem in problems:
            print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    print("EasyTier and its pinned source revision are in sync.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
