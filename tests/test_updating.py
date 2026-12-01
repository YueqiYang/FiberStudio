import json
from pathlib import Path
import zipfile

import pytest

from fiberstudio.updating import (adopt_install, atomic_json, file_sha256,
                                   installed_redirect, prepare_update, version_tuple)


def feed(tmp_path, entries=None, version="9.1.0"):
    package = tmp_path / "FiberStudio_update.zip"
    default = {"FiberStudio/FiberStudio.exe": b"TEST FILE - NOT EXECUTABLE",
               "FiberStudio/_internal/runtime.txt": b"runtime",
               "FiberStudio/release.json": json.dumps(dict(app_id="fiberstudio", version=version))}
    with zipfile.ZipFile(package, "w") as archive:
        for name, value in (entries if entries is not None else default).items():
            archive.writestr(name, value)
    manifest = tmp_path / "latest.json"
    atomic_json(manifest, dict(app_id="fiberstudio", format_version=1, version=version,
                              package=package.name, sha256=file_sha256(package)))
    return manifest, package


def test_valid_release_installs_separately_and_can_be_reused(tmp_path):
    manifest, package = feed(tmp_path)
    root = tmp_path / "versions"
    result = prepare_update("1.0.0", manifest, root)
    assert Path(result["program"]).is_file()
    assert Path(result["program"]).parent.parent == root
    assert json.loads((Path(result["program"]).parent / "installed.json").read_text())["sha256"] == file_sha256(package)
    assert prepare_update("1.0.0", manifest, root) == result


def test_equal_or_older_feed_does_not_install(tmp_path):
    manifest, _ = feed(tmp_path)
    assert prepare_update("9.1.0", manifest, tmp_path / "versions") is None
    assert prepare_update("10.0.0", manifest, tmp_path / "versions") is None
    assert prepare_update("1.0.0", tmp_path / "missing.json", tmp_path / "versions") is None
    assert not (tmp_path / "versions").exists()


def test_bad_checksum_keeps_old_version(tmp_path):
    manifest, package = feed(tmp_path)
    package.write_bytes(package.read_bytes() + b"CORRUPTED")
    old = tmp_path / "old.exe"
    old.write_bytes(b"OLD")
    with pytest.raises(ValueError, match="checksum"):
        prepare_update("1.0.0", manifest, tmp_path / "versions")
    assert old.read_bytes() == b"OLD"


@pytest.mark.parametrize("bad_path", ["FiberStudio/../../escape.exe", "C:/outside.exe", "FiberStudio/..\\escape.exe"])
def test_zip_traversal_is_rejected(tmp_path, bad_path):
    manifest, _ = feed(tmp_path, {bad_path: b"BAD"})
    with pytest.raises(ValueError):
        prepare_update("1.0.0", manifest, tmp_path / "versions")
    assert not (tmp_path / "escape.exe").exists()
    assert not list((tmp_path / "versions").glob(".staging-*"))


def test_incomplete_release_rejected(tmp_path):
    manifest, _ = feed(tmp_path, {"FiberStudio/release.json": json.dumps(dict(app_id="fiberstudio", version="9.1.0"))})
    with pytest.raises(ValueError, match="Incomplete"):
        prepare_update("1.0.0", manifest, tmp_path / "versions")


def test_startup_redirect_uses_only_valid_installed_newer_version(tmp_path):
    manifest, _ = feed(tmp_path)
    root = tmp_path / "versions"
    result = prepare_update("1.0.0", manifest, root)
    pointer = tmp_path / "current.json"
    assert adopt_install(result["program"], "9.1.0", pointer, root)
    assert installed_redirect("1.0.0", pointer, root) == result["program"]
    assert installed_redirect("9.1.0", pointer, root) is None
    assert not adopt_install(tmp_path / "outside.exe", "9.1.0", pointer, root)


def test_version_comparison_is_numeric():
    assert version_tuple("1.10.0") > version_tuple("1.9.9")
    with pytest.raises(ValueError):
        version_tuple("latest")


