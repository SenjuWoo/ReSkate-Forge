"""Command-line entry point for the portable ReSkate mod workbench."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__
from .artifacts import json_write
from .errors import PROG, envelope, hinted
from .inspect import inspect_mod_archive, inspect_model_zip, stage_model
from .validate import validate_mod
from .plugin_api import lookup, table
from .studio import (ROOT, STUDIO, STUDIO_UPDATE, blender_job, build_map, build_mod, default_owner, deploy_mod,
                     diagnostics, find_blender, find_game, launch_studio, probe_compiler, project_cli, run_studio,
                     swap_dependencies)
from .workflow import (adopt_studio, create_project, install_preview, package_project,
                       release_prep, task_plan, workspace_meta)

SWAP_SCRIPT = ROOT / "tools" / "character_swap" / "build.py"
SWAP_STAGES = ("dump", "tex", "glb", "import")


def _configured_path_warnings() -> list[dict]:
    """Paths the operator configured that no longer exist (never a red forge)."""
    warnings = []
    for var, want_dir in (("RESKATE_GAME", True), ("RESKATE_BLENDER", False)):
        value = os.environ.get(var)
        if value and not (Path(value).is_dir() if want_dir else Path(value).is_file()):
            warnings.append({"item": var, "problem": f"{var} points at a missing path: {value}",
                             "fix": f"Correct or clear {var}."})
    mcp_config = ROOT / "local-config" / "mcp-servers.json"
    if mcp_config.is_file():
        try:
            servers = json.loads(mcp_config.read_text(encoding="utf-8-sig")).get("mcpServers", {})
            for name, server in servers.items():
                for arg in server.get("args", []):
                    if str(arg).lower().endswith(".cmd") and not Path(arg).is_file():
                        warnings.append({"item": f"local-config/mcp-servers.json:{name}",
                                         "problem": f"MCP entry point no longer exists: {arg}",
                                         "fix": "Rerun Setup-Forge.cmd from this folder."})
        except (OSError, ValueError, AttributeError):
            warnings.append({"item": "local-config/mcp-servers.json", "problem": "unreadable",
                             "fix": "Rerun Setup-Forge.cmd from this folder."})
    return warnings


def _install_report() -> tuple[dict, list[dict]]:
    """This forge runs from its source checkout; report the PATH shim and that no skill ships."""
    shim = shutil.which(PROG)
    targets_here = None
    warnings = []
    if shim:
        try:
            text = Path(shim).read_text(encoding="utf-8", errors="replace").lower()
            targets_here = str(ROOT / "Forge.cmd").lower() in text or "uabs_launch.py" in text
        except OSError:
            targets_here = False
        if targets_here is False:
            warnings.append({"item": "path_shim", "problem": f"{shim} does not run this forge",
                             "fix": "Re-run the bundle installer so the shim points at this Forge.cmd."})
    return ({"runtime": "source checkout (no installed copy)", "root": str(ROOT),
             "skills": "none shipped; AGENTS.md is the agent contract", "path_shim": shim,
             "path_shim_targets_this_forge": targets_here}, warnings)


def doctor() -> dict:
    """Forge health (ok) kept apart from what this PC has (missing, each with a fix). Always exit 0."""
    studio = diagnostics()
    forge_checks = {
        "python_3_10_plus": sys.version_info >= (3, 10),
        "character_swap_scripts": SWAP_SCRIPT.is_file(),
        "blender_scripts": (ROOT / "tools" / "blender_preflight.py").is_file(),
    }
    missing = []
    if sys.platform != "win32":
        missing.append({"item": "Windows", "unlocks": "every Studio, Blender and game build",
                        "fix": "Run Studio and game builds on the Windows PC that has the game."})
    if not studio["bundled_toolkit_complete"]:
        absent = [k for k, v in studio["bundled_tool_presence"].items() if not v]
        missing.append({"item": "ReSkate Studio", "absent": absent,
                        "unlocks": "build-map, build-mod, deploy-mod, map-convert, launch-studio, character-swap import",
                        "fix": f"Place your own copy of ReSkate Studio in {STUDIO}."})
    elif sys.platform == "win32" and not project_cli():
        missing.append(STUDIO_UPDATE)
    if not studio["blender_executable"]:
        missing.append({"item": "Blender", "unlocks": "map-import, map-convert, blender-preflight, character-swap",
                        "fix": "Install Blender, or set RESKATE_BLENDER to blender.exe."})
    if not studio["game_directory"]:
        missing.append({"item": "ReSkate game folder", "unlocks": "build-map, build-mod, deploy-mod, character-swap",
                        "fix": "Set RESKATE_GAME to the ReSkate-managed game folder, or pass --game."})
    deps = swap_dependencies()
    if not deps["ok"]:
        missing.append({"item": "character-swap Python extra", "absent": deps["missing"],
                        "unlocks": "character-swap", "fix": "python -m pip install -e .[swap]"})
    install, install_warnings = _install_report()
    local = os.environ.get("LOCALAPPDATA")
    return {
        "name": "ReSkateForge", "version": __version__,
        "ok": all(forge_checks.values()), "forge_checks": forge_checks,
        "platform": sys.platform, "python": sys.version.split()[0],
        "missing": missing,
        "warnings": _configured_path_warnings() + install_warnings,
        "tools": {n: shutil.which(n) for n in ("blender", "git", "python", "py", "luau")},
        "studio": studio,
        "swap_dependencies": deps,
        "plugin_api": {"docs_fetched": table()["fetched"], "refresh": "python tools/refresh_plugin_api.py --check"},
        "install": install,
        "reskate_game_settings": str(Path(local) / "ReSkate" / "Game") if local else None,
        "notes": ["A missing game, Studio or Blender limits what can be built here; it is not a broken forge.",
                  "Forge does not patch or inject into game executables.",
                  "install --apply and deploy-mod need the real Mods folder; nothing is overwritten silently."],
        "next": f'{PROG} plan "<idea>"',
    }


def character_swap(config: str, stage: str, blender: str | None, game: str | None) -> dict:
    cfg = Path(config).resolve()
    stages = SWAP_STAGES if stage == "all" else tuple(s.strip() for s in stage.split(","))
    unknown = [s for s in stages if s not in SWAP_STAGES]
    if unknown:
        raise hinted(ValueError(f"Unknown character-swap stage: {', '.join(unknown)}"),
                     "Use all, or a comma list of dump, tex, glb, import.",
                     f"{PROG} character-swap {config} --stage all")
    if not cfg.is_file():
        raise hinted(FileNotFoundError(f"Swap config not found: {cfg}"),
                     "Pass a workspace's source/swap_config.json (format: docs/CHARACTER_SWAP.md).",
                     f'{PROG} plan "replace the skater with a character"')
    if "import" in stages and project_cli():
        # a current Studio imports into a project folder; its window and command line replaced cosmetic-mesh-import
        if stage != "all":
            raise hinted(ValueError("The installed ReSkate Studio has no cosmetic-mesh-import"),
                         "Build the GLB with dump,tex,glb, then bring it in with `studio import ... cosmetic-mesh`.",
                         f"{PROG} character-swap {config} --stage dump,tex,glb")
        stages = tuple(s for s in stages if s != "import")
    deps = swap_dependencies()
    if not deps["ok"]:
        raise hinted(OSError(f"character-swap needs Python packages: {', '.join(deps['missing'])}"),
                     "Install the swap extra into the Python that runs the forge.",
                     "python -m pip install -e .[swap]")
    command = [sys.executable, "-I", str(SWAP_SCRIPT), str(cfg), "--stage", ",".join(stages)]
    found_blender = find_blender(blender)
    found_game = find_game(game)
    if found_blender:
        command += ["--blender", str(found_blender)]
    if found_game:
        command += ["--game", str(found_game)]
    log = cfg.parent.parent / "build" / "character-swap.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    if log.exists():
        os.replace(log, log.with_name("character-swap.prev.log"))
    with log.open("w", encoding="utf-8") as stream:
        rc = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            cwd=ROOT, check=False).returncode
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    result = {"success": rc == 0, "returncode": rc, "config": str(cfg), "stages": list(stages),
              "blender": str(found_blender) if found_blender else None,
              "game": str(found_game) if found_game else None,
              "log": str(log), "tail": lines[-20:]}
    if rc == 0 and "import" in stages:
        result["next"] = f"{PROG} build-mod <Studio-exported .fbmod> --staging <new folder> --dry-run"
    elif rc == 0 and "glb" in stages and project_cli():
        result["next"] = f"{PROG} studio --dry-run import <project> {{game}} cosmetic-mesh <cosmetic of the mod> <build/item.glb>"
    return result


def run(args: argparse.Namespace) -> object:
    action = args.action
    if action == "doctor": return doctor()
    if action == "launch-studio": return launch_studio()
    if action == "studio-probe": return probe_compiler()
    if action == "plugin-api": return lookup(" ".join(args.query))
    if action == "studio":
        return run_studio(args.verb, game=args.game, log=Path(args.log) if args.log else None,
                          game_write=args.game_write, dry_run=args.dry_run)
    if action == "build-map":
        return build_map(Path(args.source), Path(args.output), game=args.game,
                         deploy=args.deploy, dry_run=args.dry_run)
    if action == "build-mod":
        return build_mod(Path(args.fbmod), Path(args.staging), game=args.game, dry_run=args.dry_run)
    if action == "deploy-mod":
        return deploy_mod(Path(args.staging), args.name, game=args.game, overwrite=args.overwrite,
                          dry_run=args.dry_run)
    if action in {"blender-preflight", "map-import", "map-convert", "install-blender-addon"}:
        return blender_job(action, Path(args.source) if getattr(args, "source", None) else None,
                           output=Path(args.output), blender=args.blender, dry_run=args.dry_run)
    if action == "plan": return task_plan(args.request)
    if action == "inspect-archive":
        result = inspect_mod_archive([Path(x) for x in args.parts])
        if args.output: json_write(Path(args.output), result)
        return result if args.verbose else {k: v for k, v in result.items() if k != "mods"} | {"mods": [{"folder": m["folder"], "kinds": m["kinds"], "entries": m["entries"]} for m in result["mods"]]}
    if action == "inspect-model":
        result = inspect_model_zip(Path(args.archive))
        if args.output: json_write(Path(args.output), result)
        return result if args.verbose else {k: v for k, v in result.items() if k != "textures"}
    if action == "stage-model":
        result = stage_model(Path(args.archive), Path(args.destination))
        return {"destination": args.destination, "models": len(result["models"]), "textures": result["texture_count"]}
    if action == "new":
        path = create_project(Path(args.root), args.name, args.kind, args.owner, args.description, args.version)
        return {"project": str(path), "kind": args.kind, "next": f"{PROG} validate {path}"}
    if action == "adopt-studio":
        paths = adopt_studio(Path(args.project), Path(args.from_dir))
        return {"adopted": paths, "count": len(paths)}
    if action == "validate":
        project = Path(args.project)
        meta = workspace_meta(project)
        return validate_mod(project / "mod", meta["owner"], meta["categories"])
    if action == "package": return package_project(Path(args.project), Path(args.output) if args.output else None, overwrite=args.overwrite)
    if action == "release-prep": return release_prep(Path(args.project))
    if action == "install": return install_preview(Path(args.project), Path(args.mods_dir), args.apply)
    if action == "character-swap":
        return character_swap(args.config, args.stage, args.blender, args.game)
    if action == "mcp":
        from .mcp import serve
        return serve()
    raise ValueError(f"Unsupported action: {action}")


class UsageError(Exception):
    def __init__(self, message: str, prog: str) -> None:
        super().__init__(message)
        self.prog = prog


class Parser(argparse.ArgumentParser):
    """Raise usage errors so main() can answer with the JSON envelope under --json."""

    def error(self, message: str):  # type: ignore[override]
        raise UsageError(message, self.prog)


def parser() -> argparse.ArgumentParser:
    p = Parser(prog=PROG, description="ReSkateForge: build/validate/package AI-assisted ReSkate mods. "
               "Every command prints JSON; --json (anywhere) also puts errors on stdout as one envelope.")
    p.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    sp = p.add_subparsers(dest="action", required=True, metavar="COMMAND")
    sp.add_parser("doctor", help="Forge health, what this PC has, and a fix per missing piece")
    sp.add_parser("launch-studio", help="Launch bundled ReSkate Studio on Windows")
    sp.add_parser("studio-probe", help="The verbs of the installed reskate_cli, and whether it builds project folders")
    q = sp.add_parser("studio", help="Run any verb of the installed reskate_cli, with a log; {game} becomes the game folder")
    q.add_argument("--game", help="ReSkate game directory (or RESKATE_GAME)")
    q.add_argument("--log", help="Fresh log file (default: local-config/logs)")
    q.add_argument("--game-write", action="store_true", help="Allow a verb that writes into the game's Mods folder; the game must be closed")
    q.add_argument("--dry-run", action="store_true", help="Show command; do not run it")
    q.add_argument("verb", nargs=argparse.REMAINDER, metavar="VERB ...", help="The verb and its arguments")
    q = sp.add_parser("plugin-api", help="Look up plugin functions, events and permissions by name")
    q.add_argument("query", nargs="*", help="A word such as skater, camera, trick_landed; none lists the tables")
    q = sp.add_parser("build-map", help="Compile a .blend through bundled ReSkate Studio CLI (verified BAT syntax)")
    q.add_argument("source", help="Existing .blend map scene")
    q.add_argument("--output", required=True, help="Fresh game-map build directory")
    q.add_argument("--game", help="Local ReSkate game directory; defaults to RESKATE_GAME or discovered local folder")
    q.add_argument("--deploy", action="store_true", help="Also deploy into the game; game must be closed")
    q.add_argument("--dry-run", action="store_true", help="Show command; do not run external executable")
    q = sp.add_parser("build-mod", help="Compile a Studio-exported .fbmod with reskate_cli compile-mod")
    q.add_argument("fbmod", help="Existing .fbmod exported from ReSkate Studio")
    q.add_argument("--staging", required=True, help="Fresh staging folder (compile-mod writes <staging>/Patch)")
    q.add_argument("--game", help="ReSkate game directory (or RESKATE_GAME)")
    q.add_argument("--dry-run", action="store_true", help="Show command; do not run external executable")
    q = sp.add_parser("deploy-mod", help="Deploy a compiled staging folder into Mods/<Owner-Name> with reskate_cli deploy-mod")
    q.add_argument("staging", help="Staging folder written by build-mod")
    q.add_argument("--name", required=True, help="Owner-Name mod folder, e.g. YourTeam-My_Costume")
    q.add_argument("--game", help="ReSkate game directory (or RESKATE_GAME); the game must be closed")
    q.add_argument("--overwrite", action="store_true", help="Allow an existing Mods/<Owner-Name>; the forge deletes nothing")
    q.add_argument("--dry-run", action="store_true", help="Show command; do not run external executable")
    for name, description in (
        ("blender-preflight", "Read mesh/rig stats via Blender, detect missing textures"),
        ("map-import", "Import FBX/GLB/GLTF/OBJ into a new editable Blender map scene"),
        ("map-convert", "Run Studio's actual Blender map converter into its map.json handshake"),
        ("install-blender-addon", "Install/refresh the bundled Skate Map add-on in Blender"),
    ):
        q = sp.add_parser(name, help=description)
        if name != "install-blender-addon":
            q.add_argument("source")
        q.add_argument("--output", required=True)
        q.add_argument("--blender", help="Explicit blender.exe path (or RESKATE_BLENDER)")
        q.add_argument("--dry-run", action="store_true")
    q = sp.add_parser("plan", help="Route a natural-language idea to a realistic forge pipeline")
    q.add_argument("request")
    q = sp.add_parser("inspect-archive", help="Inspect a split archive in supplied sequential order without extracting")
    q.add_argument("parts", nargs="+", help="Parts in order (names may differ after uploads)")
    q.add_argument("--output", help="Write full JSON inventory")
    q.add_argument("--verbose", action="store_true", help="Print full file samples and manifests")
    q = sp.add_parser("inspect-model", help="Analyze a ZIP containing FBX and texture assets")
    q.add_argument("archive")
    q.add_argument("--output")
    q.add_argument("--verbose", action="store_true")
    q = sp.add_parser("stage-model", help="Extract allowed model files to a private workbench; never to public package")
    q.add_argument("archive")
    q.add_argument("destination")
    q = sp.add_parser("new", help="Create a new mod project with manifests, icon and starter files")
    q.add_argument("name")
    q.add_argument("--kind", choices=("plugin", "park", "map", "cosmetic"), required=True)
    q.add_argument("--owner", default=default_owner(), help="Thunderstore team name (default: RESKATE_OWNER, then local-config/owner.txt)")
    q.add_argument("--description", required=True)
    q.add_argument("--version", default="0.1.0")
    q.add_argument("--root", default="workspaces")
    q = sp.add_parser("adopt-studio", help="Bring authentic built data and version stamp into mod/")
    q.add_argument("project")
    q.add_argument("--from", dest="from_dir", required=True)
    q = sp.add_parser("validate", help="Validate content and Thunderstore categories")
    q.add_argument("project")
    q = sp.add_parser("package", help="Validate and produce a deterministic Thunderstore ZIP")
    q.add_argument("project")
    q.add_argument("--output")
    q.add_argument("--overwrite", action="store_true")
    q = sp.add_parser("release-prep", help="Write publication checks and validation results")
    q.add_argument("project")
    q = sp.add_parser("install", help="Preview or explicitly copy into a specified existing ReSkate Mods directory")
    q.add_argument("project")
    q.add_argument("--mods-dir", required=True)
    q.add_argument("--apply", action="store_true", help="Actually copy; without this flag makes no changes")
    q = sp.add_parser("character-swap", help="Fit a rigged FBX character onto the skate. skeleton and import it as a full-body costume (see docs/CHARACTER_SWAP.md)")
    q.add_argument("config", help="Workspace source/swap_config.json")
    q.add_argument("--stage", default="all", help="all, or a comma list of dump,tex,glb,import")
    q.add_argument("--blender", help="Explicit blender.exe (or RESKATE_BLENDER, then discovery)")
    q.add_argument("--game", help="skate. game folder (or RESKATE_GAME, then discovery)")
    sp.add_parser("mcp", help="Start MCP stdio server for Hermes, Codex, Claude, etc.")
    return p


def _emit(value: object, stream=None) -> None:
    stream = stream or sys.stdout
    if stream.isatty():
        text = json.dumps(value, indent=2, ensure_ascii=False, default=str)
    else:
        text = json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))
    print(text, file=stream)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if as_json and argv[:1] == ["--version"]:
        _emit({"name": "ReSkateForge", "version": __version__})
        return 0
    action = None
    try:
        args = parser().parse_args(argv)
        action = args.action
        result = run(args)
        if result is not None:
            _emit(result)
        return 1 if isinstance(result, dict) and (result.get("ready") is False or result.get("success") is False) else 0
    except UsageError as exc:
        if as_json:
            _emit({"error": str(exc), "fix": "Fix the arguments; the usage is in the help.",
                   "next": f"{exc.prog} --help"})
        else:
            print(f"usage error: {exc}\nrun: {exc.prog} --help", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, json.JSONDecodeError, TimeoutError) as exc:
        _emit(envelope(exc, action), None if as_json else sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
