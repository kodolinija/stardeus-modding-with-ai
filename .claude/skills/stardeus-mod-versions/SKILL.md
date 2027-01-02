---
name: stardeus-mod-versions
description: Make a Stardeus mod work on a chosen game version or on several at once - v0.15 and v1.0 from one mod and one Workshop item, only 1.0, only 0.15 - with version folders (1.0/, 0.15/, CommonPre, CommonPost). Covers how the game picks a folder, splitting only what differs, checking and building for a version that is not installed (tools/stardeus versions, validate --game, build --game), #if in C#, and what an upload does. Use when the user asks to support 1.0, 0.15, both, another version or an older game, to port a mod while keeping the old version working, or when a mod works on one version and not on the other.
---

# One mod, several game versions

A mod can hold content per game version in folders named after it. Each game takes the files made
for it, and there is one mod and one Workshop item for everybody. The guide for modders:
https://github.com/kodolinija/stardeus-mod-template/blob/master/GameVersions.md

## How the game picks a folder

For each kind of content the game reads the **first of these that exists** and ignores the others:

1. `CommonPre/`
2. its own version, then the older ones, newest first: `1.0/`, `0.15/`, `0.14/`...
3. `CommonPost/`
4. the mod's root

- **Nothing is merged.** `1.0/Patches/` with one patch means 1.0 applies one patch, whatever the root
  has. Each folder must be complete for its kind.
- Kinds: `Definitions`, `Patches`, `Graphics`, `Sounds`, `Translations`, `Libraries`, and **every
  Config folder on its own** (`Config/Tunable`, `Config/Traits/Defs`...). Name lists (`.txt`) in
  `Config/Generation/Names` and the files in `DLLFiles` are looked up file by file.
- **Newer games read older folders, never the other way round**: 1.0 uses `0.15/Patches/` when there
  is no `1.0/Patches/`; 0.15 ignores `1.0/`.
- Names are the first two numbers: `1.0`, not `v1.0` or `1.0.0`. Other names are never read.
- **"Nothing of this kind on 1.0"** is a `1.0/<Kind>/` folder with a placeholder in it, for example
  `empty.txt`. An empty folder works on this computer, but the upload removes empty folders, so
  players would get the older folder's content. No `.gitkeep`: names with a dot fail the upload.
- `CommonPre/` hides the version folders. Put shared things in the root or in `CommonPost/`.
- `ModInfo.json`, `ModCover.jpg` and `SteamWorkshopItemId` stay in the root, one for all versions.
  `GameVersion` is a label, the game loads the mod whatever it says. To keep content away from a
  version, use the folders.
- Patch `target` paths never contain a version folder, also with `targetMod`.

`tools/stardeus versions <ModId>` prints which folder each version reads, and warns about folders
that no version reads. The list for a game version is `ModDirLoadOrder` in its snapshot's
`ReferenceSourceCode/Constants/Consts.cs`.

## Before you start: a snapshot of each version

`tools/stardeus status` lists the versions mods can be checked and built for. For a missing one, the
user installs that version once: in Steam, right click Stardeus > Properties > Game Versions & Betas,
pick a branch that has it, wait for the download. Then `tools/stardeus setup`, and they can switch
back. The newest snapshot of every version stays, with its DLLs. Remind them to copy their `Saves`
folder before they play in another version. Saves of 0.15 don't load in 1.0, and saves of 1.0 don't
load in 0.15, so test each version in a game of its own.

Without the snapshot, still do the folder work if the user wants, but say plainly that nothing was
checked against that version.

## What the user asks for

| Request | Do |
|---|---|
| "Make it work on 1.0 too", "support both" | Leave the root as it is for 0.15. Find what breaks or differs on 1.0 (below), and put complete copies of only those kinds in `1.0/`, changed for 1.0. Add `0.15/empty.txt`, so that the Workshop item is tagged for 0.15 too |
| "Make it work on 0.15 too" (a mod made for 1.0) | Move the kinds that differ from the root into `1.0/`, and put the 0.15 variant in `0.15/`. What both can use stays in the root |
| "Only 1.0" | Move all content into `1.0/`. On 0.15 the mod then loads with nothing in it |
| "Only 0.15" | Move all content into `0.15/`, and add `1.0/<Kind>/empty.txt` for every kind the mod has, each Config folder included, because 1.0 reads `0.15/` too |
| "Drop 0.15" | Move `1.0/<Kind>/` over the root's folder and delete `0.15/`. Ask first: players on 0.15 lose the mod's content |

