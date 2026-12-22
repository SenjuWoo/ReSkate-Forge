# Changelog

## 0.4.0 - 2026-12-22

The forge now knows the plugin API and the whole ReSkate Studio command line.

- `validate` reads a plugin's code against the published API: a function or event used without its permission is an error with file and line, an unknown function, event or an unused permission is a warning. Permission names and the manifest's `domains`, `content` and `effects` rules are checked too. These mistakes showed up only in game before.
- New `plugin-api [word]` looks up the 330 functions, 33 events and 66 permissions with the page to read. The table is generated from the ReSkate docs by `tools/refresh_plugin_api.py`.
- New `studio <verb> ...` runs any verb of the installed `reskate_cli` with a log. `{game}` becomes the game folder, and verbs that write into the game need `--game-write`.
- `doctor` and `studio-probe` say whether the installed Studio builds mods from the command line. `plan` gives the route that fits it, and commands that a current Studio no longer has say what replaced them.
- `plan` tells plugins, maps, parks, cosmetics and game data (textures, sounds, animations, props, videos) apart by whole words, and lists matching API functions for a plugin idea.
- `validate` also checks `reskate-music.json`, `reskate-objects.json`, plugin variants and park map keys. `adopt-studio` accepts `reskate-music.json`.
- Generated icons draw every letter and digit; 15 of them were left out before.
- MCP tools `forge_studio` and `forge_plugin_api`.

## 0.3.1 - 2026-12-18

- AGENTS.md gains a Learning loop section: read `lesson-inbox/` before working and take each lesson on its merits; anything the next agent should not have to rediscover about another owner's tool, forge or skill goes to that owner with `lesson.py drop`, not only defects.

## 0.3.0 - 2026-12-15

The cosmetic route is wired as forge commands and the CLI gets an agent contract.

- New `build-mod MOD.fbmod --staging DIR` and `deploy-mod DIR --name Owner-Name` run Studio's `reskate_cli compile-mod` and `deploy-mod`, with `--dry-run`, a log beside the output, a fresh-staging check and a refusal of an existing `Mods/<Owner-Name>` unless `--overwrite`. MCP tools `forge_build_mod`, `forge_deploy_mod` and `forge_character_swap`.
- `character-swap` checks its config and the new `swap` extra (`pip install -e .[swap]`: numpy, Pillow) before running, uses the same Blender and game discovery as `doctor`, logs to `<workspace>/build/character-swap.log` and returns the last 20 lines instead of streaming. A bad config is one error line, not a traceback.
- `plan` for a character or cosmetic names the real route: `inspect-model`, `character-swap`, the two Studio GUI steps, `build-mod`, `deploy-mod`, `adopt-studio`, `validate`, `package`.
- `doctor` reports `version`, `ok` (forge health), `missing` (what this PC lacks, each with a fix), `warnings` (configured paths that no longer exist) and how this forge is installed; it no longer says the cosmetic compile is unverified.
- Errors are one envelope `{"error", "fix", "next"}`; with `--json` it goes to stdout with stderr empty, usage errors included (exit 2). `--version` added. Output is compact JSON when piped.
- The version lives in `pyproject.toml` only; the package and the MCP server read it from there (the package said 0.1.0 before).
- A bare `Forge.cmd` (and so a bare `reskate-forge`) pauses only on an Explorer double-click, so agent shells never hang on it.
- `pip install -e .` also installs a `reskate-forge` command.
- The release builder `tools/build_distribution.py OUTDIR` archives tracked files only (so `ReSkate Studio/`, `local-config/` and `workspaces/` can never ship), writes `SHA256SUMS.txt` and takes the release notes from this file. `--include-private-sources` is gone.
- Licence and package author name the public handle SenjuWoo.
- Docs: AGENTS.md is the one agent contract (CLAUDE.md points at it) and holds the forge release steps; PLAN.md and QUALITY.md added; STATE.md is current truth only.
- CI adds a Windows leg on Python 3.14.

### Since 0.2.0, documentation and CI

- README rewritten: install steps for Windows and pip, a full command table, the MCP tool list including `forge_plan` and the inspectors, and terminal shots from real runs in `docs/presentation/`.
- README and AGENTS.md no longer describe ReSkate Studio or a staged model as bundled in this repository. Both stay out of Git.
- The pip install step is editable (`pip install -e .`): Studio, `tools/` and `local-config/` are found next to the package.
- The map-compile and converter bridges are listed as implemented with no live run recorded yet; the headless character swap is listed as run on the maintainer's machine and not loaded in game, matching STATE.md.
- `docs/icon.svg` and `docs/icon.png`: the RS tile that `new` draws for workspaces, as the repository mark.
- CI: Dependabot for pip and GitHub Actions; `actions/checkout` and `actions/setup-python` moved to v7.

## 0.2.0 - 2026-11-12

First public source release.

- CLI and opt-in MCP server: `doctor`, `plan`, archive inspection, `new` for plugin, park, map and cosmetic workspaces, static validation, Thunderstore packaging, release preparation and a preview-by-default install.
- Bridges to ReSkate Studio's command-line compiler and Blender tools, and a headless character-swap pipeline under `tools/character_swap/`.
- ReSkate Studio is not included; place your own copy in `ReSkate Studio/`.
- The four `.cmd` launchers pin delayed expansion off, so a folder whose name contains `!` works.
- Nothing has been verified in game yet.
