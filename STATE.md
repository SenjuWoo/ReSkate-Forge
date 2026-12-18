# State

- Version: 0.3.1 (pyproject.toml is the only version file). Released: 0.3.1 as a GitHub pre-release (tag `v0.3.1` on `2a4f1a8`, assets `ReSkate-Forge-0.3.1.zip` and `SHA256SUMS.txt`); pre-release until an in-game check passes. 0.3.1 changes AGENTS.md only (learning loop); rollback 0.3.0 (tag `v0.3.0` on `39753b4`).
- What it is: a CLI and an opt-in MCP server for ReSkate mods: archive inspection, workspace scaffolding for plugins, parks, maps and cosmetics, static validation, Thunderstore packaging, and bridges to ReSkate Studio's own compiler and Blender tools.

## Last known good

- Gate: `python -m unittest discover -s tests` passes on the release commit (see its output for counts); CI runs it on Python 3.10, 3.12 and 3.14 (Ubuntu) and 3.14 (Windows).
- Release 0.3.1 (`2a4f1a8`): "ReSkateForge checks" and CodeQL green on that SHA, Dependabot, code-scanning and secret-scanning alerts 0, the downloaded zip matches `SHA256SUMS.txt` (sha256 `fb0324c33d47851ca5e3b8cbb7243159f95391ac063ae2034f232c3655aecca6`), `reskate-forge doctor` reports version 0.3.1, `ok` and `path_shim_targets_this_forge` true.
- Release 0.3.0 (`39753b4`): "ReSkateForge checks" and CodeQL green on that SHA, Dependabot, code-scanning and secret-scanning alerts 0, the published zip matches `SHA256SUMS.txt` and holds exactly the tracked files, `reskate-forge doctor` on the maintainer's PC reports `ok` and `path_shim_targets_this_forge` true.
- Cosmetic route run on the maintainer's PC (0.2.0 code plus hand-run Studio CLI steps): `character-swap` produced the GLB and the `.fbproject` (Studio `cosmetic-mesh-import`), Studio GUI import added the textures and exported the `.fbmod`, `reskate_cli compile-mod` wrote the staging `Patch`, `reskate_cli deploy-mod` installed it into the game's `Mods` folder with a build stamp matching other working mods, and `adopt-studio` plus `package` gave a zip that validates ready. Since 0.3.0 the two Studio CLI steps are `build-mod` and `deploy-mod`; those wrappers are tested by dry run only.
- Plugin route: `new`, `validate`, `package` on Windows and Linux (CI smoke).

## Not verified

- Anything in game. No mod built with this kit has been loaded and inspected in ReSkate yet.
- A live `build-map` compile and the Studio Blender converter (bridges tested by dry run).
- Whether baked skin tone, eyebrows and lips read well under the game's shader.

## Dead ends

- Re-importing a mesh in the Studio GUI onto a CLI-created cosmetic item fails ("Rig dependency partition is unavailable"); create a new cosmetic on the donor instead.
- Animation-export FBX rigs are rejected by `cosmetic-mesh-import` ("bind pose differs at AITrajectory"); the bind must equal the costume render skeleton.
- Paid-store donors (Isaac Clarke, Mocap Suit): a costume on them fails for players without the bundle.

## Next

- The operator's in-game check of the deployed cosmetic and one plugin, then record the `logs\ReSkate.log` evidence here (PLAN.md).

## Map

- `reskateforge/` CLI, MCP, validators, Studio bridges; `tools/` Blender scripts and `tools/character_swap/`; `tests/`; `docs/` design, release rules, character swap.
- Private and ignored: `ReSkate Studio/` (operator's Studio copy), `workspaces/` (sources and builds), `local-config/` (owner name, MCP config, private notes).

## Commands

`reskate-forge doctor`, `reskate-forge plan "<idea>"`, `reskate-forge --help`; release steps in AGENTS.md.
