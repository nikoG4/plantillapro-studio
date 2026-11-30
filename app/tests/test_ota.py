import hashlib
import zipfile

import pytest

from app.core import ota


def release(tag="v1.2.0", **kw):
    name = f"PlantillaProStudio-{tag}-windows-x64.zip"
    base = f"https://github.com/{ota.REPO}/releases/download/{tag}/"
    return dict(tag_name=tag, assets=[
        dict(name=name, size=100, browser_download_url=base + name),
        dict(name="SHA256SUMS.txt", browser_download_url=base + "SHA256SUMS.txt")
    ], **kw)


def test_versions_and_stable_policy():
    assert ota.version_key("v1.1.0") > ota.version_key("1.1.0-beta.1")
    assert ota.version_key("v1.10.0") > ota.version_key("v1.2.0")
    assert ota.stable_asset(release("v1.0.0"), ota.VERSION) is None
    assert ota.stable_asset(release(prerelease=True), ota.VERSION) is None
    assert ota.stable_asset(release(draft=True), ota.VERSION) is None
    assert ota.stable_asset(release(), ota.VERSION)[0] == "v1.2.0"


def test_wrong_origin_and_checksum():
    r = release()
    r["assets"][0]["browser_download_url"] = "https://example.com/update.zip"
    with pytest.raises(ValueError):
        ota.stable_asset(r, ota.VERSION)
    h = hashlib.sha256(b"data").hexdigest()
    assert ota.expected_hash(f"{h}  file.zip\n".encode(), "file.zip") == h
    with pytest.raises(ValueError):
        ota.expected_hash(f"{h}  other.zip\n".encode(), "file.zip")


@pytest.mark.parametrize("name", ["../escape", "/absolute", "C:/absolute", "_internal/a:stream",
    "_internal/a\\b", "_internal/CON.txt", "_internal/a."])
def test_unsafe_zip_rejected_before_extraction(tmp_path, name):
    archive = tmp_path / "update.zip"
    dest = tmp_path / "dest"
    dest.mkdir()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(ota.EXE, b"exe")
        z.writestr("_internal/example", b"data")
        z.writestr(name, b"bad")
    with pytest.raises(ValueError):
        ota.extract_package(archive, dest)
    assert not list(dest.iterdir())


def test_valid_zip_and_offline_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    root = tmp_path / "install"
    cache = ota.cache_dir(root)
    dest = cache / "v1.2.0"
    dest.mkdir(parents=True)
    archive = tmp_path / "update.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(ota.EXE, b"exe")
        z.writestr("_internal/example", b"data")
    ota.extract_package(archive, dest)
    (dest / ".ota-complete").touch()
    def offline(*args, **kwargs):
        raise OSError("offline")
    monkeypatch.setattr(ota, "fetch", offline)
    assert ota.prepare(root) == [dest]
    (dest / ".ota-failed").touch()
    assert ota.prepare(root) == []
