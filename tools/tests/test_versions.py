import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from stardeuslib import mods, snapshot, validate, versions  # noqa: E402
from stardeuslib.defs import merge  # noqa: E402
from stardeuslib.util import UserError, game_of  # noqa: E402

ORDER_15 = mods.order_for("0.15")
ORDER_10 = mods.order_for("1.0")


class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, *files: str) -> Path:
        for f in files:
            path = self.root / "MyMod" / f
            if f.endswith("/"):
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("{}", encoding="utf-8")
        return self.root / "MyMod"

    def problems(self, order, severity="warning"):
        mod = mods.Mod(self.root / "MyMod", order)
        return {where: message for s, where, message in mods.folder_problems(mod) if s == severity}


class GameVersionTests(unittest.TestCase):
    def test_game_of(self):
        self.assertEqual(game_of("v0.15.23"), "0.15")
        self.assertEqual(game_of("v1.0.0-rc14_b27620405"), "1.0")
        self.assertEqual(game_of("1.0"), "1.0")
        self.assertIsNone(game_of("unknown_f00"))
        self.assertIsNone(game_of(None))

    def test_order_is_own_version_then_older(self):
        self.assertEqual(ORDER_15, ["CommonPre", "0.15", "0.14", "0.13", "0.12", "0.11", "CommonPost", ""])
        self.assertEqual(ORDER_10[:3], ["CommonPre", "1.0", "0.15"])

    def test_symbols_reach_up_to_the_version(self):
        self.assertIn("STARDEUS_0_15_OR_NEWER", versions.symbols(ORDER_15))
        self.assertNotIn("STARDEUS_1_0_OR_NEWER", versions.symbols(ORDER_15))
        self.assertEqual(versions.symbols(ORDER_10)[-1], "STARDEUS_1_0_OR_NEWER")

    def test_spawnable_rule_changed_in_1_0(self):
        parent = {"Spawnable": {"Chance": 1.0}}
        child = {"Spawnable": {"Chance": 0.0, "ChanceLocked": 0.0}}
        self.assertEqual(merge(parent, child, "X", "0.15")["Spawnable"], {"Chance": 1.0})
        self.assertEqual(merge(parent, child, "X", "1.0")["Spawnable"], child["Spawnable"])
        self.assertEqual(merge(parent, child, "X")["Spawnable"], child["Spawnable"])


class FolderTests(TempCase):
    def segment(self, kind, order):
        return mods.Mod(self.root / "MyMod", order).content_segment(kind)

    def test_first_folder_wins(self):
        self.write("Patches/a.json", "1.0/Patches/a.json", "Graphics/a.png")
        self.assertEqual(self.segment("Patches", ORDER_15), "")
        self.assertEqual(self.segment("Patches", ORDER_10), "1.0")
        self.assertEqual(self.segment("Graphics", ORDER_10), "")
        self.assertEqual(self.problems(ORDER_15), {})
        self.assertEqual(self.problems(ORDER_10), {})
        self.assertIn("Patches/", self.problems(ORDER_10, "info"))

    def test_newer_game_falls_back_to_an_older_folder(self):
        self.write("0.15/Patches/a.json")
        self.assertEqual(self.segment("Patches", ORDER_10), "0.15")
        self.assertIn("there is no 1.0/Patches/", self.problems(ORDER_10, "info")["0.15/Patches/"])

    def test_each_config_folder_is_looked_up_on_its_own(self):
        self.write("1.0/Config/Traits/Defs/a.json", "Config/Traits/Defs/a.json", "Config/Traits/Types/a.json",
                   "Config/Tunable/a.json", "Config/Generation/SpaceObjectLooks/Planet/a.json")
        mod = mods.Mod(self.root / "MyMod", ORDER_10)
        self.assertEqual(mod.kinds(), ["Config/Generation/SpaceObjectLooks/Planet", "Config/Traits/Defs",
                                       "Config/Traits/Types", "Config/Tunable"])
        self.assertEqual(self.segment("Config/Traits/Defs", ORDER_10), "1.0")
        self.assertEqual(self.segment("Config/Traits/Types", ORDER_10), "")
        self.assertEqual(self.problems(ORDER_10), {})

    def test_shared_folders_hide_the_ones_behind_them(self):
        self.write("CommonPre/Patches/a.json", "1.0/Patches/a.json", "CommonPost/Sounds/a.ogg", "Sounds/a.ogg",
                   "1.0/Sounds/a.ogg")
        found = self.problems(ORDER_10)
        self.assertEqual(sorted(found), ["1.0/Patches/", "Sounds/"])
        self.assertIn("no game version reads it", found["Sounds/"])

    def test_empty_folder_is_lost_on_upload(self):
        self.write("0.15/Patches/a.json", "1.0/Patches/")
        self.assertIn("empty.txt", self.problems(ORDER_10)["1.0/Patches/"])
        self.write("1.0/Patches/empty.txt")
        self.assertEqual(self.problems(ORDER_10), {})
        self.assertEqual(self.segment("Patches", ORDER_10), "1.0")

    def test_folders_no_version_reads(self):
        self.write("v1.0/Patches/a.json", "1.0.0/Patches/a.json", "0.15.x/Patches/a.json", "Common/Sounds/a.ogg",
                   "commonpost/Sounds/a.ogg", "0.16/Patches/a.json", "Artwork/Graphics/a.png")
        found = self.problems(ORDER_10)
        self.assertEqual(sorted(found), ["0.15.x/", "0.16/", "1.0.0/", "Common/", "commonpost/", "v1.0/"])
        self.assertIn("1.0/", found["v1.0/"])
        self.assertIn("0.15/", found["0.15.x/"])

    def test_newer_folder_is_only_a_note(self):
        self.write("1.0/Patches/a.json")
        self.assertEqual(self.problems(ORDER_15), {})
        self.assertIn("1.0/", self.problems(ORDER_15, "info"))
        self.assertEqual(mods.Mod(self.root / "MyMod", ORDER_15).game_folders(), ["1.0"])

    def test_patch_targets_have_no_version_folder(self):
        folder = self.write("Definitions/a.json", "1.0/Definitions/a.json")
        self.assertEqual(mods.Mod(folder, ORDER_10).content_file("Definitions/a.json"),
                         folder / "1.0/Definitions/a.json")
        self.assertEqual(mods.Mod(folder, ORDER_15).content_file("Definitions/a.json"), folder / "Definitions/a.json")
        self.assertIsNone(mods.Mod(folder, ORDER_10).content_file("Definitions/b.json"))


