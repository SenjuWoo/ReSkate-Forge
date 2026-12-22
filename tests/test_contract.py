"""The agent contract in AGENTS.md, held true by running it."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CEILING = 8 * 1024


def forge(*args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "reskateforge", *args], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=timeout)


def pyproject_version() -> str:
    return re.search(r'(?m)^version\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8")).group(1)


def tracked() -> list[str]:
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True)
    return [n for n in out.stdout.decode("utf-8").split("\0") if n]


class VersionTests(unittest.TestCase):
    def test_one_version_source(self):
        from reskateforge import __version__
        self.assertEqual(__version__, pyproject_version())
        proc = forge("--version")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), f"reskate-forge {pyproject_version()}")
        self.assertEqual(json.loads(forge("--json", "--version").stdout)["version"], pyproject_version())

    def test_mcp_reports_the_same_version(self):
        wire = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
        proc = subprocess.run([sys.executable, "-m", "reskateforge", "mcp"], cwd=ROOT, input=wire, text=True,
                              capture_output=True, timeout=30)
        self.assertEqual(json.loads(proc.stdout)["result"]["serverInfo"]["version"], pyproject_version())

    def test_mcp_tool_errors_carry_the_envelope(self):
        wire = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": "forge_validate", "arguments": {"project": "nope"}}}) + "\n"
        proc = subprocess.run([sys.executable, "-m", "reskateforge", "mcp"], cwd=ROOT, input=wire, text=True,
                              capture_output=True, timeout=30)
        result = json.loads(proc.stdout)["result"]
        self.assertTrue(result["isError"])
        self.assertTrue(json.loads(result["content"][0]["text"])["next"].startswith("reskate-forge new"))

    def test_changelog_has_the_release_builder_section(self):
        sys.path.insert(0, str(ROOT / "tools"))
        try:
            import build_distribution
        finally:
            sys.path.pop(0)
        self.assertTrue(build_distribution.release_notes(pyproject_version()).strip())


class DoctorAndListingTests(unittest.TestCase):
    def test_doctor_separates_forge_health_from_the_pc(self):
        proc = forge("doctor")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertLess(len(proc.stdout.encode("utf-8")), CEILING)
        self.assertEqual(len(proc.stdout.strip().splitlines()), 1, "compact JSON when stdout is not a terminal")
        data = json.loads(proc.stdout)
        self.assertEqual(data["version"], pyproject_version())
        self.assertIs(data["ok"], True)
        for item in data["missing"]:
            self.assertTrue(item["fix"], item)
        self.assertIn("path_shim_targets_this_forge", data["install"])
        self.assertIn("swap_dependencies", data)
        self.assertTrue(data["next"].startswith("reskate-forge "))

    def test_doctor_names_a_fix_for_each_missing_piece(self):
        from reskateforge import cli
        with mock.patch.object(cli, "diagnostics", return_value={
                "bundled_toolkit_complete": False, "bundled_tool_presence": {"studio_cli": False},
                "blender_executable": None, "game_directory": None}), \
             mock.patch.object(cli, "swap_dependencies", return_value={"ok": False, "missing": ["numpy"]}), \
             mock.patch.dict(os.environ, {"RESKATE_GAME": str(ROOT / "no-such-game")}):
            data = cli.doctor()
        items = {m["item"] for m in data["missing"]}
        self.assertTrue({"ReSkate Studio", "Blender", "ReSkate game folder", "character-swap Python extra"} <= items)
        self.assertTrue(data["ok"], "a missing game or tool is not a broken forge")
        self.assertIn("RESKATE_GAME", [w["item"] for w in data["warnings"]])

    def test_listings_stay_under_the_byte_ceiling(self):
        for args in (("--help",), ("plan", "replace the skater with a character"), ("plan", "a map")):
            proc = forge(*args)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertLess(len(proc.stdout.encode("utf-8")), CEILING, args)

    def test_plan_names_character_swap(self):
        data = json.loads(forge("plan", "replace skater with a character").stdout)
        self.assertEqual(data["classification"], "cosmetic")
        self.assertIn("character-swap", " ".join(data["steps"]))


class ErrorEnvelopeTests(unittest.TestCase):
    def assert_envelope(self, proc, next_command):
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stderr, "")
        lines = proc.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, proc.stdout)
        data = json.loads(lines[0])
        self.assertTrue(data["error"] and data["fix"])
        self.assertEqual(data["next"], next_command)
        return data

    def test_usage_errors_under_json(self):
        self.assert_envelope(forge("--json", "build-mod"), "reskate-forge build-mod --help")
        self.assert_envelope(forge("deploy-mod", "--json", "x"), "reskate-forge deploy-mod --help")
        self.assert_envelope(forge("--json"), "reskate-forge --help")
        self.assert_envelope(forge("--json", "frobnicate"), "reskate-forge --help")
        self.assert_envelope(forge("--json", "new", "X", "--kind", "skin", "--description", "d"),
                             "reskate-forge new --help")

    def test_runtime_errors_under_json_name_the_next_command(self):
        data = self.assert_envelope(forge("--json", "validate", "nope"),
                                    'reskate-forge new <Name> --kind plugin --description "<what it does>"')
        self.assertIn("Not a ReSkateForge project", data["error"])

    def test_errors_without_json_go_to_stderr(self):
        proc = forge("validate", "nope")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, "")
        self.assertIn("next", json.loads(proc.stderr))
        usage = forge("build-mod")
        self.assertEqual(usage.returncode, 2)
        self.assertIn("reskate-forge build-mod --help", usage.stderr)

    def test_check_failure_exits_1(self):
        with tempfile.TemporaryDirectory() as td:
            made = forge("new", "Exit_Probe", "--kind", "plugin", "--owner", "ExampleOwner",
                         "--description", "exit code probe", "--root", td)
            self.assertEqual(made.returncode, 0, made.stderr)
            project = Path(td) / "Exit_Probe"
            self.assertEqual(forge("validate", str(project)).returncode, 0)
            (project / "mod" / "evil.dll").write_bytes(b"MZ")
            self.assertEqual(forge("validate", str(project)).returncode, 1)


class CharacterSwapTests(unittest.TestCase):
    def test_missing_config_is_one_envelope_not_a_traceback(self):
        proc = forge("--json", "character-swap", "nope.json")
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("Swap config not found", data["error"])
        self.assertEqual(proc.returncode, 2)

    def test_unknown_stage_is_refused(self):
        proc = forge("--json", "character-swap", "nope.json", "--stage", "dump,bake")
        self.assertIn("Unknown character-swap stage", json.loads(proc.stdout)["error"])

    def test_builder_itself_fails_in_one_line(self):
        proc = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "character_swap" / "build.py"), "nope.json"],
                              capture_output=True, text=True, timeout=60)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1, proc.stderr)

    def test_run_is_logged_with_a_bounded_tail(self):
        from reskateforge import cli

        def fake_run(command, stdout, **kwargs):
            for i in range(30):
                stdout.write(f"line {i}\n")
            return subprocess.CompletedProcess(command, 0)

        with tempfile.TemporaryDirectory() as td:
            config = Path(td) / "Ws" / "source" / "swap_config.json"
            config.parent.mkdir(parents=True)
            config.write_text("{}", encoding="utf-8")
            with mock.patch.object(cli, "swap_dependencies", return_value={"ok": True, "missing": []}), \
                 mock.patch.object(cli, "project_cli", return_value=False), \
                 mock.patch.object(cli.subprocess, "run", side_effect=fake_run) as run:
                result = cli.character_swap(str(config), "glb,import", None, None)
            command = run.call_args.args[0]
            self.assertEqual(command[1], "-I")
            self.assertEqual(command[command.index("--stage") + 1], "glb,import")
            self.assertTrue(result["success"])
            # The CLI resolves the workspace; a Windows temp dir can be an 8.3 short name.
            self.assertEqual(Path(result["log"]).resolve(), (Path(td) / "Ws" / "build" / "character-swap.log").resolve())
            self.assertEqual(len(result["tail"]), 20)
            self.assertIn("build-mod", result["next"])


class AgentSurfaceTests(unittest.TestCase):
    def test_claude_md_is_the_pointer(self):
        self.assertEqual((ROOT / "CLAUDE.md").read_text(encoding="utf-8").strip(), "@AGENTS.md")

    def test_agents_md_is_small_and_names_real_commands(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertLess(len(text.encode("utf-8")), 6 * 1024)
        from reskateforge.cli import parser
        commands = set(next(a for a in parser()._actions if a.dest == "action").choices)
        named = set(re.findall(r"reskate-forge ([a-z][a-z-]+)", text))
        self.assertTrue(named, "AGENTS.md names the entry commands")
        self.assertEqual(named - commands, set())
        for flag in ("--json", "--dry-run", "--version"):
            self.assertIn(flag, text)

    def test_mcp_tools_and_cli_actions_agree(self):
        from reskateforge.cli import parser
        from reskateforge.mcp import FIELDS, TOOLS
        commands = set(next(a for a in parser()._actions if a.dest == "action").choices)
        self.assertEqual({t["name"] for t in TOOLS}, set(FIELDS))
        self.assertEqual(set(FIELDS.values()) - commands, set())

    def test_records_follow_the_fleet_shape(self):
        self.assertFalse((ROOT / "ROADMAP.md").exists())
        for name in ("STATE.md", "PLAN.md", "QUALITY.md", "AGENTS.md"):
            self.assertTrue((ROOT / name).is_file(), name)
        quality = (ROOT / "QUALITY.md").read_text(encoding="utf-8")
        self.assertRegex(quality, rf"(?m)^Version: {re.escape(pyproject_version())}\s*$")
        self.assertNotIn("[x]", (ROOT / "PLAN.md").read_text(encoding="utf-8"), "finished rows leave PLAN.md")


class PublicTextTests(unittest.TestCase):
    """Public tracked text names only SenjuWoo: no other handle, user name, home path or drive layout."""

    GITHUB_ALLOWED = {"SenjuWoo", "Dingo-Shenanigans"}  # the owner; the ReSkate project referenced in docs/SOURCES.md
    RULES = (
        (re.compile(r"(?i)\b[a-z]:\\users\\"), "Windows home path"),
        (re.compile(r"(?i)(?<![\w.])/(?:home|Users)/[a-z]"), "home path"),
        (re.compile(r"\b[D-Zd-z]:[\\/]"), "drive layout"),
        (re.compile(r"(?i)\bC:\\\\?(?!Games\\\\?ReSkate|Program Files|Windows)\w"), "drive path"),
    )

    def private_names(self) -> list[str]:
        # Names that must never ship are kept out of the repository too: one per line in an ignored file.
        guard = ROOT / "local-config" / "public-guard.txt"
        if not guard.is_file():
            return []
        return [line.strip().lower() for line in guard.read_text(encoding="utf-8").splitlines() if line.strip()]

    def test_tracked_text_is_public(self):
        names = self.private_names()
        problems = []
        for name in tracked():
            path = ROOT / name
            if not path.is_file() or path.suffix.lower() in {".png", ".jpg", ".ico", ".zip"}:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for rule, label in self.RULES:
                for match in rule.finditer(text):
                    problems.append(f"{name}: {label}: {match.group(0)!r}")
            for handle in re.findall(r"github\.com/([A-Za-z0-9-]+)", text):
                if handle not in self.GITHUB_ALLOWED:
                    problems.append(f"{name}: GitHub handle {handle}")
            lowered = text.lower()
            problems += [f"{name}: private name #{i}" for i, n in enumerate(names) if n in lowered]
        self.assertEqual(problems, [])


class DistributionTests(unittest.TestCase):
    def test_release_archive_is_tracked_files_only_and_ships_what_docs_name(self):
        with tempfile.TemporaryDirectory() as td:
            proc = subprocess.run([sys.executable, str(ROOT / "tools" / "build_distribution.py"), td],
                                  capture_output=True, text=True, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            version = pyproject_version()
            asset = Path(td) / f"ReSkate-Forge-{version}.zip"
            with zipfile.ZipFile(asset) as archive:
                names = {n.split("/", 1)[1] for n in archive.namelist()}
            sums = (Path(td) / "SHA256SUMS.txt").read_text(encoding="utf-8")
            self.assertTrue(sums.endswith(f" *{asset.name}\n"))
            self.assertTrue((Path(td) / "release-notes.md").read_text(encoding="utf-8").strip())
        for private in ("ReSkate Studio/", "local-config/", "workspaces/"):
            self.assertFalse([n for n in names if n.startswith(private)], private)
        expected = {n for n in tracked() if (ROOT / n).is_file()}
        self.assertEqual(names, expected)
        documented = set()
        for doc in ("README.md", "AGENTS.md", "docs/CHARACTER_SWAP.md", "docs/RELEASE.md"):
            text = (ROOT / doc).read_text(encoding="utf-8")
            documented |= set(re.findall(r"`((?:docs|tools|examples|reskateforge)/[\w./-]+\.\w+|[\w-]+\.(?:cmd|ps1))`", text))
        self.assertTrue(documented)
        self.assertEqual(sorted(documented - names), [])


@unittest.skipUnless(sys.platform == "win32", "Forge.cmd is the Windows launcher")
class LauncherTests(unittest.TestCase):
    def run_cmd(self, command_line: str, stdin_bytes: bytes | None) -> str:
        with tempfile.TemporaryFile() as out:
            proc = subprocess.Popen(command_line, stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT)
            try:
                if stdin_bytes is not None:
                    proc.stdin.write(stdin_bytes)
                    proc.stdin.flush()
                proc.wait(timeout=60)  # stdin stays open: a pause would hang here
            finally:
                proc.stdin.close()
                if proc.poll() is None:
                    proc.kill()
            out.seek(0)
            return out.read().decode("utf-8", errors="replace")

    def test_bare_launch_from_a_shell_does_not_pause(self):
        output = self.run_cmd(f'cmd.exe /d /c ""{ROOT / "Forge.cmd"}""', None)
        self.assertIn('"name":"ReSkateForge"', output)
        self.assertNotIn("Press any key", output)

    def test_explorer_double_click_still_pauses(self):
        output = self.run_cmd(f'cmd.exe /d /c ""{ROOT / "Forge.cmd"}" "', b"x\r\n")
        self.assertIn("Press any key", output)


if __name__ == "__main__":
    unittest.main()
