# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 0.4.0
Commit: dea71e9cce01
Date: 2026-12-22
Assessor: claude-opus-5-6, from the test run, broken-on-purpose checks, CLI runs and the docs snippets read by the API check; the cosmetic run is the recorded 0.2.0 one
Verdict: usable-with-gaps
Bar: a mod workbench that takes a mod from source to a Thunderstore upload with every step run and checked, the way the ReSkate team's own Studio plus the Thunderstore CLI do it

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 3 | run: plugin new/validate/package and the cosmetic route up to a deployed Mods folder ran on the maintainer's PC; `studio` ran read-only verbs; build-mod, deploy-mod and the current Studio's project build are untested live; nothing loaded in game |
| Output quality (look, feel, sound, craft against the bar) | 3 | seen: the plugin zip validates and installs as a preview; the Kitana costume's in-game look has not been seen |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: python -m unittest discover -s tests covers overwrite refusals, unsafe zip paths, bad config, usage errors, game-write refusals and the no-pause launcher; run: 415 Luau snippets of the official docs give no false API finding |
| Code and data health (structure, no dead or copied leftovers) | 4 | cmd: a synthetic-rig test covers the character-swap fit, weights and GLB bind pose; the plugin API table is generated and `--check` compares it with the live docs |
| Install, docs and packaging (a stranger can use it) | 4 | cmd: build_distribution test proves the archive holds tracked files only and every documented file; run: reskate-forge doctor names a fix for each missing piece |
| Evidence (what was really run or seen, not assumed) | 3 | run: STATE.md separates the run cosmetic route from the dry-run wrappers; no in-game evidence yet |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- No mod built with the forge has been loaded in game, so a validated package is not yet proof of a working mod.
- build-mod and deploy-mod have not run live through the forge; the hand-run Studio CLI steps are the only evidence of the contract.
- The route for a current ReSkate Studio is written from its documentation; the installed copy is older.
- The FBX bind reader and the texture bake of character-swap have no unit tests.

## Not checked
- In-game load of any cosmetic, map or plugin (no game launches in this pass).
- A live Studio compile-map, compile-mod or deploy-mod through the forge (would write into the game folder).
- Blender stages of character-swap in this pass (no Blender run).

## Next to raise the score
- The operator's in-game check of the deployed cosmetic with ReSkate.log evidence (PLAN.md).