class SnapshotTests(TempCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(snapshot, "GAME", self.root / "game")
        patcher.start()
        self.addCleanup(patcher.stop)

    def add(self, name: str, day: int):
        folder = self.root / "game" / name
        (folder / "Managed").mkdir(parents=True)
        (folder / "Core").mkdir()
        (folder / "meta.json").write_text(json.dumps({
            "game_version": name.split("_")[0], "created": f"2026-12-{day:02}"}), encoding="utf-8")

    def names(self):
        return [p.name for p, _ in snapshot.all_snapshots()]

    def test_prune_keeps_the_newest_of_every_version(self):
        self.add("v0.15.28_b1", 1)
        for day in range(2, 7):
            self.add(f"v1.0.0-rc{day}_b{day}", day)
        snapshot.prune(keep_id="v1.0.0-rc6_b6")
        self.assertEqual(self.names(), ["v0.15.28_b1", "v1.0.0-rc5_b5", "v1.0.0-rc6_b6"])
        self.assertEqual({g: p.name for g, p in snapshot.by_game().items()},
                         {"0.15": "v0.15.28_b1", "1.0": "v1.0.0-rc6_b6"})
        with_dlls = [n for n in self.names() if (self.root / "game" / n / "Managed").is_dir()]
        self.assertEqual(with_dlls, ["v0.15.28_b1", "v1.0.0-rc6_b6"])

    def test_choosing_versions(self):
        self.add("v1.0.0-rc6_b6", 6)
        self.add("v0.15.28_b1", 7)
        self.assertIsNone(versions.parse(None))
        self.assertEqual(versions.parse("all"), ["0.15", "1.0"])
        self.assertEqual(versions.parse("1.0, v0.15"), ["0.15", "1.0"])
        with self.assertRaises(UserError):
            versions.parse("newest")
        with self.assertRaisesRegex(UserError, "Game Versions & Betas"):
            versions.parse("0.14")

    def test_report(self):
        self.add("v0.15.28_b1", 1)
        mod = mods.Mod(self.write("ModInfo.json", "Patches/a.json", "1.0/Patches/empty.txt", "Sounds/a.ogg"), [])
        lines = [" ".join(line.split()) for line in versions.report(mod).splitlines()]
        self.assertIn("Stardeus 0.15 Stardeus 1.0", lines)
        self.assertIn("Patches root 1.0/", lines)
        self.assertIn("Sounds root root", lines)
        self.assertTrue(any("No snapshot of Stardeus 1.0" in line for line in lines))


class ValidateTests(TempCase):
    def test_only_the_folders_the_version_reads_are_checked(self):
        """A 1.0 def must not be judged by 0.15, and a mod is no duplicate of itself."""
        good = json.dumps({"Layer": "Objects", "NameKey": "my.key"})
        folder = self.write("ModInfo.json", "Definitions/Objects/MyThing.json", "1.0/Definitions/Objects/MyThing.json",
                            "Translations/English.csv")
        (folder / "ModInfo.json").write_text('{"Id": "MyMod", "GameVersion": "0.15.0"}', encoding="utf-8")
        (folder / "Definitions/Objects/MyThing.json").write_text(good, encoding="utf-8")
        (folder / "1.0/Definitions/Objects/MyThing.json").write_text("{ broken", encoding="utf-8")
        (folder / "Translations/English.csv").write_text("key,translation,version,comment\nmy.key,Thing,,\n",
                                                         encoding="utf-8")
        games = self.root / "game"
        for name in ("v0.15.28_b1", "v1.0.0_b2"):
            (games / name / "Core/Definitions").mkdir(parents=True)
            (games / name / "Core/Translations").mkdir()
            (games / name / "Core/Translations/English.csv").write_text("key,t,v,c\n", encoding="utf-8")
            (games / name / "meta.json").write_text(json.dumps({"game_version": name.split("_")[0]}), encoding="utf-8")
        with mock.patch.object(snapshot, "GAME", games):
            found = {}
            for game in ("0.15", "1.0"):
                ctx = validate.Context({"mods_dir": str(self.root / "Mods")}, game)
                report = validate.validate_mod(mods.Mod(folder, ctx.order), ctx, [mods.Mod(folder, ctx.order)])
                found[game] = [where for severity, where, _ in report.items if severity == "error"]
        self.assertEqual(found["0.15"], [])
        self.assertEqual(found["1.0"], ["1.0/Definitions/Objects/MyThing.json"])


if __name__ == "__main__":
    unittest.main()
