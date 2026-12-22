# Plan

Open rows only. Finished rows leave at release; CHANGELOG and Git keep the history.

| Row | Status | Owner | What closes it |
| --- | --- | --- | --- |
| In-game check of the deployed full-body cosmetic: equip it, check textures, deformation, the physics plugin and `logs\ReSkate.log` | pending | operator | Log evidence and a verdict recorded in STATE.md |
| In-game check of one scaffolded Luau plugin (permission prompt, `plugin list`, behaviour) | pending | operator | Same as above |
| Publish the first cosmetic on Thunderstore (Mods + Cosmetics + Plugins) | blocked on the in-game check and the operator's go-ahead | operator | Listing installed through the launcher |
| Replace the local ReSkate Studio copy with the current release, whose command line builds mods without the window | pending | operator | `reskate-forge studio-probe` says `project_command_line: true` |
| Build one cosmetic and one map with `studio build ... --package` on a current Studio | blocked on the row above | agent on the Windows PC | Logged runs and packages that validate |
| Live `build-mod` / `deploy-mod` run through the forge (so far run by hand with `reskate_cli`) | pending | agent on the Windows PC, game closed | A logged run whose staging `Patch` and `Mods/<Owner-Name>` match the hand-run result |
| Live `build-map` compile of a small test scene | pending | agent on the Windows PC | `<output>.compile.log` and an adopted map that validates |
| Donor-rig bone correspondence and configurable weight transfer beyond the HS2 profile | idea | agent | A second source rig family fitted and previewed |
| Map geometry QA from Blender audits (collision, rail length, normals, material budget, LOD) | idea | agent | `blender-preflight` reports these for a map scene |
| Parse `ReSkate.log` from a test profile into a pass/fail report | idea | agent | Report produced from a real log |
| Thunderstore listing status polling for categories and build availability (no credential capture) | idea | agent | Read-only status for a published package |
| Dependency-graph parsers for `.toc`/`.cas`/`.fas`, only on established format contracts | idea | agent | Parser with tests on real sample metadata |
