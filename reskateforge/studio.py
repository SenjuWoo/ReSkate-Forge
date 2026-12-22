"""Verified Windows bridges to the user-bundled ReSkate Studio and Blender tools.

The map compiler argument contract comes from the bundled ``Build Skate Map.bat``;
``compile-mod``, ``deploy-mod`` and ``cosmetic-mesh-import`` come from runs of the
bundled CLI recorded in docs/CHARACTER_SWAP.md. Blender's command arguments come
from the bundled scripts themselves. Newer Studio releases work on a mod's project
folder from the command line (docs.reskate.dev/studio/command-line); ``project_cli``
asks the installed copy which kind it is, and ``run_studio`` runs any verb it has.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from .artifacts import NAME
from .errors import PROG, hinted


ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "ReSkate Studio"
STUDIO_EXE = STUDIO / "ReSkate Studio.exe"
STUDIO_CLI = STUDIO / "reskate_cli.exe"
BLENDER_TOOLS = STUDIO / "Native" / "Blender"
MAP_CONVERTER = BLENDER_TOOLS / "studio_map_import.py"
ADDON_INSTALLER = BLENDER_TOOLS / "install_studio_addon.py"
SKATE_ADDON = BLENDER_TOOLS / "sk8_map_export.py"


def default_owner() -> str:
    """The Thunderstore team name new projects are created under.

    It is yours, so it is not written into the source: set RESKATE_OWNER, or put
    the name on the first line of local-config/owner.txt (that folder is private
    and never committed). Without either, projects get a placeholder to replace.
    """
    name = os.environ.get("RESKATE_OWNER", "").strip()
    if name:
        return name
    try:
        lines = (ROOT / "local-config" / "owner.txt").read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        lines = []
    return next((line.strip() for line in lines if line.strip()), "YourTeam")


def _first_file(paths: list[Path | None]) -> Path | None:
    for candidate in paths:
        if candidate and candidate.is_file():
            return candidate.resolve()
    return None


def find_blender(override: str | None = None) -> Path | None:
    paths: list[Path | None] = []
    if override:
        return _first_file([Path(override)])
    env = os.environ.get("RESKATE_BLENDER")
    if env:
        paths.append(Path(env))
    from_path = shutil.which("blender")
    if from_path:
        paths.append(Path(from_path))
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        prefix = os.environ.get(key)
        if not prefix:
            continue
        base = Path(prefix)
        paths.append(base / "Steam" / "steamapps" / "common" / "Blender" / "blender.exe")
        paths += sorted((base / "Blender Foundation").glob("Blender */blender.exe"), reverse=True)
    return _first_file(paths)


def find_game(override: str | None = None) -> Path | None:
    if override:
        game = Path(override)
        return game.resolve() if game.is_dir() else None
    env = os.environ.get("RESKATE_GAME")
    candidates = ([Path(env)] if env else [])
    # This is only a fallback because the user's installed Studio displayed it.
    if sys.platform == "win32":
        candidates.append(Path(r"C:\Games\ReSkate"))
    for candidate in candidates:
        if candidate.is_dir():
            return candidate.resolve()
    return None


STUDIO_DOCS = "https://docs.reskate.dev/studio/command-line.md"
# verbs and flags that write into the game folder
GAME_WRITES = {"undo-install", "deploy-mod"}
GAME_WRITE_FLAGS = {"--install", "--deploy"}


def _cli_usage() -> str:
    """What reskate_cli prints without arguments: its list of verbs."""
    if sys.platform != "win32" or not STUDIO_CLI.is_file():
        return ""
    try:
        out = subprocess.run([str(STUDIO_CLI)], cwd=STUDIO, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=25, stdin=subprocess.DEVNULL, check=False)
        return out.stdout + out.stderr
    except (OSError, subprocess.SubprocessError):
        return ""


def project_cli() -> bool:
    """True when the installed Studio makes, fills, builds and packages a mod from the command line."""
    usage = _cli_usage()
    return "new-project" in usage and "verify-mod" in usage


STUDIO_UPDATE = {"item": "a current ReSkate Studio",
                 "unlocks": "cosmetics, models, textures, sounds, props and maps built and packaged without the Studio window",
                 "fix": "Replace the 'ReSkate Studio' folder of this forge with the current release (its command line then "
                        "has new-project, import, build and verify-mod)."}


def run_studio(args: list[str], *, game: str | None = None, log: Path | None = None, game_write: bool = False,
               dry_run: bool = False) -> dict:
    """Run one reskate_cli verb. ``{game}`` in the arguments becomes the game folder."""
    if not args:
        raise hinted(ValueError("Name a reskate_cli verb"), f"The verbs and their arguments: {STUDIO_DOCS}",
                     f"{PROG} studio-probe")
    writes = args[0] in GAME_WRITES or bool(GAME_WRITE_FLAGS & set(args))
    if writes and not game_write:
        raise hinted(ValueError(f"{args[0]} writes into the game's Mods folder"),
                     "Close the game, then repeat the command with --game-write before the verb.",
                     f"{PROG} studio --game-write --dry-run {subprocess.list2cmdline(args)}")
    if any("{game}" in a for a in args):
        found = str(_game(game))
        args = [a.replace("{game}", found) for a in args]
    command = [str(_studio_file(STUDIO_CLI)), *args]
    result = {"command": command, "writes_game_folder": writes, "dry_run": dry_run}
    if dry_run:
        return result
    _windows("studio")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = log or ROOT / "local-config" / "logs" / f"studio-{args[0]}-{stamp}.log"
    result.update(_run_logged(command, target.resolve(), cwd=STUDIO))
    if not result["success"]:
        result["fix"] = f"read output_tail; the verb's arguments are on {STUDIO_DOCS}"
    return result


COSMETIC_ROUTE = ("Verified on the bundled CLI: cosmetic-mesh-import (character-swap import stage), "
                  "compile-mod (build-mod) and deploy-mod (deploy-mod). Only the texture-slot import "
                  "(Model > Import mesh) and Export .fbmod need the Studio GUI. Nothing is verified in game yet.")


def diagnostics(blender: str | None = None, game: str | None = None) -> dict:
    found_blender = find_blender(blender)
    found_game = find_game(game)
    essentials = {
        "studio_executable": STUDIO_EXE.is_file(),
        "studio_cli": STUDIO_CLI.is_file(),
        "native_libraries": (STUDIO / "Native" / "dxcompiler.dll").is_file(),
        "map_converter": MAP_CONVERTER.is_file(),
        "blender_addon": SKATE_ADDON.is_file(),
        "blender_addon_installer": ADDON_INSTALLER.is_file(),
    }
    return {
        "platform": sys.platform,
        "bundled_studio_directory": str(STUDIO),
        "bundled_tool_presence": essentials,
        "bundled_toolkit_complete": all(essentials.values()),
        "blender_executable": str(found_blender) if found_blender else None,
        "game_directory": str(found_game) if found_game else None,
        "windows_build_ready": sys.platform == "win32" and all(essentials.values()) and bool(found_blender and found_game),
        "supported_automation": ["map-import", "map-convert", "build-map", "blender-preflight", "install-blender-addon",
                                 "launch-studio", "character-swap", "build-mod", "deploy-mod"],
        "limitation": COSMETIC_ROUTE,
    }


SWAP_MODULES = ("numpy", "PIL")


def swap_dependencies() -> dict:
    """Probe the character-swap extra the way character-swap runs it (``python -I``)."""
    probe = ("import importlib.util as u, json, sys; "
             f"print(json.dumps([m for m in {SWAP_MODULES!r} if u.find_spec(m) is None]))")
    try:
        out = subprocess.run([sys.executable, "-I", "-c", probe], capture_output=True, text=True,
                             timeout=20, stdin=subprocess.DEVNULL, check=False)
        missing = json.loads(out.stdout.strip() or "null")
    except (OSError, subprocess.SubprocessError, ValueError):
        missing = None
    if missing is None:
        return {"ok": False, "missing": list(SWAP_MODULES), "probe": "failed"}
    return {"ok": not missing, "missing": missing}


def _windows(command: str) -> None:
    if sys.platform != "win32":
        raise hinted(OSError(f"{command} requires Windows; this runtime is {sys.platform}."),
                     "Run this command on the Windows PC that has the game and ReSkate Studio.",
                     f"{PROG} doctor")


def _studio_file(path: Path) -> Path:
    if not path.is_file():
        raise hinted(FileNotFoundError(f"ReSkate Studio file missing: {path}"),
                     "Place your own copy of ReSkate Studio in the 'ReSkate Studio' folder of this forge.",
                     f"{PROG} doctor")
    return path.resolve()


def _game(game: str | None) -> Path:
    found = find_game(game)
    if not found:
        raise hinted(FileNotFoundError("No ReSkate game folder found."),
                     "Pass --game <ReSkate-managed game folder> or set RESKATE_GAME.", f"{PROG} doctor")
    return found


def _existing_file(path: Path, suffixes: tuple[str, ...] | None = None) -> Path:
    if not path.is_file():
        raise FileNotFoundError(f"Missing source file: {path}")
    if suffixes and path.suffix.lower() not in suffixes:
        raise ValueError(f"{path.name} must be one of {', '.join(suffixes)}")
    return path.resolve()


def _run_logged(command: list[str], report: Path, *, cwd: Path, timeout_seconds: int = 3600) -> dict:
    """Run a confirmed argument vector, collecting the full console output in a log."""
    if report.exists():
        raise FileExistsError(f"Refusing to overwrite an existing build log: {report}")
    report.parent.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc).isoformat()
    with report.open("x", encoding="utf-8") as log:
        try:
            outcome = subprocess.run(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL, timeout=timeout_seconds, check=False)
            rc = outcome.returncode
        except subprocess.TimeoutExpired as exc:
            raise TimeoutError(f"Command timed out after {timeout_seconds}s; inspect {report}") from exc
    # Read the tail without loading arbitrarily large compiler logs into memory.
    with report.open("rb") as stream:
        stream.seek(0, os.SEEK_END)
        stream.seek(max(0, stream.tell() - 24000))
        tail = stream.read().decode("utf-8", errors="replace")[-8000:]
    return {"returncode": rc, "success": rc == 0, "log": str(report),
            "command": command, "started_utc": started, "output_tail": tail}


def launch_studio() -> dict:
    _windows("launch-studio")
    executable = _studio_file(STUDIO_EXE)
    process = subprocess.Popen([str(executable)], cwd=STUDIO, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"started": True, "pid": process.pid, "executable": str(executable)}


def probe_compiler() -> dict:
    _windows("studio-probe")
    executable = _studio_file(STUDIO_CLI)
    usage = _cli_usage()
    current = project_cli()
    result = {"command": [str(executable)], "project_command_line": current, "usage": usage[-16000:], "docs": STUDIO_DOCS,
              "next": f"{PROG} studio --dry-run <verb> <arguments>"}
    if not current:
        result["update"] = STUDIO_UPDATE
    return result


def build_map(source: Path, package: Path, *, game: str | None = None, deploy: bool = False,
              dry_run: bool = False, log: Path | None = None) -> dict:
    """Execute the *exact* compile-map command documented in Build Skate Map.bat."""
    blend = _existing_file(source, (".blend",))
    game_dir = _game(game)
    cli = _studio_file(STUDIO_CLI)
    package = package.resolve()
    if package.exists():
        raise FileExistsError(f"Refusing to overwrite an existing map build: {package}")
    if package == game_dir or package.is_relative_to(game_dir):
        raise ValueError("Build output must not be inside the game directory")
    command = [str(cli), "compile-map", str(game_dir), str(blend), str(package)]
    if deploy:
        command.append("--deploy")
    result = {"command": command, "deploy": deploy, "package": str(package), "dry_run": dry_run}
    if dry_run:
        return result
    _windows("build-map")
    target_log = log or package.parent / (package.name + ".compile.log")
    result.update(_run_logged(command, target_log.resolve(), cwd=STUDIO))
    result["built_package_exists"] = package.exists()
    result["success"] = result["success"] and result["built_package_exists"]
    if not result["built_package_exists"]:
        result["output_warning"] = "Compiler did not create the requested package directory; review the log"
    return result


def _old_studio(verb: str) -> None:
    """compile-mod and deploy-mod belong to the older single-file Studio; the project build replaced them."""
    if project_cli():
        raise hinted(OSError(f"The installed ReSkate Studio has no {verb}: it builds project folders"),
                     "Convert an older .fbproject with `studio project-convert`, then use `studio build` with --package or --install.",
                     f'{PROG} plan "replace the skater with a character"')


def build_mod(fbmod: Path, staging: Path, *, game: str | None = None, dry_run: bool = False,
              log: Path | None = None) -> dict:
    """Run ``reskate_cli compile-mod <game> <staging> <mod.fbmod>`` (recorded run: docs/CHARACTER_SWAP.md)."""
    mod_file = _existing_file(fbmod, (".fbmod",))
    game_dir = _game(game)
    cli = _studio_file(STUDIO_CLI)
    staging = staging.resolve()
    if staging.exists():
        raise hinted(FileExistsError(f"Refusing to build over an existing staging folder: {staging}"),
                     "Pick a fresh --staging folder; the forge never compiles over an earlier build.",
                     f"{PROG} build-mod {fbmod} --staging <new folder> --dry-run")
    if staging == game_dir or staging.is_relative_to(game_dir):
        raise ValueError("Staging folder must not be inside the game directory")
    command = [str(cli), "compile-mod", str(game_dir), str(staging), str(mod_file)]
    result = {"command": command, "staging": str(staging), "dry_run": dry_run}
    if dry_run:
        return result
    _windows("build-mod")
    _old_studio("compile-mod")
    target_log = log or staging.parent / (staging.name + ".compile.log")
    result.update(_run_logged(command, target_log.resolve(), cwd=STUDIO))
    result["patch_exists"] = (staging / "Patch").is_dir()
    result["success"] = result["success"] and result["patch_exists"]
    if not result["patch_exists"]:
        result["output_warning"] = "Compiler did not create <staging>/Patch; review the log"
    else:
        result["next"] = f"{PROG} deploy-mod {staging} --name <Owner-Name> --dry-run"
    return result


def deploy_mod(staging: Path, name: str, *, game: str | None = None, overwrite: bool = False,
               dry_run: bool = False, log: Path | None = None) -> dict:
    """Run ``reskate_cli deploy-mod <game> <staging> <Owner-Name>`` into the game's Mods folder.

    An existing ``Mods/<Owner-Name>`` is refused unless ``overwrite``; even then the
    forge deletes nothing itself, it only lets the Studio CLI deploy over it.
    """
    stage = staging.resolve()
    if not stage.is_dir():
        raise hinted(NotADirectoryError(f"Staging folder missing: {stage}"),
                     "Compile the .fbmod into a staging folder first.",
                     f"{PROG} build-mod <mod.fbmod> --staging {staging} --dry-run")
    owner, sep, mod_name = name.partition("-")
    if not sep or not NAME.fullmatch(owner) or not NAME.fullmatch(mod_name) or len(name) > 64:
        raise hinted(ValueError(f"Not an Owner-Name mod folder name: {name}"),
                     "Use Owner-Name: letters, digits and underscores on each side, 64 characters at most.",
                     f"{PROG} deploy-mod {staging} --name YourTeam-Mod_Name --dry-run")
    game_dir = _game(game)
    cli = _studio_file(STUDIO_CLI)
    target = game_dir / "Mods" / name
    if target.exists() and not overwrite:
        raise hinted(FileExistsError(f"Mods folder already exists: {target}"),
                     "Pass --overwrite to let the Studio CLI deploy over it (the forge deletes nothing), or pick another name.",
                     f"{PROG} deploy-mod {staging} --name {name} --overwrite --dry-run")
    command = [str(cli), "deploy-mod", str(game_dir), str(stage), name]
    result = {"command": command, "target": str(target), "target_exists": target.exists(),
              "overwrite": overwrite, "dry_run": dry_run}
    if dry_run:
        return result
    _windows("deploy-mod")
    _old_studio("deploy-mod")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target_log = log or stage.parent / f"{stage.name}.deploy-{stamp}.log"
    result.update(_run_logged(command, target_log.resolve(), cwd=STUDIO))
    result["deployed"] = target.is_dir()
    result["success"] = result["success"] and result["deployed"]
    if not result["deployed"]:
        result["output_warning"] = "Deploy did not create the Mods folder; review the log"
    return result


def blender_job(kind: str, source: Path | None = None, *, output: Path,
                blender: str | None = None, log: Path | None = None, dry_run: bool = False) -> dict:
    blender_path = find_blender(blender)
    if not blender_path:
        raise hinted(FileNotFoundError("Blender executable unavailable."),
                     "Pass --blender <blender.exe> or set RESKATE_BLENDER.", f"{PROG} doctor")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {output}")
    python_script: Path
    flags: list[str] = []
    if kind == "blender-preflight":
        if source is None:
            raise ValueError("blender-preflight requires a source")
        source = _existing_file(source, (".fbx", ".glb", ".gltf", ".obj", ".blend"))
        python_script = ROOT / "tools" / "blender_preflight.py"
        flags = ["--input", str(source), "--report", str(output)]
    elif kind == "map-import":
        if source is None:
            raise ValueError("map-import requires a source")
        source = _existing_file(source, (".fbx", ".glb", ".gltf", ".obj"))
        if output.suffix.lower() != ".blend":
            raise ValueError("map-import output must end in .blend")
        python_script = ROOT / "tools" / "blender_map_ingest.py"
        flags = ["--input", str(source), "--output", str(output)]
    elif kind == "map-convert":
        if source is None:
            raise ValueError("map-convert requires a source")
        source = _existing_file(source, (".fbx", ".blend"))
        python_script = _studio_file(MAP_CONVERTER)
        flags = ["--input", str(source), "--output", str(output)]
    elif kind == "install-blender-addon":
        python_script = _studio_file(ADDON_INSTALLER)
        flags = ["--addon", str(_studio_file(SKATE_ADDON)), "--result", str(output)]
    else:
        raise ValueError(f"Unsupported Blender job: {kind}")
    script = _existing_file(python_script)
    command = [str(blender_path), "--background", "--python", str(script), "--", *flags]
    result = {"command": command, "output": str(output), "dry_run": dry_run}
    if dry_run:
        return result
    _windows(kind)
    target_log = log or output.parent / (output.name + ".blender.log")
    result.update(_run_logged(command, target_log.resolve(), cwd=ROOT))
    result["output_exists"] = output.exists()
    if kind == "map-convert":
        result["map_json_exists"] = (output / "map.json").is_file()
        result["success"] = result["success"] and result["map_json_exists"]
    else:
        result["success"] = result["success"] and result["output_exists"]
    if not result["success"] and result["returncode"] == 0:
        result["output_warning"] = "Process exited zero but expected output was missing; inspect the log"
    return result
