"""Builds a mod's C# project into its Libraries folder, for the installed game or for a chosen version."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from . import mods, snapshot, versions
from .mods import Mod
from .util import UserError, rel


def projects(mod: Mod) -> list[Path]:
    found = sorted((mod.dir / ".vscode").glob("*.csproj"))
    if not found:
        found = sorted(p for p in mod.dir.rglob("*.csproj")
                       if "obj" not in p.relative_to(mod.dir).parts)
    return found


def run(mod: Mod, paths: dict, configuration: str, games: list[str] | None = None) -> int:
    found = projects(mod)
    if not found:
        raise UserError(f"{rel(mod.dir)} has no .csproj. Create one with the C# template "
                        "(see the stardeus-mod-csharp skill).")
    dotnet = shutil.which("dotnet")
    if not dotnet:
        raise UserError("The .NET SDK is not installed: https://dotnet.microsoft.com/download")
    if games:
        for proj in found:
            if "$(StardeusManaged)" not in proj.read_text(encoding="utf-8-sig", errors="replace"):
                raise UserError(f"{rel(proj)} names the game's DLL folder itself, so it can only be built "
                                "for the installed game. Change its game Reference to "
                                'Include="$(StardeusManaged)/*.dll" first')
        code = 0
        for game in games:
            code = _build(mod, found, dotnet, paths, configuration, game) or code
    else:
        code = _build(mod, found, dotnet, paths, configuration, None)
    if code == 0:
        print("Restart the game to load the new DLL (the game loads mod code only at startup).")
    return code


def _build(mod: Mod, found: list[Path], dotnet: str, paths: dict, configuration: str,
           game: str | None) -> int:
    snap = snapshot.for_game(game) if game else snapshot.path_for(paths["snapshot_id"])
    order = mods.load_order(snap)
    managed = snapshot.managed_dir(snap, paths) if game else Path(paths["managed_dir"])
    options = [f"-p:StardeusManaged={managed}",
               # MSBuild splits options at semicolons unless they are escaped
               f"-p:StardeusSymbols={'%3B'.join(versions.symbols(order))}"]
    libraries = mod.dir / game / "Libraries" if game else None
    if libraries:
        # Its own obj folder: the versions must not reuse each other's results
        options += [f"-p:OutputPath={libraries.as_posix()}/", f"-p:IntermediateOutputPath=obj/{game}/"]
    code = 0
    for proj in found:
        print(f"Building {rel(proj)}" + (f" for Stardeus {game}" if game else ""), flush=True)
        cmd = [dotnet, "build", str(proj), "-c", configuration, "-nologo", *options]
        code = subprocess.run(cmd).returncode or code
    if code:
        return code
    view = Mod(mod.dir, order)
    read = view.content("Libraries")
    for dll in sorted(read.glob("*.dll")) if read else []:
        print(f"  {rel(dll)}")
    if libraries is None and read and view.content_segment("Libraries"):
        print(f"  Note: the installed game reads {rel(read)}/ and ignores {rel(mod.dir)}/Libraries/. Build "
              "with --game to fill the version folders")
    if libraries:
        _warn_left_behind(view, libraries)
    return 0


def _warn_left_behind(mod: Mod, libraries: Path) -> None:
    """DLLs beside the mod's own (a library it uses) are not read once a version has its own folder."""
    have = {p.name for p in libraries.glob("*.dll")}
    for other in mod.candidates("Libraries"):
        left = sorted(p.name for p in other.glob("*.dll") if p.name not in have)
        if left and other != libraries:
            print(f"  Note: {', '.join(left)} is only in {rel(other)}/, which this game version ignores now. "
                  f"Copy it to {rel(libraries)}/ if the mod still needs it")
