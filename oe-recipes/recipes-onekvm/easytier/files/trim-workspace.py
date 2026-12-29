#!/usr/bin/env python3
from pathlib import Path
import re
import sys
import tomllib

path = Path(sys.argv[1])
text = path.read_text()
workspace = tomllib.loads(text)["workspace"]
members = ["easytier", "easytier-core", "easytier-proto"]
if not set(members).issubset(workspace["members"]):
    raise SystemExit("Missing EasyTier client workspace members")

# Preserve the rest of the manifest, including shared dependency declarations.
for key, values in (("members", members), ("default-members", ["easytier"])):
    items = ", ".join(f'"{value}"' for value in values)
    text, count = re.subn(rf"(?m)^{key}\s*=\s*\[[^\]]*\]", f"{key} = [{items}]", text)
    if count != 1 or tomllib.loads(text)["workspace"][key] != values:
        raise SystemExit(f"Could not trim EasyTier workspace {key}")
path.write_text(text)
