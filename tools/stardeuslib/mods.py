"""Mods in the workspace: ModInfo, version folders and where the game finds each kind of content."""
from __future__ import annotations

import re
from pathlib import Path

from . import catalog, jsonc
from .util import MODS, UserError, game_key, game_of

# Every game version that looks for a folder of its own in a mod, oldest first. Only used when a
# snapshot's Consts.cs (Consts.ModDirLoadOrder) cannot be read, and for versions without a snapshot
GAME_VERSIONS = ("0.11", "0.12", "0.13", "0.14", "0.15", "1.0")
SHARED_FOLDERS = ("CommonPre", "CommonPost")
TOP_FOLDERS = ("Definitions", "Config", "Patches", "Graphics", "Sounds", "Translations", "Libraries")
# Config folders the game opens one subfolder at a time (one per species, one per look type)
SPLIT_CONFIG_FOLDERS = ("Config/Generation/NameInGame", "Config/Generation/SpaceObjectLooks")
_GAME = re.compile(r"\d+\.\d+")


def order_for(game: str | None) -> list[str]:
    """The folders a game version looks in, first match wins: its own version, then older ones."""
    known = set(GAME_VERSIONS) | ({game} if game else set())
    versions = [v for v in known if game is None or game_key(v) <= game_key(game)]
    return ["CommonPre", *sorted(versions, key=game_key, reverse=True), "CommonPost", ""]


def load_order(snapshot: Path | None) -> list[str]:
    """The folders a mod may use per game version, read from the snapshot's game code."""
    if snapshot:
        consts = snapshot / "Core/ReferenceSourceCode/Constants/Consts.cs"
        if consts.is_file():
            text = consts.read_text(encoding="utf-8-sig", errors="replace")
            m = re.search(r"ModDirLoadOrder\s*=\s*new\s+string\[\]\s*\{(.*?)\}", text, re.S)
            if m:
                body = re.sub(r"//[^\n]*", "", m.group(1))
                items = re.findall(r'"([^"]*)"', body)
                if items:
                    return items
        return order_for(game_of(snapshot.name))
    return order_for(None)


def newest_in(order: list[str]) -> str | None:
    """The game version a load order belongs to: the newest one it lists."""
    versions = [seg for seg in order if _GAME.fullmatch(seg)]
    return max(versions, key=game_key) if versions else None


class Mod:
    def __init__(self, folder: Path, order: list[str]):
        self.dir = folder
        self.order = order
        self.info: dict = {}
        self.info_error: str | None = None
        path = folder / "ModInfo.json"
        if path.is_file():
            try:
                data, _ = jsonc.load(path)
                if isinstance(data, dict):
                    self.info = data
                else:
                    self.info_error = "ModInfo.json must be a JSON object"
            except (jsonc.JsoncError, OSError) as e:
                self.info_error = str(e)
        else:
            self.info_error = "ModInfo.json is missing"

    @property
    def id(self) -> str:
        return str(self.info.get("Id") or self.dir.name)

    def folder(self, seg: str, kind: str) -> Path:
        return self.dir / seg / kind if seg else self.dir / kind

    def candidates(self, rel: str) -> list[Path]:
        return [p for p in (self.folder(seg, rel) for seg in self.order) if p.is_dir()]

    def content(self, rel: str) -> Path | None:
        """The folder the game reads for rel (for example "Definitions"): the first that exists."""
        found = self.candidates(rel)
        return found[0] if found else None

    def content_segment(self, kind: str) -> str | None:
        """Like content, but the version folder it is in: "1.0", "CommonPre", "" for the root."""
        return next((seg for seg in self.order if self.folder(seg, kind).is_dir()), None)

    def content_file(self, rel: str) -> Path | None:
        """The file the game reads for a path without a version folder, for example a patch target."""
        kind = kind_of(rel)
        base = self.content(kind) if kind else self.dir
        path = base / rel[len(kind) + 1:] if base and kind else self.dir / rel
        return path if path.is_file() else None

    def version_segment(self, file: Path) -> str:
        """"0.15" for mods/X/0.15/Definitions/a.json, "" for mods/X/Definitions/a.json."""
        parts = file.relative_to(self.dir).parts
        if len(parts) > 1 and parts[0] in self.order and parts[0]:
            return parts[0]
        return ""

    def strip_version(self, file: Path) -> str:
        rel = file.relative_to(self.dir).as_posix()
        seg = self.version_segment(file)
        return rel[len(seg) + 1:] if seg else rel

    def segments(self) -> list[str]:
        """The first-level folders that hold game content in them, and "" for the mod's root."""
        found = [p.name for p in sorted(self.dir.iterdir())
                 if p.is_dir() and not p.name.startswith(".") and p.name not in TOP_FOLDERS
                 and any((p / top).is_dir() for top in TOP_FOLDERS)]
        return found + [""]

    def game_folders(self) -> list[str]:
        """The game versions the mod has a folder for, oldest first."""
        return sorted((s for s in self.segments() if _GAME.fullmatch(s)), key=game_key)

    def kinds(self) -> list[str]:
        """The kinds of content the mod has in any folder, each one looked up on its own."""
        found = set()
        for seg in self.segments():
            for top in TOP_FOLDERS:
                base = self.folder(seg, top)
                if not base.is_dir():
                    continue
                if top != "Config":
                    found.add(top)
                    continue
                for p in base.rglob("*"):
                    # A folder counts even when it is empty: the game stops at it
                    kind = kind_of(p.relative_to(base.parent).as_posix() + ("/" if p.is_dir() else ""))
                    if kind:
                        found.add(kind)
        return sorted(found, key=lambda k: (TOP_FOLDERS.index(k.split("/")[0]), k))


