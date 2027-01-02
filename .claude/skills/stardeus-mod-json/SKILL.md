---
name: stardeus-mod-json
description: Write Stardeus mod JSON - defs in Definitions/ (devices, furniture, items, materials, beings, walls, floors, research) and configs in Config/ (traits, quests, story events, recipes, materials, tunables, curves) - with the right ids, ParentId inheritance, components and typed properties, and check them against the game's JSON schemas with tools/stardeus validate. Use for adding new content or deciding where a JSON file goes; for changing existing content use the patches skill.
---

# Defs and configs

Look at how the game does the same thing first: find the closest Core def or config
(stardeus-mod-source skill) and follow its shape. The game is the reference, these notes explain
what is not obvious.

## Defs (`Definitions/`)

A def describes something that exists in the world. Its id is its path under `Definitions/`
without `.json` (`Definitions/Objects/Devices/MyLamp.json` is `Objects/Devices/MyLamp`), unless
the file sets `"Id"`.

```jsonc
{
    "Layer" : "Objects",
    "ParentId" : "Objects/Devices/BaseDevice",
    "Researchable" : { "Prerequisites" : [ "Research/Energy/Solar" ] },
    "TranslationVars" : [ "50" ],
    "Components" : [
        {
            "Component" : "TileTransform",
            "Properties" : [
                { "Key" : "Width", "Int" : 2 },
                { "Key" : "IsRotatable", "Bool" : true }
            ]
        }
    ]
}
```

- `Layer`: `Objects` (devices, furniture, cosmetics), `FreeEntities` (items, materials,
  beings), `Floor`, `Walls` (walls and doors). Every def that is not `"IsAbstract": true` must
  set it, even when its parent does.
- A component is a C# class (`<Name>Comp.cs`). A property has a `Key` and exactly one typed
  value: `Int`, `Float`, `Bool`, `String`, `Vector2` (`{ "x": 0, "y": -1 }`), `IntSet`,
  `FloatSet`, `StringSet`, `BoolSet`, `Vector2Set`, `PosIdx`, or `RawMaterials`
  (`[ { "TypeId": "SteelPlate", "StackSize": 4 } ]`). Use the type the component's code reads.
- Name and description: the translation keys are the id in lower case with dots
  (`objects.devices.mylamp`, `objects.devices.mylamp.desc`), or `NameKey` / `DescKey`.
  `TranslationVars` fill `{0}`, `{1}` in the name and description. `UseParentTexts` reuses the
  parent's texts. Add the keys to `Translations/English.csv` (stardeus-mod-assets skill).
- `ToolPath` (build menu category, like `Energy` or `Devices/Facilities`), `BuildGroup`,
  `Researchable` (tech tree gate), `Spawnable` (appears in generated places), `PreviewIcon`.
  In a new story game with Show Hints on, the stock build menu tabs appear one at a time as
  the tutorial reaches them, and a mod item in a stock tab waits with it (the build menu
  search still finds it). A tab of the mod's own is always shown. Test with hints off, or
  load a save past the tutorial.
- How good or bad a thing looks to the people around it: the `Aesthetics` component with the
  property `Aesthetics` as a `Float` (an `Int` reads as 0). Decor has 6 to 40 on one tile (a
  multi-tile centerpiece up to 60 for the whole object, which is spread over its tiles), furniture 0 to 8,
  small devices -1 to -2, crafting devices -4 to -6, big machines -8 to -12, floors 0 to 2 (lit
  like unlit).
  Without it a thing is neutral. The game shows it as a word in the build menu.
- `Prerequisites` of a `Researchable` must never require each other in a circle, also not through
  other research or another mod's patch. The game cuts one link of the circle and tells the player
  which mod it came from.
- Ids are global. A mod def whose id already exists is refused (the game says to use JSON
  patching), so new defs need new ids. Putting the mod's name in the file name avoids clashes
  with other mods.

### What a child def inherits

`ParentId` copies the parent (already merged with its own parents), then applies the child:

