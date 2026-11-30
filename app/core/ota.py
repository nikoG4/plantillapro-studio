"""Startup OTA for the official stable GitHub releases, without in-place replacement."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

REPO = "nikoG4/plantillapro-studio"
VERSION = "1.1.0-beta.1"  # Change before packaging each official release.
EXE = "PlantillaProStudio.exe"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
MAX_ZIP = 500 * 1024**2
MAX_UNPACKED = 1800 * 1024**2
TAG = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?\Z")
CHILD = "PLANTILLAPRO_OTA_CHILD"
ROOT = "PLANTILLAPRO_INSTALL_ROOT"
READY = "PLANTILLAPRO_OTA_READY"


def version_key(value):
    m = TAG.fullmatch(value)
    if not m:
        raise ValueError("Versión no admitida.")
    a, b, c, pre, n = m.groups()
    return (int(a), int(b), int(c), {None: 3, "rc": 2, "beta": 1, "alpha": 0}[pre], int(n or 0))


def stable_asset(release, installed):
    tag = release["tag_name"]
    if release.get("draft") or release.get("prerelease") or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        return None
    if version_key(tag) <= version_key(installed):
        return None
    name = f"PlantillaProStudio-{tag}-windows-x64.zip"
    base = f"https://github.com/{REPO}/releases/download/{tag}/"
    assets = {a["name"]: a for a in release["assets"]}
    package, sums = assets[name], assets["SHA256SUMS.txt"]
    if package["browser_download_url"] != base + name or sums["browser_download_url"] != base + "SHA256SUMS.txt":
        raise ValueError("Origen de actualización inválido.")
    if not 0 < package["size"] <= MAX_ZIP:
        raise ValueError("Tamaño de actualización inválido.")
    return tag, name, package["browser_download_url"], sums["browser_download_url"], package["size"]


class HTTPSOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise ValueError("Redirección no segura.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit, deadline, target=None, progress=lambda _: None):
    if not url.startswith("https://"):
        raise ValueError("HTTPS obligatorio.")
    request = urllib.request.Request(url, headers={"User-Agent": "PlantillaProStudio-OTA/1"})
    opener = urllib.request.build_opener(HTTPSOnly())
    digest = hashlib.sha256()
    data = bytearray()
    size = 0
    with opener.open(request, timeout=8) as response:
        stream = target.open("wb") if target else None
        try:
            while True:
                if time.monotonic() > deadline:
                    raise TimeoutError("Tiempo de actualización agotado.")
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit:
                    raise ValueError("Descarga demasiado grande.")
                digest.update(chunk)
                if stream:
                    stream.write(chunk)
                    progress(size)
                else:
                    data.extend(chunk)
        finally:
            if stream:
                stream.close()
    return (size, digest.hexdigest()) if target else bytes(data)


def expected_hash(sums, name):
    matches = []
    for line in sums.decode("utf-8-sig").splitlines():
        fields = line.split(maxsplit=1)
        if len(fields) == 2 and fields[1].lstrip("*") == name and re.fullmatch(r"[0-9a-fA-F]{64}", fields[0]):
            matches.append(fields[0].lower())
    if len(matches) != 1:
        raise ValueError("SHA-256 ausente o ambiguo.")
    return matches[0]


def extract_package(archive, dest):
    # Validate ALL members before creating any extracted files.
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        if len(members) > 25000 or sum(m.file_size for m in members) > MAX_UNPACKED:
            raise ValueError("Paquete demasiado grande.")
        seen = set()
        for m in members:
            name = m.filename.rstrip("/")
            parts = name.split("/")
            if not name or any(
                not p or p in (".", "..") or p.endswith((".", " "))
                or re.search(r'[<>:"\\|?*\x00-\x1f]', p)
                or re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", p)
                for p in parts
            ):
                raise ValueError("Ruta de paquete no válida.")
            mode = (m.external_attr >> 16) & 0o170000
            if mode not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise ValueError("Enlace o archivo especial no permitido.")
            key = name.casefold()
            if key in seen:
                raise ValueError("Ruta duplicada.")
            seen.add(key)
        if EXE.casefold() not in seen or not any(n.startswith("_internal/") for n in seen):
            raise ValueError("Paquete de aplicación incompleto.")
        for m in members:
            out = dest.joinpath(*m.filename.rstrip("/").split("/"))
            if m.is_dir():
                out.mkdir(parents=True, exist_ok=True)
            else:
                out.parent.mkdir(parents=True, exist_ok=True)
                with z.open(m) as src, out.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
        if not (dest / EXE).is_file() or not (dest / "_internal").is_dir():
            raise ValueError("Paquete de aplicación incompleto.")


def cache_dir(root):
    ident = hashlib.sha256(os.path.normcase(str(root.resolve())).encode()).hexdigest()[:20]
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PlantillaPro" / "ota" / ident


def installed_versions(cache):
    result = []
    if cache.is_dir():
        for path in cache.iterdir():
            if (re.fullmatch(r"v\d+\.\d+\.\d+", path.name) and not path.is_symlink()
                    and (path / ".ota-complete").is_file()
                    and not (path / ".ota-failed").exists()
                    and (path / EXE).is_file() and version_key(path.name) > version_key(VERSION)):
                result.append(path)
    return sorted(result, key=lambda p: version_key(p.name), reverse=True)


def prepare(root, report=lambda _: None):
    cache = cache_dir(root)
    cache.mkdir(parents=True, exist_ok=True)
    current = installed_versions(cache)
    installed = current[0].name if current else VERSION
    deadline = time.monotonic() + 150
    report("Buscando actualizaciones de PlantillaPro…")
    try:
        release = json.loads(fetch(API, 2 * 1024**2, deadline))
        info = stable_asset(release, installed)
        if info:
            tag, name, url, sums_url, size = info
            final = cache / tag
            # Do not repeatedly retry a version that failed startup.
            if not final.exists():
                with tempfile.TemporaryDirectory(prefix="stage-", dir=cache) as temp:
                    stage = Path(temp)
                    checksum = expected_hash(fetch(sums_url, 64 * 1024, deadline), name)
                    archive = stage / "update.zip"
                    received, digest = fetch(url, size, deadline, archive,
                        lambda n: report(f"Descargando {tag}: {n * 100 // size}%"))
                    if received != size or digest != checksum:
                        raise ValueError("La actualización no coincide con SHA-256.")
                    report("Verificando y preparando la nueva versión…")
                    dest = stage / "app"
                    dest.mkdir()
                    extract_package(archive, dest)
                    (dest / ".ota-complete").write_text(checksum, encoding="ascii")
                    try:
                        dest.rename(final)
                    except OSError:
                        if not final.exists():
                            raise
    except Exception as exc:
        report("No se pudo actualizar; se usará la versión disponible.")
        # Local diagnostics only; do not include user data or document paths.
        try:
            (cache / "last-error.txt").write_text(type(exc).__name__, encoding="utf-8")
        except OSError:
            pass
    return installed_versions(cache)


def launch_candidate(path, root, args):
    # A fresh PyInstaller process, not a child reusing the previous bundle.
    fd, marker = tempfile.mkstemp(prefix="plantillapro-ready-", dir=path.parent)
    os.close(fd)
    ready = Path(marker)
    env = os.environ.copy()
    env.update({CHILD: "1", ROOT: str(root), READY: str(ready), "PYINSTALLER_RESET_ENVIRONMENT": "1"})
    proc = None
    try:
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.SetDllDirectoryW(None)
        try:
            proc = subprocess.Popen([str(path / EXE), *args], cwd=str(root), env=env)
        finally:
            bundle = getattr(sys, "_MEIPASS", None)
            if bundle:
                kernel.SetDllDirectoryW(str(bundle))
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                return False
            if ready.read_text(encoding="ascii") == "ready":
                return True
            time.sleep(.15)
        return False
    finally:
        try:
            # On failure, stop only the process just created by this launcher.
            if proc is not None and proc.poll() is None and ready.read_text(encoding="ascii") != "ready":
                proc.terminate()
                proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        try:
            ready.unlink()
        except OSError:
            pass


def mark_ready():
    if os.environ.get(CHILD) == "1" and os.environ.get(READY):
        try:
            Path(os.environ[READY]).write_text("ready", encoding="ascii")
        except OSError:
            pass


def startup(app):
    """Return True when a verified newer editor was launched; otherwise open this one."""
    if os.name != "nt" or not getattr(sys, "frozen", False) or os.environ.get(CHILD) == "1":
        return False
    if "--no-update" in sys.argv:
        return False
    from PySide6.QtCore import QThread, Signal, Qt
    from PySide6.QtWidgets import QProgressDialog

    root = Path(sys.executable).resolve().parent
    dialog = QProgressDialog("Buscando actualizaciones…", "", 0, 0)
    dialog.setWindowTitle("PlantillaPro Studio")
    dialog.setCancelButton(None)
    dialog.setWindowFlags(dialog.windowFlags() & ~Qt.WindowType.WindowCloseButtonHint)
    dialog.setMinimumDuration(0)
    dialog.setAutoClose(False)
    dialog.setWindowModality(Qt.WindowModality.ApplicationModal)

    class Worker(QThread):
        status = Signal(str)
        launched = False

        def run(self):
            try:
                for path in prepare(root, self.status.emit):
                    self.status.emit(f"Iniciando PlantillaPro {path.name}…")
                    try:
                        if launch_candidate(path, root, sys.argv[1:]):
                            self.launched = True
                            return
                    except Exception:
                        pass
                    try:
                        (path / ".ota-failed").touch()
                    except OSError:
                        pass
            except Exception:
                pass

    worker = Worker()
    worker.status.connect(dialog.setLabelText)
    worker.finished.connect(dialog.accept)
    worker.start()
    dialog.exec()
    worker.wait()
    return worker.launched
