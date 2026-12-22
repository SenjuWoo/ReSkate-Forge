# Authoritative documentation reviewed (2026-12-22 UTC)

- ReSkate docs index: https://docs.reskate.dev/llms.txt
- Mod content and load order: https://docs.reskate.dev/mods/overview
- Mod folder/manifest/stamp: https://docs.reskate.dev/mods/mod-folder
- ReSkate Studio (FBX/GLB cosmetic mesh, donor, Blender scene map): https://docs.reskate.dev/mods/studio
- Studio command line (projects, import kinds, build, verify): https://docs.reskate.dev/studio/command-line
- Studio cosmetics and models: https://docs.reskate.dev/studio/cosmetics and https://docs.reskate.dev/studio/models
- Custom map descriptor: https://docs.reskate.dev/mods/maps
- Park JSON: https://docs.reskate.dev/mods/parks
- Quick Drop objects: https://docs.reskate.dev/mods/objects
- Music and playlists: https://docs.reskate.dev/mods/music
- Variants (one of several sets of game data): https://docs.reskate.dev/mods/variants
- Thunderstore packaging/categories: https://docs.reskate.dev/mods/thunderstore
- Load rejection/copy rules: https://docs.reskate.dev/mods/rules
- Luau plugin overview: https://docs.reskate.dev/plugins/overview
- Plugin manifest/API constraints: https://docs.reskate.dev/plugins/manifest
- Official speed readout example: https://docs.reskate.dev/plugins/quickstart
- Core console API: https://docs.reskate.dev/plugins/api/console
- Overlay API: https://docs.reskate.dev/plugins/api/overlay
- Skater read API: https://docs.reskate.dev/plugins/api/skater
- Every API page, events and limits: https://docs.reskate.dev/plugins/events and the pages named in `reskateforge/data/plugin_api.json`, which `tools/refresh_plugin_api.py` generates
- Permission list: https://docs.reskate.dev/plugins/permissions
- GitHub source and releases: https://github.com/Dingo-Shenanigans/ReSkate
- Thunderstore ReSkate community policy: https://thunderstore.io/c/reskate/

Because ReSkate is under rapid active development, agents must check the current docs at the start of a new task and avoid hardcoded assumptions about supported game build numbers, latest plugin permission counts or Studio API availability. This repo's validators intentionally enforce only published structural rules supported by these pages.