| Field | Result |
|---|---|
| `Components` | Merged by component name: a child component adds properties to the parent's one or replaces properties with the same `Key`; new components are added |
| A property with the same `Key` | `String` and the `...Set` / `RawMaterials` values replace the parent's when set. `Int`, `Float`, `Bool`, `PosIdx` and `Vector2` always take the child's value, 0 or false when the child leaves them out |
| `Layer`, `TranslationVars`, `NameKey`, `DescKey`, `UseParentTexts`, `BuildGroup`, `ParentId` | Always the child's own value, even when the child does not set them |
| `ToolPath`, `PreviewIcon`, `Seasonal` | The child's when set, else the parent's |
| `Researchable` | `Prerequisites`, `UnlockEffects` and `DatoidCosts` from the child when set; `UnlockValue` and `Storage` the larger; `IsTreeNode` either. Other Researchable fields are dropped |
| `Spawnable` | The child's whole block when it has one, else the parent's. A block with a `Chance` and `ChanceLocked` of 0 means the def never spawns |
| `Tier` | The larger. `ResearchValue`: the child's when above 0. `WealthValueMul`: the child's unless 1 |
| `IsAbstract` | Only when both are abstract |
| `IsImportant`, `IsUnfinished`, `IgnoreMarket`, `SkipToolListing` | True when either is |
| `InternalValue`, `IsBeing` | Always the parent's |

So a variant of an existing device can inherit straight from it
(`"ParentId": "Objects/Devices/Battery"`) and override only what differs, setting `Layer`
and `TranslationVars` again. `tools/stardeus def <id>` shows the result, including for mod defs.

## Configs (`Config/`)

Each folder holds one type of data, one object per file, loaded from Core and then from every
mod in load order. When a config type has an `Id` and the file does not set it, the id is the
file's path inside the folder. A mod file at the same path as a Core file replaces it
entirely, so to change a Core config, patch it instead. `tools/schema_catalog.json` lists the
folders the game reads.

- Tunables (`Config/Tunable/`): global numbers in `Ints`, `Floats` and similar lists of
  `{ "Key": ..., "Int": ... }`. A mod's tunable file may have any name and only the keys it
  changes; its values replace the game's by key.
  The size of the galaxy is not among them from 1.0 on (`UniverseWidth`, `UniverseRegionWidth`).
- Materials: a material needs a config in `Config/Materials/<folder>/<Id>.json`, an item def
  in `Definitions/Obj/Materials/<Id>.json` whose `UnstoredMat` component has `Type` = the
  material Id, and usually recipes in `Config/Craftable/<Type>/` (`ProductDefId` names what
  is made). Copy the pattern of a similar Core material.
- Story events, quests and traits have their own folders and schemas. Mirror a Core file of
  the same kind, then test it in the game (stardeus-mod-test skill has the console commands).

### Story events that ask for a decision

A story event with a `Choice` block tells a whole story and asks the player what to do, without any
C#. Core's own are `Config/Story/Events/Choice/*.json` and, for an expedition team,
`Config/Story/Events/Expedition/SalvageDispute.json` and its siblings. Start from the closest one.

- `EventId` is `Choice`, or `ExpeditionChoice` together with the flags `OnDemand` and `Expedition`.
  Both need the flag `NeverTimeout`. `MinRepeatDelayDays` keeps the same story from coming back soon.
- `Steps` are what happens one after another. A step with `Options` asks (`TextKey`, `AnswerHours`,
  and `NoAnswer`, the option that counts when the player doesn't answer; it can't have a price). A step
  without them just happens.
- An option has a `LabelKey`, a `HintKey`, `Needs` (the price or a condition) and `Outcomes`. The first
  outcome whose `When` is met happens, otherwise one without a `When` is rolled by `Weight`. An outcome
  has a `TextKey`, `Effects`, and maybe the `Next` step and when it comes (`AfterHours`: from, to).
