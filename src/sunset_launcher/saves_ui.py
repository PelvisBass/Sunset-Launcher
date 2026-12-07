"""The Saves page: every installed layer's game saves, with backups, copies between layers, zips and shared saves."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QMessageBox, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import saves
from .backend import Library
from .catalog import Project

KEY = Qt.ItemDataRole.UserRole


def _label(value: str, style: str = "", *, wrap: bool = False) -> QLabel:
    widget = QLabel(value)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    return widget


def _button(value: str, *, quiet: bool = False, primary: bool = False) -> QPushButton:
    widget = QPushButton(value)
    widget.setProperty("quiet", quiet)
    if primary:
        widget.setObjectName("primary")
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def page_heading(title: str, *actions: QWidget) -> QWidget:
    """A page's title, with its page-wide actions on the right, the same height on every page."""
    row = QWidget()
    row.setFixedHeight(36)
    line = QHBoxLayout(row)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(8)
    line.addWidget(_label(title, "sectionTitle"), 1)
    for action in actions:
        line.addWidget(action)
    return row


def size_text(size: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024
    return ""


def when_text(seconds: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(seconds))


class ShareDialog(QDialog):
    """Pick the layers that share a title's save, and the one whose save they start from."""

    def __init__(self, parent: QWidget, title: str, layers: list[tuple[Project, bool, bool]], shared: set[str]):
        super().__init__(parent)
        self.setWindowTitle(f"Share save {title}")
        layout = QVBoxLayout(self)
        layout.addWidget(_label(
            "The layers picked here share this title's save. Before one of them launches, the launcher brings in the "
            "save from the layer played since. Each layer keeps its own game settings, and every save it replaces is "
            "backed up first.", "muted", wrap=True,
        ))
        self.boxes: dict[str, QCheckBox] = {}
        for project, has_save, _ in layers:
            box = QCheckBox(project.name + ("" if has_save else "  (no save yet)"))
            box.setChecked(project.key in shared or (not shared and has_save))
            box.toggled.connect(self._update)
            self.boxes[project.key] = box
            layout.addWidget(box)
        row = QHBoxLayout()
        row.addWidget(_label("Start from"))
        self.source = QComboBox()
        for project, has_save, newest in layers:
            if has_save:
                self.source.addItem(project.name, project.key)
                if newest:
                    self.source.setCurrentIndex(self.source.count() - 1)
        row.addWidget(self.source, 1)
        layout.addLayout(row)
        layout.addWidget(_label(
            "Its save is copied into every other layer picked. Pick the layer with the progress you want to keep.",
            "note", wrap=True,
        ))
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Share")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self._update()

    def picked(self) -> list[str]:
        return [key for key, box in self.boxes.items() if box.isChecked()]

    def _update(self):
        picked = self.picked()
        ready = len(picked) >= 2 and self.source.currentData() in picked
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(ready)


class SavesPage(QWidget):
    def __init__(self, library: Library, installed: Callable[[], tuple[Project, ...]], busy: Callable[[], bool],
                 log: Callable[[str], None]):
        super().__init__()
        self.library = library
        self.installed = installed
        self.busy = busy
        self.log = log
        self.setObjectName("savesPage")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 23, 24, 23)
        layout.setSpacing(12)
        refresh = _button("Refresh")
        refresh.setToolTip("Read every layer's saves again.")
        refresh.clicked.connect(self.refresh)
        layout.addWidget(page_heading("Saves", refresh))
        layout.addWidget(_label(
            "The game saves of every installed layer that keeps its own: back them up, restore them, copy one layer's "
            "save to another, or share a title's save between layers. Zips are the same as Darner's F1 EXPORT SAVE "
            "and IMPORT SAVE make and read. Each layer keeps its own game settings.", "muted", wrap=True,
        ))

        card = QFrame()
        card.setObjectName("card")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(15, 13, 15, 13)
        inner.setSpacing(10)
        self.tree = QTreeWidget()
        self.tree.setObjectName("saves")
        self.tree.setHeaderLabels(["Layer", "Title", "Last saved", "Size", "Shared"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, 5):
            self.tree.header().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        inner.addWidget(self.tree, 1)
        self.empty = _label("", "muted", wrap=True)
        inner.addWidget(self.empty)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.copy = _button("Copy to layer…", primary=True)
        self.copy.setToolTip("Put this save in another layer. The save there is backed up first.")
        self.copy.clicked.connect(self._copy)
        self.back_up = _button("Back up")
        self.back_up.setToolTip("Keep a copy of this save in the launcher's backups.")
        self.back_up.clicked.connect(self._back_up)
        self.restore = _button("Restore…")
        self.restore.setToolTip("Put a backup of this layer's save back. The save there now is backed up first.")
        self.restore.clicked.connect(self._restore)
        self.export = _button("Export…")
        self.export.setToolTip("Write this save into a zip, to keep or to share.")
        self.export.clicked.connect(self._export)
        self.import_ = _button("Import…")
        self.import_.setToolTip("Put a save from a zip in a layer, such as one Darner's F1 menu exported.")
        self.import_.clicked.connect(self._import)
        self.folder = _button("Open folder", quiet=True)
        self.folder.clicked.connect(self._open_folder)
        for widget in (self.copy, self.back_up, self.restore, self.export, self.import_):
            actions.addWidget(widget)
        actions.addStretch()
        actions.addWidget(self.folder)
        inner.addLayout(actions)
        layout.addWidget(card, 1)

        share = QFrame()
        share.setObjectName("card")
        share_layout = QHBoxLayout(share)
        share_layout.setContentsMargins(15, 13, 15, 13)
        text = QVBoxLayout()
        text.addWidget(_label("Shared saves", "rowTitle"))
        self.share_status = _label("", "muted", wrap=True)
        text.addWidget(self.share_status)
        share_layout.addLayout(text, 1)
        self.share = _button("Share between layers…")
        self.share.clicked.connect(self._share)
        self.unshare = _button("Stop sharing", quiet=True)
        self.unshare.clicked.connect(self._stop_sharing)
        share_layout.addWidget(self.unshare)
        share_layout.addWidget(self.share)
        layout.addWidget(share)
        layout.addWidget(_label(
            "Close the game before changing its saves: a running game writes over them. Darner, larp and their "
            "family can restart themselves, so a game may still run after its launch shows as ended.",
            "note", wrap=True,
        ))
        self.shares: dict[str, saves.Share] = {}
        self.refresh()

    # --- Listing ----------------------------------------------------------------------------------------------------

    def layers(self) -> list[tuple[Project, Path]]:
        """Installed layers whose save folder is known."""
        found = []
        for project in self.installed():
            data = self.library.save_data(project)
            if data is not None:
                found.append((project, data))
        return found

    def refresh(self):
        selected = self._selected()
        try:
            self.shares = saves.load_shares(self.library.shares_file())
        except saves.SaveError as error:
            self.shares = {}
            self.log(f"{error}\n")
        self.tree.clear()
        layers = self.layers()
        for project, data in layers:
            for found in saves.titles(data):
                share = self.shares.get(found.title)
                shared = ""
                if share and project.key in share.layers:
                    shared = "Conflict" if project.key in share.conflict else "Shared"
                item = QTreeWidgetItem([project.name, found.title, when_text(found.modified), size_text(found.size), shared])
                item.setData(0, KEY, (project.key, found.title))
                item.setToolTip(0, str(found.folder))
                self.tree.addTopLevelItem(item)
                if selected == (project.key, found.title):
                    self.tree.setCurrentItem(item)
        if not layers:
            self.empty.setText("No installed layer keeps saves the launcher knows of. The VIctory-based layers and "
                               "CNF's larp do.")
        elif not self.tree.topLevelItemCount():
            self.empty.setText("No saves yet. A layer makes its save the first time you play a title with it; "
                               "Import… puts one in from a zip.")
        else:
            self.empty.setText("")
        self.empty.setVisible(bool(self.empty.text()))
        self._update_buttons()

    def _selected(self) -> tuple[str, str] | None:
        item = self.tree.currentItem()
        return item.data(0, KEY) if item is not None and item.isSelected() else None

    def _project(self, key: str) -> Project | None:
        return next((project for project, _ in self.layers() if project.key == key), None)

    def _update_buttons(self):
        selected = self._selected()
        for widget in (self.copy, self.back_up, self.restore, self.export, self.folder):
            widget.setEnabled(selected is not None)
        self.import_.setEnabled(bool(self.layers()))
        title = selected[1] if selected else None
        share = self.shares.get(title) if title else None
        self.share.setEnabled(title is not None)
        self.unshare.setVisible(share is not None)
        if share is None:
            shared = [f"{name} ({len(item.layers)} layers)" for name, item in sorted(self.shares.items())]
            self.share_status.setText(
                ("Shared now: " + ", ".join(shared) + ". " if shared else "")
                + "Select a save to share its title between layers."
            )
        else:
            names = [project.name for project, _ in self.layers() if project.key in share.layers]
            text = f"{title} is shared by {', '.join(names) or 'layers no longer installed'}."
            if share.conflict:
                conflicted = [project.name for project, _ in self.layers() if project.key in share.conflict]
                text += (f" {' and '.join(conflicted)} were each played since they last shared it, so neither was "
                         "copied. Select Share between layers… and pick the one to keep.")
            self.share_status.setText(text)
        self.share.setText("Pick the save to keep…" if share is not None and share.conflict else "Share between layers…")

    # --- Actions ----------------------------------------------------------------------------------------------------

    def _ready(self) -> bool:
        if self.busy():
            QMessageBox.information(self, "Saves", "Wait for the running job to end, and close the game, first.")
            return False
        return True

    def _done(self, message: str):
        self.log(message + "\n")
        self.refresh()

    def _fail(self, error: Exception):
        QMessageBox.warning(self, "Saves", str(error))
        self.refresh()

    def _confirm(self, title: str, text: str) -> bool:
        return QMessageBox.question(self, title, text) == QMessageBox.StandardButton.Yes

    def _target(self, prompt: str, exclude: str = "", current: str = "") -> Project | None:
        choices = [project for project, _ in self.layers() if project.key != exclude]
        if not choices:
            QMessageBox.information(self, "Saves", "There is no other installed layer that keeps saves.")
            return None
        names = [project.name for project in choices]
        start = next((index for index, project in enumerate(choices) if project.key == current), 0)
        name, ok = QInputDialog.getItem(self, "Saves", prompt, names, start, False)
        return choices[names.index(name)] if ok else None

    def _copy(self):
        selected = self._selected()
        if selected is None or not self._ready():
            return
        source = self._project(selected[0])
        target = self._target(f"Copy {source.name}'s save {selected[1]} to:", exclude=source.key)
        if target is None:
            return
        title = selected[1]
        if not self._confirm("Copy save", f"Put {source.name}'s save {title} in {target.name}? The save {target.name} "
                                          "has for it now is backed up first, and it keeps its own game settings."):
            return
        try:
            files = saves.read_folder(self.library.save_data(source) / title)
            backup = saves.replace(self.library.save_data(target) / title, files,
                                   self.library.save_backups(target, title), f"before {source.name}'s save")
        except (OSError, saves.SaveError) as error:
            self._fail(error)
            return
        self._done(f"Copied {source.name}'s save {title} to {target.name}."
                   + (f" The one it replaced is in {backup}." if backup else ""))

    def _back_up(self):
        selected = self._selected()
        if selected is None:
            return
        project = self._project(selected[0])
        try:
            path = saves.back_up(self.library.save_data(project) / selected[1],
                                 self.library.save_backups(project, selected[1]), saves.MANUAL)
        except (OSError, saves.SaveError) as error:
            self._fail(error)
            return
        self._done(f"Backed up {project.name}'s save {selected[1]} to {path}.")

    def _restore(self):
        selected = self._selected()
        if selected is None or not self._ready():
            return
        project, title = self._project(selected[0]), selected[1]
        found = saves.backups(self.library.save_backups(project, title))
        if not found:
            QMessageBox.information(self, "Restore", f"There is no backup of {project.name}'s save {title} yet.")
            return
        names = [f"{when_text(item.created)}  ·  {item.reason}" for item in found]
        name, ok = QInputDialog.getItem(self, "Restore", f"Backup of {project.name}'s save {title} to put back:",
                                        names, 0, False)
        if not ok:
            return
        backup = found[names.index(name)]
        self._replace(project, title, backup.path, "before restore")

    def _export(self):
        selected = self._selected()
        if selected is None:
            return
        project, title = self._project(selected[0]), selected[1]
        default = Path.home() / f"{project.name} {title} {time.strftime('%Y-%m-%d')}.zip"
        path, _ = QFileDialog.getSaveFileName(self, "Export save", str(default), "Zip files (*.zip)")
        if not path:
            return
        try:
            saves.export(self.library.save_data(project) / title, Path(path))
        except (OSError, saves.SaveError) as error:
            self._fail(error)
            return
        self._done(f"Exported {project.name}'s save {title} to {path}.")

    def _import(self):
        if not self._ready():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Import save", str(Path.home()), "Zip files (*.zip)")
        if not path:
            return
        selected = self._selected()
        project = self._target("Put the save in:", current=selected[0] if selected else "")
        if project is None:
            return
        titles = sorted({found.title for _, data in self.layers() for found in saves.titles(data)}
                        | ({selected[1]} if selected else set()))
        if len(titles) == 1:
            title = titles[0]
        else:
            title, ok = QInputDialog.getItem(self, "Import save", "The title it is a save of (its title ID):",
                                             titles or [""], titles.index(selected[1]) if selected else 0, bool(not titles))
            if not ok or not saves.TITLE.fullmatch(title.strip()):
                return
            title = title.strip().upper()
        self._replace(project, title, Path(path), "before import")

    def _replace(self, project: Project, title: str, zip_path: Path, reason: str):
        try:
            files = saves.read_zip(zip_path, title)
        except saves.SaveError as error:
            self._fail(error)
            return
        if not self._confirm("Replace save", f"Put the save from {zip_path.name} in {project.name} for {title}? The "
                                             "save there now is backed up first."):
            return
        try:
            backup = saves.replace(self.library.save_data(project) / title, files,
                                   self.library.save_backups(project, title), reason)
        except (OSError, saves.SaveError) as error:
            self._fail(error)
            return
        self._done(f"Put the save from {zip_path} in {project.name} for {title}."
                   + (f" The one it replaced is in {backup}." if backup else ""))

    def _share(self):
        selected = self._selected()
        if selected is None or not self._ready():
            return
        title = selected[1]
        layers = self.layers()
        found = {project.key: saves.titles(data) for project, data in layers}
        times = {key: next((item.modified for item in items if item.title == title), None) for key, items in found.items()}
        newest = max((key for key in times if times[key] is not None), key=lambda key: times[key], default="")
        share = self.shares.get(title)
        dialog = ShareDialog(
            self, title,
            [(project, times[project.key] is not None, project.key == (selected[0] if share is None else newest))
             for project, _ in layers],
            set(share.layers) if share else set(),
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        picked = [project for project, _ in layers if project.key in dialog.picked()]
        source = next(project for project in picked if project.key == dialog.source.currentData())
        others = ", ".join(project.name for project in picked if project is not source)
        if not self._confirm("Share save", f"Copy {source.name}'s save {title} into {others}, and keep them shared? "
                                           "The saves there now are backed up first."):
            return
        try:
            self.library.share_saves(title, picked, source)
        except (OSError, saves.SaveError) as error:
            self._fail(error)
            return
        self._done(f"Sharing save {title} between {source.name} and {others}, starting from {source.name}'s.")

    def _stop_sharing(self):
        selected = self._selected()
        if selected is None:
            return
        try:
            self.library.stop_sharing(selected[1])
        except (OSError, saves.SaveError) as error:
            self._fail(error)
            return
        self._done(f"Stopped sharing save {selected[1]}. Each layer keeps the save it has.")

    def _open_folder(self):
        selected = self._selected()
        if selected is None:
            return
        project = self._project(selected[0])
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.library.save_data(project) / selected[1])))
