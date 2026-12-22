"""Rebuild reskateforge/data/plugin_api.json from the published ReSkate plugin docs.

Usage: python tools/refresh_plugin_api.py [--from FOLDER] [--check]

ReSkate adds plugin functions and permissions in most releases, so the table the
validator reads is generated, never typed. --from reads saved copies of the .md
pages (docs path with "_" for "/", e.g. plugins_api_skater.md) instead of the site.
--check writes nothing and exits 1 when the published docs differ from the table.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

SITE = "https://docs.reskate.dev/"
TABLE = Path(__file__).resolve().parents[1] / "reskateforge" / "data" / "plugin_api.json"


def reader(folder: str | None):
    def read(page: str) -> str:
        if folder:
            return (Path(folder) / page.replace("/", "_")).read_text(encoding="utf-8")
        # the site refuses Python's default agent name
        request = urllib.request.Request(SITE + page, headers={"User-Agent": "reskate-forge-docs"})
        with urllib.request.urlopen(request, timeout=30) as reply:
            return reply.read().decode("utf-8")
    return read


def build(read, pages: list[str]) -> dict:
    functions: dict[str, dict] = {}
    for page in pages:
        for heading in re.findall(r"(?m)^#{2,4} (.*)$", read(page)):
            for name, args in re.findall(r"`(reskate(?:\.\w+)+)(\([^`]*\))?`", heading):
                functions.setdefault(name, {"args": args, "page": page.split("/")[-1][:-3], "permission": ""})

    events: dict[str, str] = {}
    section = ""
    for line in read("plugins/events.md").splitlines():
        if match := re.fullmatch(r"### `(\w+)`", line):
            section = match.group(1)
            events[section] = ""
        elif section and (match := re.match(r"\*\*Permission:\*\* `([\w.]+)`", line)):
            events[section] = events[section] or match.group(1)

    permissions = []
    for name, unlocks in re.findall(r"(?m)^\| `([\w.]+)` \| (.*?) \| ", read("plugins/permissions.md")):
        permissions.append(name)
        space = ""
        # the first name of a run is written in full, the rest without their table: `reskate.input.bind`, `flight`
        for token in re.findall(r"`([^`]+)`", unlocks):
            if re.fullmatch(r"reskate(\.\w+)+", token):
                space, full = token.rpartition(".")[0], token
            elif re.fullmatch(r"\w+(\.\w+)*", token) and space:
                full = f"{space}.{token}"
            else:
                continue
            if full in functions and not functions[full]["permission"]:
                functions[full]["permission"] = name
    return {"source": SITE + "plugins/permissions.md", "fetched": date.today().isoformat(),
            "permissions": sorted(permissions), "events": dict(sorted(events.items())),
            "functions": dict(sorted(functions.items()))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="folder", help="folder with saved .md pages instead of the site")
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when the docs moved")
    args = ap.parse_args()
    if args.folder:
        pages = [p.name.replace("plugins_api_", "plugins/api/") for p in sorted(Path(args.folder).glob("plugins_api_*.md"))]
    else:
        index = reader(None)("llms.txt")
        pages = sorted(set(re.findall(r"plugins/api/[\w-]+\.md", index)))
    new = build(reader(args.folder), pages)
    if len(new["permissions"]) < 40 or len(new["functions"]) < 200 or len(new["events"]) < 20:
        print(json.dumps({"ok": False, "error": "the docs layout changed: too few names were read",
                          "fix": "compare the regular expressions in this script with the published pages",
                          **{k: len(new[k]) for k in ("permissions", "functions", "events")}}))
        return 1
    old = json.loads(TABLE.read_text(encoding="utf-8")) if TABLE.is_file() else {k: {} for k in ("permissions", "functions", "events")}
    moved = {k: {"added": sorted(set(new[k]) - set(old[k])), "removed": sorted(set(old[k]) - set(new[k]))}
             for k in ("permissions", "functions", "events")}
    same = all(new[k] == old[k] for k in ("permissions", "functions", "events"))
    if not args.check and not same:
        TABLE.parent.mkdir(exist_ok=True)
        lines = [f'  "{k}": {json.dumps(new[k])}' for k in ("source", "fetched", "permissions")]
        for k in ("events", "functions"):
            rows = ",\n".join(f"    {json.dumps(n)}: {json.dumps(v)}" for n, v in new[k].items())
            lines.append(f'  "{k}": {{\n{rows}\n  }}')
        TABLE.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8", newline="\n")
    print(json.dumps({"ok": same or not args.check, "changed": not same, **{k: len(new[k]) for k in moved}, "diff": moved
                      if any(v["added"] or v["removed"] for v in moved.values()) and old["functions"] else None}))
    return 1 if args.check and not same else 0


if __name__ == "__main__":
    sys.exit(main())
