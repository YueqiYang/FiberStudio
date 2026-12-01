"""Local release-feed updates. Never replace files in a running installation."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import re
import shutil
import stat
import uuid
import zipfile
import os
import time

APP_ID = "fiberstudio"


def version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise ValueError("Invalid release version / 版本号格式无效")
    return tuple(map(int, value.split(".")))


def file_sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".new")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def read_release(folder):
    release = json.loads((Path(folder) / "release.json").read_text(encoding="utf-8"))
    if release.get("app_id") != APP_ID:
        raise ValueError("Not a Fiber Studio release / 不是 Fiber Studio 安装包")
    version_tuple(release["version"])
    return release


def prepare_update(current_version, manifest_path, install_root, progress=None):
    """Verify a published ZIP, unpack safely into a separate version, return its executable."""
    manifest_path, install_root = Path(manifest_path), Path(install_root).resolve()
    if not manifest_path.is_file():
        return None
    feed = json.loads(manifest_path.read_text(encoding="utf-8"))
    if feed.get("app_id") != APP_ID or feed.get("format_version") != 1:
        raise ValueError("Invalid update manifest / 更新清单无效")
    if version_tuple(feed["version"]) <= version_tuple(current_version):
        return None
    package = (manifest_path.parent / feed["package"]).resolve()
    # A local publisher may reference only packages in its own release directory.
    if package.parent != manifest_path.parent.resolve() or package.suffix.lower() != ".zip":
        raise ValueError("Update package is outside the release folder / 更新包路径不在发布目录内")
    digest = feed.get("sha256", "")
    if not re.fullmatch(r"[a-fA-F0-9]{64}", digest) or file_sha256(package).lower() != digest.lower():
        raise ValueError("Update checksum mismatch / 更新包校验失败，原程序未改变")
    install_root.mkdir(parents=True, exist_ok=True)
    target = install_root / f"{feed['version']}-{digest[:12].lower()}"
    try:
        existing = read_release(target)
        marker = json.loads((target / "installed.json").read_text(encoding="utf-8"))
        if existing["version"] == feed["version"] and marker.get("sha256") == digest and (target / "FiberStudio.exe").is_file() and (target / "_internal").is_dir():
            return dict(version=feed["version"], program=str(target / "FiberStudio.exe"), sha256=digest)
    except (OSError, ValueError, KeyError):
        pass
    if target.exists():
        target = target.with_name(target.name + "-" + uuid.uuid4().hex[:8])
    stage = install_root / (".staging-" + uuid.uuid4().hex)
    stage.mkdir()
    try:
        with zipfile.ZipFile(package) as archive:
            entries = archive.infolist()
            if len(entries) > 15000 or sum(info.file_size for info in entries) > 2_000_000_000:
                raise ValueError("Update package exceeds size limits / 更新包超出大小限制")
            for index, info in enumerate(entries):
                name = info.filename.replace("\\", "/")
                parts = PurePosixPath(name).parts
                if (not parts or parts[0] != "FiberStudio" or name.startswith("/")
                    or ".." in parts or any(":" in part for part in parts)
                    or stat.S_ISLNK(info.external_attr >> 16)):
                    raise ValueError("Unsafe path in update ZIP / 更新包包含不安全路径")
                output = stage.joinpath(*parts).resolve()
                output.relative_to(stage.resolve())
                if info.is_dir():
                    output.mkdir(parents=True, exist_ok=True)
                else:
                    output.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(info) as source, output.open("wb") as destination:
                        shutil.copyfileobj(source, destination)
                if progress and (index % 50 == 0 or index + 1 == len(entries)):
                    progress(index + 1, len(entries))
        application = stage / "FiberStudio"
        release = read_release(application)
        if release["version"] != feed["version"] or not (application / "FiberStudio.exe").is_file() or not (application / "_internal").is_dir():
            raise ValueError("Incomplete update package / 更新包内容不完整")
        atomic_json(application / "installed.json", dict(sha256=digest, version=feed["version"]))
        application.replace(target)
        return dict(version=feed["version"], program=str(target / "FiberStudio.exe"), sha256=digest)
    finally:
        # Only our newly-created staging directory may be removed.
        resolved = stage.resolve()
        resolved.relative_to(install_root)
        if resolved != install_root and resolved.name.startswith(".staging-") and resolved.exists():
            shutil.rmtree(resolved)


def prepare_zip_update(current_version,package,install_root,progress=None):
    """Use the same validated installer for an explicitly selected offline package."""
    import tempfile
    package=Path(package).resolve()
    with zipfile.ZipFile(package) as archive:
        info=archive.getinfo('FiberStudio/release.json')
        if info.file_size>65536:raise ValueError('Invalid release metadata')
        release=json.loads(archive.read(info).decode('utf-8'))
    if release.get('app_id')!=APP_ID:raise ValueError('Not a Fiber Studio Windows package / 不是 Fiber Studio Windows 安装包')
    if version_tuple(release['version'])<=version_tuple(current_version):raise ValueError('Please select a newer version / 请选择比当前版本更新的安装包')
    # The package remains beside its temporary manifest; no write access to the ZIP's directory is needed.
    with tempfile.TemporaryDirectory(prefix='fiberstudio-offline-') as temporary:
        folder=Path(temporary);copy=folder/'Windows.zip';shutil.copyfile(package,copy)
        manifest=folder/'updates.json'
        atomic_json(manifest,dict(app_id=APP_ID,format_version=1,version=release['version'],package=copy.name,sha256=file_sha256(copy)))
        return prepare_update(current_version,manifest,install_root,progress)


def installed_redirect(current_version, pointer, install_root):
    try:
        info = json.loads(Path(pointer).read_text(encoding="utf-8"))
        if version_tuple(info["version"]) <= version_tuple(current_version):
            return None
        program = Path(info["program"]).resolve()
        program.relative_to(Path(install_root).resolve())
        release = read_release(program.parent)
        if release["version"] == info["version"] and program.name == "FiberStudio.exe" and program.is_file():
            return str(program)
    except (OSError, ValueError, KeyError):
        pass
    return None


def adopt_install(program, current_version, pointer, install_root):
    try:
        program = Path(program).resolve()
        program.relative_to(Path(install_root).resolve())
        if read_release(program.parent)["version"] != current_version:
            return False

        if not (program.parent / "installed.json").is_file():
            return False
        atomic_json(pointer, dict(version=current_version, program=str(program)))
        return True
    except (OSError, ValueError, KeyError):
        return False


def wait_for_parent_exit(pid, timeout=30):
    """Wait for the old executable to release its files before replacing its directory."""
    if os.name != "nt":
        raise OSError("Portable replacement requires Windows")
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x00100000, False, int(pid))
    if not handle:
        if ctypes.get_last_error() == 87:  # Process already exited.
            return
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if kernel.WaitForSingleObject(handle, int(timeout * 1000)) != 0:
            raise OSError("Old Fiber Studio did not exit; installation kept unchanged")
    finally:
        kernel.CloseHandle(handle)


def portable_migration_plan(source, target, version, session, plan_path):
    """Bridge old separate-directory updaters to the user's new fixed directory."""
    source, target = Path(source).resolve(), Path(target).resolve()
    if source == target or not (source / "installed.json").is_file():
        return None
    if target.exists() and version_tuple(read_release(target)["version"]) >= version_tuple(version):
        return None
    plan = dict(source=str(source), target=str(target), version=version,
                exe_sha256=file_sha256(source / "FiberStudio.exe"), parent_pid=os.getpid(), session=str(session))
    atomic_json(plan_path, plan)
    return plan


