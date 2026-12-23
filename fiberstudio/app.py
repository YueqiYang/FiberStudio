from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import json
import os
import re
import sys
import traceback
import uuid
import hashlib

import matplotlib
matplotlib.use("QtAgg")
matplotlib.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Microsoft YaHei", "DejaVu Sans"],
                            "axes.unicode_minus": False, "svg.fonttype": "none", "pdf.fonttype": 42,
                            "axes.prop_cycle": matplotlib.cycler(color=["#405f80", "#a16e54", "#748b77", "#8c7b9a"])})
from matplotlib.figure import Figure
from .appearance import FigureCanvasQTAgg
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from .line_widths import plot_trace,apply_width
import numpy as np
import pandas as pd
from .adaptive import AutoTable, FileHeight
from PyQt5 import QtCore, QtGui, QtWidgets as W

from .core import (Source, Settings, analyze, detect_events, export_analysis, get_arrays,
                   guess_columns, parse_codes, parse_marker_selection, read_table)
from .i18n import tr
from .plots import mean_figure, heat_figure, reduce_trace, style_axis
from .plots import apply_plot_font, result_panels
from .display import (WrappingLabel, HorizontalStrip, WorkspaceSplitter, PaletteCombo, NoWheelComboBox,
                      ClickWheelDoubleSpinBox, ClickWheelSpinBox, SelectionWheelGuard, ChannelChoices, DraggableChannel,
                      WrappingPushButton, WrappingCheckBox, ResponsiveTabWidget)
from .time_display import TIME_FACTORS,apply_time_display,TimeAxisControl
from . import __version__
from .app_identity import application_icon, configure_taskbar_identity, apply_native_window_icons
from .updating import (prepare_update, installed_redirect, adopt_install, atomic_json, file_sha256,
                       read_release, wait_for_parent_exit, replace_portable_install, portable_migration_plan)


STYLE = """
QMainWindow, QWidget#root { background: #fafaf9; color: #252927; }
QWidget { background: #fafaf9; font-family: 'Microsoft YaHei', 'Segoe UI'; font-size: 12px; color: #252927; }
QFrame#header { background: #fafaf9; border-bottom: 1px solid #e5e7e5; }
QLabel#brand { color: #22272c; font-size: 18px; font-weight: 600; }
QLabel#tagline { color: #8a8b89; font-size: 10px; padding-left: 0; }
QGroupBox { background: transparent; border: none; border-top: 1px solid #e3e5e2; border-radius: 0; margin-top: 20px; padding: 14px 0 6px; font-weight: 500; }
QGroupBox::title { subcontrol-origin: margin; left: 0; padding: 0 9px 0 0; color: #707670; }
QGroupBox#tabSection { border: none; margin: 0; padding: 12px 6px 8px; }
QGroupBox#eventsSection { margin-top: 11px; padding: 4px 0 0; }
QGroupBox#dataFilesSection { margin-top: 14px; padding: 5px 0 0; }
QLineEdit, QDoubleSpinBox, QComboBox { background: #f3f4f3; border: 1px solid #dddfdd; border-radius: 8px; padding: 4px 6px; min-height: 18px; selection-background-color: #e5eee8; selection-color: #275d4a; }
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus { border-color: #237a67; }
QLineEdit:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { background: #f1f2f0; color: #858b86; border-color: #e5e7e3; }
QPushButton { background: #ffffff; border: 1px solid #dddfdd; border-radius: 8px; padding: 6px 11px; font-weight: 400; }
QPushButton:hover { background: #f3f4f3; border-color: #c7ccc8; }
QToolButton { background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 4px; }
QToolButton:hover { background: #f0f2ef; }
QToolButton:checked { background: #e6eeea; border: 1px solid #8caa9b; padding: 4px; }
QPushButton:checked { background: #e6eeea; border: 1px solid #8caa9b; padding: 6px 11px; }
QPushButton:pressed { background: #e9ede9; }
QPushButton:disabled { color: #a6aaa9; background: #f5f6f3; border-color: #e5e7e3; }
QPushButton#primary { background: #237a67; color: white; border: 1px solid #237a67; font-size: 12px; font-weight: 500; padding: 10px; }
QPushButton#primary:hover { background: #1c6454; }
QPushButton#primary:disabled { background: #a4b7ae; border-color: #a4b7ae; }
QPushButton#secondary { background: #ffffff; color: #237a67; border: 1px solid #dddfdd; padding: 9px; }
QPushButton#headerAction { background: transparent; border: none; color: #626a65; padding: 2px 6px; }
QPushButton#headerAction:hover { background: #f0f2ef; }
QListWidget, QTableWidget, QPlainTextEdit { background: #ffffff; border: 1px solid #dddfdd; border-radius: 0; selection-background-color: #e8f3ef; selection-color: #275d4a; gridline-color: #eff0ed; }
QListWidget::item { padding: 4px 6px; border: 1px solid transparent; }
QListWidget::item:selected { background: #e8f3ef; color: #275d4a; padding: 4px 6px; border: 1px solid transparent; }
QTabWidget::pane { border: none; border-top: 1px solid #e1e4df; background: white; border-radius: 0; }
QTabBar::tab { background: transparent; padding: 10px 17px; margin-right: 4px; border: none; border-bottom: 2px solid transparent; color: #707670; }
QTabBar::tab:selected { background: transparent; color: #252927; font-weight: 500; border-bottom: 2px solid #237a67; }
QTabBar::tab:hover { color: #252927; background: #f3f4f1; }
QTabBar::scroller { width: 58px; }
QTabBar QToolButton { background: #f7f8f5; border: 1px solid #e1e4df; border-radius: 0; padding: 0; margin: 0; min-width: 26px; max-width: 26px; }
QTabBar QToolButton:hover { background: #e8f3ef; }
QTabBar QToolButton:disabled { background: #f7f8f5; color: #a6aaa9; }
QHeaderView::section { background: #f7f8f5; color: #707670; font-weight: 400; padding: 6px; border: none; border-bottom: 1px solid #e3e5e0; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { width: 7px; background: transparent; }
QScrollBar::handle:vertical { background: #d5d9d3; min-height: 25px; border-radius: 8px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { height: 7px; background: transparent; }
QScrollBar::handle:horizontal { background: #d5d9d3; min-width: 25px; border-radius: 8px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QWidget#sidePanel, QWidget#sideShell { background: #fafaf9; }
QSplitter::handle { background: #f1f2f0; }
QSplitter::handle:hover { background: #e2e9e2; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 19px; border: none; background: transparent; }
QComboBox::down-arrow { image: url("ICON_DOWN"); width: 10px; height: 7px; }
QToolTip { background: #343e48; color: white; border: none; padding: 6px; }
QLabel#status { color: #707670; padding: 5px 0; background: transparent; border-top: 1px solid #e3e5e0; font-size: 11px; }
QToolBar { background: white; border: none; spacing: 3px; }
QCheckBox { spacing: 6px; }
QToolButton#sidebarToggle { padding:0; border:none; background:#e8ebe9; }
QToolButton#sidebarToggle:hover { background:#d6deda; }
QFrame#header QToolButton { border: 1px solid transparent; padding: 6px 10px; background: transparent; color: #626a65; }
QFrame#header QToolButton:hover { background: #f0f2ef; }
"""
STYLE = STYLE.replace("ICON_DOWN", (Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "assets" / "chevron.svg").as_posix())


class Worker(QtCore.QThread):
    success = QtCore.pyqtSignal(object)
    failed = QtCore.pyqtSignal(str)
    progress = QtCore.pyqtSignal(int, int, str)

    def __init__(self, sources, settings):
        super().__init__()
        self.sources, self.settings = sources, settings

    def run(self):
        try:
            result = analyze(self.sources, self.settings, lambda i, n, name: self.progress.emit(i, n, name))
            self.success.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateWorker(QtCore.QThread):
    progress = QtCore.pyqtSignal(int, int)

    def __init__(self, version, manifest, install_root, package=None):
        super().__init__()
        self.version, self.manifest, self.install_root = version, manifest, install_root
        self.package=package
        self.result = None
        self.error = None

    def run(self):
        try:
            from .updating import prepare_zip_update
            installer=prepare_zip_update if self.package else prepare_update
            self.result = installer(self.version, self.package or self.manifest, self.install_root,
                                         lambda i, n: self.progress.emit(i, n))
        except Exception as exc:
            self.error = str(exc)


