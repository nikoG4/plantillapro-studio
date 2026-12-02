"""Official installer releases, independent of the experimental assistant."""
from __future__ import annotations

import json
import re
from urllib.request import Request, urlopen

VERSION = "1.1.0-beta.2"
REPO = "nikoG4/plantillapro-studio"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=100"
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?\Z")


def version_key(tag):
    match = TAG.fullmatch(tag if tag.startswith("v") else "v" + tag)
    if not match:
        raise ValueError("Versión inválida")
    major, minor, patch, beta = match.groups()
    return (int(major), int(minor), int(patch), beta is None, int(beta or 0))


def select_release(releases, channel):
    if channel not in {"stable", "beta"}:
        raise ValueError("Canal inválido")
    choices = []
    for release in releases:
        tag = release.get("tag_name", "")
        match = TAG.fullmatch(tag)
        if not match or release.get("draft"):
            continue
        is_beta = match.group(4) is not None
        if bool(release.get("prerelease")) != is_beta or (channel == "beta") != is_beta:
            continue
        name = f"PlantillaProStudio-{tag}-Setup-x64.exe"
        base = f"https://github.com/{REPO}/releases/download/{tag}/"
        assets = {a.get("name"): a for a in release.get("assets", [])}
        installer, sums = assets.get(name, {}), assets.get("SHA256SUMS.txt", {})
        if installer.get("browser_download_url") != base + name or sums.get("browser_download_url") != base + "SHA256SUMS.txt":
            continue
        if not 0 < installer.get("size", 0) < 2 * 1024**3:
            continue
        choices.append({"tag": tag, "url": base + name, "checksum": base + "SHA256SUMS.txt"})
    return max(choices, key=lambda item: version_key(item["tag"]), default=None)


def check(channel):
    req = Request(API, headers={"User-Agent": "PlantillaProStudio", "Accept": "application/vnd.github+json"})
    with urlopen(req, timeout=10) as response:
        payload = response.read(4*1024*1024 + 1)
    if len(payload) > 4*1024*1024:
        raise ValueError("Respuesta demasiado grande")
    return select_release(json.loads(payload), channel)