def kind_of(stripped: str) -> str | None:
    """The folder the game looks up for a path without its version folder: "Patches" for
    "Patches/a/b.json", "Config/Traits/Defs" for "Config/Traits/Defs/x.json"."""
    top = stripped.split("/")[0]
    if top != "Config":
        return top if top in TOP_FOLDERS and "/" in stripped else None
    for folder in catalog.config_folders():
        if stripped.startswith(folder + "/"):
            if folder in SPLIT_CONFIG_FOLDERS:
                sub = stripped[len(folder) + 1:].split("/")
                return f"{folder}/{sub[0]}" if len(sub) > 1 else None
            return folder
    return None


def has_files(folder: Path) -> bool:
    return any(p.is_file() for p in folder.rglob("*"))


def folder_problems(mod: Mod) -> list[tuple[str, str, str]]:
    """What is wrong or worth knowing about the mod's version folders, for the game version its
    load order belongs to: (severity, where, message)."""
    out = []
    game = newest_in(mod.order)
    for seg in mod.segments():
        if not seg or seg in mod.order:
            continue
        hint = _folder_hint(seg)
        if hint:
            out.append(("warning", f"{seg}/", f"no game version reads this folder; {hint}"))
        elif _GAME.fullmatch(seg) and seg not in GAME_VERSIONS and game_key(seg) < game_key(game):
            out.append(("warning", f"{seg}/", f"no game version reads this folder: there is no Stardeus {seg}"))
        elif _GAME.fullmatch(seg):
            out.append(("info", f"{seg}/", f"Stardeus {game} does not read it, {seg} and newer do"))
    for kind in mod.kinds():
        segs = [s for s in mod.order if mod.folder(s, kind).is_dir()]
        name = lambda s: mod.folder(s, kind).relative_to(mod.dir).as_posix() + "/"  # noqa: E731
        if segs and not has_files(mod.folder(segs[0], kind)):
            later = next((s for s in segs[1:] if has_files(mod.folder(s, kind))), None)
            if later is not None:
                out.append(("warning", name(segs[0]),
                            f"is empty: it hides {name(later)} on this computer, but the Workshop upload "
                            f"leaves out empty folders, so your players get {name(later)}. To have nothing "
                            "of this kind here, put a small file in it (for example empty.txt)"))
        for shared in SHARED_FOLDERS:
            if shared not in segs:
                continue
            for hidden in segs[segs.index(shared) + 1:]:
                out.append(("warning", name(hidden), f"no game version reads it, because {name(shared)} "
                                                     "comes first. The game takes one folder per kind of "
                                                     "content and does not merge them"))
            segs = segs[:segs.index(shared) + 1]
        for hidden in segs[1:]:
            out.append(("info", name(hidden), f"Stardeus {game} reads {name(segs[0])} instead"))
        if segs and _GAME.fullmatch(segs[0]) and segs[0] != game:
            out.append(("info", name(segs[0]), f"Stardeus {game} reads it too, because there is no "
                                               f"{game}/{kind}/"))
    if mod.info.get("DLLFiles") and mod.game_folders():
        out.append(("info", "ModInfo.json", '"DLLFiles" are looked up one by one: a file that is missing in '
                                            "a version's Libraries is taken from an older version or the root"))
    return out


def _folder_hint(seg: str) -> str | None:
    """What a misspelled version or shared folder should be called, None when the name is fine."""
    if seg in SHARED_FOLDERS or _GAME.fullmatch(seg):
        return None
    plain = re.sub(r"[\s_-]", "", seg).lower()
    for shared in SHARED_FOLDERS:
        if plain == shared.lower():
            return f"rename it to {shared}/ (upper and lower case matter on Linux)"
    if plain in ("common", "shared", "all"):
        return "folders for all versions are called CommonPre/ and CommonPost/"
    m = re.fullmatch(r"(?:v|version)?[\s_-]*(\d+)[._](\d+)(?:[._](?:\d+|x))*(?:-?(?:rc|alpha|beta)\d*)?",
                     seg.lower())
    if m:
        return f"rename it to {int(m.group(1))}.{int(m.group(2))}/"
    return None


def workspace_mods(order: list[str]) -> list[Mod]:
    if not MODS.is_dir():
        return []
    return [Mod(p, order) for p in sorted(MODS.iterdir())
            if p.is_dir() and not p.name.startswith(".")]


def find_mod(name: str, order: list[str]) -> Mod:
    folder = MODS / name
    if folder.is_dir():
        return Mod(folder, order)
    for mod in workspace_mods(order):
        if mod.id == name:
            return mod
    raise UserError(f'No mod "{name}" in mods/. Existing: '
                    + (", ".join(m.dir.name for m in workspace_mods(order)) or "none"))