- Who is in it: `Faction` and `Rival`, `People` (strangers who may come aboard), `Subject` (one of the
  player's own), and a `Sum` of money that grows with the colony.
- All texts get the same placeholders: `{0}` the people or the subject, `{1}` the faction, `{2}` the
  rival, `{3}` the sum, `{4}` the colonist whose skill was used, `{5}` a job.
- What the names mean and which exist: `StoryChoiceDef.cs` in the snapshot's
  `ReferenceSourceCode/Systems/Story/Choices/`, with one class per need in `Needs/` and per effect in
  `Effects/`. Kinds of factions, subjects and targets are in `StoryChoiceFactions.cs`,
  `StoryChoiceSubjects.cs` and `StoryChoiceTargets.cs`.
- The game checks every such file when it starts: an unknown name, a missing text or a step nobody
  leads to is an error in the log, and that event never happens.
- Step and option ids are saved with a running story. Renaming one ends it in saves where it runs.
- Try it with `story trigger Choice/<Name>`. An expedition story starts at the place a team explores.
- A mod can add needs and effects of its own in C#: a subclass of `StoryChoiceNeed` or
  `StoryChoiceEffect` with a `[SelfInit]` that registers it.
- A robot can join (`RobotJoins`: `What` is its species, `Job` what it is good at, `Amount` how good).
  It is `{0}` in the texts, so that event has neither `People` nor a `Subject`.
- `People` can have a `Job` (a job id): everybody made for the story can do it, and did it before.

### Landmarks: places with a story

A landmark is a place in the galaxy with a name, a picture and a story of its own that an expedition
team meets there. It takes two JSON files, a sprite and texts. Core's own are in
`Config/Space/Landmarks/` and `Config/Story/Events/Landmark/`.

- `Config/Space/Landmarks/<Id>.json` is the place. `Biome` says in which kind of region it lies (an id
  from `Config/Space/Biomes`), `Sprite` is its picture, `Story` the id of its event. The texts are its
  name, what we see when we arrive, what is left when the story is over, and what a trader, a signal and
  the log of a wreck say about it. In those three, `{0}` is the landmark, `{1}` who tells us, `{2}` the
  region. `LandmarkDef.cs` in the snapshot explains each field.
- The story is an event as described above, with `EventId` `ExpeditionChoice` and the flags `OnDemand`,
  `Expedition` and `NeverTimeout`. Give it no `When` and no `Subject`: the team flew there for it, so it
  must always be able to start.
- **Every way through the story ends with the effect `LandmarkDone`**, in the same outcome as the reward,
  or the player can come back and collect it again. The one exception is an answer that leaves
  everything as it is. Make that one the `NoAnswer`, so running out of time costs nothing.
- When the reward comes days later, on the ship, `LandmarkDone` still belongs in the outcome after which
  the team flies home. That later step can have `"Speaker": "Landmark"` if the place itself calls.
- The effects `Research` (`What` is a research id) and `Charts` (every system of the province) suit a
  landmark well.
- Each landmark takes over one asteroid zone the player hasn't seen, in new and in running games. A
  galaxy has about 125 of them and some kinds of regions only two, so a mod should add a few landmarks,
  not dozens.
- The ids of the landmark, its story and its steps are saved. Don't rename them after publishing.
- Try it in the console: `landmark list` shows where they are, and `landmark lead <Id>` tells the player
  about one and pins it on the starmap.

### Illnesses, medicine and drugs

From 1.0 on these are JSON alone. Copy the closest Core file; the schema lists the fields, and the C#
class named here explains them.

- **An illness** is `Config/Illnesses/<Id>.json` (`IllnessDef.cs`): how fast it grows, how fast the body
  becomes immune, what a doctor's care does, and its `Stages`, the first from `Mild`. Its texts are
  `cond.<Id>` and `cond.<Id>.desc`. Nobody catches it until something causes it: the effect `Illness`
  of a story that asks for a decision (`What` is the illness id), or `IllnessExposure.Infect` in C#.
- **A medicine** is a material of the group `Medicine` and `Config/Medical/Medicines/<Id>.json`
  (`MedicineDef.cs`): its `Material`, `Tier`, `Potency` and `MaxTendQuality`. Doctors use it on their
  own, as far as the player's policy allows its tier.
- **A drug or a drink** is a material (group `Drugs`, or `Medicine` for one that heals) and
  `Config/Substances/<Id>.json` (`SubstanceDef.cs`). `High` is required. `After`, `Tolerance`,
  `Addiction` and `Overdose` are optional. It is called what its material is called.
- `"Radiation"` in a file of `Config/Materials` makes a material radiate. People who stay beside it get
  sick.

### Farm animals

From 1.0 on, animals breed and give products. What a species does is in `Config/Species/Types/<Id>.json`
(`Species.cs`), what one animal gives is in its def (`Definitions/Beings/`). Start from `Cow`, `Sheep`
or `Chicken`.

- The species flag `Livestock` makes it a farm animal, which pens and door permissions tell from a pet.
- Breeding: `MateMtbHours`, `BreedingCap`, `GestationDays`, `LitterWeights`, and `LifeStages` for how the
  young grow up. The def needs the components `Growth`, `Mating` and, if it gives birth, `Pregnancy`.
- Products: the component `AnimalProduct` (milk, wool) or `EggLayer`. A fertilized egg is a material
  with `HatchDays` and `HatchSpecies`.
- A new biological species needs organs of its own. One that is born with another species' organs is
  reported as an error.
- `SpoilDays` in a material's file is how long it stays good. 0 never spoils.

### The galaxy

From 1.0 on, the universe is a galaxy of star systems with places in them: planets, asteroid zones,
stations. Its JSON is in `Config/Space/`. In the files and the code a place is still called a sector.

| Folder | What is in it |
|---|---|
| `Biomes` | The kinds of regions: what is found there, its weather, factions, events and danger |
| `SectorTemplates` | The kinds of places |
| `POIs`, `Deposits` | What a place can hold. The id of a deposit is the id of its material |
| `Effects`, `Hazards` | Storms and other things a place does to the ship, and what protects from them |
| `StarClasses`, `Terrain` | Stars, and what debris fields, rifts and nebula walls change nearby |
| `Landmarks` | See above |

- In a biome, `Deposits`, `POIs`, `Places`, `Factions` and `Events` multiply what is normal: 2 is twice as
  often, 0 is never, and what isn't named stays at 1. A new deposit needs no biome to appear.
- What traders ask and pay depends on the place. `Goods` in a biome and in a faction
  (`Config/Diplomacy/Factions`) multiplies the price of a market group or of one material: 0.8 is cheap,
  1.2 is dear. Ores follow the biome's `Deposits` instead. Your own raw and refined materials take part
  through their market group (`Ore`, `Food`, `Flora`, `Organic`, `Material`, `Electronics`, `Energy`,
  `Hyperfuel`). Everything else costs the same everywhere.
- A faction can sell licenses for a year in the Diplomacy window. `Licenses` in its file gives each a base
  price in Starcreds, such as `"Mining" : 500000`. The kinds are `Relays` (no tolls), `Mining` (its
  deposits), `Truce` (no raids), `Customs` (no inspections), `Trade` (better prices), `HiredGuns` (its ships
  help in a fight), `Recruits` and `ClassPoints`. A new kind needs C#. Without `Licenses` it sells none.
- `MarketCap` of a market item (`Config/Economy/MarketItems`) is what all shares of a company are worth
  together. Only a part of them is for sale, so a small company runs out of shares early. A company
  without it gets a usual size, and goods get one that fits how much of them traders have.
- A new biome needs the texts `spacebiome.<Id>`, `.desc` and `.feature` (the region's name, `{0} Drift`),
  and a `Color` if no sky in `Config/Visuals/SpaceSky` names it.
- A hazard describes an effect that exists, its `Counter` and the text `space.hazard.<Id>.desc`. Naming a
  counter changes what the player reads. What the counter does has to work by itself. Each effect can
  have one hazard only, so patch Core's to change it. A new storm needs C# (`SpaceEffect`).
- The galaxy is made once, when a game starts. Test changes to biomes, places and deposits in a new game.
- In the console, `chart all` shows the whole map, `front here <EffectId>` brings a storm to the ship and
  `opportunity here Comet` lets a comet pass.

### What becomes of people at the ending

`Config/Fates/<Id>.json` is one fate of a colonist after the planet is settled (`ColonistFate.cs` in
`Constants/`). The text `fate.<Id>` is a headline that ends in a colon, with the names below it.

- `Chance` is a weight against the other fates somebody could get. From 1.0 on the life they lived
  counts too: `Jobs` and `BestAtJob`, and the curves `TrustCurve`, `SanityCurve`, `HealthCurve` and
  `AgeCurve` (ids from `Config/Curves/Fates`), which multiply the chance. At 0 the fate is ruled out.
- `Max` is how many can get it, `Order` where the epilogue tells it.
- Children under 13 only get fates with `"IncludeMinors": true`. Leave it out for anything grim.

### How long a research takes

From 1.0 on, paying for a research doesn't unlock it yet: the ship's computers process its datoids
first. Each datoid takes the `ProcessingMinutes` of its type (`Config/Materials/Datoids`), in minutes of
the game with one Ship Computer and nothing else in progress. So `DatoidCosts` set the time too, and
more CPU makes it shorter. A datoid type of your own takes 20 minutes if its file doesn't say.

### Research that a story gives

`"IsSecret": true` in a def's `Researchable` hides a research and everything it unlocks until a story
gives it with the effect `Research`. Until then it isn't in the tree, the codex, the market or the
planter, and it doesn't count towards its tier.

A material of the group `Food` counts as a meal, with a quality and a chance of food poisoning from its
cook. `"EatenAsIs": true` in its `Config/Materials` file makes it a fruit instead: eaten like a meal, with
neither.

## Checking

`tools/stardeus validate <ModId>` reads every JSON file like the game does (`//` and `/* */`
comments are fine; duplicate keys are refused; avoid trailing commas), checks each against the
schema the game ships for it, and checks ids, parents, components, property keys, sprites and
translation keys. Fix every error. Warnings are likely mistakes; leave one only when you know
why it is fine (a key read by your own C# code, for example).

The schemas live in `local/game/<build>/Core/Config/Schemas/`. Older game versions ship only
some of them; files without a schema are checked for valid JSON and the def rules only.
`tools/stardeus setup --vscode` maps the schemas in VS Code for autocomplete.
