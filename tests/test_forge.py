import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from reskateforge.artifacts import json_write
from reskateforge.inspect import SegmentedReader, inspect_mod_archive, safe_zip_name, zip_security_checks
from reskateforge.validate import validate_mod
from reskateforge.workflow import create_project, package_project, release_prep, task_plan


class ForgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def make_plugin(self):
        return create_project(self.base, "Test_HUD", "plugin", "ExampleOwner", "A practical passive HUD", "1.0.0")

    def test_plugin_package_and_reproducible_zip(self):
        p = self.make_plugin()
        report = validate_mod(p / "mod", "ExampleOwner", ["Mods", "Plugins"])
        self.assertTrue(report["ready"], report)
        first = package_project(p)
        package = Path(first["package"])
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        second = package_project(p, overwrite=True)
        self.assertEqual(digest, hashlib.sha256(package.read_bytes()).hexdigest())
        self.assertEqual(first["bytes"], second["bytes"])
        with zipfile.ZipFile(package) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual([], zip_security_checks(z))
            self.assertEqual(json.loads(z.read("reskate-plugin.json"))["api"], 1)
            self.assertIn("gw hud", z.read("plugin/main.lua").decode("utf-8"))
        report = release_prep(p)
        self.assertTrue((p / "RELEASE_CHECKLIST.md").exists())
        self.assertTrue(report["validation"]["ready"])

    def test_plugin_rejects_windows_program(self):
        p = self.make_plugin()
        (p / "mod" / "evil.js").write_text("not okay", encoding="utf-8")
        result = validate_mod(p / "mod", "ExampleOwner", ["Mods", "Plugins"])
        self.assertFalse(result["ready"])
        self.assertIn("plugin-program", [x["code"] for x in result["issues"]])
        with self.assertRaises(ValueError): package_project(p)

    def test_category_gate(self):
        p = self.make_plugin()
        result = validate_mod(p / "mod", "ExampleOwner", ["Mods"])
        self.assertFalse(result["ready"])
        self.assertIn("plugin-category", [x["code"] for x in result["issues"]])

    def test_game_data_needs_real_stamp(self):
        p = create_project(self.base, "Mesh", "cosmetic", "ExampleOwner", "New wearable mesh")
        (p / "mod" / "layout.toc").write_bytes(b"placeholder")
        result = validate_mod(p / "mod", "ExampleOwner", ["Mods", "Cosmetics"])
        self.assertFalse(result["ready"])
        self.assertIn("studio-stamp", [x["code"] for x in result["issues"]])

    def test_park_schema_and_bad_quaternion(self):
        p = create_project(self.base, "Skate_Park", "park", "ExampleOwner", "A rail park")
        self.assertTrue(validate_mod(p / "mod", "ExampleOwner", ["Mods"])["ready"])
        path = p / "mod" / "parks" / "bam.park.json"
        data = json.loads(path.read_text())
        data["maps"]["bam"][0]["rotation"] = [0, 0, 0, 0]
        json_write(path, data)
        result = validate_mod(p / "mod", "ExampleOwner", ["Mods"])
        self.assertFalse(result["ready"])
        self.assertIn("park-rotation", [x["code"] for x in result["issues"]])

    def test_map_strict_schema(self):
        p = create_project(self.base, "My_Map", "map", "ExampleOwner", "An imported skate map")
        json_write(p / "mod" / "reskate-levels.json", {"schema": 1, "levels": [
            {"asset": "levels/game/test/test", "displayName": "Test", "startPoints": ["spawn"]}]})
        result = validate_mod(p / "mod", "ExampleOwner", ["Mods", "Maps"])
        self.assertFalse(result["ready"], result)
        self.assertIn("map-no-build", [x["code"] for x in result["issues"]])
        data = json.loads((p / "mod" / "reskate-levels.json").read_text())
        data["levels"][0]["arbitrary"] = True
        json_write(p / "mod" / "reskate-levels.json", data)
        invalid = validate_mod(p / "mod", "ExampleOwner", ["Mods", "Maps"])
        self.assertFalse(invalid["ready"])
        self.assertIn("map-entry", [x["code"] for x in invalid["issues"]])

    def test_safe_zip_paths(self):
        for name in ("../evil", "/absolute", "safe//bad", "x\\bad", "C:/drive", "./dot"):
            self.assertFalse(safe_zip_name(name), name)
        self.assertTrue(safe_zip_name("Patch/Win32/map.cas"))

    def test_split_archive_without_concatenation(self):
        entire = self.base / "test.zip"
        with zipfile.ZipFile(entire, "w") as z:
            z.writestr("Mods/Alpha-Plugin/manifest.json", json.dumps({"name": "Plugin", "version_number": "1.0.0"}))
            z.writestr("Mods/Alpha-Plugin/reskate-plugin.json", '{"api":1,"entry":"plugin/main.lua"}')
            z.writestr("Mods/Alpha-Plugin/plugin/main.lua", 'reskate.log("hi")')
        binary = entire.read_bytes()
        splits = [self.base / "first.001", self.base / "middle.002", self.base / "final.003"]
        cuts = [binary[:17], binary[17:114], binary[114:]]
        for path, part in zip(splits, cuts): path.write_bytes(part)
        with SegmentedReader(splits) as stream:
            with zipfile.ZipFile(stream) as z:
                self.assertIn("Mods/Alpha-Plugin/manifest.json", z.namelist())
        result = inspect_mod_archive(splits)
        self.assertEqual(result["mod_count"], 1)
        self.assertIn("plugin", result["mods"][0]["kinds"])

    def test_natural_language_routing(self):
        self.assertEqual(task_plan("Swap skater with Kitana model", False)["classification"], "cosmetic")
        for request, kind in (("Import a Skater XL map", "map"), ("warehouse skatepark map with rails", "map"),
                              ("a rail park at the docks", "park"), ("plugin that shows a map of other players", "plugin"),
                              ("red hoodie with my logo", "cosmetic"), ("replace my skater with a goth girl", "cosmetic"), ("new kick sound for the ollie", "game-data"),
                              ("slow motion on a key bind", "plugin")):
            self.assertEqual(task_plan(request, False)["classification"], kind, request)
        self.assertIn("reskate.time.slow(speed)", task_plan("slow motion plugin")["api_matches"])

    def test_the_plan_follows_the_installed_studio(self):
        """An older Studio needs its window for a cosmetic; a current one goes from GLB to package without it."""
        old = " ".join(task_plan("replace skater with a character", False)["steps"])
        for command in ("inspect-model", "character-swap", "build-mod", "deploy-mod", "adopt-studio",
                        "validate", "package", "Import mesh", "Export .fbmod"):
            self.assertIn(command, old)
        current = task_plan("replace skater with a character", True)
        steps = " ".join(current["steps"])
        for verb in ("new-project", "cosmetic-mesh", "build WORK/NAME", "--package"):
            self.assertIn(verb, steps)
        self.assertNotIn("Studio window", steps)
        self.assertNotIn("better_route", current)

    def test_validate_reads_the_plugin_code_against_the_published_api(self):
        """A missing permission, an invented function and an unknown event only show in game otherwise."""
        p = self.make_plugin()
        manifest = p / "mod" / "reskate-plugin.json"
        def check(code, **fields):
            json_write(manifest, {"api": 1, "entry": "plugin/main.lua", **fields})
            (p / "mod/plugin/main.lua").write_text(code, encoding="utf-8")
            report = validate_mod(p / "mod", "ExampleOwner", ["Mods", "Plugins"])
            return report["ready"], {i["code"]: i["message"] for i in report["issues"]}
        ready, found = check('reskate.on("draw", function(d) end)\nreskate.time.slow(0.5)\n--[[ old\nreskate.chat.send("x") ]]\n', permissions=["overlay"])
        self.assertFalse(ready)
        self.assertIn('main.lua:2: reskate.time.slow needs "game.speed"', found["plugin-permission-missing"], "and the commented call is not one")
        ready, found = check('local s = reskate.skater\ns.get()\nreskate.player.speed()\nreskate.on("jump", f)\n', permissions=["skater.read", "chat.send"])
        self.assertTrue(ready, found)
        self.assertIn("reskate.skater.speed", found["plugin-api-unknown"])
        self.assertIn('"jump"', found["plugin-event-unknown"])
        self.assertIn("chat.send", found["plugin-permission-unused"])
        self.assertNotIn("skater.read", found["plugin-permission-unused"], "an aliased table counts as used")
        for fields, code in (({"permissions": ["skater.fly"]}, "plugin-permission-unknown"),
                             ({"permissions": ["effects.game"]}, "plugin-permission-pair"),
                             ({"permissions": ["net.http"], "domains": ["https://x.com/a"]}, "plugin-domains"),
                             ({"permissions": [], "domains": ["api.x.com"]}, "plugin-domains-permission")):
            ready, found = check('reskate.log("x")', **fields)
            self.assertFalse(ready)
            self.assertIn(code, found)

    def test_music_objects_and_variants_are_recognised_and_checked(self):
        p = create_project(self.base, "Pack", "cosmetic", "ExampleOwner", "Songs and pads")
        mod = p / "mod"
        json_write(mod / "reskate-music.json", {"schema": 1, "playlists": [{"name": "Mine", "songs": ["No dash"], "artwork": "a/b.png"}]})
        json_write(mod / "reskate-objects.json", {"schema": 1, "objects": [{"key": "bkrails_x", "title": "X"}]})
        json_write(mod / "reskate-plugin.json", {"api": 1, "entry": "plugin/main.lua", "variants": {"folder": "decks"}})
        (mod / "plugin").mkdir()
        (mod / "plugin/main.lua").write_text("reskate.log('x')", encoding="utf-8")
        (mod / "decks/wide").mkdir(parents=True)
        (mod / "decks/wide/layout.toc").write_bytes(b"x")
        report = validate_mod(mod, "ExampleOwner", ["Mods", "Plugins"])
        self.assertEqual(report["kinds"], ["plugin", "game-data", "variants", "music", "objects"])
        codes = {i["code"] for i in report["issues"]}
        self.assertLessEqual({"music-song", "music-artwork", "objects-object", "studio-stamp"}, codes)

    def test_mcp_protocol(self):
        wire = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "forge_plan", "arguments": {"request": "Make a skate map"}}}),
        ]) + "\n"
        proc = subprocess.run([sys.executable, "-m", "reskateforge", "mcp"], input=wire, text=True, capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        replies = [json.loads(s) for s in proc.stdout.splitlines()]
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "ReSkateForge")
        self.assertTrue(any(t["name"] == "forge_package" for t in replies[1]["result"]["tools"]))
        self.assertEqual(json.loads(replies[2]["result"]["content"][0]["text"])["classification"], "map")


class OwnerDefaultTests(unittest.TestCase):
    def test_owner_comes_from_the_environment_then_a_private_file_then_a_placeholder(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest import mock

        from reskateforge import studio

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with mock.patch.object(studio, "ROOT", root), mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("RESKATE_OWNER", None)
                self.assertEqual(studio.default_owner(), "YourTeam")
                (root / "local-config").mkdir()
                (root / "local-config" / "owner.txt").write_text("\n  TeamFromFile  \n", encoding="utf-8")
                self.assertEqual(studio.default_owner(), "TeamFromFile")
                os.environ["RESKATE_OWNER"] = "TeamFromEnv"
                self.assertEqual(studio.default_owner(), "TeamFromEnv")

    def test_new_owner_default_is_resolved_not_hardcoded(self):
        import os
        from unittest import mock

        from reskateforge import cli

        with mock.patch.dict(os.environ, {"RESKATE_OWNER": "TeamFromEnv"}):
            args = cli.parser().parse_args(["new", "X", "--kind", "plugin", "--description", "d"])
        self.assertEqual(args.owner, "TeamFromEnv")


if __name__ == "__main__":
    unittest.main()