def test_fixed_portable_update_replaces_entry_and_keeps_complete_backup(tmp_path):
    from fiberstudio.updating import replace_portable_install, read_release
    manifest, _ = feed(tmp_path)
    source = Path(prepare_update("1.0.0", manifest, tmp_path / "versions")["program"]).parent
    target = tmp_path / "fixed" / "FiberStudio"
    target.mkdir(parents=True)
    atomic_json(target / "release.json", dict(app_id="fiberstudio", version="1.0.0"))
    (target / "FiberStudio.exe").write_bytes(b"OLD")
    (target / "user-note.txt").write_text("KEEP")
    backup = replace_portable_install(source, target, "9.1.0")
    assert backup.parent == target.parent
    assert read_release(target)["version"] == "9.1.0"
    assert (target / "FiberStudio.exe").read_bytes() == (source / "FiberStudio.exe").read_bytes()
    assert (backup / "FiberStudio.exe").read_bytes() == b"OLD"
    assert (backup / "user-note.txt").read_text() == "KEEP"


def test_fixed_portable_failed_copy_keeps_old_entry(tmp_path, monkeypatch):
    from fiberstudio.updating import replace_portable_install
    manifest, _ = feed(tmp_path)
    source = Path(prepare_update("1.0.0", manifest, tmp_path / "versions")["program"]).parent
    target = tmp_path / "FiberStudio"
    target.mkdir()
    atomic_json(target / "release.json", dict(app_id="fiberstudio", version="1.0.0"))
    (target / "FiberStudio.exe").write_bytes(b"OLD")
    def failed_copy(*args, **kwargs):
        raise OSError("copy failed")
    monkeypatch.setattr("fiberstudio.updating.shutil.copytree", failed_copy)
    with pytest.raises(OSError, match="copy failed"):
        replace_portable_install(source, target, "9.1.0")
    assert (target / "FiberStudio.exe").read_bytes() == b"OLD"


def test_fixed_portable_failed_switch_restores_old_directory(tmp_path, monkeypatch):
    from fiberstudio.updating import replace_portable_install
    manifest, _ = feed(tmp_path)
    source = Path(prepare_update("1.0.0", manifest, tmp_path / "versions")["program"]).parent
    target = tmp_path / "FiberStudio"
    target.mkdir()
    atomic_json(target / "release.json", dict(app_id="fiberstudio", version="1.0.0"))
    (target / "FiberStudio.exe").write_bytes(b"OLD")
    rename = Path.rename
    def fail_switch(path, destination):
        if "-stage-" in path.name:
            raise OSError("switch failed")
        return rename(path, destination)
    monkeypatch.setattr(Path, "rename", fail_switch)
    with pytest.raises(OSError, match="switch failed"):
        replace_portable_install(source, target, "9.1.0")
    assert (target / "FiberStudio.exe").read_bytes() == b"OLD"


def test_fixed_portable_rejects_overlap_and_downgrade(tmp_path):
    from fiberstudio.updating import replace_portable_install
    manifest, _ = feed(tmp_path)
    source = Path(prepare_update("1.0.0", manifest, tmp_path / "versions")["program"]).parent
    with pytest.raises(ValueError, match="Overlapping"):
        replace_portable_install(source, source, "9.1.0")
    target = tmp_path / "FiberStudio"
    target.mkdir()
    atomic_json(target / "release.json", dict(app_id="fiberstudio", version="99.0.0"))
    with pytest.raises(ValueError, match="downgrade"):
        replace_portable_install(source, target, "9.1.0")


def test_old_updater_migrates_once_to_fixed_entry(tmp_path):
    from fiberstudio.updating import portable_migration_plan
    manifest, _ = feed(tmp_path)
    source = Path(prepare_update("1.0.0", manifest, tmp_path / "versions")["program"]).parent
    target = tmp_path / "fixed-entry"
    target.mkdir()
    atomic_json(target / "release.json", dict(app_id="fiberstudio", version="1.0.0"))
    plan = portable_migration_plan(source, target, "9.1.0", tmp_path / "session.json", tmp_path / "plan.json")
    assert plan["exe_sha256"] == file_sha256(source / "FiberStudio.exe")
    assert plan["target"] == str(target.resolve())
    atomic_json(target / "release.json", dict(app_id="fiberstudio", version="9.1.0"))
    assert portable_migration_plan(source, target, "9.1.0", tmp_path / "session.json", tmp_path / "again.json") is None


def test_windows_waits_for_parent_process_and_times_out_while_alive():
    import os
    import subprocess
    import sys
    from fiberstudio.updating import wait_for_parent_exit
    if os.name != "nt":
        pytest.skip("Windows process handles")
    with pytest.raises(OSError, match="did not exit"):
        wait_for_parent_exit(os.getpid(), timeout=.01)
    process = subprocess.Popen([sys.executable, "-c", "pass"], creationflags=subprocess.CREATE_NO_WINDOW)
    wait_for_parent_exit(process.pid, timeout=10)
    assert process.wait(timeout=1) == 0


