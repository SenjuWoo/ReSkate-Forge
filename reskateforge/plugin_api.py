"""What the published Luau API allows, checked against a plugin's own code.

The table (data/plugin_api.json) is generated from the ReSkate docs by
tools/refresh_plugin_api.py: every function with its arguments, page and permission,
every event, every permission name.
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path

from .errors import PROG, hinted

DOCS = "https://docs.reskate.dev/plugins/"
# a permission that only works together with another one (docs: plugins/manifest, Errors)
NEEDS = {"events.physics.geometry": "events.physics", "world.physics.reuse": "world.physics",
         "effects.game": "effects"}
_COMMENT = re.compile(r"--\[(=*)\[.*?\]\1\]|--[^\n]*", re.S)
_CALL = re.compile(r"\breskate((?:\s*\.\s*\w+)+)")
_EVENT = re.compile(r"\breskate\s*\.\s*on\s*\(\s*(?:[\"'](\w+)[\"']|reskate\.Enums\.Event\.(\w+))")


@functools.lru_cache(maxsize=1)
def table() -> dict:
    return json.loads((Path(__file__).parent / "data" / "plugin_api.json").read_text(encoding="utf-8"))


def _tables() -> set[str]:
    """The tables that hold functions: reskate, reskate.skater, reskate.world.physics, ..."""
    return {name.rpartition(".")[0] for name in table()["functions"]} | {"reskate"}


def lookup(query: str = "") -> dict:
    """Functions, events and permissions whose name holds the query; without one, the tables there are."""
    api, words = table(), query.lower().split()
    found = {"docs_fetched": api["fetched"]}
    if not words:
        counts: dict[str, int] = {}
        for name in api["functions"]:
            head = name.rpartition(".")[0]
            counts[head] = counts.get(head, 0) + 1
        return found | {"tables": counts, "events": api["events"], "permissions": api["permissions"],
                        "next": f"{PROG} plugin-api skater"}
    def hit(text: str) -> bool:
        return all(w in text.lower() for w in words)
    functions = {n + v["args"]: {"permission": v["permission"] or "none", "page": f"{DOCS}api/{v['page']}.md"}
                 for n, v in api["functions"].items() if hit(f"{n} {v['permission']}")}
    events = {n: p or "none" for n, p in api["events"].items() if hit(f"{n} {p}")}
    permissions = [p for p in api["permissions"] if hit(p)]
    if not (functions or events or permissions):
        raise hinted(ValueError(f"Nothing in the ReSkate plugin API matches {query!r}"),
                     "Use one word of a table, function, event or permission name.", f"{PROG} plugin-api")
    return found | {"functions": functions, "events": events, "permissions": permissions,
                    "next": "read the page for arguments, limits and return values before calling"}


def lint(files: dict[str, str], permissions: list[str]) -> list[tuple[str, str, str]]:
    """(severity, code, message) for calls and events the manifest does not cover or the docs do not know."""
    api, tables, granted = table(), _tables(), set(permissions)
    out: list[tuple[str, str, str]] = []
    used: set[str] = set()
    whole_tables: set[str] = set()      # `local skater = reskate.skater`: which functions follow is unknown
    seen: set[str] = set()

    def need(permission: str, what: str, where: str) -> None:
        used.add(permission)
        if permission and permission not in granted and what not in seen:
            seen.add(what)
            out.append(("error", "plugin-permission-missing",
                        f"{where}: {what} needs \"{permission}\" in permissions, or it raises an error"))

    for rel, raw in files.items():
        code = _COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), raw)
        for match in _CALL.finditer(code):
            name = "reskate" + re.sub(r"\s", "", match.group(1))
            where = f"{rel}:{code.count(chr(10), 0, match.start()) + 1}"
            if name in api["functions"]:
                need(api["functions"][name]["permission"], name, where)
            elif name in tables:
                whole_tables.add(name)
            elif not name.startswith("reskate.Enums.") and name not in seen:
                seen.add(name)
                near = sorted(n for n in api["functions"] if n.rpartition(".")[2] == name.rpartition(".")[2])
                out.append(("warning", "plugin-api-unknown",
                            f"{where}: {name} is not in the ReSkate plugin API as of {api['fetched']}"
                            + (f"; did you mean {' or '.join(near[:3])}?" if near else "")))
        for match in _EVENT.finditer(code):
            event = match.group(1) or match.group(2)
            where = f"{rel}:{code.count(chr(10), 0, match.start()) + 1}"
            if event in api["events"]:
                need(api["events"][event], f"the {event} event", where)
            else:
                out.append(("warning", "plugin-event-unknown",
                            f"{where}: there is no event \"{event}\" as of {api['fetched']}"))
    possible = {v["permission"] for n, v in api["functions"].items() if n.rpartition(".")[0] in whole_tables}
    covered = {v["permission"] for v in api["functions"].values()} | set(api["events"].values())
    spare = sorted(p for p in granted & covered if p not in used | possible and p not in NEEDS.values())
    if spare and files:
        out.append(("warning", "plugin-permission-unused",
                    f"No call uses {', '.join(spare)}; players are asked for every permission in the list"))
    return out
