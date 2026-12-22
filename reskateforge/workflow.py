"""Project creation, Studio handoff, safe package production, local staging."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from .artifacts import NAME, json_write, make_icon
from .errors import PROG, hinted
from .plugin_api import table
from .inspect import safe_zip_name, zip_security_checks
from .validate import validate_mod


PLUGIN_MAIN = '''-- LineHUD: passive speed display, no physics or multiplayer edits.
-- ReSkate plugin API 1. Console: "gw hud on", "gw hud off", "gw hud kmh", "gw hud mph".
local shown = true
local units = "kmh"

reskate.console.command("gw hud", "LineHUD overlay: on | off | kmh | mph", function(args)
    local choice = args[1]
    if choice == "on" then
        shown = true
    elseif choice == "off" then
        shown = false
    elseif choice == "kmh" or choice == "mph" then
        units = choice
        shown = true
    else
        reskate.console.print("LineHUD: gw hud on | off | kmh | mph")
        return
    end
    reskate.console.print("LineHUD: " .. (shown and "on" or "off") .. ", " .. units)
end)

reskate.on("draw", function(d)
    if not shown then return end
    local skater = reskate.skater.get()
    if skater == nil then return end
    local speed = skater.speed or 0
    local value = units == "mph" and speed * 2.2369362921 or speed * 3.6
    d:rect(vector.create(38, 194, 0), vector.create(295, 250, 0),
           {colour = "#100b29bb", fill = true, rounding = 8})
    d:text(vector.create(53, 204, 0), string.format("%.0f %s", value, units),
           {colour = "#f0e6ff", size = 27})
end)

reskate.log("LineHUD loaded. Console: gw hud")
'''


def workspace_meta(project: Path) -> dict:
    path = project / "forge.json"
    if not path.is_file():
        raise hinted(FileNotFoundError(f"Not a ReSkateForge project: {path}"),
                     "Pass a workspace folder that holds forge.json (workspaces/<Name>), or create one.",
                     f'{PROG} new <Name> --kind plugin --description "<what it does>"')
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != 1:
        raise ValueError("Unsupported forge.json schema")
    return data


def create_project(parent: Path, name: str, kind: str, owner: str, description: str, version: str = "0.1.0") -> Path:
    if kind not in {"plugin", "park", "map", "cosmetic"}:
        raise ValueError("kind must be plugin, park, map or cosmetic")
    if not NAME.fullmatch(name) or not NAME.fullmatch(owner) or len(owner + "-" + name) > 64:
        raise ValueError("Owner and name must use letters/numbers/underscore; combined Owner-Name <=64")
    if not 1 <= len(description) <= 250:
        raise ValueError("Description must have 1-250 characters")
    project = parent / name
    if project.exists():
        raise FileExistsError(project)
    mod = project / "mod"
    mod.mkdir(parents=True)
    (project / "source").mkdir()
    (project / "dist").mkdir()
    categories = {"plugin": ["Mods", "Plugins"], "park": ["Mods"], "map": ["Mods", "Maps"], "cosmetic": ["Mods", "Cosmetics"]}[kind]
    json_write(project / "forge.json", {"schema": 1, "kind": kind, "owner": owner, "name": name, "categories": categories,
                                          "notes": "Categories are selected manually at Thunderstore upload."})
    json_write(mod / "manifest.json", {"name": name, "version_number": version, "website_url": "", "description": description, "dependencies": []})
    make_icon(mod / "icon.png", name[:2])
    (mod / "README.md").write_text(
        f"# {name.replace('_', ' ')}\n\n{description}\n\n"
        "## Install\n\nImport the zip into ReSkate Launcher's MODS page, "
        "or copy its contents into an appropriately named mod folder.\n\n"
        "## Compatibility\n\nDeveloped for ReSkate; see the release notes for tested game build and version.\n",
        encoding="utf-8")
    (mod / "CHANGELOG.md").write_text(f"# Changelog\n\n## {version}\n\n- Initial preview.\n", encoding="utf-8")
    if kind == "plugin":
        json_write(mod / "reskate-plugin.json", {"api": 1, "entry": "plugin/main.lua", "side": "client",
                                                    "permissions": ["console", "overlay", "skater.read"]})
        (mod / "plugin").mkdir()
        (mod / "plugin/main.lua").write_text(PLUGIN_MAIN, encoding="utf-8")
    elif kind == "park":
        json_write(mod / "parks" / "bam.park.json", {"format": "reskate-park", "schema_version": 1,
            "revision": 0, "maps": {"bam": [{"id": 86, "item": "own_bkpads_generic_padlow_00001",
                        "position": [-583.0, 1948.35, 1651.0], "rotation": [0.0, 0.3827, 0.0, 0.9239]}]},
            "object_scales": {"bam": {"86": 1.5}}})
    else:
        (project / "source" / "STUDIO_REQUIRED.md").write_text(
            "# Studio handoff (not yet a compiled mod)\n\n"
            "Import source meshes/maps into ReSkate Studio on Windows, then BUILD & INSTALL. "
            "Use `reskateforge adopt-studio PROJECT --from <built-mod-dir>` to copy authentic "
            "game data and build stamp into mod/. Do not fake layout.toc or .reskate-studio-patch.\n",
            encoding="utf-8")
    (project / "README.md").write_text(
        f"# {name} — Forge workspace\n\nKind: `{kind}`. Owner: `{owner}`.\n\n"
        "- `source/`: assets/workbench, NEVER automatically shipped.\n"
        "- `mod/`: only final installable files.\n"
        "- `dist/`: validated Thunderstore zip.\n\n"
        "Commands (with this folder's path): `reskate-forge validate`, `reskate-forge package`, "
        "`reskate-forge release-prep`.\n",
        encoding="utf-8")
    return project


def adopt_studio(project: Path, source: Path) -> list[str]:
    """Import *actual* Studio output into mod/, preserving existing project files."""
    workspace_meta(project)
    if not source.is_dir(): raise NotADirectoryError(source)
    mod = project / "mod"
    allow = {"layout.toc", ".reskate-studio-patch", "reskate-levels.json", "reskate-objects.json", "reskate-build.json",
             "reskate-music.json"}
    candidates = []
    for p in sorted(source.rglob("*")):
        if p.is_symlink(): raise ValueError(f"Studio source has symlink: {p}")
        if p.is_file():
            relative = p.relative_to(source)
            if relative.name in allow and len(relative.parts) == 1 or relative.parts[0] == "Win32":
                candidates.append(relative)
    if Path("layout.toc") not in candidates or Path(".reskate-studio-patch") not in candidates:
        raise ValueError("Studio source needs layout.toc and authentic .reskate-studio-patch")
    collisions = [r for r in candidates if (mod / r).exists()]
    if collisions:
        raise FileExistsError(f"Refusing overwrite of existing Studio files: {collisions[:5]}. Back up/remove them manually.")
    for rel in candidates:
        dst = mod / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / rel, dst)
    return [str(r).replace("\\", "/") for r in candidates]


def collect_mod_files(mod: Path) -> list[Path]:
    result = []
    for p in sorted(mod.rglob("*")):
        if p.is_symlink(): raise ValueError(f"Refusing symlink: {p}")
        if p.is_file():
            rel = p.relative_to(mod)
            if not safe_zip_name(rel.as_posix()): raise ValueError(f"Unsafe filename: {rel}")
            result.append(p)
    return result


def package_project(project: Path, output: Path | None = None, *, overwrite: bool = False) -> dict:
    meta = workspace_meta(project)
    mod = project / "mod"
    validation = validate_mod(mod, meta["owner"], meta["categories"])
    if not validation["ready"]:
        raise ValueError("Validation errors: " + "; ".join(i["message"] for i in validation["issues"] if i["severity"] == "error"))
    manifest = json.loads((mod / "manifest.json").read_text(encoding="utf-8"))
    if output is None:
        output = project / "dist" / f'{meta["owner"]}-{manifest["name"]}-{manifest["version_number"]}.zip'
    if output.resolve().is_relative_to(mod.resolve()):
        raise ValueError("Package output cannot be inside the mod/ source folder")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() and not overwrite: raise FileExistsError(f"Package already exists: {output}")
    files = collect_mod_files(mod)
    fd, temp = tempfile.mkstemp(prefix=".forge-", suffix=".zip", dir=output.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as z:
            for p in files:
                rel = p.relative_to(mod).as_posix()
                info = zipfile.ZipInfo(rel, (1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                with p.open("rb") as src, z.open(info, "w", force_zip64=True) as target:
                    shutil.copyfileobj(src, target, 1024 * 1024)
        with zipfile.ZipFile(temp) as z:
            errors = zip_security_checks(z)
            if errors: raise ValueError("Unsafe produced ZIP: " + "; ".join(errors))
            if z.testzip(): raise ValueError("CRC verification failed")
        os.replace(temp, output)
    finally:
        if os.path.exists(temp): os.unlink(temp)
    return {"package": str(output), "files": len(files), "bytes": output.stat().st_size,
            "categories": meta["categories"], "validation": validation}


def release_prep(project: Path) -> dict:
    meta = workspace_meta(project)
    report = validate_mod(project / "mod", meta["owner"], meta["categories"])
    kind = meta["kind"]
    checks = [
        "Confirm there are no paid-store donor copies or third-party assets without redistribution rights.",
        "Install the package in an isolated ReSkate test profile; confirm clean load and inspect logs/ReSkate.log.",
        "Run reskateforge validate and package. Ensure no source models, internal notes, executables or secrets ship.",
        f'Select Thunderstore categories: {", ".join(meta["categories"])} (the ZIP cannot set these).',
        "Upload through Thunderstore; test installing the published package through the launcher and confirm its listing.",
    ]
    if kind in ("map", "cosmetic"):
        checks.insert(0, "Import source via current ReSkate Studio and rebuild for the current supported skate. build; preserve authentic build stamp.")
    if kind == "map":
        checks.extend(["Test map's spawn, collisions, grinds, surfaces, light, textures, loading screen and performance.",
                       "For multiplayer map download: Maps category, a map-only package, supported owner-name folder and not NSFW."])
    elif kind == "cosmetic":
        checks.append("Check original free donor, clothing fit, body visibility, textures, deformation and animations through a real Fit Check and skate session.")
    elif kind == "plugin":
        checks.extend(["Check permission prompt, plugin list, hot reload and behavior, including session/host constraints.",
                       "Plugins category is mandatory on Thunderstore; verify approved listing and user activation."])
    elif kind == "park":
        checks.append("Load actual park in the Park Editor and test every object's placement, collisions and scaling.")
    result = {"checked_utc": datetime.now(timezone.utc).isoformat(), "owner": meta["owner"],
              "name": meta["name"], "categories": meta["categories"], "validation": report,
              "human_release_checks": checks}
    json_write(project / "release-report.json", result)
    (project / "RELEASE_CHECKLIST.md").write_text("# ReSkateForge release gate\n\n" +
        "\n".join(f"- [ ] {c}" for c in checks) + "\n", encoding="utf-8")
    return result


def install_preview(project: Path, mods_dir: Path, apply: bool = False) -> dict:
    """Copy validated mod into an explicit Mods folder; no implicit game detection or overwrite."""
    meta = workspace_meta(project)
    result = validate_mod(project / "mod", meta["owner"], meta["categories"])
    if not result["ready"]: raise ValueError("Cannot install project with validation errors")
    if not mods_dir.is_dir(): raise NotADirectoryError("Pass an existing, explicit ReSkate Mods path")
    folder = f'{meta["owner"]}-{meta["name"]}'
    target = mods_dir / folder
    if target.exists(): raise FileExistsError(f"Target exists; no overwrite: {target}")
    if apply:
        from .artifacts import copy_tree
        copy_tree(project / "mod", target)
    return {"target": str(target), "would_copy_files": len(collect_mod_files(project / "mod")), "applied": apply}


GUI_STEPS = [
    "Studio window: New Cosmetic on the donor, {change}, Create cosmetic, Save, Export .fbmod",
    f"{PROG} build-mod MOD.fbmod --staging DIR (compile-mod), then {PROG} deploy-mod DIR --name Owner-Name (deploy-mod; game closed)",
    f"{PROG} adopt-studio workspaces/NAME --from DIR/Patch, then {PROG} validate and {PROG} package"]
# the parts of a mod Studio builds: words in the request -> what `reskate_cli import` takes
STUDIO_KINDS = [
    (r"sound|sfx|audio|wav", "sound <game sound> FILE.wav --variation all"),
    (r"anim\w*|clip|mocap", "animation <game clip> FILE.fbx"),
    (r"video|movie|webm", "video <game movie> FILE.webm"),
    (r"prop|object|obstacle", "prop MODEL.glb --name \"Name\" --collision exact"),
    (r"texture|recolou?r|retexture|reskin", "texture <game texture> PICTURE.png"),
    (r"script", "lua <game script> FILE.lua"),
    (r"data|tuning|ebx", "data <game document> FILE.json"),
]
COSMETIC_WORDS = (r"character|model swap|skater swap|swap|outfit|costume|cosmetic|mesh|kitana|cloth\w*|shirt|tee|hoodie|"
                  r"jacket|pants|shorts|shoes?|sneakers?|hat|beanie|hair\w*|tattoos?|deck|sticker|wheels?|grip")


def api_matches(words: str) -> dict:
    """Functions and events that share a word with the request: where to start reading."""
    asked = {w[:-1] if w.endswith("s") else w for w in re.findall(r"[a-z]{4,}", words)} - {"plugin", "reskate", "skate", "make", "when", "with", "that"}
    names = {n + v["args"]: v["permission"] or "none" for n, v in table()["functions"].items()} | {
        f"event {n}": p or "none" for n, p in table()["events"].items()}
    score = {n: len(asked & set(re.split(r"[^a-z]+", n.split("(")[0]))) for n in names}
    return {n: names[n] for n in sorted((n for n in score if score[n]), key=lambda n: -score[n])[:15]}


def _build_steps(what: str) -> list[str]:
    """The project-folder route of a current reskate_cli, start to package."""
    s = f"{PROG} studio"
    return [f"{s} new-project WORK/NAME \"Name\" --author Owner --version 1.0.0 --description \"...\"",
            f"{s} import WORK/NAME {{game}} {what}",
            f"{s} check WORK/NAME, then {s} build WORK/NAME {{game}} WORK/build --package WORK/NAME.zip (reads the build back "
            "against the game's format; read every finding)",
            f"{s} --game-write build WORK/NAME {{game}} WORK/build --install (game closed; undo: {s} --game-write undo-install {{game}})"]


def task_plan(prompt: str, project_cli: bool | None = None) -> dict:
    """Route a request. ``project_cli``: whether the installed Studio builds project folders (None: ask it)."""
    from .studio import STUDIO_DOCS, STUDIO_UPDATE, project_cli as installed

    words = prompt.lower()
    has = lambda pattern: re.search(rf"\b(?:{pattern})\b", words) is not None
    current = (lambda: installed() if project_cli is None else project_cli)
    result: dict = {}
    studio_kind = next((what for pattern, what in STUDIO_KINDS if has(pattern)), "")
    if has(r"plugin|luau?|hud|overlay|console command|key ?bind|hotkey|script that|game mode"):
        kind = "plugin"
    elif has(r"maps?|world|unity|skater xl|level|skate ?park|warehouse|blender scene") and not has(COSMETIC_WORDS):
        kind = "map"
    elif has(r"parks?|ramps?|rails?|build kit"):
        kind = "park"
    elif studio_kind and not has(r"character|outfit|costume|skater swap"):
        kind = "game-data"
    elif has(COSMETIC_WORDS + r"|skater|fbx|glb|model|body|face"):
        kind = "cosmetic"
    else:
        kind = "plugin"

    if kind == "cosmetic":
        whole = has(r"character|model swap|skater|costume|kitana|full.?body")
        head = [f"{PROG} inspect-model ZIP: source rig, meshes and texture inventory",
                f"{PROG} new NAME --kind cosmetic, then {PROG} stage-model ZIP workspaces/NAME/source/<dir> (private)",
                "Write workspaces/NAME/source/swap_config.json with a free donor (crash test dummy, Sumo or Ghost Skater); see docs/CHARACTER_SWAP.md",
                f"{PROG} character-swap CONFIG --stage dump,tex,glb: Blender dump, texture bake, fit onto the skate. render skeleton, GLB "
                "(needs pip install -e .[swap])"] if whole else [
                f"{PROG} studio cosmetics {{game}}: pick a free game item of the right slot, never a store item"]
        if current():
            build = _build_steps("cosmetic <free game item> \"Name\" --picture PICTURE.png  (every option: "
                                 f"{PROG} studio cosmetic-new-options {{game}})")
            if whole:
                build.insert(2, f"{PROG} studio import WORK/NAME {{game}} cosmetic-mesh <cosmetic of the mod> build/<item>.glb")
            steps = head + build
        else:
            change = "Mesh > Import mesh with build/<item>.glb" if whole else "change its pictures, colours or model"
            steps = head + [s.replace("{change}", change) for s in GUI_STEPS]
            if whole:
                steps[3] = steps[3].replace(" --stage dump,tex,glb", "").replace("GLB (", "GLB, Studio cosmetic-mesh-import (")
        steps.append("In game: equip it, check textures, deformation and logs/ReSkate.log before any release")
    elif kind == "map":
        steps = ["Get the scene into Blender as .blend: "
                 f"{PROG} map-import SOURCE --output X.blend for FBX, GLB, GLTF or OBJ; open a .blend as it is",
                 f"{PROG} install-blender-addon --output addon.json; its Problems panel names what a map is missing",
                 "In Blender: collision, grind edges, surfaces, spawn, lights. Real sizes in metres; stairs, ledges and rails are "
                 "ridden, so measure them against the skater",
                 f"{PROG} blender-preflight X.blend --output report.json"]
        if current():
            steps += _build_steps("map X.blend --name \"Name\" --id map_id")
        else:
            steps += [f"{PROG} build-map X.blend --output DIR --dry-run, then without --dry-run",
                      f"{PROG} new NAME --kind map, then {PROG} adopt-studio workspaces/NAME --from DIR",
                      f"{PROG} validate and {PROG} package: a package with only the map can be downloaded by players who join"]
        steps.append("In game: spawn, every grind, collisions, loading screen, frame rate, then a second player joining")
    elif kind == "park":
        steps = [f"{PROG} new NAME --kind park writes a valid parks/bam.park.json to edit (map keys: bam, grom, mpr, stadium_1, stadium_2, ftue)",
                 "Read real coordinates and object keys first: save a layout in the in-game Park Editor, or list them from a plugin with "
                 "reskate.objects.catalog and reskate.skater.position",
                 f"{PROG} validate checks keys, ids, positions and unit quaternions; {PROG} package",
                 "In game: Park Editor > PARK MODS > LOAD, then check every object"]
    elif kind == "game-data":
        steps = [f"{PROG} studio find-name {{game}} <part of a name>: the exact name of the game file to replace"]
        steps += _build_steps(studio_kind) if current() else [
            "The installed Studio does this in its window only: update it for the command-line route"]
        steps.append("In game: check the change and logs/ReSkate.log")
    else:
        steps = [f"{PROG} plugin-api <word>: the functions, events and permissions there are, with the page to read for each",
                 f"{PROG} new NAME --kind plugin: a working plugin to replace with your own code",
                 "Write mod/plugin/main.lua (Luau, sandboxed, no DLL or EXE) and list only the permissions it uses",
                 f"{PROG} validate: finds unknown API names, unknown events and missing permissions before the game does",
                 f"{PROG} install --mods-dir DIR --apply; the game reloads the plugin at each save, and `plugin list` in its console says why one stopped",
                 f"{PROG} package (Mods + Plugins)"]
    result = {"classification": kind, "steps": steps}
    if kind == "plugin":
        result["api_matches"] = api_matches(words)
    if kind in ("cosmetic", "map", "game-data"):
        result["studio_docs"] = STUDIO_DOCS
        if not current():
            result["better_route"] = STUDIO_UPDATE
        result["boundary"] = "Game data comes only from ReSkate Studio on Windows with the game installed; never fabricate layout.toc or a build stamp."
    result["next"] = f"{PROG} plugin-api" if kind == "plugin" else f"{PROG} doctor"
    return result
