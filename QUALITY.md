# Quality assessment

How good the current version really is, scored from evidence. "Done" means the
tasks are finished; this file says whether the result is good. Re-assess after
every release or any change that touches what is scored here.

Version: 0.3.1
Commit: 849e41894941
Date: 2026-12-18
Assessor: claude-opus-5-5; 0.3.1 changes AGENTS.md only (learning loop), so the 0.3.0 scores carry over, re-checked by the gate on this tree; scores from the test run, CLI runs through the PATH shim and the recorded 0.2.0-era cosmetic run, not from memory of writing it
Verdict: usable-with-gaps
Bar: a mod workbench that takes a mod from source to a Thunderstore upload with every step run and checked, the way the ReSkate team's own Studio plus the Thunderstore CLI do it

| Dimension | Score | Evidence |
|---|---|---|
| Works as asked (every requested feature, end to end) | 3 | run: plugin new/validate/package and the cosmetic route up to a deployed Mods folder ran on the maintainer's PC; build-mod/deploy-mod as forge commands only by dry run; nothing loaded in game |
| Output quality (look, feel, sound, craft against the bar) | 3 | seen: the plugin zip validates and installs as a preview; the Kitana costume's in-game look has not been seen |
| Robustness (errors, edge cases, bad input, other mods/apps) | 4 | cmd: python -m unittest discover -s tests covers overwrite refusals, unsafe zip paths, bad config, usage errors and the no-pause launcher |
| Code and data health (structure, no dead or copied leftovers) | 3 | file: CLI, MCP and Studio bridges share one dispatch; the 1000-line character-swap numeric code has no unit tests |
| Install, docs and packaging (a stranger can use it) | 4 | cmd: build_distribution test proves the archive holds tracked files only and every documented file; run: reskate-forge doctor names a fix for each missing piece |
| Evidence (what was really run or seen, not assumed) | 3 | run: STATE.md separates the run cosmetic route from the dry-run wrappers; no in-game evidence yet |

Scores: 1 broken, 2 works in part, 3 works with clear gaps, 4 good with small
gaps, 5 matches the bar. A 4 or 5 needs evidence from running, seeing or
comparing the result, not from reading the code. The verdict can be no better
than the lowest score allows.

## Weakest points
- No mod built with the forge has been loaded in game, so a validated package is not yet proof of a working mod.
- build-mod and deploy-mod have not run live through the forge; the hand-run Studio CLI steps are the only evidence of the contract.
- The character-swap fit and GLB code has no unit tests.

## Not checked
- In-game load of any cosmetic, map or plugin (no game launches in this pass).
- A live Studio compile-map, compile-mod or deploy-mod through the forge (would write into the game folder).
- Blender stages of character-swap in this pass (no Blender run).

## Next to raise the score
- The operator's in-game check of the deployed cosmetic with ReSkate.log evidence (PLAN.md).