def replace_portable_install(source, target, expected_version):
    """Stage a complete release, preserve the old directory, then switch the fixed entry."""
    source, target = Path(source).resolve(), Path(target).resolve()
    if source == target or target in source.parents or source in target.parents or target == target.parent:
        raise ValueError("Overlapping portable installation paths")
    release = read_release(source)
    if release["version"] != expected_version or not (source / "FiberStudio.exe").is_file() or not (source / "_internal").is_dir():
        raise ValueError("Incomplete portable source")
    if target.exists():
        old = read_release(target)
        if version_tuple(old["version"]) > version_tuple(expected_version):
            raise ValueError("Refusing portable downgrade")
    stage = target.with_name(target.name + "-stage-" + uuid.uuid4().hex[:8])
    backup = target.with_name(target.name + "-backup-" + time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
    # Both rename targets are fixed siblings, never recursively move an ancestor.
    assert stage.parent == target.parent == backup.parent
    shutil.copytree(source, stage)
    if file_sha256(source / "FiberStudio.exe") != file_sha256(stage / "FiberStudio.exe"):
        raise ValueError("Staged portable executable checksum mismatch")
    existed = target.exists()
    if existed:
        try:
            target.rename(backup)
        except OSError as exc:
            if getattr(exc,"winerror",None) not in (32,33):raise
            # A directory handle (Explorer, terminal, etc.) can forbid renaming the
            # root even after the old application has exited. Child entries can
            # still be switched; real executable/DLL locks fail and roll back.
            _switch_contents(stage,target,backup)
            return backup
    try:
        stage.rename(target)
    except OSError:
        if existed:
            backup.rename(target)
        raise
    if os.name == "nt":
        import ctypes
        notify = ctypes.windll.shell32.SHChangeNotify
        notify.argtypes = [ctypes.c_long, ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_void_p]
        notify(0x2000, 0x0005, str(target / "FiberStudio.exe"), None)
    return backup if existed else None


def _switch_contents(stage,target,backup):
    """Preserve every old entry; reverse both move lists on any failed switch."""
    assert stage.parent == target.parent == backup.parent
    backup.mkdir()
    old_entries=list(target.iterdir());new_entries=list(stage.iterdir())
    moved_old=[];moved_new=[]
    try:
        for entry in old_entries:
            entry.rename(backup/entry.name);moved_old.append(entry.name)
        for entry in new_entries:
            entry.rename(target/entry.name);moved_new.append(entry.name)
    except OSError as original:
        try:
            for name in reversed(moved_new):(target/name).rename(stage/name)
            for name in reversed(moved_old):(backup/name).rename(target/name)
        except OSError as rollback:
            raise OSError(f"Update rollback incomplete; preserved files in {backup} and {stage}: {rollback}") from original
        raise