class Window(W.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowIcon(application_icon())
        self.refresh_native_icons()
        application=W.QApplication.instance()
        self.project_number=getattr(application,'_fiber_project_serial',0)+1;application._fiber_project_serial=self.project_number
        self.project_id=uuid.uuid4().hex;self.project_path=None;self._project_closed=False
        self._analysis_mode=None;self._active_mode=None;self._mode_switching=False
        self.lang = "zh"
        self.sources = []
        self._analysis_selection = None
        self.preview_signals = {}
        self.preview_actions = {}
        self.result_checks = {}
        self._result_selection = None
        self._result_order = []
        self._result_styles = {}
        self.pages = {}
        self._events_fraction = [.78, .22]
        self.result = None
        self.current_index = -1
        self.loading = False
        self.worker = None
        self.update_worker = None
        self.update_manifest_override = None
        self.bindings = []
        self.appearance="light"
        from .line_widths import current
        self.line_widths=current.copy()
        self.ui_font_size = 12
        self.plot_font_size = 10
        self._restarting = False
        self._screen_connected = False
        self._layout_loading = False
        self._pending_layout = None
        self.preference_path = self.profile_directory() / "preferences.json"
        self.setMinimumSize(760, 540)
        screen = W.QApplication.primaryScreen()
        available = screen.availableGeometry() if screen else QtCore.QRect(0, 0, 1480, 940)
        self.resize(min(1480, int(available.width() * .94)), min(940, int(available.height() * .92)))
        self._build()
        self._active_mode=self.mode.currentData()
        self.retranslate()
        self.mode_changed()
        self.placeholder(self.raw_fig, "empty")
        self.placeholder(self.mean_fig, "no_result")
        self.placeholder(self.heat_fig, "no_result")
        self.read_preferences()
        self.theme_timer=QtCore.QTimer(self)
        self.theme_timer.timeout.connect(self.check_system_theme)
        self.theme_timer.start(2000)
        self.init_tray()
        self.setup_cursor_shortcuts()
        self.register_project_window()
        self._saved_fingerprint=self.project_fingerprint()
        self.setAcceptDrops(True)
        self._drop_import_pending=False
        W.QApplication.instance().installEventFilter(self)
        QtCore.QTimer.singleShot(0, self.refresh_display_geometry)

    @staticmethod
    def dropped_paths(mime):
        paths=[];seen=set()
        if not mime.hasUrls():return paths
        for url in mime.urls():
            if not url.isLocalFile():continue
            path=Path(url.toLocalFile())
            if not (path.is_dir() or (path.is_file() and path.suffix.lower() in {'.csv','.txt','.xlsx'})):continue
            key=os.path.normcase(str(path.resolve()))
            if key not in seen:seen.add(key);paths.append(str(path.resolve()))
        return paths

    def eventFilter(self, watched, event):
        if event.type() in (QtCore.QEvent.DragEnter,QtCore.QEvent.DragMove,QtCore.QEvent.Drop) and isinstance(watched,W.QWidget) and watched.window() is self:
            paths=self.dropped_paths(event.mimeData())
            if paths:
                if self._drop_import_pending or not self.root.isEnabled() or self.project_busy():
                    event.ignore();return True
                event.setDropAction(QtCore.Qt.CopyAction);event.accept()
                if event.type()==QtCore.QEvent.Drop:
                    self._drop_import_pending=True
                    QtCore.QTimer.singleShot(0,lambda:self.import_dropped_paths(paths))
                return True
        return super().eventFilter(watched,event)

    def import_dropped_paths(self, paths):
        from .importing import FolderImportDialog
        try:
            selected=[]
            for path in paths:
                if Path(path).is_dir():
                    dialog=FolderImportDialog(self,self.lang,path)
                    if dialog.exec_()==W.QDialog.Accepted:selected.extend(dialog.paths)
                else:selected.append(path)
            selected=list(dict.fromkeys(selected))
            if selected:
                target=self.pretreat_workspace if self.mode.currentData()=='pretreat' else self
                target.import_paths(selected)
        finally:self._drop_import_pending=False

    def register_project_window(self):
        application=W.QApplication.instance()
        windows=getattr(application,'_fiber_project_windows',[])
        if self not in windows:windows.append(self)
        application._fiber_project_windows=windows;self._project_closed=False

    def project_windows(self):
        return [window for window in getattr(W.QApplication.instance(),'_fiber_project_windows',[]) if not window._project_closed]

    def project_busy(self):
        if hasattr(self,'bench') and any(getattr(getattr(b,'spectrum',None),'worker',None) is not None for b in (self.bench,self.pretreat_workspace.bench)):return True
        return getattr(self,"_project_io_active",False) or self.pretreat_workspace.busy() or self.aligned_workspace.busy() or any(worker is not None and worker.isRunning() for worker in (self.worker,self.update_worker))

    def update_project_title(self):
        name=Path(self.project_path).stem if self.project_path else f"{self.t('project')} {self.project_number}"
        self.setWindowTitle(f"{self.t('app')} · {name}")
        if hasattr(self,'tray_icon'):self.tray_icon.setToolTip(f'Fiber Studio {__version__} · {name}')

    def new_project(self,mode=None):
        if getattr(W.QApplication.instance(),'_fiber_restart_owner',None) is not None:
            self.message(self.t('restart_busy'));return None
        mode=mode if mode in ('trials','files','pretreat') else self.mode.currentData()
        project=Window();project.setAttribute(QtCore.Qt.WA_DeleteOnClose,True)
        project.language.setCurrentIndex(project.language.findData(self.lang));project.apply_fonts(self.ui_font_size,self.plot_font_size)
        project.set_project_mode(mode)
        project.resize(self.size());project.move(self.pos()+QtCore.QPoint(24,24));project.show()
        if self.isMaximized():project.showMaximized()
        project.raise_();project.activateWindow();return project

    def set_project_mode(self,mode):
        """Internal mode setup for a new/restored project, not a user mode switch."""
        if mode not in ('trials','files','pretreat'):raise ValueError('Unknown project mode / 未知项目模式')
        self._mode_switching=True
        try:
            self.mode.setCurrentIndex(self.mode.findData(mode));self._active_mode=mode
            if mode in ('trials','files'):self._analysis_mode=mode
            self.mode_changed()
        finally:self._mode_switching=False

    def ask_new_analysis_project(self,mode):
        answer=W.QMessageBox.question(self,self.t('new_project'),self.t('mode_new_project_question'),W.QMessageBox.Yes|W.QMessageBox.No,W.QMessageBox.No)
        return self.new_project(mode) if answer==W.QMessageBox.Yes else None

    def analysis_target_project(self,mode):
        if self._analysis_mode is not None and self._analysis_mode!=mode:return self.ask_new_analysis_project(mode)
        self.set_project_mode(mode);return self

    def bind_analysis_mode(self,*_):
        if self._analysis_mode is None and self.mode.currentData() in ('trials','files'):self._analysis_mode=self.mode.currentData()

    def mode_selection_changed(self,*_):
        desired=self.mode.currentData();previous=self._active_mode
        if not self.loading and not self._mode_switching and desired in ('trials','files') and self._analysis_mode is not None and desired!=self._analysis_mode:
            self.mode.blockSignals(True);self.mode.setCurrentIndex(self.mode.findData(previous));self.mode.blockSignals(False)
            self.pretreat_workspace.mode.blockSignals(True);self.pretreat_workspace.mode.setCurrentIndex(self.pretreat_workspace.mode.findData(previous));self.pretreat_workspace.mode.blockSignals(False)
            self.ask_new_analysis_project(desired);return
        self._active_mode=desired
        if not self.loading and not self._mode_switching:self.bind_analysis_mode()
        self.mode_changed()

    def active_cursor_manager(self,fallback=False):
        if not hasattr(self,"pretreat_workspace"):return None
        if self.mode.currentData()=="pretreat":
            pre=self.pretreat_workspace
            if hasattr(pre,'bench') and pre.tabs.currentWidget() is pre.bench.spectrum and pre.bench.spectrum.built:return pre.bench.spectrum.chart.cursors
            if hasattr(pre,'bench') and pre.tabs.currentWidget() in pre.bench.pages:return pre.tabs.currentWidget().chart.cursors
            if pre.tabs.currentWidget() is pre.multi_preview:return pre.multi_preview.canvas.cursors
            if pre.tabs.currentWidget() is pre.preview:return pre.canvas.cursors
            if pre.tabs.currentWidget() is pre.research:
                if pre.research.tabs.currentIndex()==2:return pre.research.kinetic.canvas.cursors
                if pre.research.tabs.currentIndex()==3:return pre.research.active_plot_shortcuts()
            if fallback:
                previous=getattr(self,'_last_cursor_manager',None)
                return previous if previous in (pre.canvas.cursors,pre.multi_preview.canvas.cursors,pre.research.kinetic.canvas.cursors) else pre.canvas.cursors
            return None
        page=self.tabs.currentWidget()
        if hasattr(self,'bench') and page is self.bench.spectrum and page.built:return page.chart.cursors
        if hasattr(self,'bench') and page in self.bench.pages:return page.chart.cursors
        if hasattr(self,"aligned_workspace") and page is self.aligned_workspace:
            if self.aligned_workspace.research.tabs.currentIndex()==3:return self.aligned_workspace.research.active_plot_shortcuts()
            return self.aligned_workspace.research.kinetic.canvas.cursors if self.aligned_workspace.research.tabs.currentIndex()==2 else self.mean_canvas.cursors
        for key,canvas in (("raw_tab",self.raw_canvas),("mean_tab",self.mean_canvas),("heat_tab",self.heat_canvas)):
            if page is self.pages[key]:return canvas.cursors
        return getattr(self,"_last_cursor_manager",self.raw_canvas.cursors) if fallback else None

    def cursor_entries(self,kind="any"):
        manager=self.active_cursor_manager(True)
        return manager.entries(kind) if manager else []

    def editing_has_focus(self):
        widget=W.QApplication.focusWidget()
        while widget is not None and widget is not self:
            if isinstance(widget,(W.QLineEdit,W.QTextEdit,W.QPlainTextEdit,W.QAbstractItemView,W.QAbstractSpinBox,W.QComboBox)):return True
            widget=widget.parentWidget()
        return False

    def setup_cursor_shortcuts(self):
        self.cursor_shortcuts={}
        bindings={f"Ctrl+{n}":("v",n) for n in range(10)}
        bindings.update({f"Alt+{n}":("h",n) for n in range(1,10)})
        bindings.update({"Ctrl+C":("copy",0),"Ctrl+E":("out_left",0),"Ctrl+I":("in_center",0),"Ctrl+Q":("optimize",0),"Ctrl+R":("in_left",0),"Ctrl+S":("save",0),"Ctrl+Z":("back",0),"Ctrl+Shift+Z":("forward",0)})
        for sequence,(action,number) in bindings.items():
            shortcut=W.QShortcut(QtGui.QKeySequence(sequence),self);shortcut.setContext(QtCore.Qt.WindowShortcut)
            shortcut.activated.connect(lambda a=action,n=number:self.cursor_action(a,n))
            self.cursor_shortcuts[sequence]=shortcut
        self.tabs.currentChanged.connect(self.update_cursor_shortcuts);self.pretreat_workspace.tabs.currentChanged.connect(self.update_cursor_shortcuts);self.pretreat_workspace.research.tabs.currentChanged.connect(self.update_cursor_shortcuts);self.aligned_workspace.research.tabs.currentChanged.connect(self.update_cursor_shortcuts)
        self.mode.currentIndexChanged.connect(self.update_cursor_shortcuts);W.QApplication.instance().focusChanged.connect(self.update_cursor_shortcuts)
        for canvas in (self.raw_canvas,self.mean_canvas,self.heat_canvas,self.pretreat_workspace.canvas,self.pretreat_workspace.multi_preview.canvas,self.pretreat_workspace.research.kinetic.canvas,self.aligned_workspace.research.kinetic.canvas):
            canvas.cursors.toolbar._actions['back'].setToolTip('Back (Ctrl+Z)')
            canvas.cursors.toolbar._actions['forward'].setToolTip('Forward (Ctrl+Shift+Z)')
        for workspace in (self.pretreat_workspace,self.aligned_workspace):
            for target in workspace.research.region_shortcut_targets:
                target.toolbar._actions['back'].setToolTip('Back (Ctrl+Z)');target.toolbar._actions['forward'].setToolTip('Forward (Ctrl+Shift+Z)')
        self.update_cursor_shortcuts()

    def update_cursor_shortcuts(self,*_):
        if not hasattr(self,"cursor_shortcuts"):return
        active=self.active_cursor_manager();editing=self.editing_has_focus()
        if active:self._last_cursor_manager=active
        for key,shortcut in self.cursor_shortcuts.items():
            cursor_key=(key.startswith('Ctrl+') and key[5:].isdigit()) or (key.startswith('Alt+') and key[4:].isdigit())
            shortcut.setEnabled(key=="Ctrl+S" or (active is not None and (not cursor_key or getattr(active,'supports_cursors',True)) and (not editing or key not in ("Ctrl+C","Ctrl+Z","Ctrl+Shift+Z"))))

    def cursor_action(self,action,number=0):
        if action=="save":
            if self.pretreat_workspace.busy() or (self.worker and self.worker.isRunning()):return
            self.save_project();return
        manager=self.active_cursor_manager()
        if manager is None:return
        if action in ("v","h"):manager.fetch(action,number)
        elif action=="copy" and not self.editing_has_focus():manager.copy_image()
        elif action=="optimize":manager.optimize_y()
        elif action in ("out_left","in_left","in_center"):manager.zoom_x(2. if action=="out_left" else .5,"center" if action=="in_center" else "left")
        elif action in ("back","forward") and not self.editing_has_focus():getattr(manager.toolbar,action)()

    def t(self, key):
        return tr(key, self.lang)

    def label(self, key):
        label = WrappingLabel()
        label.setWordWrap(False)
        self.bindings.append((label, key))
        return label

    def button(self, key, callback):
        b = WrappingPushButton()
        self.bindings.append((b, key))
        b.clicked.connect(callback)
        return b

    def combo(self, options, invalidate=True):
        c = NoWheelComboBox()
        c.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        c.setMinimumContentsLength(7)
        c.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Fixed)
        c.setMinimumWidth(60)
        for key, data in options:
            c.addItem(self.t(key), data)
        c.setProperty("translation_options", options)
        if invalidate:c.currentIndexChanged.connect(self.invalidate)
        return c

    def spin(self, value, low=-864000., high=864000., decimals=3, cursor_kind="v"):
        from .cursor_fields import CursorValueSpinBox
        s = CursorValueSpinBox(self.cursor_entries,cursor_kind)
        s.setRange(low, high)
        s.setDecimals(decimals)
        s.setButtonSymbols(W.QAbstractSpinBox.NoButtons)
        s.setValue(value)
        s.setKeyboardTracking(False)
        s.valueChanged.connect(self.invalidate)
        return s

    def _build(self):
        self.root = W.QWidget()
        self.root.setObjectName("root")
        self.setCentralWidget(self.root)
        layout = W.QVBoxLayout(self.root)
        layout.setContentsMargins(22, 8, 22, 6)
        layout.setSpacing(10)
        header = W.QFrame()
        header.setObjectName("header")
        hl = W.QHBoxLayout(header)
        hl.setContentsMargins(0, 0, 0, 2)
        brand_box = W.QHBoxLayout();brand_box.setSpacing(7)
        self.header_logo=W.QLabel();self.header_logo.setObjectName("headerLogo")
        self.header_logo.setAlignment(QtCore.Qt.AlignCenter);self.header_logo.setStyleSheet("background: transparent;")
        logo_path=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parents[1]))/"assets"/"logo-header.png"
        self.header_logo_source=QtGui.QPixmap(str(logo_path));self.header_logo.setFixedSize(28,28)
        self.header_logo.setPixmap(self.header_logo_source.scaled(144,144,QtCore.Qt.KeepAspectRatio,QtCore.Qt.SmoothTransformation))
        pixmap=self.header_logo.pixmap();pixmap.setDevicePixelRatio(2);self.header_logo.setPixmap(pixmap)
        brand_box.addWidget(self.header_logo)
        brand_text=W.QHBoxLayout();brand_text.setSpacing(10);brand_text.setContentsMargins(0,0,0,0)
        brand_text.setAlignment(QtCore.Qt.AlignVCenter)
        self.brand_label=W.QLabel("Fiber Studio");self.brand_label.setObjectName("brand")
        brand_text.addWidget(self.brand_label,0,QtCore.Qt.AlignBottom)
        self.tagline_label=self.label("tagline");self.tagline_label.setWordWrap(False);self.tagline_label.setObjectName("tagline")
        brand_text.addWidget(self.tagline_label,0,QtCore.Qt.AlignBottom)
        brand_box.addLayout(brand_text)
        hl.addLayout(brand_box)
        hl.addStretch()
        self.file_menu_button = W.QToolButton()
        self.file_menu_button.setPopupMode(W.QToolButton.InstantPopup)
        self.file_menu = W.QMenu(self)
        self.file_menu_button.setMenu(self.file_menu)
        self.menu_bindings = []
        self.folder_action = None
        new_action=self.file_menu.addAction("");new_action.triggered.connect(lambda *_:self.new_project());new_action.setShortcut(QtGui.QKeySequence.New);self.menu_bindings.append((new_action,'new_project'))
        self.file_menu.addSeparator()
        for key, action in (("add", self.add_files), ("add_folder", self.add_folder),
                            ("project_load", self.load_project), ("project_save", self.save_project), ("project_save_as", self.save_project_as), ("demo", self.load_demo)):
            a = self.file_menu.addAction("")
            a.triggered.connect(action)
            self.menu_bindings.append((a, key))
            if key=='project_load':
                self.recent_menu=self.file_menu.addMenu('')
                self.recent_menu.setToolTipsVisible(True);self.recent_menu.aboutToShow.connect(self.populate_recent_projects)
            if key == "add_folder":
                self.folder_action = a
        self.file_menu.addSeparator()
        for key, action in (("restart", lambda: self.restart_application()),):
            a = self.file_menu.addAction("")
            a.triggered.connect(action)
            self.menu_bindings.append((a, key))
        self.zip_update_action=self.file_menu.addAction("")
        self.zip_update_action.triggered.connect(self.update_from_zip)
        self.menu_bindings.append((self.zip_update_action,"update_zip"))
        hl.addWidget(self.file_menu_button)
        self.display_button = self.button("display_settings", self.show_display_settings)
        self.display_button.setObjectName("headerAction")
        hl.addWidget(self.display_button)
        self.help_btn = self.button("help", lambda:None)
        self.help_menu=W.QMenu(self.help_btn);self.help_btn.setMenu(self.help_menu)
        from .help_ui import populate_help
        self.help_menu.aboutToShow.connect(lambda:populate_help(self,self.help_menu))
        self.help_btn.setObjectName("headerAction")
        hl.addWidget(self.help_btn)
        self.language = NoWheelComboBox()
        self.language.addItem("简体中文", "zh")
        self.language.addItem("English", "en")
        self.language.currentIndexChanged.connect(self.change_language)
        hl.addWidget(self.language)
        version = W.QLabel(__version__)
        version.setStyleSheet("color:#a3a7a5; padding-left:8px")
        hl.addWidget(version)
        self.header_strip = HorizontalStrip(header)
        layout.addWidget(self.header_strip)

        splitter = WorkspaceSplitter()
        self.main_splitter = splitter
        layout.addWidget(splitter, 1)
        sidebar = WorkspaceSplitter(QtCore.Qt.Vertical)
        self.left_splitter = sidebar
        sidebar.setMinimumSize(220, 160)
        sidebar_shell = W.QWidget()
        sidebar_shell.setObjectName("sideShell")
        sidebar_shell.setMinimumWidth(230)
        shell_layout = W.QVBoxLayout(sidebar_shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(7)
        self.mode_header = W.QWidget()
        mh = W.QVBoxLayout(self.mode_header)
        mh.setContentsMargins(0, 1, 12, 5)
        mh.setSpacing(6)
        mh.addWidget(self.label("mode"))
        shell_layout.addWidget(sidebar, 1)
        splitter.addWidget(sidebar_shell)
        self.sidebar = sidebar_shell
        box = W.QGroupBox()
        box.setObjectName("dataFilesSection")
        self.bindings.append((box, "files"))
        bl = W.QVBoxLayout(box)
        bl.setContentsMargins(8,5,8,6);bl.setSpacing(5)
        from .display import WrappingChannelChoices
        file_actions = WrappingChannelChoices()
        row = file_actions.layout()
        row.addWidget(self.button("add", self.add_files))
        self.folder_button = self.button("add_folder", self.add_folder)
        row.addWidget(self.folder_button)
        row.addWidget(self.button("remove", self.remove_file))
        self.file_action_strip = file_actions
        bl.addWidget(self.file_action_strip)
        self.trial_batch=WrappingCheckBox();self.trial_batch.toggled.connect(self.trial_batch_changed)
        self.analysis_select_all=WrappingPushButton();self.analysis_select_all.clicked.connect(self.select_all_analysis_files);row.addWidget(self.analysis_select_all)
        self.file_list = W.QListWidget()
        from .file_menu import install_file_menu
        install_file_menu(self.file_list,lambda i:self.sources[i].path,self.remove_file_at,lambda:self.lang,self.message,self.project_busy)
        self.file_list.setMinimumHeight(50)
        self.file_list.currentRowChanged.connect(self.current_file_changed)
        self.file_list.itemChanged.connect(self.file_included_changed)
        bl.addWidget(self.file_list)
        from .display import CollapsiblePanel
        file_content=W.QWidget();file_layout=W.QVBoxLayout(file_content);file_layout.setContentsMargins(0,0,0,0)
        file_layout.addWidget(self.mode_header);file_layout.addWidget(self.trial_batch);file_layout.addWidget(box,1)
        self.file_panel=CollapsiblePanel(file_content,"Experiment / files",scrollable=True)
        sidebar.addWidget(self.file_panel)
        self.file_height=FileHeight(self.file_panel,self.file_list)

        self.side_tabs = ResponsiveTabWidget()
        self.parameter_scroll = self.side_tabs
        sidebar.addWidget(self.side_tabs)
        sidebar.setStretchFactor(0, 0)
        sidebar.setStretchFactor(1, 1)
        sidebar.setSizes([180, 500])

        self.mapping_box = W.QGroupBox()
        self.mapping_box.setObjectName("tabSection")
        ml = W.QFormLayout(self.mapping_box)
        ml.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
        ml.setRowWrapPolicy(W.QFormLayout.WrapLongRows);ml.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);ml.setFormAlignment(QtCore.Qt.AlignTop)
        ml.setFormAlignment(QtCore.Qt.AlignTop)
        self.files_combo=NoWheelComboBox()
        self.files_combo.currentIndexChanged.connect(self.select_mapping_file)
        ml.addRow(self.label("current_file"),self.files_combo)
        self.animal = W.QLineEdit()
        self.animal.editingFinished.connect(self.mapping_changed)
        self.time_col = NoWheelComboBox()
        self.event_col = NoWheelComboBox()
        self.time_col.currentIndexChanged.connect(self.mapping_changed)
        self.event_col.currentIndexChanged.connect(self.mapping_changed)
        self.signal_list = W.QListWidget()
        self.signal_list.setMinimumHeight(90)
        self.signal_list.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Expanding)
        self.signal_list.itemChanged.connect(self.analysis_signals_changed)
        ml.addRow(self.label("animal"), self.animal)
        ml.addRow(self.label("time"), self.time_col)
        ml.addRow(self.label("events"), self.event_col)
        ml.addRow(self.label("signals"))
        ml.addRow(self.signal_list)
        self.apply_mapping_button=self.button("apply_mapping", self.apply_mapping)
        ml.addRow(self.apply_mapping_button)
        for label in self.mapping_box.findChildren(W.QLabel):label.setWordWrap(True)
        self.side_tabs.addTab(self.mapping_box, "")

        self.settings_box = W.QGroupBox()
        self.settings_box.setObjectName("tabSection")
        form = W.QFormLayout(self.settings_box)
        form.setVerticalSpacing(5)
        form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(W.QFormLayout.WrapLongRows);form.setLabelAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter);form.setFormAlignment(QtCore.Qt.AlignTop)
        form.setFormAlignment(QtCore.Qt.AlignTop)
        self.mode = self.combo([("trials", "trials"), ("multi", "files"), ("pretreat", "pretreat")],invalidate=False)
        self.mode.currentIndexChanged.connect(self.mode_selection_changed);self.mode.activated.connect(self.bind_analysis_mode)
        mh.addWidget(self.mode)
        self.input_kind = self.combo([("raw", "raw"), ("dff", "dff"), ("z", "z"), ("power", "power")])
        self.input_kind.currentIndexChanged.connect(self.update_enabled)
        self.input_kind.currentIndexChanged.connect(self.sync_processed_metrics)
        self.time_unit = NoWheelComboBox()
        self.time_unit.addItems(["ms", "s", "min", "h"])
        self.time_unit.setCurrentText("s")
        self.time_unit.currentIndexChanged.connect(self.time_unit_changed)
        self.codes = W.QLineEdit("all")
        self.codes.editingFinished.connect(self.code_changed)
        self.baseline_mode = self.combo([("trial_base", "trial"), ("shared_base", "shared"), ("full_base", "pre_first")])
        self.baseline_mode.currentIndexChanged.connect(self.update_enabled)
        self.bstart = self.spin(-30)
        self.bend = self.spin(0)
        self.wstart = self.spin(-30)
        self.wend = self.spin(300)
        self.step = self.spin(.1, .001, 3600, 4)
        self.calc_z = WrappingCheckBox()
        self.bindings.append((self.calc_z, "calc_z"))
        self.calc_z.toggled.connect(self.invalidate)
        self.calc_z.toggled.connect(self.update_enabled)
        self.coverage = self.combo([("available", "available"), ("complete", "complete")])
        form.addRow(self.label("input"), self.input_kind)
        form.addRow(self.label("unit"), self.time_unit)
        note = self.label("seconds_note")
        note.setWordWrap(True)
        note.setStyleSheet("color:#8c9290; font-weight:400")
        form.addRow(note)
        form.addRow(self.label("codes"), self.codes)
        form.addRow(self.label("baseline"), self.baseline_mode)
        form.addRow(self.label("bstart"), self.bstart)
        form.addRow(self.label("bend"), self.bend)
        form.addRow(self.label("wstart"), self.wstart)
        form.addRow(self.label("wend"), self.wend)
        form.addRow(self.label("step"), self.step)
        form.addRow(self.calc_z)
        form.addRow(self.label("coverage"), self.coverage)
        for label in self.settings_box.findChildren(W.QLabel):label.setWordWrap(True)
        self.side_tabs.addTab(self.settings_box, "")
        self.run_btn = self.button("run", self.run_analysis)
        self.run_btn.setObjectName("primary")
        shell_layout.addWidget(self.run_btn)
        self.export_btn = self.button("export", self.export)
        self.export_btn.setObjectName("secondary")
        self.export_btn.setEnabled(False)
        shell_layout.addWidget(self.export_btn)

        content = W.QWidget()
        content.setMinimumWidth(320)
        cl = W.QVBoxLayout(content)
        cl.setContentsMargins(15, 0, 0, 0)
        splitter.addWidget(content)
        splitter.setSizes([350, 1100])
        splitter.enable_sidebar_toggle(lambda:self.lang)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        self.content_splitter = WorkspaceSplitter(QtCore.Qt.Vertical)
        cl.addWidget(self.content_splitter, 1)
        self.preview_panel = W.QWidget()
        preview_layout = W.QVBoxLayout(self.preview_panel)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.setSpacing(5)
        self.content_splitter.addWidget(self.preview_panel)
        self.tabs = W.QTabWidget()
        self.tabs.setMinimumSize(220, 210)
        self.tabs.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Expanding)
        self.data_table = AutoTable()
        self.data_table.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.data_table.setAlternatingRowColors(True)
        self.pages["table_tab"] = self.data_table
        self.tabs.addTab(self.data_table, "")
        self.raw_fig, self.raw_canvas = self.add_plot_tab("raw_tab")
        self.mean_fig, self.mean_canvas = self.add_plot_tab("mean_tab")
        self.heat_fig, self.heat_canvas = self.add_plot_tab("heat_tab")
        self.raw_canvas.mpl_connect("button_press_event", self.raw_click)
        self.heat_canvas.mpl_connect("button_press_event", self.heat_click)
        from .activity_log import ActivityLogTabs
        self.log=ActivityLogTabs([('alignment','对齐','Alignment'),('analysis','分析','Analysis')],lambda:self.lang)
        self.pages["log_tab"] = self.log
        self.tabs.addTab(self.log, "")

        from .display import StackedControlRows
        self.view_controls = StackedControlRows()
        self.result_choices_widget = WrappingChannelChoices()
        vc = self.result_choices_widget.layout()
        self.result_label = self.label("channel")
        vc.addWidget(self.result_label)
        self.result_all=W.QCheckBox('All channels');vc.addWidget(self.result_all)
        self.result_all.toggled.connect(self.select_all_result_channels)
        self.result_choices_widget.orderChanged.connect(self.result_order_changed)
        self.result_choices = vc
        self.view_controls.layout().addWidget(self.result_choices_widget)
        self.result_settings_widget=WrappingChannelChoices();vc=self.result_settings_widget.layout()
        self.view_controls.layout().addWidget(self.result_settings_widget)
        self.individual = W.QCheckBox()
        self.bindings.append((self.individual, "individual"))
        self.individual.setChecked(True)
        self.individual.toggled.connect(self.mean_visibility_changed)
        vc.addWidget(self.individual)
        self.show_mean=W.QCheckBox();self.bindings.append((self.show_mean,'show_mean'));self.show_mean.setChecked(True);self.show_mean.toggled.connect(self.mean_visibility_changed);vc.addWidget(self.show_mean)
        self.show_sem=W.QCheckBox();self.bindings.append((self.show_sem,'show_sem'));self.show_sem.setChecked(True);self.show_sem.toggled.connect(self.mean_visibility_changed);vc.addWidget(self.show_sem)
        self.display_unit=self.plot_time_controls['mean_tab'].combo
        self.display_unit.currentIndexChanged.connect(self.draw_all)
        self.display_unit.currentTextChanged.connect(self.raw_display_unit.setCurrentText)
        self.display_unit.currentTextChanged.connect(self.plot_time_controls['heat_tab'].combo.setCurrentText)
        self.view_strip = self.view_controls
        self.pages["mean_tab"].layout().insertWidget(0, self.view_strip)
        preview_layout.addWidget(self.tabs, 1)

        self.heat_controls_widget = W.QWidget()
        heat_controls = W.QHBoxLayout(self.heat_controls_widget)
        heat_controls.setContentsMargins(0, 3, 0, 3)
        heat_controls.addWidget(self.label("palette"))
        self.palette = PaletteCombo()
        self.palette.currentIndexChanged.connect(self.draw_results)
        heat_controls.addWidget(self.palette)
        self.auto_color = W.QCheckBox()
        self.bindings.append((self.auto_color, "auto_color"))
        self.auto_color.setChecked(True)
        self.auto_color.toggled.connect(self.draw_results)
        heat_controls.addWidget(self.auto_color)
        self.color_min = self.spin(-.1, -1e9, 1e9, 4,cursor_kind="h")
        self.color_max = self.spin(.1, -1e9, 1e9, 4,cursor_kind="h")
        for key, spin in (("color_min", self.color_min), ("color_max", self.color_max)):
            spin.valueChanged.disconnect(self.invalidate)
            spin.valueChanged.connect(self.draw_results)
            spin.setMaximumWidth(100)
            heat_controls.addWidget(self.label(key))
            heat_controls.addWidget(spin)
        heat_controls.addStretch()
        self.export_options = W.QGroupBox()
        self.export_options.setObjectName("tabSection")
        export_layout = W.QVBoxLayout(self.export_options)
        export_layout.setContentsMargins(3, 12, 3, 4)
        self.export_csv = W.QCheckBox()
        self.export_images = W.QCheckBox()
        self.export_records = W.QCheckBox()
        for widget, key, checked in ((self.export_csv, "export_csv", True),
                                     (self.export_images, "export_images", True),
                                     (self.export_records, "export_records", False)):
            self.bindings.append((widget, key))
            widget.setChecked(checked)
        export_layout.addWidget(self.export_csv)
        image_row = W.QHBoxLayout()
        image_row.addWidget(self.export_images)
        self.png = W.QCheckBox("PNG")
        self.png.setChecked(True)
        self.svg = W.QCheckBox("SVG")
        self.pdf = W.QCheckBox("PDF")
        for w in (self.png, self.svg, self.pdf):
            image_row.addWidget(w)
        image_row.addStretch()
        export_layout.addLayout(image_row)
        export_layout.addWidget(self.export_records)
        export_unit_row = W.QHBoxLayout()
        export_unit_row.addWidget(self.label("export_time_unit"))
        self.export_unit = NoWheelComboBox()
        self.export_unit.addItems(["ms", "s", "min", "h"])
        self.export_unit.setCurrentText("s")
        export_unit_row.addWidget(self.export_unit)
        export_layout.addLayout(export_unit_row)
        unit_note = self.label("export_unit_note")
        unit_note.setWordWrap(True)
        export_layout.addWidget(unit_note)
        export_layout.addStretch(1)
        self.side_tabs.addTab(self.export_options, "")
        self.export_images.toggled.connect(self.update_enabled)
        self.heat_strip = HorizontalStrip(self.heat_controls_widget)
        preview_layout.addWidget(self.heat_strip)
        self.heat_canvas._fiber_popup_heat_controls=lambda:(self.palette,self.auto_color,self.color_min,self.color_max)

        self.events_box = W.QGroupBox()
        self.events_box.setObjectName("eventsSection")
        self.bindings.append((self.events_box, "event_title"))
        el = W.QVBoxLayout(self.events_box)
        el.setContentsMargins(3, 4, 3, 3)
        el.setSpacing(3)
        er = W.QHBoxLayout()
        self.select_all_markers = self.button("all", lambda: self.select_events("all"))
        er.addWidget(self.select_all_markers)
        er.addWidget(self.button("none", lambda: self.select_events("none")))
        er.addWidget(self.button("first", lambda: self.select_events("first")))
        self.select_code_button=self.button("select_code",self.select_event_codes)
        er.addWidget(self.select_code_button)
        event_hint = self.label("event_help")
        event_hint.setVisible(False)
        er.setSpacing(4)
        self.marker_edit = W.QLineEdit()
        self.marker_edit.setMinimumWidth(120)
        self.marker_edit.setMaximumWidth(300)
        self.marker_edit.returnPressed.connect(self.apply_marker_text)
        er.addWidget(self.marker_edit, 1)
        er.addWidget(self.button("apply_markers", self.apply_marker_text))
        er.addStretch(1)
        el.addLayout(er)
        self.event_table = AutoTable(0, 5)
        self.event_table.setMinimumHeight(45)
        self.event_table.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.event_table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.event_table.setSelectionMode(W.QAbstractItemView.SingleSelection)
        self.event_table.itemChanged.connect(self.event_checked)
        self.event_table.cellClicked.connect(self.locate_event)
        el.addWidget(self.event_table)
        self.events_box.setMinimumHeight(95)
        self.content_splitter.addWidget(self.events_box)
        self.content_splitter.setStretchFactor(0, 4)
        self.content_splitter.setStretchFactor(1, 1)
        self.content_splitter.setSizes([620, 155])
        self.tabs.currentChanged.connect(self.tab_changed)
        self.status = self.label("ready")
        self.status.setObjectName("status")
        self.status.setMinimumHeight(32)
        self.status.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Fixed)
        self.status.setMaximumHeight(40)
        layout.addWidget(self.status)
        from .pretreat_ui import PretreatWorkspace
        self.pretreat_workspace = PretreatWorkspace(self)
        layout.insertWidget(layout.count()-1, self.pretreat_workspace, 1)
        self.pretreat_workspace.hide()
        from .aligned_analysis import AlignedWorkspace
        self.aligned_workspace=AlignedWorkspace(self);self.pages["aligned_analysis_tab"]=self.aligned_workspace;self.tabs.insertTab(self.tabs.indexOf(self.log),self.aligned_workspace,"")
        from .trace_ui import Bench
        self.bench=Bench(self,False)
        self.pretreat_workspace.bench=Bench(self.pretreat_workspace,True)
        self.apply_fonts()
        for widget in (self.bstart, self.bend):
            widget.valueChanged.connect(lambda *_: self.draw_raw())
        self.baseline_mode.currentIndexChanged.connect(lambda *_: self.draw_raw())
        self.mode.currentIndexChanged.connect(lambda *_: self.draw_raw())
        self.input_kind.currentIndexChanged.connect(lambda *_: self.draw_raw())
        self.calc_z.toggled.connect(lambda *_: self.draw_raw())
        self.tab_changed()

    def add_plot_tab(self, key):
        page = W.QWidget()
        layout = W.QVBoxLayout(page)
        layout.setContentsMargins(5, 3, 5, 3)
        fig = Figure(figsize=(9, 5), facecolor="white")
        canvas = FigureCanvasQTAgg(fig)
        canvas.setMinimumSize(150, 150)
        canvas.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Expanding)
        toolbar = NavigationToolbar2QT(canvas, self)
        from .plot_navigation import PlotNavigation
        canvas.plot_navigation = PlotNavigation(canvas, toolbar,auto_bind=True)
        from .plot_cursors import CursorManager
        canvas.cursors=CursorManager(canvas,toolbar,lambda:self.lang);canvas.cursors.add_toolbar_menu()
        canvas.time_axis_control=TimeAxisControl(canvas,lambda:self.display_unit.currentText(),lambda unit:self.display_unit.setCurrentText(unit),lambda:self.lang)
        toolbar.setIconSize(QtCore.QSize(17, 17))
        for action in toolbar.actions():
            if action.icon().isNull():
                continue
            pixmap = action.icon().pixmap(24, 24)
            painter = QtGui.QPainter(pixmap)
            painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceIn)
            painter.fillRect(pixmap.rect(), QtGui.QColor("#737d83"))
            painter.end()
            action.setIcon(QtGui.QIcon(pixmap))
        if key=='heat_tab':
            from .figure_export import install_heatmap_export
            self.heat_export_menu=install_heatmap_export(toolbar,page,fig,self.heat_csv_tables,lambda zh,en:zh if self.lang=='zh' else en,'aligned_heatmap')
        if key == "raw_tab":
            from .display import WrappingChannelChoices
            self.preview_controls = WrappingChannelChoices()
            pl = self.preview_controls.layout()
            pl.addWidget(self.label("preview_signals"))
            self.preview_all=W.QCheckBox()
            self.preview_all.toggled.connect(lambda checked:self.set_preview_signals(self.preview_columns(self.current_source()) if checked and self.current_source() else []))
            pl.addWidget(self.preview_all)
            self.preview_choices = pl
        from .display import PlotTimeUnitControl
        unit_control=PlotTimeUnitControl(self.label('display_unit'))
        if not hasattr(self,'plot_time_controls'):self.plot_time_controls={}
        self.plot_time_controls[key]=unit_control
        if key=='raw_tab':self.raw_display_unit=unit_control.combo
        unit_control.combo.currentTextChanged.connect(lambda text:self.display_unit.setCurrentText(text) if hasattr(self,'display_unit') else None)
        toolbar_row=W.QWidget();toolbar_layout=W.QHBoxLayout(toolbar_row)
        toolbar_layout.setContentsMargins(0,0,0,0);toolbar_layout.setSpacing(8)
        toolbar_layout.addWidget(toolbar,1);toolbar_layout.addWidget(unit_control,0,QtCore.Qt.AlignRight|QtCore.Qt.AlignVCenter)
        layout.addWidget(toolbar_row)
        if key == "raw_tab":
            self.preview_strip = self.preview_controls
            layout.addWidget(self.preview_strip)
        from .plot_viewport import PlotViewport
        canvas.view_controls=PlotViewport(canvas,lambda:self.lang)
        if key in ("raw_tab","mean_tab","heat_tab"):
            scroll=W.QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(W.QFrame.NoFrame);scroll.setWidget(canvas.view_controls)
            setattr(self,{"raw_tab":"raw_plot_scroll","heat_tab":"heat_plot_scroll","mean_tab":"mean_plot_scroll"}[key],scroll)
            layout.addWidget(scroll,1)
            canvas.view_controls.dock_horizontal(layout)
        else:layout.addWidget(canvas.view_controls, 1)
        self.pages[key] = page
        self.tabs.addTab(page, "")
        return fig, canvas

    def tab_changed(self, *_):
        if not hasattr(self, "events_box"):
            return
        page = self.tabs.currentWidget()
        raw = page is self.pages["raw_tab"]
        result = page in (self.pages["mean_tab"], self.pages["heat_tab"])
        if not raw and not self.events_box.isHidden():
            self._events_fraction = self.content_splitter.fractions()
        self.events_box.setVisible(raw)
        self.heat_strip.setVisible(page is self.pages["heat_tab"])
        # Finalize the controls before Qt paints/resizes the Matplotlib canvas.
        # Hidden result controls can have a stale, one-row fixed height.
        page.setUpdatesEnabled(False)
        try:
            if result and self.view_strip.parentWidget() is not page:
                page.layout().insertWidget(0, self.view_strip)
            self.view_strip.setVisible(result)
            self.result_label.setVisible(result)
            self.result_choices_widget.setVisible(result)
            self.individual.setVisible(page is self.pages["mean_tab"])
            for widget in (self.show_mean,self.show_sem):widget.setVisible(page is self.pages['mean_tab'])
            if raw:
                self.content_splitter.set_fractions(self._events_fraction)
                self.preview_strip.sync_height()
            if result:
                margins=page.layout().contentsMargins()
                width=max(1,page.width()-margins.left()-margins.right())
                self.view_strip.resize(width,self.view_strip.height())
                for row in (self.result_choices_widget,self.result_settings_widget):
                    row.resize(width,row.height());row.sync_height()
                self.view_strip.sync_height()
                if page is self.pages['heat_tab']:self.heat_strip.sync_height()
                page.layout().invalidate();page.layout().activate()
        finally:page.setUpdatesEnabled(True)

    def profile_directory(self):
        custom = os.environ.get("FIBERSTUDIO_PROFILE_DIR")
        if custom:
            return Path(custom)
        for flag in ("--self-check", "--layout-check", "--workflow-check", "--update-check", "--pretreat-check"):
            if flag in sys.argv:
                index = sys.argv.index(flag)
                if index + 1 < len(sys.argv):
                    return Path(sys.argv[index + 1]) / "profile"
        return Path(QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.AppConfigLocation))

    def update_header_logo(self):
        if not hasattr(self,'header_logo_source'):return
        side=max(22,round(28*self.ui_font_size/12.));dpr=max(1.,self.devicePixelRatioF())
        key=(side,dpr)
        if getattr(self,'_header_logo_size',None)==key:return
        self._header_logo_size=key;self.header_logo.setFixedSize(side,side)
        pixels=round(side*dpr)
        pixmap=self.header_logo_source.scaled(pixels,pixels,QtCore.Qt.KeepAspectRatio,QtCore.Qt.SmoothTransformation)
        pixmap.setDevicePixelRatio(dpr);self.header_logo.setPixmap(pixmap)

    def apply_fonts(self, ui_size=None, plot_size=None, redraw=False):
        if ui_size is not None:
            self.ui_font_size = max(8, min(24, int(ui_size)))
        if plot_size is not None:
            self.plot_font_size = max(7, min(24, int(plot_size)))
        self.apply_appearance()
        if hasattr(self,"header_logo_source"):
            self.update_header_logo()
        f = QtGui.QFont("Microsoft YaHei")
        f.setPixelSize(self.ui_font_size)
        self.setFont(f)
        for dialog in self.findChildren(W.QDialog):
            if dialog.property('fiberPlotWindow'):dialog.setFont(f)
        for table in (self.event_table, self.data_table):
            table.verticalHeader().setDefaultSectionSize(max(25, round(self.ui_font_size * 2.2)))
        self.event_table.setMinimumHeight(max(82, round(self.ui_font_size * 5.5)))
        if hasattr(self, "view_strip"):
            QtCore.QTimer.singleShot(0, self.refresh_display_geometry)
        if hasattr(self, "pretreat_workspace"):
            self.pretreat_workspace.setFont(f)
            for table in (self.pretreat_workspace.table,self.pretreat_workspace.statistics.table,self.pretreat_workspace.statistics.windows):
                table.verticalHeader().setDefaultSectionSize(max(25,round(self.ui_font_size*2.2)))
            self.pretreat_workspace.statistics.update_window_height()
            self.pretreat_workspace.draw()
        if redraw:
            self.draw_all()

    def refresh_display_geometry(self):
        self.update_header_logo()
        self.header_strip.sync_height()
        self.file_action_strip.sync_height()
        self.view_strip.sync_height()
        self.heat_strip.sync_height()
        self.preview_strip.sync_height()
        self.events_box.layout().invalidate()
        needed = self.events_box.minimumSizeHint().height()
        if self.events_box.minimumHeight() != needed:
            self.events_box.setMinimumHeight(needed)
        self.side_tabs.setMinimumHeight(0)
        self.side_tabs.setMinimumHeight(self.side_tabs.minimumSizeHint().height())
        for splitter in (self.main_splitter, self.left_splitter, self.content_splitter):
            splitter.update_sidebar_toggle()
            for i in range(1, splitter.count()):
                splitter.handle(i).setToolTip(self.t("drag_resize"))
        self.event_table.setToolTip(self.t("event_help"))
        for canvas in (self.raw_canvas, self.mean_canvas, self.heat_canvas):
            canvas.draw_idle()

    def layout_settings(self):
        if not self.events_box.isHidden():
            self._events_fraction = self.content_splitter.fractions()
        return dict(main=self.main_splitter.fractions(), left=self.left_splitter.fractions(),
                    content=self._events_fraction)

    def restore_layout(self, layout):
        if not layout:
            return
        if not self.isVisible():
            self._pending_layout = layout.copy()
            return
        self.apply_layout_now(layout)
        QtCore.QTimer.singleShot(0, lambda: self.apply_layout_now(layout))

    def apply_layout_now(self, layout):
        self.root.layout().activate()
        for key, splitter in (("main", self.main_splitter), ("left", self.left_splitter), ("content", self.content_splitter)):
            try:
                if key == "content":
                    self._events_fraction = [float(x) for x in layout.get(key, self._events_fraction)]
                    if self.events_box.isHidden():
                        continue
                splitter.set_fractions([float(x) for x in layout.get(key, [])])
            except (ValueError, TypeError):
                pass

    def reset_layout(self):
        self.restore_layout(dict(main=[.25, .75], left=[.25, .75], content=[.78, .22]))
        self.refresh_display_geometry()

    def apply_appearance(self):
        scale = self.ui_font_size / 12.
        style = re.sub(r"font-size:\s*(\d+)px", lambda m: f"font-size: {max(8, round(int(m[1]) * scale))}px", STYLE)
        from .appearance import dark_style,sync_icons,palette
        dark=bool(W.QApplication.instance().property('fiberDark'))
        if dark:style=dark_style(style)
        self.setPalette(palette() if dark else W.QApplication.palette())
        self.setStyleSheet(style if dark else '')
        self.root.setStyleSheet(style)
        sync_icons(self,dark)
        for dialog in self.findChildren(W.QDialog):
            if dialog.property('fiberPlotWindow'):dialog.setStyleSheet(style)

    def check_system_theme(self):
        if self.appearance=='system':
            from .appearance import system_dark
            if system_dark()!=bool(W.QApplication.instance().property('fiberDark')):
                self.set_appearance('system')

    def set_appearance(self,mode):
        from .appearance import MODES,system_dark
        mode=mode if mode in MODES else 'light'
        dark=mode=='dark' or (mode=='system' and system_dark())
        app=W.QApplication.instance()
        changed=bool(app.property('fiberDark'))!=dark
        app.setProperty('fiberDark',dark)
        for window in set(self.project_windows()+[self]):
            window.appearance=mode
            if changed:
                window.apply_appearance()
                for canvas in window.findChildren(FigureCanvasQTAgg):
                    if canvas.isVisible():canvas.draw_idle()

    def set_line_widths(self,values):
        from .line_widths import current,normalized,sync_widths
        values=normalized(values)
        changed=current!=values
        current.update(values)
        for window in set(self.project_windows()+[self]):
            window.line_widths=values.copy()
            if changed:
                for canvas in window.findChildren(FigureCanvasQTAgg):
                    sync_widths(canvas.figure)
                    if canvas.isVisible():canvas.draw_idle()

    def show_display_settings(self):
        previous_widths=self.line_widths.copy()
        previous_mode=self.appearance
        previous = (self.ui_font_size, self.plot_font_size, self.layout_settings())
        dialog = W.QDialog(self)
        dialog.setWindowTitle(self.t("display_settings"))
        dialog.setMinimumWidth(350)
        form = W.QFormLayout(dialog)
        ui = ClickWheelSpinBox()
        ui.setRange(8, 24)
        ui.setValue(self.ui_font_size)
        ui.setSuffix(" px")
        plot = ClickWheelSpinBox()
        plot.setRange(7, 24)
        plot.setValue(self.plot_font_size)
        plot.setSuffix(" pt")
        theme=W.QComboBox()
        theme.setObjectName('appearanceMode')
        for mode,zh,en in [('light','浅色','Light'),('dark','深色','Dark'),('system','跟随系统','Follow system')]:
            theme.addItem(zh if self.lang=='zh' else en,mode)
        theme.setCurrentIndex(theme.findData(self.appearance))
        theme.currentIndexChanged.connect(lambda *_:self.set_appearance(theme.currentData()))
        form.addRow('外观' if self.lang=='zh' else 'Appearance',theme)
        form.addRow(self.t("ui_font"), ui)
        form.addRow(self.t("plot_font"), plot)
        widths={}
        for kind,zh,en in [('trace','曲线线宽','Line width'),('axis','坐标轴线宽','Axis width'),('event','事件虚线线宽','Event line width')]:
            spin=ClickWheelDoubleSpinBox()
            spin.setObjectName('width_'+kind)
            spin.setRange(0,10);spin.setDecimals(1);spin.setSingleStep(.1)
            spin.setSuffix(' pt')
            spin.setSpecialValueText('默认' if self.lang=='zh' else 'Default')
            spin.setValue(self.line_widths[kind])
            widths[kind]=spin
            form.addRow(zh if self.lang=='zh' else en,spin)
        for spin in widths.values():
            spin.valueChanged.connect(lambda *_:self.set_line_widths({k:v.value() for k,v in widths.items()}))
        note = W.QLabel(self.t("display_note"))
        note.setWordWrap(True)
        note.setMaximumWidth(390)
        form.addRow(note)
        reset = W.QPushButton(self.t("reset_layout"))
        reset.clicked.connect(self.reset_layout)
        form.addRow(reset)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.Ok | W.QDialogButtonBox.Cancel)
        buttons.button(W.QDialogButtonBox.Ok).setText(self.t("apply"))
        buttons.button(W.QDialogButtonBox.Cancel).setText(self.t("cancel"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        ui.valueChanged.connect(lambda value: self.apply_fonts(value, plot.value(), redraw=True))
        plot.valueChanged.connect(lambda value: self.apply_fonts(ui.value(), value, redraw=True))
        if dialog.exec_() == W.QDialog.Accepted:
            self.save_preferences()
        else:
            self.set_line_widths(previous_widths)
            self.set_appearance(previous_mode)
            if previous[:2]!=(self.ui_font_size,self.plot_font_size):self.apply_fonts(previous[0], previous[1], redraw=True)
            self.restore_layout(previous[2])

    def read_preferences(self):
        try:
            pref = json.loads(self.preference_path.read_text(encoding="utf-8"))
            self.set_line_widths(pref.get("line_widths",{}))
            self.set_appearance(pref.get("appearance","light"))
            self.apply_fonts(pref.get("ui_font_size", 12), pref.get("plot_font_size", 10))
            self.restore_layout(pref.get("layout", {}))
        except (OSError, ValueError, TypeError):
            pass

    def save_preferences(self):
        self.preference_path.parent.mkdir(parents=True, exist_ok=True)
        pref = dict(appearance=self.appearance,line_widths=self.line_widths, ui_font_size=self.ui_font_size, plot_font_size=self.plot_font_size, layout=self.layout_settings())
        temporary = self.preference_path.with_suffix(".new")
        temporary.write_text(json.dumps(pref, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.preference_path)

    def session_snapshot(self,commit=True):
        from .result_cache import analysis_pack,pack
        return dict(format="fiberstudio-project", version=1, saved_fingerprint=getattr(self,'_saved_fingerprint',None),project_id=self.project_id, project_path=self.project_path,analysis_mode=self._analysis_mode,window_geometry=bytes(self.saveGeometry().toBase64()).decode('ascii'),settings=asdict(self.settings()),
                    sources=[dict(source.manifest(),embedded_frame=pack(source.frame)) for source in self.sources], view=self.view_settings(commit=commit),
                    computed_alignment=analysis_pack(self.result),reanalyze=False)

    def restore_restart_session(self,snapshot):
        states=[snapshot]+snapshot.get('open_projects',[]);windows=[self]
        self.restore_project(snapshot)
        for state in states[1:]:
            project=self.new_project(state.get('settings',{}).get('mode','trials'))
            project.restore_project(state);windows.append(project)
        for project,state in zip(windows,states):
            if state.get('window_geometry'):project.restoreGeometry(QtCore.QByteArray.fromBase64(state['window_geometry'].encode('ascii')))
            if state.get('reanalyze') and project.sources and not project.result:QtCore.QTimer.singleShot(0,project.run_restored_analysis)
        return windows

    def run_restored_analysis(self):
        if self._project_closed:return
        if self.pretreat_workspace.busy() or self.aligned_workspace.busy():
            QtCore.QTimer.singleShot(100,self.run_restored_analysis);return
        mode=self._analysis_mode or self.mode.currentData()
        if mode in ('trials','files'):self.run_analysis(analysis_mode=mode)

    def launch_detached(self, program, arguments):
        started = QtCore.QProcess.startDetached(program, arguments, str(Path(program).parent))
        return started[0] if isinstance(started, tuple) else bool(started)

    def init_tray(self):
        self.tray_icon = W.QSystemTrayIcon(W.QApplication.windowIcon(), self)
        self.tray_icon.setToolTip(f"Fiber Studio {__version__}")
        self.tray_menu = W.QMenu(self)
        self.tray_show_action = self.tray_menu.addAction(self.t("tray_show"))
        self.tray_show_action.triggered.connect(self.show_from_tray)
        self.tray_restart_action = self.tray_menu.addAction(self.t("restart"))
        self.tray_restart_action.triggered.connect(self.restart_application)
        self.tray_menu.addSeparator()
        self.tray_exit_action = self.tray_menu.addAction(self.t("tray_exit"))
        self.tray_exit_action.triggered.connect(self.close)
        self.tray_icon.setContextMenu(self.tray_menu)
        self.tray_icon.activated.connect(lambda reason: self.show_from_tray() if reason in (W.QSystemTrayIcon.Trigger, W.QSystemTrayIcon.DoubleClick) else None)
        if W.QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.show()
        self.update_project_title()

    def show_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def installation_directory(self):
        testing = any(flag in sys.argv for flag in ("--self-check", "--layout-check", "--workflow-check", "--update-check", "--pretreat-check"))
        if testing or os.environ.get("FIBERSTUDIO_PROFILE_DIR"):
            return self.preference_path.parent / "installed-versions"
        return Path(QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.AppLocalDataLocation)) / "installed-versions"

    def update_manifest(self):
        if self.update_manifest_override is not None:
            return Path(self.update_manifest_override)
        if any(flag in sys.argv for flag in ("--self-check", "--layout-check", "--workflow-check", "--update-check", "--pretreat-check")):
            return self.preference_path.parent / "test-feed.json"
        custom = os.environ.get("FIBERSTUDIO_UPDATE_MANIFEST")
        if custom:
            return Path(custom)
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
        settings = json.loads((base / "assets" / "update_sources.json").read_text(encoding="utf-8"))
        return Path(settings["manifest_path"])

    def update_from_zip(self,*_):
        path,_=W.QFileDialog.getOpenFileName(self,self.t('update_zip'),'', 'Fiber Studio Windows (*.zip)')
        if not path:return
        projects=self.project_windows()
        if any(project.project_busy() for project in projects):
            self.message(self.t('restart_busy'));return
        self.restart_application(package=path)

    def restart_application(self, *_, package=None):
        projects=[self]+[project for project in self.project_windows() if project is not self]
        if getattr(W.QApplication.instance(),'_fiber_restart_owner',None) is not None or any(project.project_busy() for project in projects):
            self.message(self.t("restart_busy"))
            return
        self._restart_projects=projects;W.QApplication.instance()._fiber_restart_owner=self
        self.set_restart_controls(False)
        try:
            for project in projects:project.mapping_changed()
            snapshot = self.session_snapshot()
            snapshot['open_projects']=[project.session_snapshot() for project in projects[1:]]
            state = self.preference_path.parent / "restart-session.json"
            state.parent.mkdir(parents=True, exist_ok=True)
            state.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
            self.save_preferences()
            self._restart_state_path = state
            self._manual_update_target=Path(sys.executable).resolve().parent if package and getattr(sys,"frozen",False) else None
            manifest = None if package else self.update_manifest()
            self.root.setEnabled(False)
            self.tray_restart_action.setEnabled(False)
            self.tray_exit_action.setEnabled(False)
            self.status.setText(self.t("checking_updates"))
            self.update_worker = UpdateWorker(__version__, manifest, self.installation_directory(),package=package) if package else UpdateWorker(__version__, manifest, self.installation_directory())
            self.update_worker.progress.connect(lambda i, n: self.status.setText(f"{self.t('installing_update')} {i}/{n}"))
            self.update_worker.finished.connect(self.finish_update_check)
            self.update_worker.start()
        except Exception as exc:
            self.set_restart_controls(True);W.QApplication.instance()._fiber_restart_owner=None
            self.message(str(exc))

    def set_restart_controls(self,enabled):
        for project in getattr(self,'_restart_projects',[self]):
            project.root.setEnabled(enabled);project.tray_restart_action.setEnabled(enabled);project.tray_exit_action.setEnabled(enabled)

    def portable_target(self):
        if hasattr(self, "portable_target_override"):
            return self.portable_target_override
        if any(flag in sys.argv for flag in ("--self-check", "--layout-check", "--workflow-check", "--update-check", "--pretreat-check")):
            return None
        config = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "assets" / "update_sources.json"
        value = json.loads(config.read_text(encoding="utf-8")).get("portable_path")
        return Path(value).resolve() if value else None

    def finish_update_check(self):
        self.set_restart_controls(True)
        if self.update_worker.error:
            W.QApplication.instance()._fiber_restart_owner=None
            self.status.setText(self.t("update_failed"))
            self.message(self.t("update_failed") + "\n" + self.update_worker.error)
            return
        try:
            candidate = self.update_worker.result
            state = self._restart_state_path
            if candidate:
                program, arguments = candidate["program"], ["--restore-session", str(state)]
                target = getattr(self,"_manual_update_target",None) or self.portable_target()
                if target and getattr(sys, "frozen", False):
                    plan = self.preference_path.parent / "portable-update-plan.json"
                    atomic_json(plan, dict(source=str(Path(program).parent), target=str(target),
                        version=candidate["version"], exe_sha256=file_sha256(program),
                        parent_pid=os.getpid(), session=str(state)))
                    arguments = ["--apply-portable-update", str(plan)]
            elif getattr(sys, "frozen", False):
                program, arguments = sys.executable, ["--restore-session", str(state)]
            else:
                program = sys.executable
                arguments = [str(Path(__file__).resolve().parents[1] / "main.py"), "--restore-session", str(state)]
            if not self.launch_detached(program, arguments):
                raise OSError(self.t("restart_failed"))
            self._restarting = True
            for project in list(getattr(self,'_restart_projects',[self])):
                project._restarting=True;project.close()
            W.QApplication.instance()._fiber_restart_owner=None
        except Exception as exc:
            W.QApplication.instance()._fiber_restart_owner=None
            self.message(str(exc))

    def showEvent(self, event):
        super().showEvent(event)
        self.register_project_window()
        self.update_header_logo()
        QtCore.QTimer.singleShot(0,self.refresh_native_icons)
        if self._pending_layout:
            layout, self._pending_layout = self._pending_layout, None
            QtCore.QTimer.singleShot(0, lambda: self.apply_layout_now(layout))
        if self.windowHandle() is not None and not self._screen_connected:
            self.windowHandle().screenChanged.connect(self.screen_changed)
            self._screen_connected = True

    def screen_changed(self, *_):
        QtCore.QTimer.singleShot(150, self.refresh_display_geometry)
        QtCore.QTimer.singleShot(150,self.refresh_native_icons)

    def refresh_native_icons(self):
        try:self._native_icon_report=apply_native_window_icons(self)
        except OSError as error:self._native_icon_error=str(error)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "view_strip"):
            QtCore.QTimer.singleShot(0, self.refresh_display_geometry)

    def retranslate(self):
        if hasattr(self,'bench'):self.bench.translate()
        self.trial_batch.setText('批量操作' if self.lang=='zh' else 'Batch operation')
        self.trial_batch.setToolTip('各勾选文件独立对齐 trials，不合并为跨文件平均。' if self.lang=='zh' else 'Align trials independently for each checked file; do not pool trials across files.')
        self.analysis_select_all.setText('全选' if self.lang=='zh' else 'Select all')
        self.analysis_select_all.setToolTip('全部勾选后再点击可全部取消。' if self.lang=='zh' else 'Click again when all files are checked to deselect all.')
        self.recent_menu.setTitle('打开最近项目' if self.lang=='zh' else 'Open recent project')
        self.update_project_title()
        if hasattr(self, "tray_show_action"):
            self.tray_show_action.setText(self.t("tray_show"))
            self.tray_restart_action.setText(self.t("restart"))
            self.tray_exit_action.setText(self.t("tray_exit"))
        self.file_menu_button.setText(self.t("file_menu"))
        for action, key in self.menu_bindings:
            action.setText(self.t(key))
        for widget, key in self.bindings:
            if isinstance(widget, W.QGroupBox):
                widget.setTitle(self.t(key))
            else:
                widget.setText(self.t(key))
        for combo in self.findChildren(W.QComboBox):
            options = combo.property("translation_options")
            if options:
                combo.blockSignals(True)
                for i, (key, _) in enumerate(options):
                    combo.setItemText(i, self.t(key))
                combo.blockSignals(False)
        for key, page in self.pages.items():
            self.tabs.setTabText(self.tabs.indexOf(page), self.t(key))
        self.side_tabs.setTabText(0, self.t("mapping_short"))
        self.side_tabs.setTabText(1, self.t("analysis_short"))
        self.side_tabs.setTabText(2, self.t("save_options"))
        self.result_choices_widget.setToolTip(self.t("drag_result_order"))
        self.sync_result_all()
        self.log.retranslate()
        self.palette.translate_labels(self.lang)
        self.codes.setToolTip(self.t("codes_tip"))
        self.marker_edit.setPlaceholderText("1,2,3  /  1-5  /  1-2,4-5")
        self.update_enabled()

    def change_language(self):
        if getattr(self,'_changing_language',False):return
        self._changing_language=True
        self.root.setUpdatesEnabled(False)
        blockers=[QtCore.QSignalBlocker(combo) for combo in self.findChildren(W.QComboBox)]
        try:
            self.lang = self.language.currentData()
            self.retranslate()
            self.populate_events()
            self.populate_preview_signals()
            self.file_panel.set_title(("实验与文件" if self.lang=="zh" else "Experiment / files")+f" · {len(self.sources)}")
            self.pretreat_workspace.translate()
            self.aligned_workspace.translate()
            if getattr(self, "_log_result", None) is not None:
                self.render_analysis_log(self._log_result)
            self.status.setText(self.t("done") if self.result is not None else (self.t("stale") if self.sources else self.t("ready")))
            if self.mode.currentData() == "pretreat":
                self.pretreat_workspace.refresh_status()
        finally:
            blockers.clear();self.root.setUpdatesEnabled(True);self._changing_language=False
        self.refresh_display_geometry()
        self.draw_all()

    def placeholder(self, fig, key):
        fig.clear()
        ax = fig.add_subplot(111)
        ax.text(.5, .53, self.t(key), ha="center", va="center", transform=ax.transAxes,
                color="#8fa3b2", fontsize=15)
        ax.set_axis_off()
        apply_plot_font(fig, self.plot_font_size)
        fig.canvas.draw_idle()

    def invalidate(self, *_):
        if self.loading or not hasattr(self, "export_btn"):
            return
        if self.result is not None:
            self.result = None
            if hasattr(self,"aligned_workspace"):self.aligned_workspace.clear()
            self.clear_result_choices()
            self.result_checks = {}
            self.export_btn.setEnabled(False)
            self.placeholder(self.mean_fig, "no_result")
            self.placeholder(self.heat_fig, "no_result")
        self.status.setText(self.t("stale"))

    def current_source(self):
        return self.sources[self.current_index] if 0 <= self.current_index < len(self.sources) else None

    def mode_changed(self):
        if hasattr(self,'bench'):
            self.bench.timer.stop()
            self.pretreat_workspace.bench.timer.stop()
        self.apply_mapping_button.setVisible(self.mode.currentData()=='files')
        if hasattr(self, "pretreat_workspace"):
            active = self.mode.currentData() == "pretreat"
            self.main_splitter.setVisible(not active)
            self.pretreat_workspace.setVisible(active)
            self.pretreat_workspace.mode.blockSignals(True)
            self.pretreat_workspace.mode.setCurrentIndex(self.pretreat_workspace.mode.findData(self.mode.currentData()))
            self.pretreat_workspace.mode.blockSignals(False)
            if active:
                if not self.loading and not self.pretreat_workspace.records and self.sources:
                    self.pretreat_workspace.import_paths([source.path for source in self.sources],interactive=False,
                        selections={src.path:dict(options=src.import_options,time=src.time_col,event=src.event_col,signals=src.signals,unit=self.time_unit.currentText()) for src in self.sources})
                self.folder_action.setEnabled(True)
                return
        if not self.loading and self.current_source() is not None:
            self.sync_analysis_signals(self.current_source().signals)
        self.update_enabled()
        if not self.loading and hasattr(self, "event_table"):
            self.populate_events()
            self.select_all_markers.setVisible(self.mode.currentData() == "trials");self.select_code_button.setVisible(self.mode.currentData() == "trials")

    def sync_processed_metrics(self,*_,refresh=True):
        if self.loading:return
        from .pretreat_export import inspect_processed
        changed=False
        for source in self.sources:
            info=inspect_processed(source.frame)
            if not info:continue
            desired=info['groups'].get(self.input_kind.currentData(),[])
            def base(name):return name.rsplit(' | ',1)[0]
            old={base(name) for name in source.signals} if source.signals else set(source.import_options.get('processed_channel_bases',[base(name) for columns in info['groups'].values() for name in columns]))
            source.import_options['processed_channel_bases']=sorted(old)
            source.signals=[name for name in desired if base(name) in old]
            if desired and source.path in self.preview_signals:
                shown={base(name) for name in self.preview_signals[source.path]}
                self.preview_signals[source.path]=[name for name in source.signals if base(name) in shown]
            changed=True
        if changed:
            self._analysis_selection=list(dict.fromkeys(c for source in self.sources for c in source.signals))
            if refresh and hasattr(self,'file_list'):self.refresh_files(self.current_index)

    def update_enabled(self, *_):
        if not hasattr(self, "calc_z"):
            return
        if hasattr(self,'trial_batch'):
            self.trial_batch.setVisible(self.mode.currentData()=='trials')
            self.analysis_select_all.setVisible(self.mode.currentData()=='files' or (self.mode.currentData()=='trials' and self.trial_batch.isChecked()))
        self.input_kind.setEnabled(self.mode.currentData() in ("trials","files"))
        kind = self.input_kind.currentData()
        self.calc_z.setEnabled(kind != "z")
        need = kind == "raw" or (kind in ("dff","power") and self.calc_z.isChecked())
        self.baseline_mode.setEnabled(need)
        window = need and self.baseline_mode.currentData() != "pre_first"
        self.bstart.setEnabled(window)
        self.bend.setEnabled(window)
        if hasattr(self, "color_min"):
            self.color_min.setEnabled(not self.auto_color.isChecked())
            self.color_max.setEnabled(not self.auto_color.isChecked())
        if hasattr(self, "export_images"):
            for widget in (self.png, self.svg, self.pdf):
                widget.setEnabled(self.export_images.isChecked())
        if hasattr(self, "folder_button"):
            enabled = self.mode.currentData() == "files" or (self.mode.currentData()=='trials' and self.trial_batch.isChecked())
            self.folder_button.setEnabled(enabled)
            self.folder_action.setEnabled(enabled)

    def settings(self):
        return Settings(mode=self.mode.currentData(), input_kind=self.input_kind.currentData(),
                        time_unit=self.time_unit.currentText(), baseline_mode=self.baseline_mode.currentData(),
                        baseline_start=self.bstart.value(), baseline_end=self.bend.value(),
                        window_start=self.wstart.value(), window_end=self.wend.value(), step=self.step.value(),
                        event_codes=self.codes.text(), calculate_z=self.calc_z.isChecked() and self.input_kind.currentData() != "z",
                        coverage=self.coverage.currentData(),trial_batch=self.trial_batch.isChecked())

    def add_files(self):
        if self.mode.currentData() == "pretreat":
            return self.pretreat_workspace.add_files()
        paths, _ = W.QFileDialog.getOpenFileNames(self, self.t("add"), "", "Data (*.csv *.txt *.xlsx)")
        self.import_paths(paths)

    def add_folder(self):
        if self.mode.currentData() == "pretreat":
            return self.pretreat_workspace.add_folder()
        from .importing import FolderImportDialog
        current = self.current_source()
        initial = str(Path(current.path).parent) if current else ""
        dialog = FolderImportDialog(self, self.lang, initial)
        if dialog.exec_() == W.QDialog.Accepted:
            self.import_paths(dialog.paths)

    def import_paths(self, paths, interactive=True):
        errors = []
        self.status.setText(self.t("importing"))
        self.root.setEnabled(False)
        template = None
        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            for path in paths:
                from .importing import is_event_sidecar
                if is_event_sidecar(path):continue
                self.status.setText(self.t("importing") + " " + Path(path).name)
                W.QApplication.processEvents()
                sheet = None
                if any(os.path.normcase(x.path) == os.path.normcase(path) for x in self.sources):
                    errors.append(f"{Path(path).name}: already imported / 已导入")
                    continue
                try:
                    if Path(path).suffix.lower() == ".xlsx":
                        with pd.ExcelFile(path, engine="openpyxl") as book:
                            names = book.sheet_names
                        sheet = names[0]
                        if len(names) > 1:
                            W.QApplication.restoreOverrideCursor()
                            sheet, ok = W.QInputDialog.getItem(self, self.t("sheet"), Path(path).name, names, 0, False)
                            W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
                            if not ok:
                                continue
                    if interactive:
                        from .import_preview import choose_import
                        W.QApplication.restoreOverrideCursor()
                        chosen=choose_import(self,path,sheet,self.lang,False,template)
                        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
                        if chosen is None:continue
                        frame,selection,template=chosen
                        time,event,signals=selection["time"],selection["event"],selection["signals"]
                        suggested_unit=selection["unit"]
                    else:
                        frame=read_table(path,sheet)
                        time,event,signals=guess_columns(frame)
                        suggested_unit=frame.attrs.get("import_info",{}).get("time_unit")
                    from .pretreat_export import inspect_processed
                    processed=inspect_processed(frame)
                    if interactive and processed:
                        kinds=[kind for kind,columns in processed['groups'].items() if set(signals).intersection(columns)]
                        processed=dict(processed,kind=kinds[0]) if len(kinds)==1 else processed
                    if processed:
                        bases={name.rsplit(' | ',1)[0] for name in signals}
                        if not self.sources:self.input_kind.setCurrentIndex(self.input_kind.findData(processed['kind']))
                        time=processed['time'];suggested_unit=processed['unit']
                        desired=processed['groups'].get(self.input_kind.currentData(),[])
                        signals=[name for name in desired if not interactive or name.rsplit(' | ',1)[0] in bases]
                        self.calc_z.setChecked(False)
                        if not interactive and 'Events_RWD' in frame:event='Events_RWD'
                    if suggested_unit:
                        if self.sources and self.time_unit.currentText()!=suggested_unit:
                            raise ValueError("Files in this mode must use the same input time unit / 此模式下所有文件须使用相同输入时间单位")
                        if not self.sources:self.time_unit.setCurrentText(suggested_unit)
                    self.sources.append(Source(str(Path(path).resolve()), frame, time, event, signals,
                                               sheet=sheet, animal=frame.attrs.get('file_identity',{}).get('animal') or Path(path).stem,import_options=frame.attrs.get("read_options",{})))
                    if processed:self.sources[-1].import_options['processed_channel_bases']=sorted(bases if interactive else {name.rsplit(' | ',1)[0] for columns in processed['groups'].values() for name in columns})
                    self.bind_analysis_mode()
                    if not interactive and self._analysis_selection is not None:
                        self.sources[-1].signals = [c for c in self._analysis_selection if c in frame.columns and c not in (time, event)]
                    from .trace_tools import qc_snapshot,log_quality
                    log_quality(self.log,self.sources[-1].path,qc_snapshot(frame,self.sources[-1],unit=self.time_unit.currentText()),'analysis')
                except Exception as exc:
                    errors.append(f"{Path(path).name}: {exc}")
        finally:
            self.root.setEnabled(True)
            W.QApplication.restoreOverrideCursor()
        self.invalidate()
        self.refresh_files(len(self.sources) - 1)
        if self.sources and not (self.mode.currentData()=='trials' and self.trial_batch.isChecked()):self.file_panel.set_expanded(False)
        self.side_tabs.setCurrentIndex(0)
        self.status.setText(f"{len(self.sources)} files / 文件 · {sum(len(x.frame) for x in self.sources):,} samples / 采样点")
        if errors:
            self.message("\n".join(errors))

    def source_label(self,source):
        name=source.animal or Path(source.path).stem
        session=source.frame.attrs.get('file_identity',{}).get('session','')
        return name+' · '+session if session else name

    def refresh_files(self, selected=0):
        self.loading = True
        self.file_list.clear()
        for src in self.sources:
            item = W.QListWidgetItem(f"{self.source_label(src)}  ·  {len(src.frame):,}")
            item.setToolTip(src.path)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.Checked if src.included else QtCore.Qt.Unchecked)
            self.file_list.addItem(item)
        self.loading = False
        self.current_index = -1
        if self.sources:
            self.file_list.setCurrentRow(max(0, min(selected, len(self.sources) - 1)))
        else:
            self.populate_mapping()

    def current_file_changed(self, index):
        if self.loading:
            return
        self.current_index = index
        self.file_panel.set_title(("实验与文件" if self.lang=="zh" else "Experiment / files")+f" · {len(self.sources)}")
        self.populate_mapping()

    def select_mapping_file(self,index):
        if not self.loading and 0<=index<len(self.sources):self.file_list.setCurrentRow(index)

    def refresh_mapping_files(self):
        self.files_combo.blockSignals(True);self.files_combo.clear()
        for index,source in enumerate(self.sources):
            self.files_combo.addItem(self.source_label(source),index)
            self.files_combo.setItemData(index,source.path,QtCore.Qt.ToolTipRole)
        self.files_combo.setCurrentIndex(self.current_index);self.files_combo.blockSignals(False)

    def file_included_changed(self, item):
        if self.loading:
            return
        i = self.file_list.row(item)
        self.sources[i].included = item.checkState() == QtCore.Qt.Checked
        if not (self.mode.currentData()=='trials' and self.trial_batch.isChecked()):self.invalidate()

    def trial_batch_changed(self):
        if self.loading:return
        if self.trial_batch.isChecked() and self.mode.currentData()=='trials':
            self.file_panel.set_expanded(True)
            self.file_height.schedule()
        self.update_enabled();self.invalidate()

    def select_all_analysis_files(self):
        checked=not all(source.included for source in self.sources)
        self.file_list.blockSignals(True)
        try:
            for i,source in enumerate(self.sources):
                source.included=checked
                item=self.file_list.item(i)
                if item:item.setCheckState(QtCore.Qt.Checked if checked else QtCore.Qt.Unchecked)
        finally:self.file_list.blockSignals(False)
        if not (self.mode.currentData()=='trials' and self.trial_batch.isChecked()):self.invalidate()

    def populate_mapping(self):
        if hasattr(self,'bench'):self.bench.defer()
        src = self.current_source()
        self.refresh_mapping_files()
        self.loading = True
        self.time_col.clear()
        self.event_col.clear()
        self.signal_list.clear()
        self.animal.setText(src.animal if src else "")
        if src:
            self.time_col.addItems(list(src.frame.columns))
            self.event_col.addItems(list(src.frame.columns))
            self.time_col.setCurrentText(src.time_col)
            self.event_col.setCurrentText(src.event_col)
            for col in src.frame.columns:
                if col in (src.time_col, src.event_col):
                    continue
                item = W.QListWidgetItem(col)
                item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
                item.setCheckState(QtCore.Qt.Checked if col in src.signals else QtCore.Qt.Unchecked)
                self.signal_list.addItem(item)
            rows = min(len(src.frame), 100)
            self.data_table.setRowCount(rows)
            self.data_table.setColumnCount(len(src.frame.columns))
            self.data_table.setHorizontalHeaderLabels(list(src.frame.columns))
            for r in range(rows):
                for c in range(len(src.frame.columns)):
                    self.data_table.setItem(r, c, W.QTableWidgetItem(str(src.frame.iloc[r, c])))
        else:
            self.data_table.setRowCount(0)
        self.mapping_box.setEnabled(src is not None)
        self.loading = False
        self.populate_preview_signals()
        self.populate_events()
        self.draw_raw()

    def sync_analysis_signals(self, names):
        self._analysis_selection = list(names)
        for source in self.sources:
            source.signals = [c for c in names if c in source.frame.columns and c not in (source.time_col, source.event_col)]
            if 'processed_channel_bases' in source.import_options:source.import_options['processed_channel_bases']=list(dict.fromkeys(c.rsplit(' | ',1)[0] for c in names))

    def analysis_signals_changed(self, *_):
        if self.loading:
            return
        previous=list(self.current_source().signals) if self.current_source() else []
        self.mapping_changed()
        src = self.current_source()
        if src is not None:
            if 'processed_channel_bases' in src.import_options:src.import_options['processed_channel_bases']=list(dict.fromkeys(c.rsplit(' | ',1)[0] for c in src.signals))
            if self.mode.currentData() == "files":
                self.sync_analysis_signals(src.signals.copy())
            else:
                self._analysis_selection = src.signals.copy()
            if src.path in self.preview_signals:
                shown=self.preview_signals[src.path]
                self.preview_signals[src.path]=[c for c in src.signals if c in shown or c not in previous]
            self.invalidate()
            self.populate_preview_signals()
            self.redraw_raw_preserving_view()

    def preview_columns(self, src):
        available = [c for c in src.signals if c in src.frame.columns and c not in (src.time_col, src.event_col,"Events_RWD")
                     and pd.to_numeric(src.frame[c], errors="coerce").notna().any()]
        return available

    def populate_preview_signals(self):
        for checkbox in getattr(self,'preview_actions',{}).values():
            self.preview_choices.removeWidget(checkbox);checkbox.hide();checkbox.deleteLater()
        self.preview_actions = {}
        src = self.current_source()
        self.preview_controls.setEnabled(src is not None)
        self.preview_all.setText('全选／全不选' if self.lang=='zh' else 'All channels')
        if src is None:
            self.sync_preview_all();return
        columns = self.preview_columns(src)
        selected = self.preview_signals.get(src.path, columns)
        for col in columns:
            checkbox = W.QCheckBox(col)
            checkbox.setChecked(col in selected)
            self.preview_actions[col] = checkbox
            self.preview_choices.addWidget(checkbox)
            checkbox.toggled.connect(self.preview_signal_toggled)
        self.sync_preview_all()
        self.preview_strip.sync_height()

    def sync_preview_all(self):
        self.preview_all.blockSignals(True)
        self.preview_all.setChecked(bool(self.preview_actions) and all(box.isChecked() for box in self.preview_actions.values()))
        self.preview_all.blockSignals(False)

    @staticmethod
    def clear_choices(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
                item.widget().deleteLater()

    def set_preview_signals(self, columns):
        src = self.current_source()
        if src:
            allowed=self.preview_columns(src)
            self.preview_signals[src.path] = [column for column in columns if column in allowed]
            self.populate_preview_signals()
            self.draw_raw()

    def preview_signal_toggled(self, *_):
        src = self.current_source()
        if src:
            self.preview_signals[src.path] = [c for c, action in self.preview_actions.items() if action.isChecked()]
            self.sync_preview_all()
            self.draw_raw()

    def mapping_changed(self, *_):
        if self.loading:
            return
        src = self.current_source()
        if not src:
            return
        previous = (src.time_col, src.event_col, src.animal, src.signals.copy())
        event_changed = src.event_col != self.event_col.currentText()
        time_changed = src.time_col != self.time_col.currentText()
        src.time_col = self.time_col.currentText()
        src.event_col = self.event_col.currentText()
        src.animal = self.animal.text().strip() or Path(src.path).stem
        src.signals = [self.signal_list.item(i).text() for i in range(self.signal_list.count())
                       if self.signal_list.item(i).checkState() == QtCore.Qt.Checked and self.signal_list.item(i).text() not in (src.time_col, src.event_col)]
        if event_changed:
            src.selected_events = None
        self.loading = True
        self.file_list.item(self.current_index).setText(f"{self.source_label(src)}  ·  {len(src.frame):,}")
        self.refresh_mapping_files()
        self.loading = False
        if previous != (src.time_col, src.event_col, src.animal, src.signals):
            self.invalidate()
        if event_changed or time_changed:
            self.populate_mapping()
            return
        self.populate_events()
        self.draw_raw()

    def apply_mapping(self):
        src = self.current_source()
        if not src:
            return
        missing = []
        for dst in self.sources:
            if dst is src:
                continue
            if not set([src.time_col, src.event_col] + src.signals).issubset(dst.frame.columns):
                missing.append(dst.animal)
                continue
            if dst.event_col != src.event_col:
                dst.selected_events = None
            dst.time_col, dst.event_col, dst.signals = src.time_col, src.event_col, src.signals.copy()
        self.invalidate()
        self.status.setText("Mapping applied / 已应用列映射" + (" · skipped / 跳过: " + ", ".join(missing) if missing else ""))

    def remove_file_at(self,index):
        if self.project_busy():return
        self.file_list.setCurrentRow(index)
        self.remove_file()

    def remove_file(self):
        if self.current_source():
            self.sources.pop(self.current_index)
            if not self.sources:
                self._analysis_selection = None
                self.preview_signals = {}
            self.invalidate()
            self.refresh_files(self.current_index)

    def time_unit_changed(self):
        self.invalidate()
        self.populate_events()
        self.draw_raw()

    def code_changed(self):
        self.invalidate()
        self.populate_events()
        self.draw_raw()

    def populate_events(self):
        was_loading = self.loading
        self.loading = True
        self.event_table.clear()
        self.event_table.setRowCount(0)
        self.event_table.setColumnCount(0)
        src = self.current_source()
        self.event_cache = []
        if src:
            try:
                time, events = get_arrays(src, self.time_unit.currentText())
                self.event_cache = detect_events(time, events)
                codes = parse_codes(self.codes.text())
                transposed = self.mode.currentData() == "trials"
                if transposed:
                    self.event_table.setRowCount(3)
                    self.event_table.setColumnCount(len(self.event_cache))
                    self.event_table.setHorizontalHeaderLabels([f"M{i+1}" for i in range(len(self.event_cache))])
                    self.event_table.setVerticalHeaderLabels(
                        ["使用", "编码", "时间 (s)"] if self.lang == "zh" else ["Use", "Code", "Time (s)"])
                    self.event_table.horizontalHeader().setSectionResizeMode(W.QHeaderView.Interactive)
                    self.event_table.horizontalHeader().setMinimumSectionSize(30)
                    self.event_table.setSelectionBehavior(W.QAbstractItemView.SelectColumns)
                    for i in range(len(self.event_cache)):
                        self.event_table.horizontalHeaderItem(i).setToolTip(f"Marker {i+1}")
                else:
                    self.event_table.setColumnCount(4)
                    self.event_table.setRowCount(len(self.event_cache))
                    self.event_table.setHorizontalHeaderLabels(
                        ["使用", "编号", "编码", "时间 (s)"] if self.lang == "zh" else ["Use", "No.", "Code", "Time (s)"])
                    self.event_table.horizontalHeader().setSectionResizeMode(W.QHeaderView.Interactive)
                    self.event_table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
                candidates = [event["index"] for event in self.event_cache if codes is None or event["code"] in codes]
                selected = candidates if src.selected_events is None else [i for i in candidates if i in src.selected_events]
                if not transposed:
                    selected = selected[:1]
                for r, event in enumerate(self.event_cache):
                    item = W.QTableWidgetItem("")
                    item.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsUserCheckable | QtCore.Qt.ItemIsSelectable)
                    included = (src.selected_events is None or r in src.selected_events) if transposed else r in selected
                    item.setCheckState(QtCore.Qt.Checked if included else QtCore.Qt.Unchecked)
                    self.event_table.setItem(0, r, item) if transposed else self.event_table.setItem(r, 0, item)
                    match = codes is None or event["code"] in codes
                    values = [f"{event['code']} · {event['label']}" if event.get("label") else str(event["code"]), f"{event['time']:.3f}"]
                    if not transposed:
                        values.insert(0, str(r + 1))
                    for c, value in enumerate(values, 1):
                        cell = W.QTableWidgetItem(value)
                        cell.setToolTip(value)
                        self.event_table.setItem(c, r, cell) if transposed else self.event_table.setItem(r, c, cell)
            except Exception as exc:
                self.status.setText(str(exc))
        self.loading = was_loading
        self.select_all_markers.setVisible(self.mode.currentData() == "trials");self.select_code_button.setVisible(self.mode.currentData() == "trials")
        self.sync_marker_text()

    def sync_marker_text(self):
        source = self.current_source()
        if source is None:
            self.marker_edit.clear()
            return
        selected = list(range(len(self.event_cache))) if source.selected_events is None else source.selected_events
        if self.mode.currentData() == "files":
            codes = parse_codes(self.codes.text())
            selected = [i for i in selected if codes is None or self.event_cache[i]["code"] in codes][:1]
        runs = []
        for value in sorted(set(selected)):
            number = value + 1
            if runs and number == runs[-1][-1] + 1:
                runs[-1].append(number)
            else:
                runs.append([number])
        self.marker_edit.setText(",".join(str(run[0]) if len(run) == 1 else f"{run[0]}-{run[-1]}" for run in runs))

    def apply_marker_text(self):
        source = self.current_source()
        if source is None:
            return
        try:
            selected = parse_marker_selection(self.marker_edit.text(), len(self.event_cache))
            if self.mode.currentData() == "files" and len(selected) > 1:
                raise ValueError(self.t("one_marker_per_file"))
        except ValueError as exc:
            self.message(str(exc))
            return
        self.set_marker_selection(selected)

    def set_marker_selection(self, selected):
        source = self.current_source()
        if source is None:
            return
        source.selected_events = selected
        self.loading = True
        checked = set(range(len(self.event_cache))) if selected is None else set(selected)
        for i in range(len(self.event_cache)):
            self.event_checkbox(i).setCheckState(QtCore.Qt.Checked if i in checked else QtCore.Qt.Unchecked)
        self.loading = False
        self.invalidate()
        self.sync_marker_text()
        self.redraw_raw_preserving_view()

    def event_checkbox(self, event_index):
        return self.event_table.item(0, event_index) if self.mode.currentData() == "trials" else self.event_table.item(event_index, 0)

    def redraw_raw_preserving_view(self):
        src = self.current_source()
        if src and getattr(self, "_raw_source_path", None) == src.path and self.raw_fig.axes:
            for ax in self.raw_fig.axes:
                limits = (ax.get_xlim(), ax.get_ylim())
                codes = parse_codes(self.codes.text())
                chosen = [e for e in self.event_cache if (codes is None or e["code"] in codes)
                          and (src.selected_events is None or e["index"] in src.selected_events)]
                if self.mode.currentData() == "files":
                    chosen = chosen[:1]
                selected_ids = {e["index"] for e in chosen}
                for line in ax.lines:
                    gid = line.get_gid()
                    if gid and gid.startswith("event-"):
                        selected = int(gid[6:]) in selected_ids
                        line.set_color("#c74b50" if selected else "#c0c4c4")
                        line.set_alpha(.85 if selected else .35)
                        if hasattr(line,'_fiber_original_width'):line._fiber_original_width=1. if selected else .7
                        line.set_linewidth(1. if selected else .7)
                        apply_width(line,"event")
                self.update_baseline_spans(ax, self._raw_start_time, self.event_cache, chosen)
                ax.set_xlim(limits[0])
                ax.set_ylim(limits[1])
            self.raw_canvas.draw_idle()
        else:
            self.draw_raw()

    def update_baseline_spans(self, ax, start_time, detected, chosen):
        for patch in list(ax.patches):
            patch.remove()
        if not chosen or not (self.input_kind.currentData() == "raw" or self.calc_z.isChecked()):
            return
        factor = TIME_FACTORS[self.display_unit.currentText()]
        codes = parse_codes(self.codes.text())
        first_matching = chosen[0] if self.mode.currentData() == "files" else next((e for e in detected if codes is None or e["code"] in codes), None)
        anchors = chosen if (self.baseline_mode.currentData() == "trial" or self.mode.currentData() == "files") else ([first_matching] if first_matching else [])
        for e in anchors[:100]:
            if self.baseline_mode.currentData() == "pre_first":
                start, end = start_time, first_matching["time"]
            else:
                start, end = e["time"] + self.bstart.value(), e["time"] + self.bend.value()
            ax.axvspan(start / factor, end / factor, color="#9cae9c", alpha=.13)

    def event_checked(self, item=None):
        if self.loading:
            return
        src = self.current_source()
        if src:
            if self.mode.currentData() == "files" and item is not None and item.column() == 0 and item.checkState() == QtCore.Qt.Checked:
                self.set_marker_selection([item.row()])
                return
            src.selected_events = [r for r in range(len(self.event_cache))
                                   if self.event_checkbox(r).checkState() == QtCore.Qt.Checked]
            self.invalidate()
            self.redraw_raw_preserving_view()
            self.sync_marker_text()

    def select_event_codes(self):
        source=self.current_source()
        if source is None or self.mode.currentData()!='trials':return
        dialog=W.QDialog(self);dialog.setWindowTitle(self.t('select_code'));dialog.resize(560,400)
        layout=W.QVBoxLayout(dialog)
        all_codes=W.QCheckBox(self.t('all'));all_codes.setTristate(True);layout.addWidget(all_codes)
        choices=W.QListWidget();choices.setWordWrap(True);choices.setTextElideMode(QtCore.Qt.ElideNone);layout.addWidget(choices)
        codes=list(dict.fromkeys(e['code'] for e in self.event_cache))
        selected=set(e['index'] for e in self.event_cache) if source.selected_events is None else set(source.selected_events)
        for code in codes:
            labels=list(dict.fromkeys(str(e.get('label','')).strip() for e in self.event_cache if e['code']==code and str(e.get('label','')).strip()))
            text=str(code)+(' · '+' / '.join(labels) if labels else '')
            item=W.QListWidgetItem(text);item.setToolTip(text);item.setData(QtCore.Qt.UserRole,code)
            matching=[e['index'] for e in self.event_cache if e['code']==code]
            item.setCheckState(QtCore.Qt.Checked if all(i in selected for i in matching) else QtCore.Qt.Unchecked)
            choices.addItem(item)
        def sync(*_):
            count=sum(choices.item(i).checkState()==QtCore.Qt.Checked for i in range(choices.count()))
            all_codes.blockSignals(True);all_codes.setCheckState(QtCore.Qt.Checked if count==choices.count() and count else QtCore.Qt.PartiallyChecked if count else QtCore.Qt.Unchecked);all_codes.blockSignals(False)
        def toggle(state):
            choices.blockSignals(True)
            for i in range(choices.count()):choices.item(i).setCheckState(QtCore.Qt.Unchecked if state==QtCore.Qt.Unchecked else QtCore.Qt.Checked)
            choices.blockSignals(False);sync()
        all_codes.stateChanged.connect(toggle);choices.itemChanged.connect(sync);sync()
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel);layout.addWidget(buttons)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
        if dialog.exec_()==W.QDialog.Accepted:
            wanted={choices.item(i).data(QtCore.Qt.UserRole) for i in range(choices.count()) if choices.item(i).checkState()==QtCore.Qt.Checked}
            self.set_marker_selection([e['index'] for e in self.event_cache if e['code'] in wanted])

    def select_events(self, which):
        src = self.current_source()
        if not src:
            return
        try:
            codes = parse_codes(self.codes.text())
            matching = [e["index"] for e in self.event_cache if codes is None or e["code"] in codes]
            self.set_marker_selection(None if which == "all" else ([] if which == "none" else matching[:1]))
        except Exception as exc:
            self.message(str(exc))

    def draw_raw(self, highlight=None):
        if getattr(self,"_restoring_project",False):return
        src = self.current_source()
        if not src:
            self.placeholder(self.raw_fig, "empty")
            return
        try:
            time, events = get_arrays(src, self.time_unit.currentText())
            factor = TIME_FACTORS[self.display_unit.currentText()]
            self.raw_fig.clear()
            self._raw_source_path = src.path
            self._raw_start_time = float(time[0])
            shown_signals = self.preview_signals.get(src.path, self.preview_columns(src))
            shown_signals = [c for c in shown_signals if c in self.preview_columns(src)]
            self.raw_canvas.setMinimumHeight(max(150,len(shown_signals)*max(230,round(self.plot_font_size*23))))
            codes = parse_codes(self.codes.text());detected = detect_events(time, events)
            chosen = [e for e in detected if (codes is None or e['code'] in codes) and (src.selected_events is None or e['index'] in src.selected_events)]
            if self.mode.currentData()=='files':chosen=chosen[:1]
            chosen_ids={e['index'] for e in chosen};axes=[]
            for i,signal in enumerate(shown_signals or [None]):
                ax=self.raw_fig.add_subplot(max(1,len(shown_signals)),1,i+1,sharex=axes[0] if axes else None);axes.append(ax)
                if signal is not None:
                    values=pd.to_numeric(src.frame[signal],errors='coerce').to_numpy(float)
                    tx,y=reduce_trace(time,values)
                    from .core import preview_color
                    plot_trace(ax,tx/factor,y,lw=.85,label=signal,color=preview_color(src.frame,signal))
                    ax._channel_key=signal
                ax._event_records=detected
                for event in detected[:500]:
                    selected=event['index'] in chosen_ids
                    line=ax.axvline(event['time']/factor,color='#c74b50' if selected else '#c0c4c4',alpha=.85 if selected else .35,lw=1. if selected else .7)
                    line.set_gid(f"event-{event['index']}")
                    apply_width(line,"event")
                    if len(detected)<=35:
                        label_artist=ax.text(event['time']/factor,.985,f"{event['index']+1}:{event.get('label',event['code'])}",transform=ax.get_xaxis_transform(),ha='center',va='top',fontsize=8,color='#8c8075',clip_on=True,in_layout=False)
                        label_artist._event_row=event['index']
                self.update_baseline_spans(ax,float(time[0]),detected,chosen)
                if highlight is not None:
                    target=highlight/factor;span=max((self.wend.value()-self.wstart.value())/factor,10/factor)
                    ax.set_xlim(target-span*.35,target+span*.65);ax.axvline(target,color='#ce4c60',lw=1.6)
                ax.set_title(signal or src.animal,loc='left',fontsize=10,color='#25374a',pad=22)
                ax.set_xlabel(f'Time ({self.display_unit.currentText()})')
                metric='Z-score' if signal and signal.endswith(' | zscore') else r'$\Delta R/R_0$' if signal and signal.endswith(' | dR_R0') else r'$\Delta F/F_0$' if signal and signal.endswith(' | dF_F0') else ('输入信号' if self.lang=='zh' else 'Input signal')
                ax.set_ylabel(metric);style_axis(ax);ax.tick_params(axis='x',labelbottom=True)
            self.raw_fig.set_layout_engine('constrained');apply_plot_font(self.raw_fig,self.plot_font_size)
            apply_time_display(axes,self.display_unit.currentText(),factor)
            self.raw_canvas.cursors.set_context('raw:'+src.path+'|'+self.time_unit.currentText(),factor,self.display_unit.currentText(),shown_signals or ['raw'])
            self.raw_canvas.draw_idle()
        except Exception as exc:
            self.raw_fig.clear()
            ax = self.raw_fig.add_subplot(111)
            ax.text(.03, .5, str(exc), transform=ax.transAxes, wrap=True, color="#ae5060")
            ax.set_axis_off()
            self.raw_canvas.draw_idle()

    def locate_event(self, row, column=0):
        index = column if self.mode.currentData() == "trials" else row
        if index < len(self.event_cache):
            self.tabs.setCurrentWidget(self.pages["raw_tab"])
            if self.mode.currentData() == "files" and column != 0:
                self.set_marker_selection([index])

    def raw_click(self, event):
        if event.button!=1 or self.raw_canvas.widgetlock.locked():return
        if event.inaxes is None or event.xdata is None or not self.event_cache:
            return
        if self.raw_canvas.toolbar.mode:
            return
        factor = TIME_FACTORS[self.display_unit.currentText()]
        closest = min(self.event_cache, key=lambda e: abs(e["time"] / factor - event.xdata))
        ax = event.inaxes
        tolerance = (ax.get_xlim()[1] - ax.get_xlim()[0]) * .012
        if abs(closest["time"] / factor - event.xdata) < tolerance:
            row = closest["index"]
            item = self.event_checkbox(row)
            item.setCheckState(QtCore.Qt.Unchecked if item.checkState() == QtCore.Qt.Checked else QtCore.Qt.Checked)
            self.event_table.selectColumn(row) if self.mode.currentData() == "trials" else self.event_table.selectRow(row)

    def heat_click(self, event):
        if event.button!=1 or self.heat_canvas.widgetlock.locked():return
        if not self.result or event.ydata is None or event.inaxes is None:
            return
        c = self.result.channels.get(getattr(event.inaxes, "_channel_key", ""))
        if not c:
            return
        row = int(np.floor(event.ydata + .5)) - 1
        if not 0 <= row < len(c.metadata):
            return
        meta = c.metadata[row]
        for i, src in enumerate(self.sources):
            if src.path == meta["file"]:
                self.file_list.setCurrentRow(i)
                if self.mode.currentData() == "trials":
                    self.event_table.selectColumn(meta["event_number"] - 1)
                else:
                    self.event_table.selectRow(meta["event_number"] - 1)
                self.tabs.setCurrentWidget(self.pages["raw_tab"])
                self.redraw_raw_preserving_view()
                break

    def draw_all(self, *_):
        if getattr(self,"_restoring_project",False):return
        self.draw_raw()
        self.draw_results()

    def limits(self):
        if self.auto_color.isChecked():
            return None
        if self.color_min.value() >= self.color_max.value():
            raise ValueError("Heatmap minimum must be less than maximum / 热图最小值须小于最大值")
        return (self.color_min.value(), self.color_max.value())

    def capture_result_styles(self):
        from matplotlib.colors import to_hex,to_rgba
        figure=getattr(self,'mean_fig',None)
        if figure is None:return
        for ax in figure.axes:
            key=getattr(ax,'_channel_key',None)
            if key is None:continue
            style=dict(self._result_styles.get(key,{}))
            for artist,prefix in [(line,'mean') for line in ax.lines if line.get_gid()=='alignment-mean']+[(band,'sem') for band in ax.collections if band.get_gid()=='alignment-sem' and len(band.get_facecolor())]:
                color=to_hex(artist.get_color() if prefix=='mean' else artist.get_facecolor()[0])
                alpha=to_rgba(artist.get_color(),artist.get_alpha())[3] if prefix=='mean' else float(artist.get_facecolor()[0][3])
                baseline=getattr(artist,'_fiber_style_baseline',None)
                if baseline is None or color!=to_hex(baseline[0]) or abs(alpha-baseline[1])>1e-8:
                    style[prefix+'_color']=color;style[prefix+'_alpha']=alpha
            if style:self._result_styles[key]=style

    def clear_result_choices(self):
        for checkbox in self.result_checks.values():
            self.result_choices.removeWidget(checkbox);checkbox.hide();checkbox.deleteLater()
        self.result_checks={}
        self.result_choices_widget.sync_height();self.view_strip.sync_height()

    def heat_csv_tables(self):
        if not getattr(self,'result',None):return {}
        from .plots import heat_row_labels
        unit=self.export_unit.currentText();factor={'ms':.001,'s':1.,'min':60.,'h':3600.}[unit]
        tables={}
        for key in self._result_order:
            if key not in self.result_checks or not self.result_checks[key].isChecked():continue
            channel=self.result.channels[key]
            frame=pd.DataFrame(channel.matrix,index=heat_row_labels(channel,self.lang,self.result.settings.mode),columns=channel.time/factor)
            frame.index.name=f'Trial / animal; Time ({unit})';tables[key]=frame
        return tables

    def mean_visibility_changed(self,*_):
        from .plots import mean_layer_visibility
        if not hasattr(self,'mean_canvas') or not hasattr(self,'show_sem'):return
        self.capture_result_styles()
        figures=[self.mean_fig]
        popup=getattr(self.mean_canvas,'plot_popup',None)
        if popup is not None:figures.extend(dialog.figure for dialog in popup.windows.values())
        for figure in figures:
            mean_layer_visibility(figure,self.individual.isChecked(),self.show_mean.isChecked(),self.show_sem.isChecked())
            figure.canvas.draw_idle()

    def draw_results(self, *_):
        if getattr(self,"_restoring_project",False):return
        self.capture_result_styles()
        self.update_enabled()
        if not self.result:
            self.mean_canvas.setMinimumHeight(150);self.heat_canvas.setMinimumHeight(150)
            self.placeholder(self.mean_fig, "no_result")
            self.placeholder(self.heat_fig, "no_result")
            return
        selected = {key: self.result.channels[key] for key in self._result_order
                    if key in self.result.channels and key in self.result_checks and self.result_checks[key].isChecked()}
        if not selected:
            self.mean_canvas.setMinimumHeight(150);self.heat_canvas.setMinimumHeight(150)
            self.placeholder(self.mean_fig, "select_results")
            self.placeholder(self.heat_fig, "select_results")
            return
        try:
            self.heat_canvas.setMinimumHeight(len(selected)*max(230,round(self.plot_font_size*23)))
            self.mean_canvas.setMinimumHeight(len(selected)*max(230,round(self.plot_font_size*23)))
            result_panels(selected, self.mean_fig, "mean", self.lang, self.display_unit.currentText(),
                          self.individual.isChecked(), self.plot_font_size,show_mean=self.show_mean.isChecked(),show_sem=self.show_sem.isChecked(),styles=self._result_styles,prepare_layers=True)
            self.mean_visibility_changed()
            result_panels(selected, self.heat_fig, "heat", self.lang, self.display_unit.currentText(),
                          self.individual.isChecked(), self.plot_font_size, self.palette.currentData(),
                          self.limits(), self.result.settings.mode)
            if self.auto_color.isChecked():
                from .color_limits import show_auto_limits
                show_auto_limits(self.color_min,self.color_max,(image for ax in self.heat_fig.axes for image in ax.images))
            factor=TIME_FACTORS[self.display_unit.currentText()]
            keys=list(selected)
            apply_time_display(self.mean_fig.axes,self.display_unit.currentText(),factor)
            apply_time_display(self.heat_fig.axes,self.display_unit.currentText(),factor)
            self.mean_canvas.cursors.set_context("mean",factor,self.display_unit.currentText(),keys)
            self.heat_canvas.cursors.set_context("heat",factor,self.display_unit.currentText(),keys)
            self.mean_canvas.draw_idle()
            self.heat_canvas.draw_idle()
        except Exception as exc:
            self.status.setText(str(exc))

    def run_analysis(self,*_,analysis_mode=None):
        if self.aligned_workspace.busy():
            self.message("Finish aligned analyses first / 请先结束对齐后分析");return
        if self.worker and self.worker.isRunning():
            return
        self.mapping_changed()
        self.sync_processed_metrics(refresh=False)
        from .pretreat_export import inspect_processed
        missing=[self.source_label(source) for source in self.sources if source.included and (info:=inspect_processed(source.frame)) and not info['groups'].get(self.input_kind.currentData())]
        if missing:
            self.message('所选输入类型在以下文件中不存在，请更换类型或取消勾选这些文件 / Selected input type is missing: '+', '.join(missing));return
        effective_mode=analysis_mode or self.mode.currentData()
        if effective_mode == "files" and self.current_source() is not None:
            self.sync_analysis_signals(self.current_source().signals.copy())
        settings = self.settings()
        settings.mode=effective_mode
        self.sidebar.setEnabled(False)
        self.file_menu_button.setEnabled(False)
        self.events_box.setEnabled(False)
        self.language.setEnabled(False)
        self.raw_canvas.setEnabled(False)
        self.status.setText(self.t("busy"))
        self.worker = Worker(self.sources, settings)
        self.worker.progress.connect(lambda i, n, name: self.status.setText(f"{self.t('busy')} {i+1}/{n} · {name}"))
        self.worker.success.connect(self.analysis_done)
        self.worker.failed.connect(self.analysis_failed)
        self.worker.finished.connect(self.worker_finished)
        self.worker.start()

    def worker_finished(self):
        self.sidebar.setEnabled(True)
        self.file_menu_button.setEnabled(True)
        self.events_box.setEnabled(True)
        self.language.setEnabled(True)
        self.raw_canvas.setEnabled(True)
        self.update_enabled()

    def analysis_done(self, result):
        self._analysis_mode=result.settings.mode
        self.result = result
        self.aligned_workspace.load_result(result)
        self.clear_result_choices()
        self.result_checks = {}
        if self._result_selection and not set(self._result_selection).intersection(result.channels):
            self._result_selection = None
        self._result_order = [key for key in self._result_order if key in result.channels]
        self._result_order += [key for key in result.channels if key not in self._result_order]
        for key in self._result_order:
            channel = result.channels[key]
            metric = "ΔF/F₀" if channel.metric == "dff" else "Band power" if channel.metric=="power" else "z-score"
            checkbox = DraggableChannel(key, f"{channel.display_name} · {metric}", self.result_choices_widget)
            checkbox.setChecked(self._result_selection is None or key in self._result_selection)
            self.result_checks[key] = checkbox
            self.result_choices.addWidget(checkbox)
            checkbox.toggled.connect(self.result_selection_changed)
        self.sync_result_all()
        self.result_choices_widget.sync_height();self.view_strip.sync_height()
        self.export_btn.setEnabled(True)
        total = "; ".join(f"{k}: {len(v.labels)}" for k, v in result.channels.items())
        self._log_result = result
        self.log.add('alignment','alignment',dict(files=[item.get('path','') for item in result.sources],channels=list(result.channels),parameters=asdict(result.settings),result={key:len(channel.labels) for key,channel in result.channels.items()},warnings=result.warnings))
        self.render_analysis_log(result)
        self.status.setText(f"{self.t('done')} · {total} · {len(result.warnings)} {self.t('warning_count')}")
        self.draw_results()
        self.tabs.setCurrentWidget(self.pages["mean_tab"])

    def render_analysis_log(self, result):
        self.log.retranslate()
        total = "; ".join(f"{k}: {len(v.labels)}" for k, v in result.channels.items())
        self.log.setPlainText(f"{self.t('done')}\n{total}\n\n" +
                              json.dumps(asdict(result.settings), ensure_ascii=False, indent=2) + "\n\n" +
                              ("\n".join(result.warnings) or self.t("no_warnings")))

    def result_order_changed(self, order):
        self._result_order = order
        self.draw_results()

    def sync_result_all(self):
        self.result_all.blockSignals(True)
        self.result_all.setText('全部通道' if self.lang=='zh' else 'All channels')
        self.result_all.setChecked(bool(self.result_checks) and all(b.isChecked() for b in self.result_checks.values()))
        self.result_all.setEnabled(bool(self.result_checks));self.result_all.blockSignals(False)

    def select_all_result_channels(self,checked):
        for box in self.result_checks.values():
            box.blockSignals(True);box.setChecked(checked);box.blockSignals(False)
        self.result_selection_changed()

    def result_selection_changed(self, *_):
        self.sync_result_all()
        self._result_selection = [key for key, checkbox in self.result_checks.items() if checkbox.isChecked()]
        self.draw_results()

    def analysis_failed(self, message):
        self._log_result = None
        self.log.add("alignment","alignment",dict(error=message),"failed")
        self.log.setPlainText(message)
        self.status.setText(self.t("error"))
        self.message(message)

    def export(self):
        self.capture_result_styles()
        if not self.result:
            return
        image_formats = [fmt for fmt, widget in (("png", self.png), ("svg", self.svg), ("pdf", self.pdf))
                         if self.export_images.isChecked() and widget.isChecked()]
        if not self.export_csv.isChecked() and not image_formats and not self.export_records.isChecked():
            self.message(self.t("no_export_selected"))
            return
        from .export_folder import choose_export_folder
        folder=choose_export_folder(self,lambda zh,en:zh if self.lang=='zh' else en,'FiberStudio_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
        if folder is None:return
        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        self.root.setEnabled(False)
        try:
            limits = self.limits()
            stems = export_analysis(self.result, folder, save_csv=self.export_csv.isChecked(), save_records=self.export_records.isChecked(), time_unit=self.export_unit.currentText())
            formats = image_formats
            for (key, c), stem in zip(self.result.channels.items(), stems):
                if not formats:
                    continue
                self.status.setText(f"Export / 导出 · {key}")
                W.QApplication.processEvents()
                for kind, fig in (("mean", mean_figure(c, lang=self.lang, unit=self.export_unit.currentText(), individuals=self.individual.isChecked(), font_size=self.plot_font_size,show_mean=self.show_mean.isChecked(),show_sem=self.show_sem.isChecked(),**self._result_styles.get(key,{}))),
                                  ("heatmap", heat_figure(c, lang=self.lang, unit=self.export_unit.currentText(), cmap=self.palette.currentData(), limits=limits, font_size=self.plot_font_size, row_mode=self.result.settings.mode))):
                    for fmt in formats:
                        fig.savefig(folder / f"{stem}_{kind}.{fmt}", dpi=300, facecolor="white")
                    fig.clear()
            if self.export_records.isChecked():
                (folder / "view.json").write_text(json.dumps(self.view_settings(include_workspace=False), ensure_ascii=False, indent=2), encoding="utf-8")
            self.status.setText(f"{self.t('saved')}: {folder}")
            W.QMessageBox.information(self, self.t("saved"), str(folder))
        except Exception as exc:
            self.message(f"{exc}\nPartial output / 部分结果可能已写入: {folder}")
        finally:
            self.root.setEnabled(True)
            self.update_enabled()
            W.QApplication.restoreOverrideCursor()

    def view_settings(self, include_workspace=True,commit=True):
        self.capture_result_styles()
        view = dict(activity_log=self.log.snapshot(),language=self.lang, display_unit=self.display_unit.currentText(),
                    individuals=self.individual.isChecked(),show_mean=self.show_mean.isChecked(),show_sem=self.show_sem.isChecked(),mean_styles=self._result_styles.copy(),mean_styles_version=2, palette=self.palette.currentData(),
                    auto_color=self.auto_color.isChecked(), color_min=self.color_min.value(), color_max=self.color_max.value(),
                    formats=[f for f, w in (("png", self.png), ("svg", self.svg), ("pdf", self.pdf)) if w.isChecked()],
                    export_csv=self.export_csv.isChecked(), export_images=self.export_images.isChecked(),
                    export_records=self.export_records.isChecked(), preview_channels=self.preview_signals,
                    result_channels=self._result_selection, result_order=self._result_order, export_time_unit=self.export_unit.currentText(),
                    cursor_views={name:canvas.cursors.snapshot() for name,canvas in (("raw",self.raw_canvas),("mean",self.mean_canvas),("heat",self.heat_canvas))},
                    ui_font_size=self.ui_font_size, plot_font_size=self.plot_font_size, layout=self.layout_settings())
        if include_workspace:view["spectra"]=[self.bench.spectrum.snapshot(),self.pretreat_workspace.bench.spectrum.snapshot()]
        if include_workspace:view["aligned_analysis"]=self.aligned_workspace.snapshot()
        if include_workspace:view["pretreat"]=self.pretreat_workspace.snapshot(commit=commit)
        return view

    def project_fingerprint(self,state=None):
        state=state or self.session_snapshot(commit=False)
        ignored={'layout','current','file_expanded','left_fractions','panel_fractions','fractions','selection_expanded'}
        def clean(value):
            if isinstance(value,dict):return {key:clean(item) for key,item in value.items() if key not in ignored}
            if isinstance(value,list):return [clean(item) for item in value]
            return value
        payload=clean({key:state.get(key) for key in ('settings','sources','view')})
        return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,allow_nan=True).encode('utf-8')).hexdigest()

    def empty_project(self):
        return not (self.sources or self.pretreat_workspace.records or self.result is not None or self.aligned_workspace.records or self.project_busy())

    def confirm_close_project(self):
        if self._restarting:return True
        if self.empty_project():return True
        if any(flag in sys.argv for flag in ('--self-check','--workflow-check','--layout-check','--update-check','--pretreat-check','--smoke-test')):return True
        try:
            self.mapping_changed();state=self.session_snapshot()
            if self.project_fingerprint(state)==self._saved_fingerprint:return True
        except Exception as error:
            self.message(str(error));return False
        answer=W.QMessageBox.question(self,self.t('unsaved_project'),self.t('save_before_close'),W.QMessageBox.Save|W.QMessageBox.Discard|W.QMessageBox.Cancel,W.QMessageBox.Save)
        if answer==W.QMessageBox.Save:return self.save_project(close_after=True)
        return answer==W.QMessageBox.Discard

    def save_project_as(self,*_):return self.save_project(save_as=True)

    def save_project(self,*_,save_as=False,close_after=False):
        if self.project_busy():return False
        self.mapping_changed()
        path=self.project_path
        if save_as or not path:path,_=W.QFileDialog.getSaveFileName(self,self.t('project_save_as') if save_as else self.t('project_save'),path or f'fiber_project_{self.project_number}.json','Project (*.json)')
        if not path:
            return False
        try:
            if self.large_project():
                from .result_cache import defer_results
                from .project_io import write_project
                with defer_results():project=self.session_snapshot()
                project['project_path']=str(Path(path).resolve())
                def saved(fingerprint):
                    self._saved_fingerprint=fingerprint;self.project_path=project['project_path'];self.remember_project(self.project_path);self.update_project_title()
                    self.status.setText(self.t('saved')+': '+self.project_path)
                    if close_after:QtCore.QTimer.singleShot(0,self.close)
                self.start_project_io(lambda worker:write_project(path,project,self.project_fingerprint,worker),saved)
                return not close_after
            project = self.session_snapshot();project['project_path']=str(Path(path).resolve())
            fingerprint=self.project_fingerprint(project);project['saved_fingerprint']=fingerprint
            atomic_json(Path(path),project)
            self._saved_fingerprint=fingerprint
            self.project_path=project['project_path'];self.remember_project(self.project_path);self.update_project_title()
            self.status.setText(self.t("saved") + ": " + path + " · " + self.t("project_note"))
            return True
        except Exception as exc:
            self.message(str(exc))
            return False

    def large_project(self):
        size=0;seen=set()
        for record in self.pretreat_workspace.records:
            for key in ('frame','result','base_result','bleach_result','motion_result'):
                frame=record.get(key)
                if frame is not None and id(frame) not in seen:size+=frame.shape[0]*frame.shape[1]*8;seen.add(id(frame))
        size+=sum(source.frame.memory_usage(deep=True).sum() for source in self.sources)
        if self.result is not None:size+=sum(c.matrix.nbytes for c in self.result.channels.values())
        return size>8*1024*1024

    def start_project_io(self,task,success):
        from .project_io import ProjectIO
        self._project_io_active=True;self.root.setEnabled(False)
        dialog=W.QProgressDialog('Opening / saving project · 正在读写项目','Cancel / 取消',0,0,self)
        dialog.setWindowTitle('Fiber Studio');dialog.setMinimumDuration(0);dialog.setAutoClose(False)
        worker=ProjectIO(task);self._project_io_worker=worker;self._project_io_dialog=dialog
        dialog.canceled.connect(worker.requestInterruption)
        worker.progress.connect(dialog.setLabelText);worker.progress.connect(self.status.setText)
        def completed(value,error):
            worker.wait(1000);self._project_io_active=False
            try:
                if error:
                    self.status.setText(error)
                    if 'Cancelled' not in error:self.message(error)
                else:success(value)
            except Exception as exc:self.message(str(exc))
            finally:
                dialog.close();self.root.setEnabled(True)
                worker.done.disconnect();self._project_io_worker=None
                worker.deleteLater();dialog.deleteLater()
        worker.done.connect(completed);dialog.show();worker.start()

    def recent_store(self):return self.preference_path.parent/'recent-projects.json'

    def remember_project(self,path):
        from .recent_projects import remember_project
        remember_project(self.recent_store(),path)

    def populate_recent_projects(self):
        from .recent_projects import recent_paths
        self.recent_menu.clear()
        paths=recent_paths(self.recent_store())
        if not paths:self.recent_menu.addAction('暂无最近项目' if self.lang=='zh' else 'No recent projects').setEnabled(False)
        for path in paths:
            action=self.recent_menu.addAction(Path(path).stem)
            action.setToolTip(path);action.setStatusTip(path);action.setData(path)
            action.setEnabled(Path(path).is_file())
            action.triggered.connect(lambda checked=False,p=path:self.load_project(p))

    def load_project(self,path=None,*,_reuse_window=False):
        if _reuse_window and self.project_busy():return
        if isinstance(path,bool):path=None
        if not path:path, _ = W.QFileDialog.getOpenFileName(self, self.t("project_load"), "", "Project (*.json)")
        if not path:
            return
        if not _reuse_window and not self.empty_project():
            # Preserve nonempty projects, including unsaved work, in their window.
            target=self.new_project()
            if target is not None:target.load_project(path,_reuse_window=True)
            return
        try:
            with Path(path).open('r',encoding='utf-8') as header_file:
                checkpoint_file='fiberstudio-checkpoint' in header_file.read(256)
            if checkpoint_file or Path(path).stat().st_size>4*1024*1024:
                from .project_io import read_project
                def loaded(value):
                    project,prepared=value;self.restore_project(project,prepared=prepared)
                    self.project_path=str(Path(path).resolve());self.remember_project(self.project_path);self.update_project_title();self.mark_loaded_project_clean()
                    self.status.setText(('Project opened: ' if self.lang=='en' else '已打开项目：')+self.project_path)
                self.start_project_io(lambda worker:read_project(path,worker),loaded);return
            from .checkpoint_store import read_project_json
            self.restore_project(read_project_json(path))
            self.project_path=str(Path(path).resolve());self.remember_project(self.project_path);self.update_project_title()
            self.mark_loaded_project_clean()
        except Exception as exc:
            self.message(str(exc))

    def restore_project(self,project,prepared=None):
        self._restoring_project=True;self.root.setUpdatesEnabled(False)
        try:self._restore_project(project,prepared)
        finally:self._restoring_project=False;self.loading=False;self.root.setUpdatesEnabled(True)
        self.draw_all()
        if self.mode.currentData()=='pretreat':self.pretreat_workspace.draw()

    def _restore_project(self, project,prepared=None):
        if project.get("format") != "fiberstudio-project" or project.get("version") != 1:
            raise ValueError("Not a supported Fiber Studio project / 项目格式不受支持")
        # Load into temporary objects first, so failure leaves the current workspace intact.
        if prepared is not None:sources=prepared['sources']
        else:
            sources = []
            for entry in project["sources"]:
                from .project_io import source_from_entry
                sources.append(source_from_entry(entry))
        s = Settings(**project["settings"])
        if s.mode not in ('trials','files','pretreat'):raise ValueError('Unknown project mode / 未知项目模式')
        self.project_id=project.get('project_id',self.project_id);self.project_path=project.get('project_path',self.project_path)
        if project.get('saved_fingerprint'):self._saved_fingerprint=project['saved_fingerprint']
        self._analysis_mode=project.get('analysis_mode')
        if self._analysis_mode not in ('trials','files'):self._analysis_mode=s.mode if sources and s.mode in ('trials','files') else None
        self.invalidate()
        self.loading = True
        self.sources = sources
        self._analysis_selection = list(dict.fromkeys(c for source in sources for c in source.signals)) if s.mode == "files" else None
        for widget, value in ((self.mode, s.mode), (self.input_kind, s.input_kind),
                              (self.baseline_mode, s.baseline_mode), (self.coverage, s.coverage)):
            widget.setCurrentIndex(widget.findData(value))
        self.time_unit.setCurrentText(s.time_unit)
        self.codes.setText(s.event_codes)
        for widget, value in ((self.bstart, s.baseline_start), (self.bend, s.baseline_end),
                              (self.wstart, s.window_start), (self.wend, s.window_end), (self.step, s.step)):
            widget.setValue(value)
        self.calc_z.setChecked(s.calculate_z)
        self.trial_batch.setChecked(s.trial_batch)
        view = project.get("view", {})
        self.log.restore(view.get("activity_log",{}))
        self.preview_signals = view.get("preview_channels", {})
        if view.get("pretreat"):
            self.pretreat_workspace.restore(view["pretreat"],prepared=prepared["records"] if prepared is not None else None)
        self.aligned_workspace.restore(view.get("aligned_analysis",{}))
        for b,state in zip((self.bench,self.pretreat_workspace.bench),view.get("spectra",[{},{}])):b.spectrum.restore(state)
        self._result_selection = view.get("result_channels")
        self._result_order = list(dict.fromkeys(view.get("result_order", [])))
        for name,canvas in (("raw",self.raw_canvas),("mean",self.mean_canvas),("heat",self.heat_canvas)):
            canvas.cursors.restore(view.get("cursor_views",{}).get(name,{}))
        self.export_unit.setCurrentText(view.get("export_time_unit", "s"))
        self.display_unit.setCurrentText(view.get("display_unit", "s"))
        self.palette.setCurrentIndex(max(0, self.palette.findData(view.get("palette", "slate"))))
        self.individual.setChecked(view.get("individuals", True))
        self._result_styles={key:dict(style) for key,style in view.get('mean_styles',{}).items()}
        if view.get('mean_styles_version',0)<2:
            # Legacy snapshots captured the generic default blue as though manually set.
            for style in self._result_styles.values():
                for field in ('mean_color','sem_color'):
                    if str(style.get(field,'')).lower()=='#405f80':style.pop(field,None)
        self.show_mean.setChecked(view.get('show_mean',True));self.show_sem.setChecked(view.get('show_sem',True))
        self.auto_color.setChecked(view.get("auto_color", True))
        self.color_min.setValue(view.get("color_min", -.1))
        self.color_max.setValue(view.get("color_max", .1))
        for fmt, w in (("png", self.png), ("svg", self.svg), ("pdf", self.pdf)):
            w.setChecked(fmt in view.get("formats", ["png"]))
        self.export_csv.setChecked(view.get("export_csv", True))
        self.export_images.setChecked(view.get("export_images", True))
        self.export_records.setChecked(view.get("export_records", False))
        self.language.setCurrentIndex(self.language.findData(view.get("language", "zh")))
        self.apply_fonts(view.get("ui_font_size", self.ui_font_size), view.get("plot_font_size", self.plot_font_size))
        self.loading = False
        self.refresh_files()
        self.side_tabs.setCurrentIndex(1)
        self.update_enabled()
        self.restore_layout(view.get("layout", {}))
        QtCore.QTimer.singleShot(0, self.refresh_display_geometry)
        self.update_project_title()
        from .result_cache import analysis_unpack
        cached=prepared["analysis"] if prepared is not None else analysis_unpack(project.get("computed_alignment"))
        if cached is not None:
            self.analysis_done(cached)
            self.log.restore(view.get("activity_log",{}))
        self.file_menu_button.setEnabled(True)

    def load_demo(self):
        if self.mode.currentData() == "pretreat":
            self.pretreat_workspace.load_demo()
            return
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "demo"
        if not base.exists():
            self.message("Demo folder not found / 未找到示例数据")
            return
        kind = self.mode.currentData()
        filename = "single_project.json" if kind == "trials" else "multi_project.json"
        try:
            project = json.loads((base / filename).read_text(encoding="utf-8"))
            for entry in project["sources"]:
                entry["path"] = str(base / Path(entry["path"]).name)
            self.restore_project(project)
            self.status.setText("Synthetic demonstration data / 人工生成的演示数据")
            self.run_analysis()
        except Exception as exc:
            self.message(str(exc))

    def message(self, text):
        box = W.QMessageBox(self)
        box.setWindowTitle(self.t("error"))
        box.setIcon(W.QMessageBox.Warning)
        box.setText(str(text)[:1400])
        if len(str(text)) > 1400:
            box.setDetailedText(str(text))
        box.exec_()

    def show_help(self):
        from .help_ui import show_readme
        show_readme(self)

    def closeEvent(self, event):
        if self.project_busy():
            event.ignore()
            self.status.setText("Please wait for analysis / 请等待分析结束后关闭")
        else:
            if not self.confirm_close_project():event.ignore();return
            # Join completed native threads before Qt / Python tears down their wrappers.
            for worker in (getattr(self,"_project_io_worker",None),self.worker,self.update_worker,self.pretreat_workspace.worker,self.pretreat_workspace.statistics.worker,self.pretreat_workspace.research.worker,self.pretreat_workspace.research.kinetic.worker,self.aligned_workspace.statistics.worker,self.aligned_workspace.research.worker,self.aligned_workspace.research.kinetic.worker):
                if worker is not None:worker.wait(1000)
            try:
                self.save_preferences()
            except OSError:
                pass
            if hasattr(self, "tray_icon"):
                self.tray_icon.hide()
            self._project_closed=True
            application=W.QApplication.instance()
            application._fiber_project_windows=[project for project in getattr(application,'_fiber_project_windows',[]) if project is not self]
            event.accept()

    def mark_loaded_project_clean(self):
        if self._project_closed:return
        if self.project_busy():QtCore.QTimer.singleShot(100,self.mark_loaded_project_clean);return
        self._saved_fingerprint=self.project_fingerprint()


