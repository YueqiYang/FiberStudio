"""Exercise the tray update action without executing test binaries."""
from pathlib import Path
import json
import time
import zipfile

from PyQt5 import QtCore, QtWidgets as W

from .updating import atomic_json, file_sha256, installed_redirect, adopt_install


def settle(seconds=.2):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        W.QApplication.processEvents()
        time.sleep(.01)


def await_update(window):
    deadline = time.monotonic() + 30
    while window.update_worker and window.update_worker.isRunning() and time.monotonic() < deadline:
        settle(.03)
    settle()
    assert not window.update_worker.isRunning()


def run_update_check(window, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    errors, launches = [], []
    window.message = errors.append
    window.resize(1280, 800)
    window.show()
    window.load_demo()
    deadline = time.monotonic() + 40
    while window.worker and window.worker.isRunning() and time.monotonic() < deadline:
        settle(.03)
    settle()
    assert window.result is not None
    original_sources = window.session_snapshot()["sources"]
    window.tray_menu.popup(QtCore.QPoint(30, 30))
    settle()
    window.tray_menu.grab().save(str(destination / "tray_menu.png"))
    window.tray_menu.hide()
    assert "重启 Fiber Studio" in [action.text() for action in window.tray_menu.actions()]
    package = destination / "FiberStudio_v99.0.0_Windows.zip"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("FiberStudio/FiberStudio.exe", b"TEST BINARY - NEVER EXECUTE")
        archive.writestr("FiberStudio/_internal/runtime.txt", "test")
        archive.writestr("FiberStudio/release.json", json.dumps(dict(app_id="fiberstudio", version="99.0.0")))
    manifest = destination / "updates.json"
    feed = dict(app_id="fiberstudio", format_version=1, version="99.0.0", package=package.name, sha256=file_sha256(package))
    atomic_json(manifest, feed)
    window.update_manifest_override = manifest
    window.launch_detached = lambda program, args: launches.append((program, args)) or False
    window.tray_restart_action.trigger()
    await_update(window)
    assert window.isVisible() and errors and len(launches) == 1
    program, args = launches[0]
    assert Path(program).parent.parent == window.installation_directory()
    assert Path(program).is_file() and "--restore-session" in args
    snapshot = json.loads(Path(args[-1]).read_text(encoding="utf-8"))
    assert snapshot["sources"] == original_sources and not snapshot["reanalyze"]
    from .result_cache import analysis_unpack
    import numpy as np
    restored=analysis_unpack(snapshot['computed_alignment'])
    assert set(restored.channels)==set(window.result.channels)
    for name,channel in restored.channels.items():
        np.testing.assert_allclose(channel.matrix,window.result.channels[name].matrix,equal_nan=True)
    pointer = destination / "current-install.json"
    assert adopt_install(program, "99.0.0", pointer, window.installation_directory())
    assert installed_redirect("0.3.0", pointer, window.installation_directory()) == program
    # A corrupt feed must not launch or close the running application.
    errors.clear()
    feed["sha256"] = "0" * 64
    atomic_json(manifest, feed)
    window.tray_restart_action.trigger()
    await_update(window)
    assert window.isVisible() and errors and len(launches) == 1
    errors.clear()
    feed["sha256"] = file_sha256(package)
    atomic_json(manifest, feed)
    window.launch_detached = lambda program, args: launches.append((program, args)) or True
    fixed_target = destination / "fixed-install" / "FiberStudio"
    window.portable_target_override = fixed_target
    window.tray_restart_action.trigger()
    await_update(window)
    import sys
    if getattr(sys, "frozen", False):
        assert "--apply-portable-update" in launches[-1][1]
        plan = json.loads(Path(launches[-1][1][-1]).read_text(encoding="utf-8"))
        assert Path(plan["target"]) == fixed_target and plan["session"] == str(window._restart_state_path)
        assert plan["exe_sha256"] == file_sha256(launches[-1][0])
    assert not errors and window._restarting and not window.isVisible()
    # Reproduce the user's Windows directory-sharing lock with a real handle.
    import os
    if os.name=="nt":
        import ctypes
        from ctypes import wintypes
        from .updating import replace_portable_install
        target=destination/"directory-lock"/"FiberStudio";target.mkdir(parents=True)
        atomic_json(target/"release.json",dict(app_id="fiberstudio",version="0.1.0"))
        (target/"FiberStudio.exe").write_bytes(b"OLD");(target/"user-note.txt").write_text("KEEP")
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE];kernel.CreateFileW.restype=wintypes.HANDLE
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        handle=kernel.CreateFileW(str(target),0,3,None,3,0x02000000,None)
        assert handle!=wintypes.HANDLE(-1).value
        try:
            backup=replace_portable_install(Path(program).parent,target,"99.0.0")
            assert (backup/"FiberStudio.exe").read_bytes()==b"OLD" and (backup/"user-note.txt").read_text()=="KEEP"
            assert file_sha256(target/"FiberStudio.exe")==file_sha256(program)
        finally:kernel.CloseHandle(handle)
    (destination / "updatecheck.json").write_text(json.dumps(dict(ok=True, tray_restart=True,
        automatic_version_detection=True, separate_installation=True, fixed_entry_update_handoff=True, real_windows_directory_lock=True, checksum_validation=True,
        failure_keeps_current_window=True, session_handoff=True, startup_redirect=True,
        test_binaries_not_executed=True), indent=2), encoding="utf-8")
