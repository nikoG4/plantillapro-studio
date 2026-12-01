from app.core.updates import select_release, version_key, REPO

def release(tag, beta=False, **kwargs):
    base = f"https://github.com/{REPO}/releases/download/{tag}/"
    name = f"PlantillaProStudio-{tag}-Setup-x64.exe"
    return dict(tag_name=tag, prerelease=beta, assets=[
        dict(name=name, size=100, browser_download_url=base+name),
        dict(name="SHA256SUMS.txt", browser_download_url=base+"SHA256SUMS.txt")], **kwargs)

def test_channels_never_mix():
    releases = [release("v1.0.1"), release("v1.1.0-beta.1", True),
                release("v1.1.0-beta.10", True), release("v2.0.0", draft=True)]
    assert select_release(releases, "stable")["tag"] == "v1.0.1"
    assert select_release(releases, "beta")["tag"] == "v1.1.0-beta.10"
    assert version_key("v1.1.0") > version_key("v1.1.0-beta.10")

def test_reject_zip_wrong_origin_missing_checksum_and_mislabeled_beta():
    r = release("v1.0.1")
    r["assets"][0]["browser_download_url"] = "https://example.org/setup.exe"
    assert select_release([r], "stable") is None
    assert select_release([release("v1.1.0-beta.1")], "beta") is None
    r = release("v1.0.2")
    r["assets"].pop()
    assert select_release([r], "stable") is None
