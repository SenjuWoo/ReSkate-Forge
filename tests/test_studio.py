"""Exercise argument contracts against isolated fake tools, never the user's game."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reskateforge import studio
from reskateforge.mcp import TOOLS, dispatch


# ReSkate Studio is not part of this repository. The three tests that read its
# own files run where a copy sits in "ReSkate Studio/" and say so where it does not.
needs_studio = unittest.skipUnless(studio.STUDIO_CLI.is_file() and studio.MAP_CONVERTER.is_file(),
                                   "ReSkate Studio is not installed beside the Forge")


class StudioTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.game = self.root / "Game"
        self.game.mkdir()
        self.scene = self.root / "World.blend"
        self.scene.write_bytes(b"BLENDER")
        self.fbx = self.root / "World.fbx"
        self.fbx.write_bytes(b"FBX")
        self.fake_cli = self.root / "reskate_cli.exe"
        self.fake_cli.write_bytes(b"fake exe")
        self.fake_blender = self.root / "blender.exe"
        self.fake_blender.write_bytes(b"fake exe")
        usage = patch.object(studio, "_cli_usage", return_value="usage: reskate_cli <compile-mod|deploy-mod|compile-map>")
        usage.start()
        self.addCleanup(usage.stop)

    def tearDown(self) -> None:
        self.temp.cleanup()

    @needs_studio
    def test_bundled_studio_present(self) -> None:
        info = studio.diagnostics()
        self.assertTrue(info["bundled_toolkit_complete"], info)
        self.assertTrue(studio.STUDIO_CLI.is_file())

    @needs_studio
    def test_map_build_matches_actual_bundled_bat(self) -> None:
        bat = (studio.STUDIO / "Build Skate Map.bat").read_text(encoding="utf-8")
        self.assertIn('compile-map "%GAME%" "%BLEND%" "%PACKAGE%" --deploy', bat)
        with patch.object(studio, "STUDIO_CLI", self.fake_cli):
            command = studio.build_map(self.scene, self.root / "Package", game=str(self.game),
                                       deploy=True, dry_run=True)["command"]
        self.assertEqual(command[1:], ["compile-map", str(self.game), str(self.scene),
                                       str(self.root / "Package"), "--deploy"])

    def test_map_build_no_overwrite_or_input_destruction(self) -> None:
        with patch.object(studio, "STUDIO_CLI", self.fake_cli):
            target = self.root / "Package"
            target.mkdir()
            with self.assertRaises(FileExistsError):
                studio.build_map(self.scene, target, game=str(self.game), dry_run=True)
            with self.assertRaises(ValueError):
                studio.build_map(self.scene, self.game / "Inside", game=str(self.game), dry_run=True)
            self.assertEqual(self.scene.read_bytes(), b"BLENDER")

    @needs_studio
    def test_blender_job_uses_real_bundled_flags(self) -> None:
        preview = studio.blender_job("blender-preflight", self.fbx, output=self.root / "preflight.json",
                                     blender=str(self.fake_blender), dry_run=True)
        self.assertEqual(preview["command"][-4:], ["--input", str(self.fbx),
                                                  "--report", str(self.root / "preflight.json")])
        imported = studio.blender_job("map-import", self.fbx, output=self.root / "import.blend",
                                      blender=str(self.fake_blender), dry_run=True)
        self.assertIn("blender_map_ingest.py", imported["command"][3])
        conversion = studio.blender_job("map-convert", self.scene, output=self.root / "handshake",
                                        blender=str(self.fake_blender), dry_run=True)
        self.assertEqual(conversion["command"][-4:], ["--input", str(self.scene),
                                                     "--output", str(self.root / "handshake")])
        addon = studio.blender_job("install-blender-addon", output=self.root / "addon.json",
                                   blender=str(self.fake_blender), dry_run=True)
        self.assertIn("--addon", addon["command"])

    def test_external_process_exit_and_outputs_are_checked(self) -> None:
        with patch.object(studio, "STUDIO_CLI", self.fake_cli), patch.object(studio.sys, "platform", "win32"):
            with patch.object(studio.subprocess, "run", return_value=type("Result", (), {"returncode": 0})()):
                result = studio.build_map(self.scene, self.root / "ExpectedBuild", game=str(self.game))
        self.assertFalse(result["success"])
        self.assertFalse(result["built_package_exists"])
        self.assertTrue(Path(result["log"]).exists())

    def test_studio_verbs_run_logged_and_game_writes_are_opt_in(self) -> None:
        with patch.object(studio, "STUDIO_CLI", self.fake_cli), patch.object(studio.sys, "platform", "win32"):
            for verb in (["build", "P", "{game}", "W", "--install"], ["undo-install", "{game}"]):
                with self.assertRaises(ValueError) as refused:
                    studio.run_studio(verb, game=str(self.game))
                self.assertIn("--game-write", refused.exception.next)
            allowed = studio.run_studio(["undo-install", "{game}"], game=str(self.game), game_write=True, dry_run=True)
            self.assertEqual(allowed["command"][1:], ["undo-install", str(self.game.resolve())])
            with patch.object(studio.subprocess, "run", return_value=type("Result", (), {"returncode": 3})()):
                failed = studio.run_studio(["check", "P"], log=self.root / "check.log")
            self.assertFalse(failed["success"])
            self.assertTrue(Path(failed["log"]).is_file())

    def test_a_current_studio_turns_the_old_verbs_away(self) -> None:
        """compile-mod, deploy-mod and cosmetic-mesh-import are gone from a Studio that builds project folders."""
        from reskateforge import cli
        fbmod = self.root / "Costume.fbmod"
        fbmod.write_bytes(b"FBMOD")
        config = self.root / "ws" / "source" / "swap_config.json"
        config.parent.mkdir(parents=True)
        config.write_text("{}", encoding="utf-8")
        usage = "new-project <folder> <title>\nverify-mod <mod folder> <game>"
        with patch.object(studio, "STUDIO_CLI", self.fake_cli), patch.object(studio.sys, "platform", "win32"), \
             patch.object(studio, "_cli_usage", return_value=usage):
            with self.assertRaises(OSError) as refused:
                studio.build_mod(fbmod, self.root / "staging", game=str(self.game))
            self.assertIn("studio build", refused.exception.fix)
            with self.assertRaises(ValueError):
                cli.character_swap(str(config), "glb,import", None, None)
            with patch.object(cli, "swap_dependencies", return_value={"ok": True, "missing": []}), \
                 patch.object(cli, "find_blender", return_value=None), patch.object(cli, "find_game", return_value=None), \
                 patch.object(cli.subprocess, "run", return_value=type("Result", (), {"returncode": 0})()):
                self.assertEqual(cli.character_swap(str(config), "all", None, None)["stages"], ["dump", "tex", "glb"])

    def test_build_mod_matches_recorded_compile_mod_contract(self) -> None:
        # reskate_cli compile-mod <game> <staging> <mod.fbmod> (docs/CHARACTER_SWAP.md, recorded run)
        fbmod = self.root / "Costume.fbmod"
        fbmod.write_bytes(b"FBMOD")
        staging = self.root / "staging"
        with patch.object(studio, "STUDIO_CLI", self.fake_cli):
            result = studio.build_mod(fbmod, staging, game=str(self.game), dry_run=True)
            self.assertEqual(result["command"][1:], ["compile-mod", str(self.game.resolve()), str(staging.resolve()),
                                                     str(fbmod.resolve())])
            self.assertFalse(staging.exists())
            staging.mkdir()
            with self.assertRaises(FileExistsError):
                studio.build_mod(fbmod, staging, game=str(self.game), dry_run=True)
            with self.assertRaises(ValueError):
                studio.build_mod(fbmod, self.game / "Inside", game=str(self.game), dry_run=True)
            with self.assertRaises(ValueError):
                studio.build_mod(self.scene, self.root / "other", game=str(self.game), dry_run=True)

    def test_build_mod_checks_the_patch_output(self) -> None:
        fbmod = self.root / "Costume.fbmod"
        fbmod.write_bytes(b"FBMOD")
        with patch.object(studio, "STUDIO_CLI", self.fake_cli), patch.object(studio.sys, "platform", "win32"):
            with patch.object(studio.subprocess, "run", return_value=type("Result", (), {"returncode": 0})()):
                result = studio.build_mod(fbmod, self.root / "staging", game=str(self.game))
        self.assertFalse(result["success"])
        self.assertFalse(result["patch_exists"])
        self.assertTrue(Path(result["log"]).name.endswith(".compile.log"))

    def test_deploy_mod_matches_recorded_contract_and_refuses_existing(self) -> None:
        # reskate_cli deploy-mod <game> <staging> <Owner-Name>
        staging = self.root / "staging"
        staging.mkdir()
        with patch.object(studio, "STUDIO_CLI", self.fake_cli):
            result = studio.deploy_mod(staging, "ExampleOwner-Costume", game=str(self.game), dry_run=True)
            self.assertEqual(result["command"][1:], ["deploy-mod", str(self.game.resolve()), str(staging.resolve()),
                                                     "ExampleOwner-Costume"])
            self.assertFalse(result["target_exists"])
            (self.game / "Mods" / "ExampleOwner-Costume").mkdir(parents=True)
            with self.assertRaises(FileExistsError) as refused:
                studio.deploy_mod(staging, "ExampleOwner-Costume", game=str(self.game), dry_run=True)
            self.assertIn("--overwrite", refused.exception.next)
            allowed = studio.deploy_mod(staging, "ExampleOwner-Costume", game=str(self.game),
                                        overwrite=True, dry_run=True)
            self.assertTrue(allowed["target_exists"])
            for bad in ("NoDash", "Bad-Name-Here", "A-" + "x" * 70, "Sp ace-Name"):
                with self.assertRaises(ValueError):
                    studio.deploy_mod(staging, bad, game=str(self.game), dry_run=True)
            with self.assertRaises(NotADirectoryError):
                studio.deploy_mod(self.root / "missing", "ExampleOwner-Costume", game=str(self.game), dry_run=True)

    def test_missing_game_error_names_fix_and_next(self) -> None:
        with patch.object(studio, "find_game", return_value=None), patch.object(studio, "STUDIO_CLI", self.fake_cli):
            with self.assertRaises(FileNotFoundError) as missing:
                studio.build_map(self.scene, self.root / "Pkg", dry_run=True)
        self.assertIn("RESKATE_GAME", missing.exception.fix)
        self.assertEqual(missing.exception.next, "reskate-forge doctor")

    def test_doctor_cosmetic_route_matches_verified_contracts(self) -> None:
        text = studio.diagnostics()["limitation"]
        for word in ("cosmetic-mesh-import", "compile-mod", "deploy-mod", "Import mesh", "Export .fbmod", "in game"):
            self.assertIn(word, text)
        self.assertNotIn("no unattended cosmetic", text)

    def test_mcp_exposes_verified_bridge_and_sane_defaults(self) -> None:
        tool_names = {t["name"] for t in TOOLS}
        self.assertTrue({"forge_studio_launch", "forge_build_map", "forge_map_import",
                         "forge_map_convert", "forge_install_blender_addon", "forge_install",
                         "forge_build_mod", "forge_deploy_mod", "forge_character_swap"} <= tool_names)
        staging = self.root / "staging"
        staging.mkdir()
        with patch.object(studio, "STUDIO_CLI", self.fake_cli):
            deploy = dispatch("forge_deploy_mod", {"staging": str(staging), "name": "ExampleOwner-Costume",
                                                   "game": str(self.game), "dry_run": True})
        self.assertFalse(deploy["overwrite"])
        with patch.object(studio, "STUDIO_CLI", self.fake_cli):
            result = dispatch("forge_build_map", {"source": str(self.scene), "output": str(self.root / "Map"),
                                                  "game": str(self.game), "dry_run": True})
        self.assertNotIn("--deploy", result["command"])
        self.assertEqual(result["dry_run"], True)
        self.assertTrue(json.dumps(result))


if __name__ == "__main__":
    unittest.main()
