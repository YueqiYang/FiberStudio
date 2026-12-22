"""Publish a portable ZIP and atomically update the local automatic-update feed."""
from pathlib import Path
import argparse
import json
import shutil
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from fiberstudio import __version__
from fiberstudio.updating import atomic_json, file_sha256, version_tuple


def publish(distribution, output):
    distribution, output = Path(distribution).resolve(), Path(output).resolve()
    if not (distribution / "FiberStudio.exe").is_file() or not (distribution / "_internal").is_dir():
        raise ValueError("Not a complete portable distribution")
    from sync_docs import sync
    sync(root)
    output.mkdir(parents=True, exist_ok=True)
    atomic_json(distribution / "release.json", dict(app_id="fiberstudio", version=__version__))
    for name in ("README.md", "README.en.md", "CHANGELOG.md", "CHANGELOG.en.md", "VALIDATION.md", "requirements-build-lock.txt"):
        shutil.copy2(root / name, distribution / name)
    (distribution/'assets').mkdir(exist_ok=True)
    shutil.copy2(root/'assets/logo-header.png',distribution/'assets/logo-header.png')
    source_zip = output / f"FiberStudio_v{__version__}_Source.zip"
    with zipfile.ZipFile(source_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in root.rglob("*"):
            relative = path.relative_to(root)
            if path.name.startswith((".env","client_secret","credentials.json")) or path.name.endswith((".private.md",".docs-tmp",".pem",".key",".pyc")):
                continue
            if relative.as_posix()=="assets/update_sources.json":
                archive.writestr("FiberStudio_Source/assets/update_sources.json",json.dumps({"manifest_path":"","portable_path":""}))
                continue
            if path.is_file() and relative.parts[0] != "releases" and not any(part in ("__pycache__", ".pytest_cache", "dist", "build", ".venv", ".git") for part in relative.parts):
                archive.write(path, Path("FiberStudio_Source") / relative)
    with zipfile.ZipFile(source_zip) as source_package:
        if source_package.testzip() is not None:
            raise ValueError("Source ZIP failed integrity verification")
        for member in source_package.namelist():
            if member.lower().endswith((".md",".json",".py",".txt",".ps1",".bat",".spec")):
                data = source_package.read(member).lower().replace(bytes([92]),b"/")
                if any(marker in data for marker in (b"c:/" + b"users/", b"-----begin " + b"private key-----")):
                    raise ValueError("Private data in "+member)
    shutil.copy2(source_zip, distribution / source_zip.name)
    target = output / f"FiberStudio_v{__version__}_Windows.zip"
    stage = target.with_suffix(".new.zip")
    with zipfile.ZipFile(stage, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in distribution.rglob("*"):
            if path.is_file():
                archive.write(path, Path("FiberStudio") / path.relative_to(distribution))
    with zipfile.ZipFile(stage) as archive:
        if archive.testzip() is not None:
            raise ValueError("Windows ZIP failed integrity verification")
    stage.replace(target)
    feed = dict(app_id="fiberstudio", format_version=1, version=__version__, package=target.name, sha256=file_sha256(target))
    manifest = output / "FiberStudio_updates.json"
    old = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else None
    if old is None or version_tuple(feed["version"]) >= version_tuple(old["version"]):
        atomic_json(manifest, feed)
    return feed


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("distribution")
    parser.add_argument("--output")
    args = parser.parse_args()
    default = Path(json.loads((root / "assets" / "update_sources.json").read_text(encoding="utf-8"))["manifest_path"]).parent
    print(json.dumps(publish(args.distribution, args.output or default), ensure_ascii=False, indent=2))
