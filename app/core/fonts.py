"""Resolve installed font families to actual FreeType faces (including TTC indices)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont


@dataclass(frozen=True)
class Face:
    family: str
    style: str
    path: str
    index: int


def _key(value: str) -> str:
    return re.sub(r"[\s_-]+", "", value).casefold()


def _roots():
    if os.name == "nt":
        return [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
                Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Microsoft/Windows/Fonts"]
    return [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
            Path.home() / ".local/share/fonts", Path.home() / ".fonts",
            Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library/Fonts"]


def _paths():
    paths = set()
    for root in _roots():
        try:
            for p in root.rglob("*"):
                if p.suffix.lower() in {".ttf", ".otf", ".ttc", ".otc"} and p.is_file():
                    paths.add(str(p))
        except OSError:
            continue
    if os.name == "nt":
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as key:
                    for i in range(winreg.QueryInfoKey(key)[1]):
                        _, value, _ = winreg.EnumValue(key, i)
                        if not isinstance(value, str):
                            continue
                        p = Path(os.path.expandvars(value))
                        if not p.is_absolute():
                            p = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / p
                        if p.suffix.lower() in {".ttf", ".otf", ".ttc", ".otc"} and p.is_file():
                            paths.add(str(p))
            except OSError:
                continue
    return sorted(paths, key=str.casefold)


@lru_cache(maxsize=1)
def installed_faces():
    result = []
    for path in _paths():
        count = 64 if Path(path).suffix.lower() in {".ttc", ".otc"} else 1
        for index in range(count):
            try:
                face = ImageFont.truetype(path, size=12, index=index)
                family, style = face.getname()
                if family:
                    result.append(Face(family, style, path, index))
            except (OSError, ValueError):
                break
    return tuple(result)


def families():
    return sorted({f.family for f in installed_faces()}, key=str.casefold)


def _score(face, bold, italic):
    style = face.style.casefold()
    is_bold = any(t in style for t in ("bold", "demi", "black", "heavy"))
    is_italic = any(t in style for t in ("italic", "oblique", "slanted"))
    regular = style in ("regular", "normal", "book", "roman")
    return (int(is_bold != bold) + int(is_italic != italic), int(not regular and not bold and not italic), face.path.casefold(), face.index)


@lru_cache(maxsize=512)
def resolve(family, bold=False, italic=False):
    requested = _key(family)
    matches = [f for f in installed_faces() if _key(f.family) == requested]
    if not matches:
        return None
    return min(matches, key=lambda f: _score(f, bold, italic))


def open_face(face, size):
    return ImageFont.truetype(face.path, size=size, index=face.index)