def main():
    configure_taskbar_identity()
    # Preserve fractional Windows scaling rather than rounding 150% to an integer factor.
    W.QApplication.setHighDpiScaleFactorRoundingPolicy(QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    W.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    W.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)
    app = W.QApplication(sys.argv)
    app.setApplicationName("Fiber Studio")
    app.setOrganizationName("FiberStudio")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(application_icon())
    app.setStyle("Fusion")
    app._selection_wheel_guard = SelectionWheelGuard(app)
    app.installEventFilter(app._selection_wheel_guard)
    # Windows offscreen sessions may have no enumerated fonts. Load system fonts explicitly.
    if not QtGui.QFontDatabase().families():
        for filename in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "segoeuib.ttf"):
            path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / filename
            if path.exists():
                QtGui.QFontDatabase.addApplicationFont(str(path))
    app.setFont(QtGui.QFont("Microsoft YaHei", 9))
    test_flags = ("--self-check", "--layout-check", "--workflow-check", "--update-check", "--pretreat-check", "--smoke-test")
    from .diagnostics import install_exception_logging
    diagnostic_folder=Path(os.environ.get('FIBERSTUDIO_PROFILE_DIR') or QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.AppConfigLocation))
    install_exception_logging(app,diagnostic_folder,interactive=not any(flag in sys.argv for flag in test_flags))
    if "--apply-portable-update" in sys.argv:
        index = sys.argv.index("--apply-portable-update")
        plan_path = Path(sys.argv[index + 1])
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        target = Path(plan["target"]).resolve()
        try:
            config = json.loads((Path(sys._MEIPASS) / "assets" / "update_sources.json").read_text(encoding="utf-8"))
            if target != Path(config["portable_path"]).resolve():
                raise ValueError("Portable target does not match configured installation")
            if Path(plan["source"]).resolve() != Path(sys.executable).resolve().parent:
                raise ValueError("Portable helper source mismatch")
            if file_sha256(sys.executable) != plan["exe_sha256"]:
                raise ValueError("Portable helper checksum mismatch")
            wait_for_parent_exit(plan["parent_pid"])
            replace_portable_install(plan["source"], target, plan["version"])
            started = QtCore.QProcess.startDetached(str(target / "FiberStudio.exe"),
                      ["--restore-session", plan["session"]], str(target))
            if not (started[0] if isinstance(started, tuple) else started):
                raise OSError("Could not launch updated portable installation")
            return 0
        except Exception as exc:
            atomic_json(plan_path.with_name("portable-update-error.json"), dict(error=str(exc), plan=plan))
            W.QMessageBox.warning(None, "Fiber Studio", "Update failed / 更新失败\n" + str(exc))
            # An unchanged or fully updated fixed entry remains launchable after a failure.
            if (target / "FiberStudio.exe").is_file():
                QtCore.QProcess.startDetached(str(target / "FiberStudio.exe"), ["--restore-session", plan["session"]], str(target))
            return 1
    if getattr(sys, "frozen", False) and "--restore-session" in sys.argv and not any(flag in sys.argv for flag in test_flags):
        try:
            config = json.loads((Path(sys._MEIPASS) / "assets" / "update_sources.json").read_text(encoding="utf-8"))
            if config.get("portable_path"):
                session = Path(sys.argv[sys.argv.index("--restore-session") + 1])
                plan_path = session.parent / "portable-migration-plan.json"
                plan = portable_migration_plan(Path(sys.executable).parent, config["portable_path"], __version__, session, plan_path)
                if plan:
                    started = QtCore.QProcess.startDetached(sys.executable,
                              ["--apply-portable-update", str(plan_path)], str(Path(sys.executable).parent))
                    if started[0] if isinstance(started, tuple) else started:
                        return 0
                    raise OSError("Could not start fixed-directory migration")
        except Exception as exc:
            W.QMessageBox.warning(None, "Fiber Studio", "Fixed entry update / 固定入口更新\n" + str(exc))
    if getattr(sys, "frozen", False) and not any(flag in sys.argv for flag in test_flags):
        custom_profile = os.environ.get("FIBERSTUDIO_PROFILE_DIR")
        profile = Path(custom_profile) if custom_profile else Path(QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.AppConfigLocation))
        installations = profile / "installed-versions" if custom_profile else Path(QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.AppLocalDataLocation)) / "installed-versions"
        latest = installed_redirect(__version__, profile / "current-install.json", installations)
        if latest and Path(latest).resolve() != Path(sys.executable).resolve():
            started = QtCore.QProcess.startDetached(latest, sys.argv[1:], str(Path(latest).parent))
            if (started[0] if isinstance(started, tuple) else started):
                return 0
    window = Window()
    if any(flag in sys.argv for flag in ("--self-check", "--layout-check", "--workflow-check", "--update-check", "--pretreat-check")):
        from .selfcheck import run_check
        flag = next(flag for flag in ("--self-check", "--layout-check", "--workflow-check", "--update-check", "--pretreat-check") if flag in sys.argv)
        index = sys.argv.index(flag)
        if index + 1 >= len(sys.argv):
            raise ValueError("--self-check requires an output directory")
        try:
            if flag == "--pretreat-check":
                from .pretreatcheck import run_pretreat_check
                run_pretreat_check(window, Path(sys.argv[index + 1]))
            elif flag == "--update-check":
                from .updatecheck import run_update_check
                run_update_check(window, Path(sys.argv[index + 1]))
            elif flag == "--workflow-check":
                from .workflowcheck import run_workflow_check
                run_workflow_check(window, Path(sys.argv[index + 1]))
            elif flag == "--layout-check":
                from .layoutcheck import run_layout_check
                run_layout_check(window, Path(sys.argv[index + 1]))
            else:
                run_check(window, Path(sys.argv[index + 1]))
        except Exception:
            target = Path(sys.argv[index + 1])
            target.mkdir(parents=True, exist_ok=True)
            (target / "selfcheck-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            window.close()
            return 1
        window.close()
        W.QApplication.processEvents()
        window.deleteLater()
        W.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        W.QApplication.processEvents()
        return 0
    if "--smoke-test" in sys.argv:
        window.close()
        return 0
    window.show()
    restore_ok = True
    if "--restore-session" in sys.argv:
        index = sys.argv.index("--restore-session")
        try:
            snapshot = json.loads(Path(sys.argv[index + 1]).read_text(encoding="utf-8"))
            window.restore_restart_session(snapshot)
        except Exception as exc:
            restore_ok = False
            window.message(str(exc))
    if getattr(sys, "frozen", False) and restore_ok:
        adopt_install(sys.executable, __version__, window.preference_path.parent / "current-install.json", window.installation_directory())
    return app.exec_()