def test_directory_share_lock_switches_entries_and_preserves_backup(tmp_path,monkeypatch):
    from fiberstudio.updating import replace_portable_install
    manifest,_=feed(tmp_path);source=Path(prepare_update('1.0.0',manifest,tmp_path/'versions')['program']).parent
    target=tmp_path/'FiberStudio';target.mkdir();atomic_json(target/'release.json',dict(app_id='fiberstudio',version='1.0.0'))
    (target/'FiberStudio.exe').write_bytes(b'OLD');(target/'user-note.txt').write_text('KEEP')
    rename=Path.rename
    def locked(path,destination):
        if path==target:
            error=OSError('directory share lock');error.winerror=32;raise error
        return rename(path,destination)
    monkeypatch.setattr(Path,'rename',locked)
    backup=replace_portable_install(source,target,'9.1.0')
    assert (target/'FiberStudio.exe').read_bytes()==(source/'FiberStudio.exe').read_bytes()
    assert (backup/'FiberStudio.exe').read_bytes()==b'OLD' and (backup/'user-note.txt').read_text()=='KEEP'


@pytest.mark.parametrize('phase',['backup','install'])
def test_locked_directory_child_failure_restores_every_old_entry(tmp_path,monkeypatch,phase):
    from fiberstudio.updating import replace_portable_install
    manifest,_=feed(tmp_path);source=Path(prepare_update('1.0.0',manifest,tmp_path/'versions')['program']).parent
    target=tmp_path/'FiberStudio';target.mkdir();atomic_json(target/'release.json',dict(app_id='fiberstudio',version='1.0.0'))
    (target/'FiberStudio.exe').write_bytes(b'OLD');(target/'user-note.txt').write_text('KEEP')
    rename=Path.rename
    def locked(path,destination):
        if path==target:
            error=OSError('directory share lock');error.winerror=32;raise error
        if (phase=='backup' and path==target/'user-note.txt') or (phase=='install' and '-stage-' in path.parent.name and path.name=='FiberStudio.exe'):
            raise OSError('child locked')
        return rename(path,destination)
    monkeypatch.setattr(Path,'rename',locked)
    with pytest.raises(OSError,match='child locked'):replace_portable_install(source,target,'9.1.0')
    assert (target/'FiberStudio.exe').read_bytes()==b'OLD' and (target/'user-note.txt').read_text()=='KEEP'
    assert json.loads((target/'release.json').read_text())['version']=='1.0.0'


def test_real_windows_directory_handle_allows_contents_switch(tmp_path):
    import os,ctypes
    from ctypes import wintypes
    from fiberstudio.updating import replace_portable_install
    if os.name!='nt':pytest.skip('Windows sharing semantics')
    manifest,_=feed(tmp_path);source=Path(prepare_update('1.0.0',manifest,tmp_path/'versions')['program']).parent
    target=tmp_path/'FiberStudio';target.mkdir();atomic_json(target/'release.json',dict(app_id='fiberstudio',version='1.0.0'))
    (target/'FiberStudio.exe').write_bytes(b'OLD')
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE];kernel.CreateFileW.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=kernel.CreateFileW(str(target),0,3,None,3,0x02000000,None)
    assert handle!=wintypes.HANDLE(-1).value
    try:
        backup=replace_portable_install(source,target,'9.1.0')
        assert (backup/'FiberStudio.exe').read_bytes()==b'OLD'
        assert (target/'FiberStudio.exe').read_bytes()==(source/'FiberStudio.exe').read_bytes()
    finally:kernel.CloseHandle(handle)


def test_offline_zip_uses_validation_and_rejects_old_or_unsafe(tmp_path):
    from fiberstudio.updating import prepare_zip_update
    _,package=feed(tmp_path)
    result=prepare_zip_update('1.0.0',package,tmp_path/'offline')
    assert Path(result['program']).is_file()
    with pytest.raises(ValueError):prepare_zip_update('9.1.0',package,tmp_path/'old')
    with zipfile.ZipFile(package,'a') as archive:archive.writestr('FiberStudio/../escape.txt','unsafe')
    with pytest.raises(ValueError,match='Unsafe'):prepare_zip_update('1.0.0',package,tmp_path/'unsafe')
    assert not (tmp_path/'escape.txt').exists()