Ask which one they mean when "update my mod to 1.0" can be either "too" or "only". Moving and
deleting their files needs their yes; if the mod is not in git, offer a copy of it first.

## Find what differs

1. `tools/stardeus validate <ModId> --game all`: missing patch targets, changed keys, parents and
   components, for each version. Add `-v` to see which folder was read.
2. `tools/stardeus diff 0.15 1.0 --file <Core file>` for every Core file the mod patches, replaces or
   inherits from. A patch can still apply and mean something else now: compare the numbers, not just
   the errors. `tools/stardeus def <id> --game 0.15` and `--game 1.0` show both merged defs.
3. C#: `tools/stardeus build <ModId> --game all`. Compile errors show changed APIs; Harmony targets
   and reflection need a look at both versions' source.

If nothing differs, add no folders: say that the same files work on both.

### What often breaks between 0.15 and 1.0

- **Research**: 1.0 has about half the research nodes and five types of datoids instead of ten. In
  prerequisites, costs and quests the game replaces an old id with the one that took its place, and
  says so in the log. A patch whose `target` is a removed file still fails.
- **Organs** belong to a species now: `Obj/Parts/Heart/HeartHuman`, not
  `Obj/Parts/Heart/HeartMedium`. Old ids in a mod are not replaced.
- **Gone**: the Memory Modules, the Memory Compression Upgrade and the Exit Booth, and the property keys
  `WoundHealRateAddPctPerHour` and `BloodClotRateAddPctPerHour` of the AutoDoc. The Cloning Pod no
  longer grows body parts.
- **C#**: the old starmap, the hyperjump queue and the ship's old flight code are gone, with nothing in
  their place to keep old mods working. Look in `Galaxy/` of the reference source.
  `Situation.Colonists` counts people from 13 on, the younger ones are in `Situation.Children`.
- **Trading in C#**: each piece that is sold or bought moves the price, so `TradeableItem.FinalPriceOfOne`
  is the price of the next piece, not of a whole deal divided by its size. Don't multiply it by an
  amount. What a deal costs is in `Systems/Trade/DealPrices.cs` of the reference source. Shares work the
  same way: ask `MarketPortfolio.CostOf` and `IncomeOf`.

## C#

`tools/stardeus build <ModId> --game all` builds the same `Code/` once per version, against that
version's DLLs, into `0.15/Libraries/` and `1.0/Libraries/`. `--game 1.0` builds one of them. Code
that differs goes behind a symbol:

```csharp
#if STARDEUS_1_0_OR_NEWER
    // 1.0 and later
#else
    // 0.15
#endif
```

There is one symbol per version up to the one built for (`STARDEUS_0_15_OR_NEWER`...). Keep the
differences in few places, for example one static class with a method per difference.

- Once both version folders are filled, the root's `Libraries/` is read by neither version. Delete it
  (ask first), after copying DLLs of other projects the mod needs into both.
- The project must reference the game through `$(StardeusManaged)`, as the workspace's template does.
  `build` says so when it does not. Projects from the official mod template name the path itself.
- Without `--game`, `build` still writes to the root's `Libraries/`.
- One DLL for both versions is fine when it uses nothing that changed: `build --game all` must
  compile, and the game must load it on both.

## Check and hand over

1. `tools/stardeus versions <ModId>`: every version reads what you meant it to, no warnings.
2. `tools/stardeus validate <ModId> --game all`: no errors. "Not checked for Stardeus ..." at the end
   means a version folder nobody looked at. Say so to the user.
3. The user tests on each Steam branch. Mods are enabled per game version, so it starts disabled on
   the other one. In the game's `Patched/` folder, the header of each file lists the patches that
   were applied, with their version folder.
4. Set `GameVersion` to the newest version supported, raise `ModVersion`, and name the versions in
   the description.
5. Upload once, from the newest version supported. The Workshop item is tagged for the version of the
   game that uploads and for every version folder in the mod, and the new tags replace the old ones
   (stardeus-mod-workshop skill). When the files of a supported version are in the root, give it a
   folder with only a text file (`0.15/empty.txt`): it adds the tag and hides nothing. An upload from
   0.15 tags the item for 0.15 only.

Version folders cannot tell two builds of the same version apart (the default and the
experimental branch of 1.0). Make the mod work on both, or tell players which one it needs.
