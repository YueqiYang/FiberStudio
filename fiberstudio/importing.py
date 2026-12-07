from pathlib import Path
import os
import json

from PyQt5 import QtCore, QtWidgets as W
from .display import WrappingLabel

from .i18n import tr


def is_event_sidecar(path):
    """Recognize our exported event attachments without excluding raw event files."""
    path=Path(path)
    suffix='_events.csv'
    if not path.name.lower().endswith(suffix):return False
    manifest=path.with_name(path.name[:-len(suffix)]+'_pretreat.manifest.json')
    try:
        metadata=json.loads(manifest.read_text(encoding='utf-8'))
        return metadata.get('format')=='fiberstudio-processed' and 'event_overrides' in metadata
    except (OSError,ValueError):return False


def find_matching_files(folder, contains="", extensions=(".csv", ".txt", ".xlsx"), recursive=True, excludes=""):
    if not str(folder).strip():
        raise ValueError("Select an existing folder / 请选择有效文件夹")
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("Select an existing folder / 请选择有效文件夹")
    allowed = {"." + str(ext).lower().lstrip(".") for ext in extensions} & {".csv", ".txt", ".xlsx"}
    if not allowed:
        raise ValueError("Select at least one file type / 请至少选择一种文件类型")
    words = [word.strip().casefold() for word in contains.replace("，", ",").split(",") if word.strip()]
    excluded = [word.strip().casefold() for word in excludes.replace("，", ",").split(",") if word.strip()]
    found = []
    for directory, subdirs, files in os.walk(root, followlinks=False):
        subdirs[:] = [name for name in subdirs if not (Path(directory) / name).is_symlink()
                      and not (hasattr(Path(directory) / name, "is_junction") and (Path(directory) / name).is_junction())]
        for name in files:
            path = Path(directory) / name
            lowered = name.casefold()
            if path.suffix.lower() in allowed and all(word in lowered for word in words) and not any(word in lowered for word in excluded) and not is_event_sidecar(path):
                found.append(str(path.resolve()))
        if not recursive:
            break
    return sorted(found, key=str.casefold)


class FolderImportDialog(W.QDialog):
    def __init__(self, parent, lang="zh", initial=""):
        super().__init__(parent)
        self.lang = lang
        self.paths = []
        self.setWindowTitle(self.t("add_folder"))
        self.resize(720, 520)
        outer = W.QVBoxLayout(self)
        form = W.QFormLayout()
        folder_row = W.QHBoxLayout()
        self.folder = W.QLineEdit(initial)
        browse = W.QPushButton(self.t("browse"))
        browse.clicked.connect(self.browse)
        folder_row.addWidget(self.folder, 1)
        folder_row.addWidget(browse)
        form.addRow(self.t("folder_path"), folder_row)
        self.contains = W.QLineEdit()
        self.contains.setPlaceholderText(self.t("contains_hint"))
        self.excludes = W.QLineEdit()
        form.addRow(self.t("name_contains"), self.contains)
        form.addRow(self.t("name_excludes"), self.excludes)
        types = W.QHBoxLayout()
        self.extensions = {}
        for extension in (".csv", ".txt", ".xlsx"):
            checkbox = W.QCheckBox(extension.upper())
            checkbox.setChecked(True)
            types.addWidget(checkbox)
            self.extensions[extension] = checkbox
        types.addStretch()
        form.addRow(self.t("file_types"), types)
        self.recursive = W.QCheckBox(self.t("subfolders"))
        self.recursive.setChecked(True)
        form.addRow(self.recursive)
        outer.addLayout(form)
        refresh = W.QPushButton(self.t("preview_matches"))
        refresh.clicked.connect(self.refresh)
        outer.addWidget(refresh)
        self.summary = W.QLabel(self.t("folder_preview_note"))
        self.summary.setWordWrap(True)
        outer.addWidget(self.summary)
        self.list = W.QListWidget()
        outer.addWidget(self.list, 1)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.Ok | W.QDialogButtonBox.Cancel)
        self.import_button = buttons.button(W.QDialogButtonBox.Ok)
        self.import_button.setText(self.t("import_checked"))
        self.import_button.setEnabled(False)
        buttons.button(W.QDialogButtonBox.Cancel).setText(self.t("cancel"))
        buttons.accepted.connect(self.accept_selection)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        for edit in (self.folder, self.contains, self.excludes):
            edit.textChanged.connect(self.mark_dirty)
            edit.returnPressed.connect(self.refresh)
        self.recursive.toggled.connect(self.mark_dirty)
        for checkbox in self.extensions.values():
            checkbox.toggled.connect(self.mark_dirty)

    def t(self, key):
        return tr(key, self.lang)

    def mark_dirty(self, *_):
        self.import_button.setEnabled(False)
        self.summary.setText(self.t("folder_preview_note"))

    def browse(self):
        folder = W.QFileDialog.getExistingDirectory(self, self.t("folder_path"), self.folder.text())
        if folder:
            self.folder.setText(folder)
            self.refresh()

    def refresh(self):
        self.list.clear()
        self.import_button.setEnabled(False)
        W.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            matches = find_matching_files(self.folder.text(), self.contains.text(),
                [ext for ext, cb in self.extensions.items() if cb.isChecked()],
                self.recursive.isChecked(), self.excludes.text())
            root = Path(self.folder.text()).resolve()
            for path in matches:
                item = W.QListWidgetItem(str(Path(path).relative_to(root)))
                item.setData(QtCore.Qt.UserRole, path)
                item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
                item.setCheckState(QtCore.Qt.Checked)
                item.setToolTip(path)
                self.list.addItem(item)
            self.summary.setText(f"{len(matches)} " + self.t("matching_files") + " · " + self.t("folder_validation_note"))
            self.import_button.setEnabled(bool(matches))
        except Exception as exc:
            self.summary.setText(str(exc))
        finally:
            W.QApplication.restoreOverrideCursor()

    def accept_selection(self):
        self.paths = [self.list.item(i).data(QtCore.Qt.UserRole) for i in range(self.list.count())
                      if self.list.item(i).checkState() == QtCore.Qt.Checked]
        if self.paths:
            self.accept()
