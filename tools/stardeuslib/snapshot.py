"""A read-only copy of the installed game's Core text files inside the workspace.

Agents read the game from here (no permission prompts, no sandbox limits), and after a game
update two snapshots show what changed. Graphics are not copied, only listed in graphics.txt.
The newest snapshot of every game version (0.15, 1.0) stays, with the game's DLLs, so that a mod
can be checked and built for a version that is not the installed one.
"""
from __future__ import annotations

import difflib
import fnmatch
import hashlib
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from .links import is_link
from .util import LOCAL, UserError, game_key, game_of, read_json, write_json

GAME = LOCAL / "game"
TEXT_SUFFIXES = {".json", ".cs", ".csv", ".txt", ".md"}
COPY_DIRS = ["Definitions", "Config", "Scenarios", "Translations", "ReferenceSourceCode"]
COPY_FILES = ["ModInfo.json", "README.md"]
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
KEEP = 3


def path_for(snapshot_id: str) -> Path:
    return GAME / snapshot_id


def is_complete(path: Path) -> bool:
    return (path / "meta.json").is_file()


def _copy_files(jobs: list[tuple[Path, Path]]) -> int:
    for folder in {target.parent for _, target in jobs}:
        folder.mkdir(parents=True, exist_ok=True)
    # Thousands of small files: virus scanners make each copy slow, not the disk
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda job: shutil.copyfile(*job), jobs))
    return len(jobs)


def _copy_tree(src: Path, dst: Path) -> int:
    jobs = []
    for dirpath, _, files in os.walk(src):
        rel = Path(dirpath).relative_to(src)
        for name in files:
            if Path(name).suffix.lower() not in TEXT_SUFFIXES:
                continue
            jobs.append((Path(dirpath) / name, dst / rel / name))
    return _copy_files(jobs)


def _graphics_index(graphics: Path) -> list[str]:
    ids = []
    for dirpath, _, files in os.walk(graphics):
        for name in files:
            p = Path(name)
            if p.suffix.lower() in IMAGE_SUFFIXES:
                rel = (Path(dirpath) / p.stem).relative_to(graphics).as_posix()
                ids.append(rel)
    return sorted(ids)


def _safe_rmtree(path: Path) -> None:
    if is_link(path):
        raise UserError(f"{path} is a link; refusing to delete through it")
    if path.exists():
        shutil.rmtree(path)


def _copy_managed(info: dict, snap: Path) -> None:
    managed = Path(info["managed_dir"])
    if managed.is_dir():
        _copy_files([(p, snap / "Managed" / p.name) for p in managed.glob("*.dll")])


def make(info: dict, force: bool = False) -> tuple[Path, bool]:
    """Creates the snapshot for the installed build unless it exists. Returns (path, created)."""
    dest = path_for(info["snapshot_id"])
    if is_complete(dest) and not force:
        if not (dest / "Managed").is_dir():  # made before snapshots kept the DLLs
            _copy_managed(info, dest)
            prune(keep_id=info["snapshot_id"])
        return dest, False
    core = Path(info["core_dir"])
    tmp = dest.with_name(dest.name + ".partial")
    _safe_rmtree(tmp)
    counts = {}
    for d in COPY_DIRS:
        if (core / d).is_dir():
            counts[d] = _copy_tree(core / d, tmp / "Core" / d)
    for f in COPY_FILES:
        if (core / f).is_file():
            (tmp / "Core").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(core / f, tmp / "Core" / f)
    # The mod versions this build refuses to load, next to the Mods folder in StreamingAssets
    disabled = core.parent.parent / "DisabledMods.json"
    if disabled.is_file():
        tmp.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(disabled, tmp / "DisabledMods.json")
    sprites = _graphics_index(core / "Graphics") if (core / "Graphics").is_dir() else []
    (tmp / "graphics.txt").write_text("\n".join(sprites) + "\n", encoding="utf-8")
    managed = Path(info["managed_dir"])
    dlls = sorted(p.name for p in managed.glob("*.dll")) if managed.is_dir() else []
    (tmp / "managed.txt").write_text("\n".join(dlls) + "\n", encoding="utf-8")
    _copy_managed(info, tmp)
    write_json(tmp / "meta.json", {
        "snapshot_id": info["snapshot_id"],
        "game_version": info.get("game_version"),
        "build_id": (info.get("steam") or {}).get("build_id"),
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "files": counts,
        "sprites": len(sprites),
    })
    _safe_rmtree(dest)
    os.replace(tmp, dest)
    prune(keep_id=info["snapshot_id"])
    return dest, True


