"""Which folder of a mod each game version reads, and picking the game versions of a command."""
from __future__ import annotations

from . import mods, snapshot
from .util import UserError, game_key, game_of


def parse(value: str | None) -> list[str] | None:
    """The versions of a --game option, oldest first: "1.0", "0.15,1.0" or "all" (every version with
    a snapshot). None without the option: the installed game."""
    if not value:
        return None
    if value.strip().lower() == "all":
        found = list(snapshot.by_game())
        if not found:
            raise UserError("There is no game snapshot yet. Run: tools/stardeus setup")
        return found
    games = set()
    for part in value.split(","):
        game = game_of(part.strip())
        if not game:
            raise UserError(f'"{part}" is not a game version. Use for example --game 1.0, --game 0.15,1.0 '
                            "or --game all")
        snapshot.for_game(game)
        games.add(game)
    return sorted(games, key=game_key)


def symbols(order: list[str]) -> list[str]:
    """What C# code can ask with #if: STARDEUS_1_0_OR_NEWER for 1.0 and every later version."""
    games = sorted((seg for seg in order if seg[:1].isdigit()), key=game_key)
    return [f"STARDEUS_{game.replace('.', '_')}_OR_NEWER" for game in games]


def report(mod: mods.Mod) -> str:
    """The table behind tools/stardeus versions: kinds of content against game versions."""
    snaps = snapshot.by_game()
    games = sorted(set(snaps) | set(mod.game_folders()), key=game_key)
    orders = {g: mods.load_order(snaps[g]) if g in snaps else mods.order_for(g) for g in games}
    views = {g: mods.Mod(mod.dir, orders[g]) for g in games}

    def cell(game: str, kind: str) -> str:
        seg = views[game].content_segment(kind)
        if seg is None:
            return "-"
        text = f"{seg}/" if seg else "root"
        return text if mods.has_files(mod.folder(seg, kind)) else f"{text} (empty)"

    rows = [["", *(f"Stardeus {g}" for g in games)]]
    rows += [[kind, *(cell(g, kind) for g in games)] for kind in mod.kinds()]
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    lines = [f"{mod.id}: the folder each game version reads"]
    lines += ["  " + "  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in rows]
    if len(rows) == 1:
        lines.append("  no game content yet")

    seen = set()
    notes = []
    for g in games:
        for severity, at, message in mods.folder_problems(views[g]):
            if severity == "warning" and (at, message) not in seen:
                seen.add((at, message))
                notes.append(f"  WARNING {at}: {message}")
    differ = [row[0] for row in rows[1:] if len(set(row[1:])) > 1]
    if differ:
        lines.append(f"  Different per version: {', '.join(differ)}")
    elif len(rows) > 1 and len(games) > 1:
        lines.append("  Every version reads the same files")
    lines += notes
    missing = [g for g in games if g not in snaps]
    if missing:
        lines.append(f"  No snapshot of Stardeus {', '.join(missing)}: validate and build cannot cover it yet")
    return "\n".join(lines)
