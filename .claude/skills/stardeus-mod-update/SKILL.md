---
name: stardeus-mod-update
description: Keep a Stardeus mod working when the game updates - refresh the workspace snapshot, see what changed in the game files the mod touches (tools/stardeus diff), revalidate patches and defs, rebuild C# against the new DLLs and check Harmony targets. Use when the game updated or a mod broke after an update. To support several game versions at once, use stardeus-mod-versions.
---

# After a game update

## Find what changed

1. `tools/stardeus status` says "The installed game changed". Run `tools/stardeus setup`: it
   keeps the old snapshot and adds one for the new build (the last three are kept).
2. `tools/stardeus diff` compares the previous snapshot with the new one: added, removed and
   changed files under Core. Narrow it with `--path "Definitions/Objects/Devices/*"` or
   `--path "ReferenceSourceCode/Components/*"`, and show one file's changes with
   `--file Definitions/Objects/Devices/Battery.json`. Older snapshots: name them,
   `tools/stardeus diff <old> <new>` (a game version such as `0.15`, or the start of a folder name
   in `local/game/`).
3. Look first at what the mod depends on: its patch targets, the parents of its defs, the
   components and property keys it uses, the configs it replaces, and for C# the classes and
   methods it calls or patches.

## Check the mod

- `tools/stardeus validate` (all mods): broken patch paths and targets, keys that moved,
  parents that disappeared, new schema rules.
- C#: `tools/stardeus build <ModId>`; compile errors show changed APIs. A Harmony patch on a
  renamed or removed method throws when the mod loads: diff the patched classes in
  `ReferenceSourceCode`, or decompile when they are not in it.
- Test in the game and read `tools/stardeus log --mod <ModId>` (stardeus-mod-test skill).
- Then raise `ModVersion`, set `GameVersion` to the new version, and upload.

## Supporting several game versions

When the update changes something the mod uses, players on the older version still need the old
files. Version folders (`1.0/Patches/`, `0.15/Libraries/`...) let one mod serve both: see the
stardeus-mod-versions skill, also for making a mod work on only one version.