def all_snapshots() -> list[tuple[Path, dict]]:
    if not GAME.is_dir():
        return []
    found = []
    for p in GAME.iterdir():
        if p.is_dir() and is_complete(p):
            found.append((p, read_json(p / "meta.json")))
    return sorted(found, key=lambda x: x[1].get("created", ""))


def by_game() -> dict[str, Path]:
    """The newest snapshot of each game version, oldest version first: {"0.15": ..., "1.0": ...}."""
    newest = {}
    for path, meta in all_snapshots():
        game = game_of(meta.get("game_version") or path.name)
        if game:
            newest[game] = path
    return {game: newest[game] for game in sorted(newest, key=game_key)}


def for_game(game: str) -> Path:
    found = by_game()
    if game not in found:
        raise UserError(
            f"There is no snapshot of Stardeus {game} (have: {', '.join(found) or 'none'}). Install that "
            "version once: in Steam, right click Stardeus > Properties > Game Versions & Betas, pick "
            "a branch that has it, wait for the download, then run: tools/stardeus setup")
    return found[game]


def managed_dir(snap: Path, paths: dict) -> Path:
    """The DLLs of the snapshot's game version."""
    if snap.name == paths.get("snapshot_id"):
        return Path(paths["managed_dir"])
    if not (snap / "Managed").is_dir():
        raise UserError(f"The snapshot {snap.name} has no game DLLs. Switch Steam to that version, "
                        "then run: tools/stardeus setup")
    return snap / "Managed"


def prune(keep_id: str, keep: int = KEEP) -> None:
    newest = {p.name for p in by_game().values()} | {keep_id}
    snaps = [p for p, _ in all_snapshots()]
    for p in snaps:
        if p.name not in newest:
            _safe_rmtree(p / "Managed")
    removable = [p for p in snaps if p.name not in newest]
    while removable and len(removable) + len(newest) > keep:
        _safe_rmtree(removable.pop(0))
    for p in GAME.glob("*.partial") if GAME.is_dir() else []:
        _safe_rmtree(p)


def current(paths: dict) -> Path:
    snap = path_for(paths["snapshot_id"])
    if not is_complete(snap):
        raise UserError("The game snapshot is missing. Run: tools/stardeus setup")
    return snap


def _files(root: Path) -> dict[str, Path]:
    out = {}
    base = root / "Core"
    for dirpath, _, files in os.walk(base):
        for name in files:
            full = Path(dirpath) / name
            out[full.relative_to(base).as_posix()] = full
    return out


def _digest(p: Path) -> str:
    return hashlib.sha1(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def diff(old: Path, new: Path, pattern: str | None = None) -> dict[str, list[str]]:
    a, b = _files(old), _files(new)
    if pattern:
        a = {k: v for k, v in a.items() if fnmatch.fnmatch(k, pattern)}
        b = {k: v for k, v in b.items() if fnmatch.fnmatch(k, pattern)}
    added = sorted(set(b) - set(a))
    removed = sorted(set(a) - set(b))
    changed = sorted(k for k in set(a) & set(b) if _digest(a[k]) != _digest(b[k]))
    return {"added": added, "removed": removed, "changed": changed}


def unified(old: Path, new: Path, rel_path: str) -> str:
    def lines(root: Path) -> list[str]:
        p = root / "Core" / rel_path
        if not p.is_file():
            return []
        return p.read_text(encoding="utf-8-sig", errors="replace").splitlines(keepends=True)
    return "".join(difflib.unified_diff(lines(old), lines(new),
                                        f"{old.name}/{rel_path}", f"{new.name}/{rel_path}"))
