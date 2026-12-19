"""Desktop views and background job coordination."""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import sys
import threading
from contextlib import nullcontext
from dataclasses import replace
from os.path import expanduser, isdir, isfile
from pathlib import Path

from PySide6.QtCore import QDateTime, QLocale, QMimeData, QPoint, QRectF, QSettings, QSize, QThread, QTimer, Qt, QUrl, QObject, Signal, Slot
from PySide6.QtGui import QColor, QCloseEvent, QDesktopServices, QDrag, QIcon, QLinearGradient, QPainter, QPainterPath, QPixmap, QShowEvent, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLayout,
    QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
    QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from . import RELEASES_URL, __version__, centered, custom, winsetup
from .backend import (
    Cancelled, Library, OperationError, Runner, SetupRequired, WarmupProgress, host_environment,
    parse_launch_options, parse_warmup_progress, recipe_for,
)
from .catalog import CENTERED, CUSTOM_PROJECTS, PROJECTS, Project, Recipe, all_projects, frame_rate_start, launch_settings
from .saves_ui import SavesPage, page_heading
from .detect import base_project, custom_key, detect
from .logs import open_run_log, prune_run_logs
from .proton import (
    ProtonInstall, custom_proton, discover_proton, hdr_proton, prepared_wine_prefix, proton_supported, supports_wayland,
)
from .sysinfo import available_memory, gpu_vendor, process_tree_memory
from .warmup import WarmupTracker, format_bytes, format_duration

LIBRARY_PAGE, INSTALL_PAGE, CUSTOM_PAGE, WARMUP_PAGE, SAVES_PAGE, ACTIVITY_PAGE = range(6)
WARMUP_JOBS = (0, 2, 4, 8, 16)


def available_projects() -> tuple[Project, ...]:
    """Projects with a recipe for this operating system, or every project where none has one. Custom layers count
    whether or not their recipe is finished: they are the user's to fix."""
    projects = all_projects()
    return tuple(project for project in projects if project.custom or recipe_for(project) is not None) or projects


def _version(tag: str) -> tuple[int, ...] | None:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", tag)
    return tuple(map(int, match.groups())) if match else None


def latest_release(ls_remote_output: str) -> str | None:
    """Return the newest vX.Y.Z tag from git ls-remote output when it is newer than this launcher."""
    tags = [line.rpartition("refs/tags/")[2] for line in ls_remote_output.splitlines() if "refs/tags/" in line]
    versions = [(version, tag) for tag in tags if (version := _version(tag)) is not None]
    if not versions:
        return None
    version, tag = max(versions)
    return tag if version > _version(__version__) else None


def fetch_latest_release() -> str | None:
    env = {**host_environment(), "GIT_TERMINAL_PROMPT": "0"}
    git = shutil.which("git", path=env.get("PATH"))
    if git is None:
        return None
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        result = subprocess.run(
            [git, "ls-remote", "--tags", "--refs", f"{RELEASES_URL}.git", "v*"],
            env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20, **options,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return latest_release(result.stdout) if result.returncode == 0 else None


def _name_list(names, last: str = "and") -> str:
    """Names joined as a sentence lists them: "A, B and C"."""
    names = list(names)
    return f"{', '.join(names[:-1])} {last} {names[-1]}" if len(names) > 1 else "".join(names)


# The warm-up page's note when no installed layer has a warm-up, from the layers that have one here.
WARMUP_HINT = "Install " + _name_list(
    (project.name for project in PROJECTS if recipe_for(project) is not None and recipe_for(project).warmup),
    "or",
) + " to warm up shaders."


def label(value: str, style: str = "", *, wrap: bool = False) -> QLabel:
    widget = QLabel(value)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    return widget


def button(value: str, *, quiet: bool = False, primary: bool = False) -> QPushButton:
    widget = QPushButton(value)
    widget.setProperty("quiet", quiet)
    if primary:
        widget.setObjectName("primary")
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def rule() -> QFrame:
    line = QFrame()
    line.setProperty("rule", True)
    line.setFixedHeight(1)
    return line


def open_url(url: QUrl) -> bool:
    if getattr(sys, "frozen", False) and sys.platform == "linux":
        env = host_environment()
        if opener := shutil.which("xdg-open", path=env.get("PATH")):
            target = url.toLocalFile() if url.isLocalFile() else url.toString()
            try:
                subprocess.Popen(
                    [opener, target], env=env, start_new_session=True, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            except OSError:
                return False
            return True
    return QDesktopServices.openUrl(url)


def sun_logo() -> QPixmap:
    pixmap = QPixmap(80, 80)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    edge = QRectF(4, 4, 72, 72)
    circle = QPainterPath()
    circle.addEllipse(edge)
    painter.setClipPath(circle)
    gradient = QLinearGradient(20, 80, 56, 0)
    gradient.setColorAt(0, QColor("#c26cce"))
    gradient.setColorAt(0.5, QColor("#fa9ebd"))
    gradient.setColorAt(1, QColor("#ffc08a"))
    painter.fillRect(edge, gradient)
    for y, height in ((42, 3), (51, 4), (61, 5), (71, 6)):
        painter.fillRect(0, y, 80, height, QColor("#281b32"))
    painter.end()
    return pixmap


class Hero(QWidget):
    def __init__(self):
        super().__init__()
        self.art = QPixmap(str(Path(__file__).parent / "assets" / "harbor.jpg"))
        self.setFixedHeight(195)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(27, 14, 22, 22)
        layout.setSpacing(2)
        layout.addStretch()
        layout.addWidget(label("XBOX SERIES COMPATIBILITY", "eyebrow"))
        layout.addWidget(label("Build library", "heroTitle"))
        layout.addWidget(label("Build, update and launch your Xbox translation layers.", "heroText"))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        target = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        corners = QPainterPath()
        corners.addRoundedRect(target, 15, 15)
        painter.setClipPath(corners)
        painter.fillRect(target, QColor("#40253c"))
        if not self.art.isNull():
            scale = max(target.width() / self.art.width(), target.height() / self.art.height())
            source_width, source_height = target.width() / scale, target.height() / scale
            source = QRectF(
                (self.art.width() - source_width) / 2,
                (self.art.height() - source_height) * 0.63,
                source_width, source_height,
            )
            painter.drawPixmap(target, self.art, source)
        shade = QLinearGradient(target.topLeft(), target.topRight())
        shade.setColorAt(0, QColor(19, 12, 25, 215))
        shade.setColorAt(0.53, QColor(19, 12, 25, 105))
        shade.setColorAt(1, QColor(19, 12, 25, 14))
        painter.fillRect(target, shade)
        painter.setClipping(False)
        painter.setPen(QColor("#664159"))
        painter.drawPath(corners)


def initials_badge(project: Project) -> QLabel:
    initials = label(project.name[0].upper())
    initials.setAlignment(Qt.AlignmentFlag.AlignCenter)
    initials.setFixedSize(39, 39)
    initials.setStyleSheet(
        f"background: {QColor(53, 36, 61).name()}; color: {QColor(project.accent).name()}; border-radius: 9px;"
        "font-size: 19px; font-weight: 800;"
    )
    return initials


CONSOLE_LABELS = {"auto": "Automatic", "series-x": "Series X", "series-s": "Series S"}
# The Play section's names, in a column of their own.
FIELD_LABEL_WIDTH = 104
# Two options show as buttons when both labels fit a button this long; longer ones get a list.
SEGMENT_LABEL_LIMIT = 14


def section(title: str) -> QLabel:
    heading = label(title.upper(), "section")
    heading.setContentsMargins(0, 6, 0, 0)
    return heading


class ElidedLabel(QLabel):
    """A one-line label that shortens its text with an ellipsis instead of widening its column."""

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, event):
        painter = QPainter(self)
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.contentsRect().width())
        self.style().drawItemText(
            painter, self.contentsRect(), int(self.alignment()), self.palette(), self.isEnabled(), text,
            self.foregroundRole(),
        )


class SegmentedControl(QWidget):
    """A row of exclusive buttons with the small part of QComboBox's interface the window uses."""

    activated = Signal(int)

    def __init__(self):
        super().__init__()
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.idClicked.connect(self.activated.emit)
        self._data: list[object] = []
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def addItem(self, text: str, data: object = None):
        segment = QPushButton(text)
        segment.setCheckable(True)
        segment.setProperty("segment", True)
        segment.setCursor(Qt.CursorShape.PointingHandCursor)
        self._group.addButton(segment, len(self._data))
        self._layout.addWidget(segment)
        self._data.append(data)
        self._shape()
        if len(self._data) == 1:
            segment.setChecked(True)
        # Segments added after the panel was laid out must apply their stylesheet size first,
        # and the panel must hear about it, or it keeps the shorter unstyled height.
        segment.ensurePolished()
        self.updateGeometry()

    def _shape(self):
        buttons = self._group.buttons()
        for index, segment in enumerate(buttons):
            position = "only" if len(buttons) == 1 else "first" if index == 0 else "last" if index == len(buttons) - 1 else "middle"
            segment.setProperty("position", position)
            segment.style().unpolish(segment)
            segment.style().polish(segment)

    def clear(self):
        for segment in self._group.buttons():
            self._group.removeButton(segment)
            # Take it out now: deleteLater alone would leave it in the row until the event loop runs.
            self._layout.removeWidget(segment)
            segment.setParent(None)
            segment.deleteLater()
        self._data.clear()
        self.updateGeometry()

    def count(self) -> int:
        return len(self._data)

    def currentIndex(self) -> int:
        return self._group.checkedId()

    def currentData(self):
        index = self.currentIndex()
        return self._data[index] if 0 <= index < len(self._data) else None

    def findData(self, data) -> int:
        return self._data.index(data) if data in self._data else -1

    def setCurrentIndex(self, index: int):
        segment = self._group.button(index)
        if segment is not None:
            segment.setChecked(True)


class NavButton(QPushButton):
    """A sidebar tab with a count or progress badge on the right."""

    def __init__(self, title: str):
        super().__init__()
        self.setCheckable(True)
        self.setProperty("nav", True)
        # A click does not take focus, so the focus outline only marks keyboard use, not the last page clicked.
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(title)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(13, 0, 11, 0)
        self.title = label(title, "navTitle")
        self.badge = label("", "navBadge")
        layout.addWidget(self.title, 1)
        layout.addWidget(self.badge)
        for child in (self.title, self.badge):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.toggled.connect(self._restyle)
        self._restyle(False)

    def _restyle(self, checked: bool):
        self.title.setStyleSheet(f"color: {'#ffb6d2' if checked else '#d1c0d9'}; font-weight: 650;")

    def set_badge(self, text: str):
        self.badge.setText(text)
        self.setAccessibleDescription(text)


class InstallCard(QFrame):
    def __init__(self, project: Project, runtime: str):
        super().__init__()
        self.project = project
        self.setObjectName("installCard")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 13, 14, 13)
        layout.setSpacing(13)
        layout.addWidget(initials_badge(project), alignment=Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        heading = QHBoxLayout()
        heading.setSpacing(9)
        heading.addWidget(label(project.name, "rowTitle"))
        heading.addWidget(label(runtime, "rowDetail"), 1, Qt.AlignmentFlag.AlignBottom)
        self.status = label("", "status")
        heading.addWidget(self.status)
        text.addLayout(heading)
        text.addWidget(label(project.description, "muted", wrap=True))
        actions = QHBoxLayout()
        actions.setSpacing(4)
        self.install = button("Install", primary=True)
        self.requirements = button("Requirements", quiet=True)
        self.repository = button("Repository ↗", quiet=True)
        actions.addWidget(self.install)
        actions.addWidget(self.requirements)
        actions.addWidget(self.repository)
        actions.addStretch()
        text.addSpacing(6)
        text.addLayout(actions)
        layout.addLayout(text, 1)


class BuildToolsCard(QFrame):
    """Windows only: the tools every layer build needs, and one button that installs the missing ones."""

    TOOLS = (("git", "Git"), ("msvc", "Visual Studio C++ Build Tools"), ("rust", "Rust"))

    def __init__(self):
        super().__init__()
        self.setObjectName("installCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 13, 14, 13)
        layout.setSpacing(6)
        heading = QHBoxLayout()
        heading.addWidget(label("Build tools", "rowTitle"))
        heading.addStretch()
        self.status = label("", "status")
        heading.addWidget(self.status)
        layout.addLayout(heading)
        layout.addWidget(label(
            "Layers are built from source with Git, Rust and the Visual Studio C++ Build Tools. "
            "Sunset Launcher can install whichever are missing.",
            "muted", wrap=True,
        ))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(3)
        self.marks: dict[str, QLabel] = {}
        for row, (key, name) in enumerate(self.TOOLS):
            grid.addWidget(label(name, "rowDetail"), row, 0)
            self.marks[key] = label("", "rowDetail")
            grid.addWidget(self.marks[key], row, 1)
        grid.setColumnStretch(2, 1)
        layout.addSpacing(2)
        layout.addLayout(grid)
        actions = QHBoxLayout()
        actions.setSpacing(4)
        self.install = button("Install missing tools", primary=True)
        self.recheck = button("Check again", quiet=True)
        actions.addWidget(self.install)
        actions.addWidget(self.recheck)
        actions.addStretch()
        layout.addSpacing(6)
        layout.addLayout(actions)

    def update_tools(self, tools: tuple[winsetup.BuildTool, ...], winget_available: bool):
        found = {tool.key: tool for tool in tools}
        for key, mark in self.marks.items():
            tool = found.get(key)
            mark.setText("✓ Installed" if tool is not None and tool.found else tool.detail if tool else "")
        needed = winsetup.missing(tools)
        self.status.setText("Ready" if not needed else f"{len(needed)} missing")
        self.install.setVisible(bool(needed))
        self.install.setText("Install missing tools" if winget_available else "Open download pages")
        self.install.setToolTip(
            "Install them with winget. Windows asks for administrator permission." if winget_available
            else "winget is not available, so open each tool's download page instead."
        )


class ProjectRow(QPushButton):
    def __init__(self, project: Project):
        super().__init__()
        self.project = project
        self.drag_start: QPoint | None = None
        self.setProperty("projectRow", True)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(72)
        self.setAccessibleName(project.name)
        self.setToolTip("Drag to reorder")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(11)

        layout.addWidget(initials_badge(project))
        titles = QVBoxLayout()
        titles.setSpacing(1)
        titles.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        titles.addWidget(label(project.name, "rowTitle"))
        self.runtime = label("", "rowDetail")
        titles.addWidget(self.runtime)
        layout.addLayout(titles, 1)
        self.status = label("", "status")
        self.status.setWordWrap(True)
        self.status.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.status)
        layout.addWidget(label("⠿", "dragGrip"), alignment=Qt.AlignmentFlag.AlignVCenter)
        for child in self.findChildren(QLabel):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_start = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        start = self.drag_start
        if start is not None and event.buttons() & Qt.MouseButton.LeftButton and (
            event.position().toPoint() - start
        ).manhattanLength() >= QApplication.startDragDistance():
            self.drag_start = None
            self.setDown(False)
            drag = QDrag(self)
            mime = QMimeData()
            mime.setData("application/x-sunset-project", self.project.key.encode())
            drag.setMimeData(mime)
            drag.setPixmap(self.grab())
            drag.setHotSpot(start)
            drag.exec(Qt.DropAction.MoveAction)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.drag_start = None
        super().mouseReleaseEvent(event)

    def update_status(self, status: str, runtime: str, update_detail: str = ""):
        self.runtime.setText(runtime)
        self.status.setText(status)
        self.setToolTip(f"{update_detail}\nDrag to reorder" if update_detail else "Drag to reorder")
        color = {
            "Ready": "#9ce1ce", "Failed": "#ffafa8", "Building": "#ffb895",
            "Updating": "#ffb895", "Running": "#f7a7ce", "Queued": "#dfbae9",
            "Needs setup": "#ffcf9a", "Up to date": "#9ce1ce", "Update available": "#ffcf9a", "Warm-up failed": "#ffafa8", "Warming up": "#ffb895",
            "Checking": "#dfbae9", "Upstream diverged": "#ffafa8", "Check unavailable": "#ffafa8",
            "Upstream unavailable": "#ffcf9a",
        }.get(status, "#bbb0c6")
        self.status.setStyleSheet(f"color: {color};")
        self.setAccessibleDescription(f"{runtime}, {status}")


class ProjectList(QWidget):
    reordered = Signal()

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.entries = QVBoxLayout(self)
        self.entries.setContentsMargins(0, 3, 0, 3)
        self.entries.setSpacing(8)
        self.marker = QFrame(self)
        self.marker.setObjectName("dropMarker")
        self.marker.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.marker.hide()

    def _all_rows(self) -> list[ProjectRow]:
        return [self.entries.itemAt(index).widget() for index in range(self.entries.count())]

    def _rows(self) -> list[ProjectRow]:
        """Rows of installed layers. The others stay in place, hidden, to keep their saved order."""
        return [row for row in self._all_rows() if not row.isHidden()]

    def projects(self) -> tuple[Project, ...]:
        return tuple(row.project for row in self._all_rows())

    def _accept_move(self, event) -> bool:
        source = event.source()
        if (not event.mimeData().hasFormat("application/x-sunset-project")
                or not isinstance(source, ProjectRow) or self.entries.indexOf(source) < 0):
            return False
        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()
        return True

    def _slot_at(self, y: float) -> int:
        rows = self._rows()
        return next((index for index, row in enumerate(rows) if y < row.geometry().center().y()), len(rows))

    def dragEnterEvent(self, event):
        self._accept_move(event)

    def dragMoveEvent(self, event):
        if self._accept_move(event):
            rows = self._rows()
            slot = self._slot_at(event.position().y())
            y = rows[slot].y() - 3 if slot < len(rows) else rows[-1].geometry().bottom() + 1
            self.marker.setGeometry(0, y, self.width(), 3)
            self.marker.raise_()
            self.marker.show()

    def dragLeaveEvent(self, event):
        self.marker.hide()

    def dropEvent(self, event):
        self.marker.hide()
        if self._accept_move(event):
            self.move_row(event.source(), self._slot_at(event.position().y()))

    def move_row(self, row: ProjectRow, slot: int):
        """Move a row to a position among the visible rows."""
        visible = self._rows()
        old = self.entries.indexOf(row)
        target = self.entries.indexOf(visible[slot]) if slot < len(visible) else self.entries.count()
        destination = target - (target > old)
        if destination != old:
            self.entries.removeWidget(row)
            self.entries.insertWidget(destination, row)
            self.reordered.emit()


def _no_repository(project: Project) -> str:
    if project.repository:
        return ""
    if project.release is not None:
        return f"{project.name} comes from its team's GitHub releases."
    return f"{project.bundle_name or project.name} has no public repository: it comes as a zip."


def _upstream_text(project: Project, revision: str) -> str:
    return f"Newest release {revision}" if project.release is not None else f"Upstream commit {revision}"


class Job(QObject):
    line = Signal(str)
    state = Signal(str, str)
    update_check = Signal(str, str, str)
    shader_usage = Signal(str, object)
    # None marks the start of a warm-up, then each parsed progress line follows.
    progress = Signal(str, object)
    warmed = Signal(str, str, str)
    # A look-up's result: (Detection, findings, revision).
    detected = Signal(object)
    # A layer that needs something installed first: its name and what to install.
    setup = Signal(str, str)
    # A catalog layer's source scanned before it builds: its key, commit and findings.
    scanned = Signal(str, str, object)
    # What an update would bring: the layer's key and (Changes, findings).
    changes = Signal(str, object)
    complete = Signal(str)

    def __init__(
        self, library: Library, projects: tuple[Project, ...], action: str,
        game: str, proton: ProtonInstall | None, prepared_prefix: Path | None, launch_options: str = "",
        *, console_mode: str | None = None, display_mode: str | None = None, frame_rate: str | None = None,
        hdr: bool = False, picks: dict[str, str] | None = None, warm_jobs: int | None = None, warm_first: bool = False,
        install_tools: bool = False, dlss: bool = False, amd: bool = False, xess: bool = False,
        warm_pipelines: bool = False, bundle_folder: Path | None = None,
    ):
        super().__init__()
        self.library = library
        self.projects = projects
        self.action = action
        self.game = game
        self.proton = proton
        self.prepared_prefix = prepared_prefix
        self.launch_options = launch_options
        self.console_mode = console_mode
        self.display_mode = display_mode
        self.frame_rate = frame_rate
        self.hdr = hdr
        self.picks = picks
        self.warm_jobs = warm_jobs
        self.warm_first = warm_first
        self.install_tools = install_tools
        self.dlss = dlss
        self.amd = amd
        self.xess = xess
        self.warm_pipelines = warm_pipelines
        # The extracted zip a bundle project's files are imported from before it builds.
        self.bundle_folder = bundle_folder
        self.runner = Runner(self.line.emit)

    def _warm(self, project: Project, output) -> None:
        def watch(message: str):
            output(message)
            for line in message.splitlines():
                if (progress := parse_warmup_progress(line)) is not None:
                    self.progress.emit(project.key, progress)

        self.state.emit(project.key, "Warming up")
        self.progress.emit(project.key, None)
        output("Warming up shaders…\n")
        self.runner.output = watch
        try:
            revision = self.library.warm_up(
                project, self.game, self.proton, self.runner, prepared_prefix=self.prepared_prefix,
                options=self.launch_options, console_mode=self.console_mode, jobs=self.warm_jobs,
                pipelines=self.warm_pipelines,
            )
        finally:
            self.runner.output = output
        self.warmed.emit(project.key, revision, self.game)
        output("Shader warm-up finished.\n")

    @Slot()
    def execute(self):
        failures = 0
        setup_needed = 0
        try:
            logs = self.library.data / "logs"
            read_only = self.action in {"check", "shader_scan", "changes"}
            # A look-up has no row of its own to show states on until it is saved; a scan or a change list leaves
            # the row's state as it was.
            shader_job = self.action in {"shader_scan", "shader_clear", "detect", "scan", "changes"}
            what = {
                "build": "build", "update": "update", "launch": "launch", "warm": "warm-up", "delete": "delete",
                "shader_clear": "clear shader cache", "detect": "look-up", "scan": "source check",
            }.get(self.action, self.action)
            names = ", ".join(project.name for project in self.projects) or "Build tools"
            label = f"{names} {what}" if self.projects or not self.install_tools else "Build tools install"
            with (nullcontext((None, None)) if read_only else open_run_log(logs, label)) as (path, log):
                def output(message: str):
                    if log is not None:
                        log.write(message)
                    self.line.emit(message)

                if path is not None:
                    try:
                        prune_run_logs(logs, current=path)
                    except OSError as error:
                        output(f"Could not remove older launcher logs: {error}\n")

                self.runner.output = output
                tools_error = ""
                if self.install_tools:
                    output("\n[Build tools] Installing\n")
                    try:
                        winsetup.install(self.runner)
                    except (OSError, OperationError) as error:
                        tools_error = str(error)
                        output(f"Error: {error}\n")
                        for project in self.projects:
                            self.state.emit(project.key, "Needs setup")
                for project in () if tools_error else self.projects:
                    self.runner.check_cancelled()
                    verb = {
                        "build": "Building", "update": "Updating", "launch": "Running", "warm": "Warming up",
                        "delete": "Deleting", "check": "Checking",
                        "shader_scan": "Measuring shader cache", "shader_clear": "Clearing shader cache",
                        "detect": "Looking up", "scan": "Checking the source of", "changes": "Fetching the changes of",
                    }[self.action]
                    if not shader_job:
                        self.state.emit(project.key, verb)
                    output(f"\n[{project.name}] {verb}\n" if self.action != "detect" else f"\nLooking up {project.repository}\n")
                    try:
                        if self.action == "detect":
                            revision = self.library.fetch_source(project, self.runner)
                            output("Reading the repository…\n")
                            source = self.library.source(project)
                            found = detect(source, project)
                            findings = custom.review(source)
                            output(f"Found: {found.kind}.\n")
                            self.detected.emit((found, findings, revision))
                        elif self.action == "scan":
                            revision = self.library.prepare_source(project, self.runner, self.bundle_folder)
                            output("Reading the source…\n")
                            findings = custom.review(self.library.source(project))
                            output(f"{len(findings)} thing{'s' if len(findings) != 1 else ''} to look at.\n")
                            self.scanned.emit(project.key, revision, findings)
                        elif self.action == "changes":
                            changes = self.library.upstream_changes(project, self.runner)
                            findings = custom.review_diff(changes.diff)
                            output(f"{len(changes.commits) + changes.more} new commits upstream.\n")
                            self.changes.emit(project.key, (changes, findings))
                        elif self.action == "check":
                            check = self.library.check_update(project, self.runner)
                            output(f"{check.status}. {_upstream_text(project, check.revision)}.\n")
                        elif self.action == "warm":
                            self._warm(project, output)
                        elif self.action == "launch":
                            if self.warm_first:
                                try:
                                    self._warm(project, output)
                                except (OSError, OperationError, ValueError) as error:
                                    output(f"Shader warm-up did not finish: {error}\nStarting the game.\n")
                                self.state.emit(project.key, "Running")
                            self.library.launch(
                                project, self.game, self.proton, self.runner,
                                prepared_prefix=self.prepared_prefix, options=self.launch_options,
                                console_mode=self.console_mode, display_mode=self.display_mode, frame_rate=self.frame_rate,
                                hdr=self.hdr, picks=self.picks,
                            )
                            output("Exited successfully.\n")
                        elif self.action == "delete":
                            self.library.delete_build(project, self.runner)
                        elif self.action == "shader_scan":
                            self.shader_usage.emit(project.key, self.library.shader_usage(project, self.runner))
                        elif self.action == "shader_clear":
                            self.shader_usage.emit(project.key, self.library.clear_shader_cache(project, self.runner))
                        else:
                            if self.bundle_folder is not None and project.bundle:
                                self.library.import_bundle(project, self.bundle_folder, self.runner)
                            revision = self.library.build(project, self.action == "update", self.runner)
                            output(f"Built revision {revision}.\n")
                            self.library.fetch_layer_files(project, self.runner, dlss=self.dlss, amd=self.amd, xess=self.xess)
                    except Cancelled:
                        if not shader_job and self.action != "check":
                            self.state.emit(project.key, "Stopped")
                        raise
                    except SetupRequired as error:
                        setup_needed += 1
                        if self.action == "check":
                            self.update_check.emit(project.key, "Check unavailable", str(error))
                            self.state.emit(project.key, "Check unavailable")
                        elif not shader_job:
                            self.state.emit(project.key, "Needs setup")
                        if self.action != "check":
                            self.setup.emit(project.name, str(error))
                        output(f"Setup required: {error}\n")
                    except (OSError, OperationError, ValueError) as error:
                        failures += 1
                        if self.action == "check":
                            self.update_check.emit(project.key, "Check unavailable", str(error))
                            self.state.emit(project.key, "Check unavailable")
                        elif self.action == "warm":
                            # Only for the job: the row then shows its update status again, since the build is fine.
                            self.state.emit(project.key, "Warm-up failed")
                        elif not shader_job:
                            self.state.emit(project.key, "Failed")
                        output(f"Error: {error}\n")
                    else:
                        if self.action == "check":
                            self.update_check.emit(project.key, check.status, _upstream_text(project, check.revision))
                            self.state.emit(project.key, check.status)
                        elif not shader_job:
                            self.state.emit(project.key, "Not built" if self.action == "delete" else "Ready")
                    finally:
                        if self.action == "launch" and (recipe := recipe_for(project)) and recipe.shader_cache:
                            try:
                                # A stopped game may have written cache files before it exited.
                                size = self.library.shader_usage(project, Runner(output))
                                self.shader_usage.emit(project.key, size)
                            except OSError as error:
                                output(f"Could not measure the shader cache: {error}\n")
                if tools_error:
                    result = "Build tools setup did not finish"
                elif self.action == "tools":
                    result = "Build tools installed"
                elif self.action == "check" and (setup_needed or failures):
                    result = f"Update check complete · {setup_needed + failures} unavailable"
                elif setup_needed or failures:
                    result = " · ".join(
                        message for count, message in (
                            (setup_needed, f"Setup needed for {setup_needed}"),
                            (failures, f"{failures} failed"),
                        ) if count
                    )
                else:
                    result = {
                        "launch": "Launch finished", "delete": "Build removed", "check": "Update check complete",
                        "warm": "Shader warm-up finished", "detect": "Look-up finished",
                        "scan": "Source checked", "changes": "Changes fetched",
                        "shader_scan": "Shader cache measured", "shader_clear": "Shader cache cleanup complete",
                    }.get(self.action, "Build finished")
        except Cancelled as error:
            self.line.emit(f"\n{error}\n")
            result = "Stopped"
        except Exception as error:
            self.line.emit(f"\nError: {error}\n")
            result = "Job failed"
        self.complete.emit(result)


class MainWindow(QMainWindow):
    def __init__(
        self, data: Path, *, scan_runtime: bool = True, check_updates_on_startup: bool = True,
        check_launcher_release: bool = False,
    ):
        super().__init__()
        self.library = Library(data)
        self.settings = QSettings(str(data / "preferences.ini"), QSettings.Format.IniFormat)
        saved, custom_problems = custom.load(data)
        self.custom_layers: dict[str, custom.Saved] = {item.project.key: item for item in saved}
        CUSTOM_PROJECTS[:] = [item.project for item in saved]
        self.custom_cards: dict[str, object] = {}
        self.selected = next(
            (project for project in available_projects() if project.key == self.settings.value("project")),
            available_projects()[0],
        )
        self.thread: QThread | None = None
        self.worker: Job | None = None
        self._initial_check_pending = check_updates_on_startup
        # Measure shader caches once the startup check, or a job that preempted it, finishes.
        self._startup_scan_pending = check_updates_on_startup
        self._startup_check_running = False
        self._job_after_startup_check: Job | None = None
        self._close_after_startup_check = False
        self.states: dict[str, str] = {}
        self.shader_sizes: dict[str, int] = {}
        self.update_checks: dict[str, tuple[str, str]] = {}
        self.rows: dict[str, ProjectRow] = {}
        self.install_cards: dict[str, InstallCard] = {}
        self.warm_tracker = WarmupTracker()
        self.warm_key: str | None = None
        self.warm_outcome = ""
        self._last_result = ""
        # A look-up's result, shown once its job ends.
        self._detected = None
        # What jobs found missing, shown once the job ends.
        self._setup_needed: list[tuple[str, str]] = []
        # Install scans and a change list, shown once their job ends.
        self._scanned: list[tuple[str, str, list]] = []
        self._changes: tuple[str, object] | None = None
        self._installing: set[str] = set()
        self.build_tools: tuple[winsetup.BuildTool, ...] = ()
        self.build_tools_card: BuildToolsCard | None = None
        self._winget: str | None = None
        self.setWindowTitle("Sunset Launcher")
        self.setWindowIcon(QIcon(sun_logo()))
        self.setMinimumSize(870, 620)
        # A little roomier than the panels need, kept within a smaller screen.
        size = QSize(1240, 860)
        if (screen := QApplication.primaryScreen()) is not None:
            room = screen.availableGeometry().size() * 0.92
            size = size.boundedTo(room)
        self.resize(size.expandedTo(self.minimumSize()))

        content = QWidget()
        self.setCentralWidget(content)
        layout = QHBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.pages = QStackedWidget()
        layout.addWidget(self._sidebar())
        layout.addWidget(self.pages, 1)
        self.pages.addWidget(self._library_page())
        self.pages.addWidget(self._install_page())
        self.pages.addWidget(self._custom_page())
        self.pages.addWidget(self._warmup_page())
        self.saves_page = SavesPage(self.library, self._installed_projects, lambda: self.thread is not None, self._write_log)
        self.pages.addWidget(self.saves_page)
        self.pages.addWidget(self._activity_page())
        self.memory_timer = QTimer(self)
        self.memory_timer.setInterval(1000)
        self.memory_timer.timeout.connect(self._update_memory)
        self.memory_timer.start()
        try:
            prune_run_logs(self.library.data / "logs")
        except OSError as error:
            self._write_log(f"Could not remove older launcher logs: {error}\n")
        for problem in custom_problems:
            self._write_log(f"A custom layer could not be read: {problem}\n")
        if scan_runtime:
            self.scan_proton()
        self._select(self.selected)
        if check_launcher_release:
            self._check_launcher_release()

    def _check_launcher_release(self):
        """Look for a newer launcher release without blocking the window or the job queue."""
        found: list[str | None] = []
        worker = threading.Thread(target=lambda: found.append(fetch_latest_release()), daemon=True)
        poll = QTimer(self)
        poll.setInterval(500)

        def collect():
            if worker.is_alive():
                return
            poll.stop()
            poll.deleteLater()
            if found and found[0]:
                self._show_launcher_release(found[0])

        poll.timeout.connect(collect)
        worker.start()
        poll.start()

    def _show_launcher_release(self, tag: str):
        self.launcher_update.setText(f"{tag} available ↗")
        self.launcher_update.setToolTip(f"A newer launcher is out. You have v{__version__}. Open the {tag} release page.")
        self.launcher_update.show()

    def _sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(210)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(15, 25, 15, 14)
        layout.setSpacing(7)
        branding = QHBoxLayout()
        branding.setSpacing(9)
        mark = QLabel()
        mark.setPixmap(sun_logo().scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        branding.addWidget(mark)
        branding.addWidget(label("Sunset Launcher", "brand"), 1)
        layout.addLayout(branding)
        version = label(f"v{__version__}", "muted")
        # Under the name: the mark's width and the row's spacing.
        version.setIndent(32 + 9)
        version.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(version)
        layout.addSpacing(12)

        self.nav = QButtonGroup(self)
        for index, title in enumerate(("Library", "Install", "Custom", "Warm-up", "Saves", "Activity")):
            tab = NavButton(title)
            self.nav.addButton(tab, index)
            layout.addWidget(tab)
        self.nav.button(LIBRARY_PAGE).setChecked(True)
        self.nav.idClicked.connect(self._show_page)

        layout.addStretch()
        self.launcher_update = button("", quiet=True)
        self.launcher_update.clicked.connect(lambda: open_url(QUrl(f"{RELEASES_URL}/releases/latest")))
        self.launcher_update.hide()
        layout.addWidget(self.launcher_update)
        self.summary = label("Idle", "muted", wrap=True)
        self.summary.setIndent(4)
        # Keep room for a three-line message so a long one never loses its last line.
        self.summary.setMinimumHeight(self.summary.fontMetrics().lineSpacing() * 3 + 4)
        self.summary.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        self.summary.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        layout.addWidget(self.summary)
        layout.addWidget(rule())
        data = button("Open data folder", quiet=True)
        data.clicked.connect(lambda: self._open_folder(self.library.data))
        layout.addWidget(data)
        return sidebar

    def _show_page(self, index: int):
        self.nav.button(index).setChecked(True)
        self.pages.setCurrentIndex(index)
        if index == WARMUP_PAGE:
            self._update_memory()
        elif index == SAVES_PAGE:
            self.saves_page.refresh()

    def _library_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("libraryPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 23, 24, 23)
        layout.setSpacing(13)
        layout.addWidget(Hero())
        layout.addLayout(self._shared_game_controls())
        header = QHBoxLayout()
        header.addWidget(label("Projects", "sectionTitle"), 1)
        self.check_updates = button("Check for updates")
        self.check_updates.setToolTip("Compare each built project's commit with its upstream branch.")
        self.check_updates.clicked.connect(self._check_for_updates)
        header.addWidget(self.check_updates)
        self.update_all = button("Update && build all")
        self.update_all.setToolTip("Update and build every installed layer with an available upstream.")
        self.update_all.clicked.connect(lambda: self._start(self._updatable_projects(), "update"))
        header.addWidget(self.update_all)
        layout.addLayout(header)

        self.empty_library = QFrame()
        self.empty_library.setObjectName("card")
        empty = QVBoxLayout(self.empty_library)
        empty.setContentsMargins(22, 20, 22, 20)
        empty.setSpacing(6)
        empty.addWidget(label("No layers installed yet", "rowTitle"))
        empty.addWidget(label(
            "Open Install to pick a compatibility layer. Once it builds, it appears here with its "
            "launch, update and shader cache controls.", "muted", wrap=True,
        ))
        browse_layers = button("Browse layers", primary=True)
        browse_layers.clicked.connect(lambda: self._show_page(INSTALL_PAGE))
        empty.addSpacing(6)
        empty.addWidget(browse_layers, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.empty_library)

        self.library_grid = QWidget()
        grid = QHBoxLayout(self.library_grid)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(15)
        self.project_list = ProjectList()
        self.selection = QButtonGroup(self)
        pending = {project.key: project for project in available_projects()}
        restored = []
        for key in self.settings.value("projectOrder", [], type=list):
            if isinstance(key, str) and key in pending:
                restored.append(pending.pop(key))
        for project in (*restored, *pending.values()):
            self._add_row(project)
        self.project_list.reordered.connect(self._save_project_order)
        grid.addWidget(self.project_list, 5, Qt.AlignmentFlag.AlignTop)
        detail = self._details()
        detail.setMinimumWidth(365)
        # A stretch below keeps the panel at its natural height beside a taller list. Top alignment alone
        # would size it from its size hint and clip wrapped text.
        column = QVBoxLayout()
        column.setSpacing(0)
        column.addWidget(detail)
        column.addStretch()
        grid.addLayout(column, 6)
        layout.addWidget(self.library_grid)
        layout.addStretch()
        return self._scroll(page)

    def _add_row(self, project: Project):
        row = ProjectRow(project)
        row.clicked.connect(lambda checked=False, key=project.key: self._select(self._project(key)))
        self.selection.addButton(row)
        old = self.rows.get(project.key)
        self.rows[project.key] = row
        if old is None:
            self.project_list.entries.addWidget(row)
            return
        # A changed custom layer: its row is made again in the same place.
        index = self.project_list.entries.indexOf(old)
        self.project_list.entries.removeWidget(old)
        self.selection.removeButton(old)
        old.deleteLater()
        self.project_list.entries.insertWidget(index, row)

    def _details(self) -> QFrame:
        detail = QFrame()
        detail.setObjectName("detail")
        layout = QVBoxLayout(detail)
        layout.setContentsMargins(18, 15, 18, 17)
        layout.setSpacing(8)

        heading = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.project_name = label("", "projectTitle")
        self.revision = label("", "status")
        titles.addWidget(self.project_name)
        titles.addWidget(self.revision)
        heading.addLayout(titles, 1)
        # Launch sits beside the name so it stays in view however long the panel gets.
        self.launch = button("Launch", primary=True)
        self.launch.setMinimumWidth(110)
        self.launch.clicked.connect(lambda: self._start((self.selected,), "launch"))
        heading.addWidget(self.launch, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(heading)
        self.description = label("", "muted", wrap=True)
        layout.addWidget(self.description)
        sources = QHBoxLayout()
        sources.setSpacing(2)
        self.repository = button("Repository ↗", quiet=True)
        self.repository.clicked.connect(lambda: open_url(QUrl(self.selected.page)))
        setup = button("Build setup", quiet=True)
        setup.clicked.connect(lambda: self._show_setup(self.selected))
        self.checkout = button("Build folder", quiet=True)
        self.checkout.clicked.connect(lambda: self._open_folder(self.library.source(self.selected)))
        self.preset = button("Preset", quiet=True)
        self.preset.setToolTip("Show the settings this layer launches with. Launch options override them.")
        self.preset.clicked.connect(lambda: self._show_preset(self.selected))
        self.edit_recipe = button("Recipe", quiet=True)
        self.edit_recipe.setToolTip("Change how this custom layer builds and launches.")
        self.edit_recipe.clicked.connect(lambda: self._edit_custom(self.selected))
        for link in (self.repository, setup, self.checkout, self.preset, self.edit_recipe):
            link.setProperty("link", True)
            sources.addWidget(link)
        sources.addStretch()
        layout.addLayout(sources)

        layout.addWidget(section("Build"))
        builds = QHBoxLayout()
        builds.setSpacing(8)
        self.update = button("Update && build")
        self.update.setToolTip("Fetch upstream changes, fast-forward the checkout, then compile.")
        self.update.clicked.connect(self._update_selected)
        self.build = button("Rebuild")
        self.build.setToolTip("Compile the local checkout again.")
        self.build.clicked.connect(lambda: self._start((self.selected,), "build"))
        self.see_changes = button("See changes")
        self.see_changes.setToolTip("Fetch upstream and show its new commits, the files they change and anything that "
                                    "stands out, before you update. The checkout is left as it is.")
        self.see_changes.clicked.connect(lambda: self._start((self.selected,), "changes"))
        self.delete = button("Delete build…", quiet=True)
        self.delete.setProperty("danger", True)
        self.delete.setToolTip("Remove the recorded build outputs. The layer moves back to Install, or stays on Custom.")
        self.delete.clicked.connect(self._confirm_delete)
        for widget in (self.update, self.build, self.see_changes):
            builds.addWidget(widget)
        builds.addStretch()
        builds.addWidget(self.delete)
        layout.addLayout(builds)

        self.shader_section = section("Shader cache")
        layout.addWidget(self.shader_section)
        self.shader_row = QWidget()
        cache = QHBoxLayout(self.shader_row)
        cache.setContentsMargins(0, 0, 0, 0)
        cache.setSpacing(8)
        self.shader_cache_size = label("Not measured", "statValue")
        self.shader_cache_size.setToolTip("Generated shaders and pipeline caches for this project.")
        self.open_warmup = button("Warm up…")
        self.open_warmup.setToolTip("Compile this layer's shaders for the shared game before playing.")
        self.open_warmup.clicked.connect(lambda: self._open_warmup(self.selected))
        self.measure_shaders = button("Refresh size")
        self.measure_shaders.setToolTip("Measure generated shaders and pipeline caches for this project again.")
        self.measure_shaders.clicked.connect(lambda: self._start((self.selected,), "shader_scan"))
        self.clear_shaders = button("Clear cache…", quiet=True)
        self.clear_shaders.setProperty("danger", True)
        self.clear_shaders.setToolTip("Remove generated shaders and pipeline caches for this project.")
        self.clear_shaders.clicked.connect(self._confirm_shader_clear)
        cache.addWidget(self.shader_cache_size)
        cache.addStretch()
        for widget in (self.open_warmup, self.measure_shaders, self.clear_shaders):
            cache.addWidget(widget)
        layout.addWidget(self.shader_row)

        layout.addWidget(section("Play"))

        def field(title: str, control: QWidget | QLayout, into: QVBoxLayout | None = None) -> tuple[QWidget, QLabel]:
            """A row of the Play section: its name in a column of its own, then the control."""
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(12)
            name = label(title)
            name.setProperty("fieldLabel", True)
            name.setFixedWidth(FIELD_LABEL_WIDTH)
            name.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            name.setContentsMargins(0, 8, 0, 0)
            line.addWidget(name)
            if isinstance(control, QWidget):
                line.addWidget(control, 1 if not isinstance(control, SegmentedControl) else 0)
                if isinstance(control, SegmentedControl):
                    line.addStretch()
                name.setBuddy(control)
            else:
                line.addLayout(control, 1)
            (into or layout).addWidget(row)
            return row, name

        runtime = QVBoxLayout()
        runtime.setContentsMargins(0, 0, 0, 0)
        runtime.setSpacing(2)
        self.proton = QComboBox()
        self.proton.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.proton.setMinimumWidth(100)
        self.proton.currentIndexChanged.connect(self._save_proton)
        runtime.addWidget(self.proton)
        links = QHBoxLayout()
        links.setSpacing(2)
        self.rescan = button("Rescan Steam", quiet=True)
        self.rescan.clicked.connect(self.scan_proton)
        self.choose_proton = button("Add Proton…", quiet=True)
        self.choose_proton.clicked.connect(self._browse_proton)
        self.prefix = button("Open prefix", quiet=True)
        self.prefix.clicked.connect(self._prefix_action)
        for link in (self.rescan, self.choose_proton, self.prefix):
            link.setProperty("link", True)
            links.addWidget(link)
        links.addStretch()
        runtime.addLayout(links)
        self.runtime_box, proton_title = field("Proton", runtime)
        proton_title.setBuddy(self.proton)

        self.console_mode = SegmentedControl()
        self.console_mode.setToolTip("The console model the game sees, which sets its memory and device type.")
        self.console_mode.activated.connect(self._save_console_mode)
        self.console_mode_box, _ = field("Console", self.console_mode)

        self.display_mode = SegmentedControl()
        self.display_mode.setToolTip(
            "How the game's window starts. Game's choice leaves it to the layer's own setting (larp: F10's Display "
            "mode, or Alt+Enter, which it remembers); Windowed or Borderless fixes it for this launch. Centered 16:9 "
            "opens it without a frame in the middle of the screen, as large as fits: on an ultrawide screen the "
            "picture keeps its shape and sharpness, best with F10's Resolution at the window's height."
        )
        self.display_mode.activated.connect(self._save_display_mode)
        self.display_mode_box, _ = field("Window", self.display_mode)

        self.frame_rate = SegmentedControl()
        self.frame_rate.setToolTip(
            "The most frames a second the game renders; frame generation adds its frames on top. Game's choice leaves "
            "it to F10's Frame-rate cap, which can change while playing (the game's own is 30). A number fixes it for "
            "this launch, over F10."
        )
        self.frame_rate.activated.connect(self._save_frame_rate)
        self.frame_rate_box, _ = field("Frame rate cap", self.frame_rate)

        self.hdr = SegmentedControl()
        self.hdr.addItem("Off", False)
        self.hdr.addItem("On", True)
        self.hdr.setToolTip(
            "HDR10 output, with the game's window drawn through Wayland. Turn HDR on for the display in your desktop's "
            "settings too. It needs a Proton with Wayland support, such as GE-Proton: if the chosen one has none, "
            "turning this on switches to one that does. Off leaves the layer's own HDR setting alone."
        )
        self.hdr.activated.connect(self._save_hdr)
        self.hdr_box, _ = field("HDR", self.hdr)

        # The selected layer's own pickers (Recipe.pickers), made again for each layer.
        self.pickers = QWidget()
        self.pickers_layout = QVBoxLayout(self.pickers)
        self.pickers_layout.setContentsMargins(0, 0, 0, 0)
        self.pickers_layout.setSpacing(layout.spacing())
        layout.addWidget(self.pickers)
        self._picker_field = lambda title, control: field(title, control, self.pickers_layout)
        self.picker_controls: dict[str, SegmentedControl | QComboBox] = {}

        self.launch_options = QLineEdit()
        self.launch_options.setClearButtonEnabled(True)
        self.launch_options.textChanged.connect(self._save_launch_options)
        field("Launch options", self.launch_options)

        self.note = label("", "note", wrap=True)
        layout.addWidget(self.note)
        return detail

    @staticmethod
    def _scroll(page: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        return scroll

    def _install_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("installPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 23, 24, 23)
        layout.setSpacing(12)
        layout.addWidget(page_heading("Install a layer"))
        layout.addWidget(label(
            "Each layer is cloned from its upstream repository and built with your local tools. "
            + ("The launcher sets up any missing build tools first. " if sys.platform == "win32"
               else "Open Requirements first to see what it needs. ")
            + "A layer moves to your library once it builds.",
            "muted", wrap=True,
        ))
        layout.addSpacing(4)
        if sys.platform == "win32":
            self.build_tools_card = BuildToolsCard()
            self.build_tools_card.install.clicked.connect(self._install_build_tools)
            self.build_tools_card.recheck.clicked.connect(self._refresh_build_tools)
            layout.addWidget(self.build_tools_card)
            self._refresh_build_tools()
        for project in available_projects():
            card = InstallCard(project, self._runtime_name(project))
            card.install.clicked.connect(lambda checked=False, item=project: self._install(item))
            card.requirements.clicked.connect(lambda checked=False, item=project: self._show_setup(item))
            card.repository.clicked.connect(lambda checked=False, item=project: open_url(QUrl(item.page)))
            self.install_cards[project.key] = card
            layout.addWidget(card)
        self.all_installed = label("Every available layer is installed. Delete a build to move it back here.", "muted", wrap=True)
        layout.addWidget(self.all_installed)
        layout.addStretch()
        return self._scroll(page)

    def _custom_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("installPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 23, 24, 23)
        layout.setSpacing(12)
        layout.addWidget(page_heading("Custom layers"))
        caution = label(
            "⚠  Building runs the repository's code on your PC, so only add layers from people you trust. The "
            "launcher's scan reads the source for common signs of trouble, but it is not a security review.",
            wrap=True,
        )
        caution.setObjectName("caution")
        layout.addWidget(caution)
        layout.addWidget(label(
            "Add a layer from its Git repository on GitHub, Codeberg, GitLab or any other Git host. The launcher reads "
            "the repository to work out how to build and launch it, and its launch options and launch scripts, then "
            "shows what it found for you to check before anything builds.",
            "muted", wrap=True,
        ))
        layout.addSpacing(4)
        entry = QFrame()
        entry.setObjectName("installCard")
        fields = QHBoxLayout(entry)
        fields.setContentsMargins(14, 13, 14, 13)
        fields.setSpacing(8)
        self.custom_address = QLineEdit()
        self.custom_address.setPlaceholderText("https://github.com/owner/layer")
        self.custom_address.setAccessibleName("Repository address")
        self.custom_address.returnPressed.connect(self._look_up)
        self.custom_branch = QLineEdit()
        self.custom_branch.setPlaceholderText("Branch (optional)")
        self.custom_branch.setAccessibleName("Branch")
        self.custom_branch.setFixedWidth(170)
        self.custom_branch.returnPressed.connect(self._look_up)
        self.look_up = button("Look up", primary=True)
        self.look_up.setToolTip("Clone the repository and work out how to build and launch it. Nothing builds yet.")
        self.look_up.clicked.connect(self._look_up)
        fields.addWidget(self.custom_address, 1)
        fields.addWidget(self.custom_branch)
        fields.addWidget(self.look_up)
        layout.addWidget(entry)
        self.custom_list = QVBoxLayout()
        self.custom_list.setSpacing(12)
        layout.addLayout(self.custom_list)
        self.no_custom = label(
            "No custom layers yet. A layer you add shows here, and in the Library once it builds.", "muted", wrap=True,
        )
        layout.addWidget(self.no_custom)
        for saved in self.custom_layers.values():
            self._add_custom_card(saved)
        layout.addStretch()
        return self._scroll(page)

    def _custom_kind(self, saved: custom.Saved) -> str:
        recipe = recipe_for(saved.project)
        runs = "No recipe for this system" if recipe is None else self._runtime_name(saved.project)
        return " · ".join(filter(None, (saved.kind or "Custom", runs)))

    def _add_custom_card(self, saved: custom.Saved):
        from .custom_ui import CustomCard

        key = saved.project.key
        card = self.custom_cards.get(key)
        if card is not None:
            card.show_project(saved.project, self._custom_kind(saved))
            return
        card = CustomCard(saved.project, self._custom_kind(saved))
        card.build.clicked.connect(lambda: self._install(self._project(key)))
        card.edit.clicked.connect(lambda: self._edit_custom(self._project(key)))
        card.detect.clicked.connect(lambda: self._start((self._project(key),), "detect"))
        card.repository.clicked.connect(lambda: open_url(QUrl(self._project(key).repository)))
        card.remove.clicked.connect(lambda: self._remove_custom(key))
        self.custom_cards[key] = card
        self.custom_list.addWidget(card)

    def _refresh_custom_cards(self, installed: tuple[Project, ...]):
        if not hasattr(self, "no_custom"):
            return
        self.no_custom.setVisible(not self.custom_cards)
        built = {project.key for project in installed}
        for key, card in self.custom_cards.items():
            state = self.states.get(key, "")
            has_checkout = (self.library.source(card.project) / ".git").exists()
            status = state or (
                "In your library" if key in built else "Downloaded, not built" if has_checkout else "Not downloaded"
            )
            card.status.setText(status)
            card.build.setText("Rebuild" if key in built else "Retry" if state in {"Failed", "Needs setup", "Stopped"} else "Build")
            card.build.setToolTip(
                "Compile the checkout again." if key in built else "Clone the repository if needed, then build it."
                if recipe_for(card.project) is not None else "Edit the layer to give it a recipe for this system."
            )

    def _look_up(self):
        address = self.custom_address.text().strip().rstrip("/")
        branch = self.custom_branch.text().strip()
        if not re.fullmatch(r"(https?://|ssh://|git://|file://|git@)\S+", address):
            QMessageBox.warning(
                self, "Repository address", "Enter the address of a Git repository, such as https://github.com/owner/layer "
                "or https://codeberg.org/owner/layer.",
            )
            return
        if branch and not re.fullmatch(r"[\w./-]+", branch) or branch.startswith("-"):
            QMessageBox.warning(self, "Branch", f"{branch} is not a branch name.")
            return
        known = next((item for item in CUSTOM_PROJECTS if Library._matches_origin(item.repository, address)), None)
        if known is not None:
            if QMessageBox.question(
                self, "Already added", f"{known.name} is already a custom layer from this address. Look it up again?",
            ) == QMessageBox.StandardButton.Yes:
                self._start((known,), "detect")
            return
        listed = next((item for item in PROJECTS if item.repository and Library._matches_origin(item.repository, address)), None)
        if listed is not None and QMessageBox.question(
            self, "Already on the Install page",
            f"{listed.name} is on the Install page, with launch settings made for it by hand. Add it as a custom layer too?",
        ) != QMessageBox.StandardButton.Yes:
            return
        taken = {item.key for item in all_projects()}
        base = custom_key(address)
        key = next(candidate for number in range(1, 1000)
                   if (candidate := base if number == 1 else f"{base}-{number}") not in taken)
        project = base_project(address, branch, key)
        # What an earlier look-up that was not saved left behind.
        self._remove_tree(self.library.project_dir(project))
        self._start((project,), "detect")

    @Slot(object)
    def _job_detected(self, result):
        self._detected = result

    def _show_detected(self):
        from .custom_ui import ReviewDialog

        found, findings, revision = self._detected
        self._detected = None
        key = found.project.key
        earlier = self.custom_layers.get(key)
        project = found.project
        if earlier is not None:
            # The user's own name for the layer stays.
            project = replace(project, name=earlier.project.name)
        saved = custom.Saved(project, found.kind, tuple(found.found), tuple(found.guesses), revision)
        dialog = ReviewDialog(self, saved, findings, revision=revision, new=earlier is None,
                              replaces_edits=earlier is not None and earlier.edited)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            if earlier is None:
                self._remove_tree(self.library.project_dir(project))
            return
        self._store_custom(replace(dialog.saved, edited=dialog.saved.project != project), earlier)
        if earlier is None:
            self.custom_address.clear()
            self.custom_branch.clear()
        if dialog.build_after:
            self._install(dialog.saved.project)

    def _edit_custom(self, project: Project):
        from .custom_ui import ReviewDialog

        earlier = self.custom_layers.get(project.key)
        if earlier is None:
            return
        dialog = ReviewDialog(self, earlier, None, new=False)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._store_custom(dialog.saved, earlier)
            if dialog.build_after:
                self._install(dialog.saved.project)

    def _store_custom(self, saved: custom.Saved, earlier: custom.Saved | None):
        project = saved.project
        try:
            custom.save(self.library.data, saved)
        except OSError as error:
            QMessageBox.warning(self, "Not saved", f"{project.name} could not be saved: {error}")
            return
        if earlier is not None and earlier.project.branch != project.branch and self.library.source(project).exists():
            # The checkout is of the other branch: the next build clones the one asked for.
            self._remove_tree(self.library.source(project))
            (self.library.project_dir(project) / "build.json").unlink(missing_ok=True)
            self._write_log(f"{project.name} now builds the {project.branch or 'default'} branch: its checkout was removed.\n")
        self.custom_layers[project.key] = saved
        CUSTOM_PROJECTS[:] = [item.project for item in self.custom_layers.values()]
        self._add_row(project)
        self._add_custom_card(saved)
        if self.selected.key == project.key:
            self._select(project)
        else:
            self._refresh()

    def _remove_custom(self, key: str):
        project = self._project(key)
        if self.thread is not None or QMessageBox.question(
            self, f"Remove {project.name}?",
            f"Remove {project.name}, with its checkout, build, shader cache and Proton prefix in the launcher's data "
            "folder? Its address can be added again later.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            self._remove_tree(self.library.project_dir(project))
            custom.remove(self.library.data, key)
        except OSError as error:
            QMessageBox.warning(self, "Not removed", f"{project.name} could not be removed completely: {error}")
            return
        self.custom_layers.pop(key, None)
        CUSTOM_PROJECTS[:] = [item.project for item in self.custom_layers.values()]
        self.states.pop(key, None)
        self.update_checks.pop(key, None)
        for widgets in (self.custom_cards, self.rows):
            widget = widgets.pop(key, None)
            if widget is not None:
                if isinstance(widget, ProjectRow):
                    self.selection.removeButton(widget)
                widget.setParent(None)
                widget.deleteLater()
        self._save_project_order()
        if self.selected.key == key:
            self._select(available_projects()[0])
        else:
            self._refresh()

    @staticmethod
    def _remove_tree(path: Path):
        """Remove a folder of the launcher's own, Git's read-only files included."""
        def retry(function, name, *_):
            os.chmod(name, stat.S_IWRITE)
            function(name)

        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path, **({"onexc": retry} if sys.version_info >= (3, 12) else {"onerror": retry}))

    def _warmup_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("warmupPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 23, 24, 23)
        layout.setSpacing(12)
        layout.addWidget(page_heading("Shader warm-up"))
        layout.addWidget(label(
            "Prepare a game's shaders, and for some layers its GPU pipelines, before you play, so it stutters less. "
            "Each layer runs its own warm-up with the same Proton prefix, caches and settings as Launch.",
            "muted", wrap=True,
        ))
        layout.addSpacing(4)

        target = QFrame()
        target.setObjectName("card")
        form = QGridLayout(target)
        form.setContentsMargins(15, 13, 15, 13)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(9)
        layer_title = label("Layer")
        layer_title.setProperty("fieldLabel", True)
        self.warm_layer = QComboBox()
        layer_title.setBuddy(self.warm_layer)
        self.warm_layer.activated.connect(self._warm_layer_chosen)
        form.addWidget(layer_title, 0, 0)
        form.addWidget(self.warm_layer, 0, 1, 1, 2)
        game_title = label("Game")
        game_title.setProperty("fieldLabel", True)
        self.warm_game = label("", "muted")
        self.warm_game.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.warm_change_game = button("Change…", quiet=True)
        self.warm_change_game.clicked.connect(lambda: self._browse_game(self.warm_change_game))
        form.addWidget(game_title, 1, 0)
        form.addWidget(self.warm_game, 1, 1)
        form.addWidget(self.warm_change_game, 1, 2)
        self.warm_note = label("", "note", wrap=True)
        form.addWidget(self.warm_note, 2, 0, 1, 3)
        form.setColumnStretch(1, 1)
        layout.addWidget(target)

        card = QFrame()
        card.setObjectName("warmCard")
        progress = QVBoxLayout(card)
        progress.setContentsMargins(16, 14, 16, 15)
        progress.setSpacing(9)
        top = QHBoxLayout()
        self.warm_title = label("Ready to warm up", "rowTitle")
        self.warm_subject = label("", "muted")
        self.warm_percent = label("", "warmPercent")
        self.warm_button = button("Warm up", primary=True)
        self.warm_button.setMinimumWidth(92)
        self.warm_button.clicked.connect(self._warm_button_clicked)
        # Stops for good. Pausing keeps the work's processes and memory; either way a later warm-up
        # continues from what was done.
        self.warm_cancel = button("Cancel", quiet=True)
        self.warm_cancel.setProperty("danger", True)
        self.warm_cancel.setToolTip("Stop the warm-up. What it already did is kept, and the next one continues from there.")
        self.warm_cancel.clicked.connect(self._stop)
        self.warm_cancel.hide()
        top.addWidget(self.warm_title)
        top.addWidget(self.warm_subject, 1, Qt.AlignmentFlag.AlignBottom)
        top.addWidget(self.warm_percent)
        top.addSpacing(8)
        top.addWidget(self.warm_cancel)
        top.addWidget(self.warm_button)
        progress.addLayout(top)
        self.warm_bar = QProgressBar()
        self.warm_bar.setTextVisible(False)
        self.warm_bar.setFixedHeight(6)
        self.warm_bar.setRange(0, 1000)
        self.warm_bar.setValue(0)
        progress.addWidget(self.warm_bar)
        self.warm_stage = label("", "status")
        progress.addWidget(self.warm_stage)
        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.warm_stats: dict[str, QLabel] = {}
        self.warm_captions: dict[str, QLabel] = {}
        for key, caption in (("done", "Done"), ("speed", "Speed"), ("left", "Time left"),
                             ("free", "Free RAM"), ("used", "Warm-up RAM")):
            column = QVBoxLayout()
            column.setSpacing(1)
            self.warm_captions[key] = label(caption, "statCaption")
            self.warm_stats[key] = label("—", "statValue")
            column.addWidget(self.warm_captions[key])
            column.addWidget(self.warm_stats[key])
            stats.addLayout(column, 1)
        progress.addLayout(stats)
        layout.addWidget(card)

        settings = QFrame()
        settings.setObjectName("card")
        options = QGridLayout(settings)
        options.setContentsMargins(15, 13, 15, 13)
        options.setHorizontalSpacing(14)
        options.setVerticalSpacing(7)
        jobs_title = label("Parallel compiles")
        jobs_title.setProperty("fieldLabel", True)
        options.addWidget(jobs_title, 0, 0)
        options.addWidget(label(
            "Each compile can hold over a gigabyte of RAM in the driver. Lower this if free RAM runs low.",
            "muted", wrap=True,
        ), 1, 0)
        self.warm_jobs = QComboBox()
        jobs_title.setBuddy(self.warm_jobs)
        for jobs in WARMUP_JOBS:
            self.warm_jobs.addItem("Automatic" if jobs == 0 else str(jobs), jobs)
        saved_jobs = self.settings.value("warmup/jobs", 0, type=int)
        self.warm_jobs.setCurrentIndex(max(0, self.warm_jobs.findData(saved_jobs)))
        self.warm_jobs.activated.connect(lambda: self.settings.setValue("warmup/jobs", self.warm_jobs.currentData()))
        options.addWidget(self.warm_jobs, 0, 1, 2, 1, Qt.AlignmentFlag.AlignVCenter)
        options.addWidget(rule(), 2, 0, 1, 2)
        self.warm_pipelines = QCheckBox("Also make GPU pipelines from earlier sessions")
        self.warm_pipelines.setChecked(self.settings.value("warmup/pipelines", True, type=bool))
        self.warm_pipelines.toggled.connect(lambda on: self.settings.setValue("warmup/pipelines", on))
        options.addWidget(self.warm_pipelines, 3, 0, 1, 2)
        self.warm_pipelines_note = label(
            "The waits in game are the GPU making pipelines, not the shader translation. This makes every pipeline "
            "your earlier sessions recorded, so the game finds them ready. It takes longer than the shaders alone, "
            "most of all the first time and after a layer update; other times it only adds new ones. You can pause "
            "or cancel it, and the next warm-up continues where it stopped. For "
            + _name_list(project.name for project in PROJECTS
                         if any(recipe.warmup_pipelines for recipe in project.recipes.values()))
            + "; the warm-up before a launch skips it.", "muted", wrap=True,
        )
        options.addWidget(self.warm_pipelines_note, 4, 0, 1, 2)
        options.addWidget(rule(), 5, 0, 1, 2)
        self.warm_before_launch = QCheckBox("Warm up before launch after an update")
        self.warm_before_launch.setChecked(self.settings.value("warmup/beforeLaunch", True, type=bool))
        self.warm_before_launch.toggled.connect(lambda on: self.settings.setValue("warmup/beforeLaunch", on))
        options.addWidget(self.warm_before_launch, 6, 0, 1, 2)
        options.addWidget(label(
            "Launch first translates the shaders when the layer was rebuilt or the shared game changed since the "
            "last warm-up, and skips it when nothing changed.", "muted", wrap=True,
        ), 7, 0, 1, 2)
        options.setColumnStretch(0, 1)
        layout.addWidget(settings)
        layout.addStretch()
        return self._scroll(page)

    def _activity_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("activityPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 23, 24, 23)
        layout.setSpacing(12)
        self.stop = button("Stop job")
        self.stop.setProperty("danger", True)
        self.stop.clicked.connect(self._stop)
        self.stop.setEnabled(False)
        logs = button("Open saved logs")
        logs.setToolTip("Open the current and previous launcher job logs.")
        logs.clicked.connect(lambda: self._open_folder(self.library.data / "logs", create=True))
        layout.addWidget(page_heading("Activity", logs, self.stop))
        layout.addWidget(label(
            "Live output from the current job. The last two job logs are kept in the data folder, named by when they "
            "started, the layer and the job.", "muted", wrap=True,
        ))
        layout.addSpacing(4)
        self.console = QPlainTextEdit()
        self.console.setObjectName("log")
        self.console.setReadOnly(True)
        self.console.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.console.setMaximumBlockCount(5000)
        self.console.setPlaceholderText("Build and launch output will appear here.")
        self.console.setAccessibleName("Build and launch output")
        layout.addWidget(self.console, 1)
        return page

    @staticmethod
    def _runtime_name(project: Project) -> str:
        recipe = recipe_for(project)
        if recipe is None:
            return "Unavailable on this OS"
        return {"proton": "Proton", "managed": f"Managed by {project.name}", "native": "Native"}[recipe.runtime]

    def _select(self, project: Project):
        self.selected = project
        self.settings.setValue("project", project.key)
        self.rows[project.key].setChecked(True)
        self.project_name.setText(project.name)
        self.description.setText(project.description)
        recipe = recipe_for(project)
        uses_proton = recipe is not None and recipe.runtime == "proton"
        self.runtime_box.setVisible(uses_proton)
        note = "\n\n".join(filter(None, (project.upstream_unavailable, recipe.launch_note if recipe else "")))
        self.note.setText(note)
        self.note.setVisible(bool(note))
        self.repository.setEnabled(bool(project.page) and not project.upstream_unavailable)
        self.repository.setToolTip(project.upstream_unavailable or _no_repository(project))
        self.preset.setVisible(recipe is not None and bool(launch_settings(recipe, gpu_vendor())))
        self.edit_recipe.setVisible(project.custom)
        self._restore_proton()
        modes = recipe.console_modes if recipe is not None else ()
        self.console_mode_box.setVisible(bool(modes))
        self.console_mode.clear()
        for mode in modes:
            self.console_mode.addItem(CONSOLE_LABELS.get(mode, mode.replace("-", " ").title()), mode)
        if modes:
            saved_mode = self.settings.value(f"consoleMode/{project.key}", modes[0], type=str)
            self.console_mode.setCurrentIndex(max(0, self.console_mode.findData(saved_mode)))
        displays = recipe.display_modes if recipe is not None and recipe.display_env else ()
        if not centered.supported():
            displays = tuple(item for item in displays if item[1] != CENTERED)
        self.display_mode_box.setVisible(bool(displays))
        self.display_mode.clear()
        for title, value in displays:
            self.display_mode.addItem(title, value)
        if displays:
            saved_display = self.settings.value(f"displayMode/{project.key}", "", type=str)
            self.display_mode.setCurrentIndex(max(0, self.display_mode.findData(saved_display)))
        rates = recipe.frame_rates if recipe is not None and recipe.frame_rate_env else ()
        self.frame_rate_box.setVisible(bool(rates))
        self.frame_rate.clear()
        for title, value in rates:
            self.frame_rate.addItem(title, value)
        if rates:
            saved_rate = self.settings.value(f"frameRate/{project.key}", frame_rate_start(recipe), type=str)
            self.frame_rate.setCurrentIndex(max(0, self.frame_rate.findData(saved_rate)))
        self._make_pickers(project, recipe)
        self.hdr_box.setVisible(recipe is not None and bool(recipe.hdr_env))
        self.hdr.setCurrentIndex(self.hdr.findData(self.settings.value(f"hdr/{project.key}", False, type=bool)))
        self.launch_options.setText(self.settings.value(f"launchOptions/{project.key}", "", type=str))
        self.launch_options.setPlaceholderText(recipe.options_hint if recipe is not None else "")
        self.launch_options.setToolTip(
            "Saved for this project. Leading VAR=value entries set environment variables. "
            f"Quote values that contain spaces.\n{recipe.options_hint if recipe is not None else ''}".rstrip()
        )
        self.launch_options.setEnabled(recipe is not None)
        self._refresh()

    def _save_console_mode(self):
        self.settings.setValue(f"consoleMode/{self.selected.key}", self.console_mode.currentData())

    def _save_display_mode(self):
        self.settings.setValue(f"displayMode/{self.selected.key}", self.display_mode.currentData())

    def _save_frame_rate(self):
        self.settings.setValue(f"frameRate/{self.selected.key}", self.frame_rate.currentData())

    def _make_pickers(self, project: Project, recipe: Recipe | None):
        while (item := self.pickers_layout.takeAt(0)) is not None:
            if item.widget() is not None:
                item.widget().deleteLater()
        self.picker_controls = {}
        for picker in recipe.pickers if recipe is not None else ():
            # A few choices are a row of buttons; a long list, such as resolutions, is a drop-down.
            control = SegmentedControl() if len(picker.choices) <= 4 else QComboBox()
            for title, value in picker.choices:
                control.addItem(title, value)
            saved = self.settings.value(f"pickers/{project.key}/{picker.key}", "", type=str)
            control.setCurrentIndex(max(0, control.findData(saved)))
            control.setToolTip(picker.tip)
            control.activated.connect(lambda _=None, key=picker.key: self._save_picker(key))
            self._picker_field(picker.title, control)
            self.picker_controls[picker.key] = control
        self.pickers.setVisible(bool(self.picker_controls))

    def _save_picker(self, key: str):
        self.settings.setValue(f"pickers/{self.selected.key}/{key}", self.picker_controls[key].currentData())

    def _save_hdr(self):
        on = self.hdr.currentData()
        self.settings.setValue(f"hdr/{self.selected.key}", on)
        recipe = recipe_for(self.selected)
        chosen = self._chosen_proton()
        if not on or recipe is None or recipe.runtime != "proton" or (chosen is not None and supports_wayland(chosen)):
            return
        # HDR needs Wine's Wayland driver: take an installed Proton that has it.
        installs = [item for idx in range(1, self.proton.count()) if (item := self.proton.itemData(idx)) is not None]
        better = hdr_proton(installs)
        if better is None:
            QMessageBox.information(
                self, "HDR", "HDR needs a Proton with Wayland support, and none is installed. Install GE-Proton (with "
                "ProtonUp-Qt, for example), then press Rescan Steam and turn HDR on again.")
            self.hdr.setCurrentIndex(self.hdr.findData(False))
            self.settings.setValue(f"hdr/{self.selected.key}", False)
            return
        self.proton.setCurrentIndex(1 + installs.index(better))
        self._save_proton()
        self.console.appendPlainText(f"HDR: {self.selected.name} now uses {better.name}, which supports Wayland.")

    def _save_launch_options(self):
        self.settings.setValue(f"launchOptions/{self.selected.key}", self.launch_options.text().strip())

    def _installed(self, project: Project) -> bool:
        return recipe_for(project) is not None and self.library.revision(project) is not None

    def _installed_projects(self) -> tuple[Project, ...]:
        return tuple(project for project in self.project_list.projects() if self._installed(project))

    def _refresh(self):
        installed = self._installed_projects()
        for project in self.project_list.projects():
            self.rows[project.key].setVisible(project in installed)
        if installed and self.selected not in installed:
            # A deleted build leaves the library. Show the next installed layer instead.
            self._select(installed[0])
            return
        self.empty_library.setVisible(not installed)
        self.library_grid.setVisible(bool(installed))
        self._refresh_install_cards(installed)
        self._refresh_custom_cards(installed)
        self._refresh_warmup_layers(installed)
        self.nav.button(LIBRARY_PAGE).set_badge(str(len(installed)) if installed else "")
        waiting = sum(not card.isHidden() for card in self.install_cards.values())
        self.nav.button(INSTALL_PAGE).set_badge(str(waiting) if waiting else "")
        for project in self.project_list.projects():
            revision = self.library.revision(project)
            recipe = recipe_for(project)
            update_status, detail = self.update_checks.get(project.key, ("Ready", "")) if revision else ("Not built", "")
            if project.upstream_unavailable:
                update_status, detail = "Upstream unavailable", project.upstream_unavailable
            status = self.states.get(project.key) or ("Unsupported" if recipe is None else update_status)
            update_detail = f"Built commit {revision}\n{detail}" if revision and detail else detail
            self.rows[project.key].update_status(status, self._runtime_name(project), update_detail)
        revision = self.library.revision(self.selected)
        tag = self.library.release_tag(self.selected) if revision and self.selected.release is not None else ""
        self.revision.setText(f"Release {tag}" if tag else f"Commit {revision[:7]}" if revision else "")
        _, detail = self.update_checks.get(self.selected.key, ("", ""))
        self.revision.setToolTip(f"Built commit {revision}\n{detail}".rstrip() if revision else "")
        self.checkout.setEnabled(self.library.source(self.selected).is_dir())
        recipe = recipe_for(self.selected)
        supports_prepared = recipe is not None and bool(recipe.prepared_wine_env)
        prepared = self._prepared_prefix()
        self.prefix.setEnabled(supports_prepared or self.library.prefix(self.selected).is_dir())
        self.prefix.setText(
            "Prepared prefix ✓" if prepared is not None else "Wine prefix…" if supports_prepared else "Open prefix"
        )
        self.prefix.setToolTip(str(prepared) if prepared is not None else "")
        self._refresh_actions()

    def _refresh_install_cards(self, installed: tuple[Project, ...]):
        for key, card in self.install_cards.items():
            project = card.project
            card.setVisible(project not in installed)
            state = self.states.get(key, "")
            has_checkout = (self.library.source(project) / ".git").exists()
            if project.upstream_unavailable and not has_checkout:
                status = "Upstream unavailable"
            elif state:
                status = state
            else:
                status = "Downloaded, not built" if has_checkout else ""
            card.status.setText(status)
            card.install.setText("Retry" if state in {"Failed", "Needs setup", "Stopped"} or has_checkout else "Install")
            card.install.setToolTip(project.upstream_unavailable or (
                f"Download {project.name}'s newest release from GitHub and set it up."
                if project.release is not None else
                f"Choose the folder the {project.bundle_name} zip was extracted to, then build its layers."
                if project.bundle else "Clone the upstream source and build it."
            ))
            card.repository.setEnabled(bool(project.page) and not project.upstream_unavailable)
            card.repository.setToolTip(_no_repository(project))
        self.all_installed.setVisible(all(card.isHidden() for card in self.install_cards.values()))

    def _refresh_warmup_layers(self, installed: tuple[Project, ...]):
        layers = [project for project in installed if (recipe := recipe_for(project)) and recipe.warmup]
        current = self.warm_layer.currentData()
        self.warm_layer.blockSignals(True)
        self.warm_layer.clear()
        for project in layers:
            self.warm_layer.addItem(project.name, project)
        if not layers:
            self.warm_layer.addItem("No installed layer has a warm-up")
        preferred = self.warm_key and next((p for p in layers if p.key == self.warm_key), None)
        chosen = preferred or (current if current in layers else self.selected if self.selected in layers else None)
        if chosen is not None:
            self.warm_layer.setCurrentIndex(layers.index(chosen))
        self.warm_layer.blockSignals(False)
        self._update_warm_card()

    def _warm_layer_chosen(self):
        project = self.warm_layer.currentData()
        if project is not None and project != self.selected:
            # Warm-up uses the layer's own Proton, prefix and launch settings, which follow the selection.
            self._select(project)
        self._update_warm_card()

    def _open_warmup(self, project: Project):
        self._show_page(WARMUP_PAGE)
        index = self.warm_layer.findText(project.name)
        if index >= 0:
            self.warm_layer.setCurrentIndex(index)
        self._update_warm_card()

    def _update_selected(self):
        if self.selected.bundle and self.selected.release is None:
            self._install(self.selected)
        else:
            self._start((self.selected,), "update")

    def _choose_bundle(self, project: Project) -> Path | None:
        """Ask for the folder a bundle's zip was extracted to; None when cancelled or not that folder."""
        picked = QFileDialog.getExistingDirectory(
            self, f"Choose the folder the {project.bundle_name} zip was extracted to", str(Path.home()),
        )
        if not picked:
            return None
        root = self.library.bundle_root(project, Path(picked))
        if root is None:
            QMessageBox.warning(
                self, f"Not the {project.bundle_name} folder",
                f"{picked} has no {project.bundle} folder with {project.bundle_marker} in it.\n\nChoose the folder you extracted "
                f"the official {project.bundle_name} zip to, the one that holds "
                + ", ".join(sorted({p.bundle for p in PROJECTS if p.bundle_name == project.bundle_name}))
                + ".",
            )
            return None
        return Path(picked)

    def _install(self, project: Project):
        bundle_folder = None
        projects = (project,)
        if project.bundle and project.release is None:
            bundle_folder = self._choose_bundle(project)
            if bundle_folder is None:
                return
            # Every layer of the zip that runs here and that it holds, the one asked for first.
            projects = (project, *(
                other for other in self.project_list.projects()
                if other is not project and other.bundle_name == project.bundle_name and recipe_for(other) is not None
                and self.library.bundle_root(other, bundle_folder) is not None
            ))
        install_tools = False
        if self.build_tools_card is not None:
            self._refresh_build_tools()
            if winsetup.missing(self.build_tools):
                if not self._confirm_build_tools(f"{project.name} needs build tools that are not installed yet."):
                    return
                install_tools = True
        # The source is cloned or imported and scanned first; it builds once its review is accepted.
        self._start(projects, "scan", install_tools=install_tools, bundle_folder=bundle_folder)

    def _confirm_install(self, entries: list) -> bool:
        from .review_ui import InstallReview

        return InstallReview(self, entries).exec() == QDialog.DialogCode.Accepted

    def _show_install_review(self):
        scanned, self._scanned = self._scanned, []
        if not scanned or self._busy():
            return
        entries = [(self._project(key), revision, findings) for key, revision, findings in scanned]
        if not self._confirm_install(entries):
            self._set_summary("Install cancelled")
            return
        projects = tuple(project for project, _, _ in entries)
        self._installing.update(project.key for project in projects)
        self._start(projects, "build")

    def _confirm_update(self, project: Project, changes, findings: list) -> bool:
        from .review_ui import ChangesWindow

        return ChangesWindow(self, project, changes, findings).exec() == QDialog.DialogCode.Accepted

    def _busy(self) -> bool:
        """A job is running that a new one would not interrupt: a startup check or measure may run beside a window,
        and the job its answer starts takes the startup job's place."""
        return self.thread is not None and not self._startup_check_running

    def _show_changes(self):
        result, self._changes = self._changes, None
        if result is None or self._busy():
            return
        key, (changes, findings) = result
        project = self._project(key)
        if self._confirm_update(project, changes, findings):
            self._start((project,), "update")

    def _refresh_build_tools(self):
        if self.build_tools_card is None:
            return
        self.build_tools = winsetup.detect()
        self._winget = winsetup.winget()
        self.build_tools_card.update_tools(self.build_tools, self._winget is not None)

    def _install_build_tools(self):
        self._refresh_build_tools()
        if winsetup.missing(self.build_tools) and self._confirm_build_tools("Install the missing build tools?"):
            self._start((), "tools", install_tools=True)

    def _agree_to_dlss_files(self, projects: tuple[Project, ...]) -> bool:
        """Whether this build may fetch NVIDIA's DLSS files: asked once, then remembered when the answer is yes."""
        if not any(self.library.needs_dlss_files(project) for project in projects):
            return False
        if self.settings.value("downloads/nvidiaStreamline", False, type=bool):
            return True
        box = QMessageBox(self)
        box.setWindowTitle("DLSS files")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText("Download NVIDIA's DLSS files?")
        box.setInformativeText(
            "DLSS and DLSS frame generation need NVIDIA Streamline 2.14.16: 8 files, about 70 MB, from NVIDIA's own "
            "GitHub release, and Ray Reconstruction (Broadside-RT, VODKA and larp-more-better) 2 more, about 46 MB. "
            "They are NVIDIA's files under NVIDIA's license, which is saved beside them, and each is "
            "checked against the copy the launcher was tested with.\n\n"
            "Without them the game runs with its own upscaling and no frame generation."
        )
        download = box.addButton("Download", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(download)
        box.exec()
        agreed = box.clickedButton() is download
        if agreed:
            self.settings.setValue("downloads/nvidiaStreamline", True)
        return agreed

    def _agree_to_amd_files(self, projects: tuple[Project, ...]) -> bool:
        """Whether this build may fetch AMD's FidelityFX files: asked once, then remembered when the answer is yes."""
        if not any(self.library.needs_amd_files(project) for project in projects):
            return False
        if self.settings.value("downloads/amdFidelityFX", False, type=bool):
            return True
        box = QMessageBox(self)
        box.setWindowTitle("FidelityFX files")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText("Download AMD's FidelityFX files?")
        box.setInformativeText(
            "FSR upscaling and FSR 3 frame generation need AMD's FidelityFX SDK 2.4.0: 3 signed DLLs, about 83 MB, "
            "from AMD's own GitHub repository. They are AMD's files under AMD's MIT license, which is saved beside "
            "them, and each is checked against the copy the launcher was tested with.\n\n"
            "Without them, turn the layer's FSR upscaling off (for RAZDA4A ENGINE, add VICTORY_FSR_PC=0 to Launch options): the game then runs with its own upscaling."
        )
        download = box.addButton("Download", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(download)
        box.exec()
        agreed = box.clickedButton() is download
        if agreed:
            self.settings.setValue("downloads/amdFidelityFX", True)
        return agreed

    def _agree_to_xess_files(self, projects: tuple[Project, ...]) -> bool:
        """Whether this build may fetch Intel's XeSS files: asked once, then remembered when the answer is yes."""
        if not any(self.library.needs_xess_files(project) for project in projects):
            return False
        if self.settings.value("downloads/intelXeSS", False, type=bool):
            return True
        box = QMessageBox(self)
        box.setWindowTitle("XeSS files")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText("Download Intel's XeSS files?")
        box.setInformativeText(
            "XeSS upscaling and frame generation, which also run on NVIDIA and AMD cards, need Intel's XeSS 3.0.2: 3 "
            "DLLs, about 70 MB, from Intel's own GitHub release. They are Intel's files under Intel's license, which "
            "is saved beside them, and each is checked against the copy the launcher was tested with.\n\n"
            "Without them the game runs the same, with XeSS not working in its F10 menu."
        )
        download = box.addButton("Download", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(download)
        box.exec()
        agreed = box.clickedButton() is download
        if agreed:
            self.settings.setValue("downloads/intelXeSS", True)
        return agreed

    def _confirm_build_tools(self, lead: str) -> bool:
        """Ask before installing anything. Returns whether to go ahead with winget."""
        needed = winsetup.missing(self.build_tools)
        names = "\n".join(f"• {tool.name}, {tool.size}" for tool in needed)
        box = QMessageBox(self)
        box.setWindowTitle("Build tools")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(lead)
        if self._winget is None:
            box.setInformativeText(
                f"{names}\n\nwinget (App Installer) is not available on this PC, so the launcher cannot install "
                "them for you. Open their download pages, install them, then choose Check again."
            )
            pages = box.addButton("Open download pages", QMessageBox.ButtonRole.AcceptRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            if box.clickedButton() is pages:
                for tool in needed:
                    open_url(QUrl(winsetup.MANUAL_URLS[tool.key]))
            return False
        box.setInformativeText(
            f"Sunset Launcher will install these with winget:\n{names}\n\n"
            "Installing accepts each package's license terms. Windows asks for administrator permission. The C++ "
            "Build Tools are the largest and take a while. Progress shows in Activity."
        )
        install = box.addButton("Install", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(install)
        box.exec()
        return box.clickedButton() is install

    def _warm_key(self, project: Project) -> str:
        return f"warmup/{project.key}"

    def _last_warmup(self, project: Project) -> tuple[str, str, str]:
        key = self._warm_key(project)
        return tuple(self.settings.value(f"{key}/{name}", "", type=str) for name in ("revision", "game", "time"))

    def _needs_warmup(self, project: Project, game: str) -> bool:
        recipe = recipe_for(project)
        if recipe is None or not recipe.warmup:
            return False
        revision, warmed_game, _ = self._last_warmup(project)
        return revision != self.library.revision(project) or warmed_game != game

    def _warm_button_clicked(self):
        if self.warm_key is not None:
            self._toggle_warm_pause()
            return
        project = self.warm_layer.currentData()
        if project is not None:
            if project != self.selected:
                self._select(project)
            self._start((project,), "warm")

    def _toggle_warm_pause(self):
        """Freeze or continue the warm-up's processes, the Proton container and Wine included."""
        if self.worker is None:
            return
        runner = self.worker.runner
        if self.warm_tracker.paused:
            if runner.resume():
                self.warm_tracker.resume()
                self._set_summary("Warm-up resumed")
        elif runner.pause():
            self.warm_tracker.pause()
            self._set_summary("Warm-up paused")
        self._update_warm_card()

    def _update_memory(self):
        if self.pages.currentIndex() != WARMUP_PAGE and self.warm_key is None:
            return
        if self.warm_key is not None:
            # Elapsed time and the estimate move on between Victory's ten-second progress lines.
            self._update_warm_card()
        self.warm_stats["free"].setText(format_bytes(available_memory()))
        pid = self.worker.runner.pid if self.warm_key is not None and self.worker is not None else None
        used = process_tree_memory(pid) if pid else None
        self.warm_stats["used"].setText(format_bytes(used) if used is not None else "—")

    def _update_warm_card(self):
        if not hasattr(self, "warm_button"):
            return
        project = next((item for item in PROJECTS if item.key == self.warm_key), None) or self.warm_layer.currentData()
        recipe = recipe_for(project) if project is not None else None
        game = self.game.text().strip()
        self.warm_game.setText(game or "Choose a shared game path in Library or with Change…")
        self.warm_game.setToolTip(game)
        active = self.warm_key is not None
        tracker = self.warm_tracker
        progress = tracker.progress if active or self.warm_outcome else None
        kind = recipe.warmup_progress if recipe is not None else "none"
        self.warm_note.setText({
            "total": "Shows overall progress and time left.",
            "file": "Works through the game's files one at a time. Progress and time left are for the current file.",
            "count": "Reports how many shaders are cached so far, without a total, so there is no time left estimate. "
                     "Pipelines, when they follow, show a total and time left.",
            "none": "Prepares shaders with its own per-title profiles and reports no counts. Follow it in Activity.",
        }[kind] if recipe is not None and recipe.warmup else WARMUP_HINT)
        self.warm_captions["left"].setText("Time left (file)" if kind == "file" else "Time left")
        self.warm_subject.setText(project.name if project is not None else "")
        self.warm_pipelines.setEnabled(recipe is not None and bool(recipe.warmup_pipelines))
        paused = active and tracker.paused
        if paused:
            self.warm_title.setText("Paused")
        elif active:
            self.warm_title.setText(
                "Making GPU pipelines" if progress is not None and progress.unit == "pipelines" else "Warming up shaders"
            )
        elif self.warm_outcome:
            self.warm_title.setText(self.warm_outcome)
        else:
            self.warm_title.setText("Ready to warm up")
        fraction = tracker.fraction if progress is not None else None
        if active and fraction is None:
            self.warm_bar.setRange(0, 0)
            self.warm_percent.setText("")
        else:
            self.warm_bar.setRange(0, 1000)
            if self.warm_outcome == "Warm-up finished" and fraction is None:
                fraction = 1.0
            self.warm_bar.setValue(int((fraction or 0) * 1000))
            self.warm_percent.setText(f"{fraction:.0%}" if fraction is not None else "")
        if progress is not None:
            unit = progress.unit
            done = f"{progress.done:,} / {progress.total:,}" if progress.total is not None else f"{progress.done:,}"
            self.warm_stats["done"].setText(done)
            speed = tracker.speed
            self.warm_stats["speed"].setText(f"{speed:,.0f} {unit}/s" if speed is not None else "—")
            self.warm_stats["left"].setText(format_duration(tracker.seconds_left) if active and not paused else "—")
        else:
            for key in ("done", "speed", "left"):
                self.warm_stats[key].setText("—")
        if active:
            # One word where the stage and its unit are the same, as with pipelines.
            stage = tuple(dict.fromkeys((progress.stage, progress.unit))) if progress is not None else ("Starting",)
            if paused:
                stage = ("Paused: Resume continues it, Cancel stops it", *stage)
            self.warm_stage.setText(" · ".join(filter(None, (*stage, f"{format_duration(tracker.elapsed)} elapsed"))))
        elif project is not None:
            revision, warmed_game, when = self._last_warmup(project)
            if revision and warmed_game == game and revision == self.library.revision(project):
                self.warm_stage.setText(f"Warmed up for this game on {when}. Run it again to pick up new shaders.")
            elif revision and warmed_game == game:
                self.warm_stage.setText("The layer changed since its last warm-up for this game.")
            else:
                self.warm_stage.setText("Not warmed up for this game yet.")
        else:
            self.warm_stage.setText("")
        self.warm_button.setText(("Resume" if paused else "Pause") if active else "Warm up")
        self.warm_button.setToolTip(
            "Continue the warm-up." if paused else
            "Freeze the warm-up where it is. Its processes keep their memory until you resume or cancel."
            if active else self.warm_button.toolTip()
        )
        self.warm_cancel.setVisible(active)
        # This runs every second during a warm-up: restyle the button only when its look changes.
        if self.warm_button.objectName() != ("" if active else "primary"):
            self.warm_button.setObjectName("" if active else "primary")
            self.warm_button.style().unpolish(self.warm_button)
            self.warm_button.style().polish(self.warm_button)
        badge = (f"{fraction:.0%}" if fraction is not None else "…") if active else ""
        self.nav.button(WARMUP_PAGE).set_badge(badge)

    @Slot()
    def _refresh_actions(self):
        if not hasattr(self, "launch"):
            return
        can_start_job = self.thread is None or (
            self._startup_check_running and self._job_after_startup_check is None and not self._close_after_startup_check
        )
        recipe = recipe_for(self.selected)
        proton = self._chosen_proton()
        has_game = bool(self.game.text().strip())
        ready = self.library.revision(self.selected) is not None
        upstream_unavailable = self.selected.upstream_unavailable
        has_checkout = (self.library.source(self.selected) / ".git").exists()
        self.update_all.setEnabled(can_start_job and bool(self._updatable_projects()))
        self.check_updates.setEnabled(self.thread is None and bool(self._built_projects()))
        self.build.setEnabled(can_start_job and recipe is not None and (not upstream_unavailable or has_checkout))
        self.build.setToolTip(
            "Compile the existing local checkout." if upstream_unavailable and has_checkout
            else upstream_unavailable or "Clone on first build, then compile the local checkout."
        )
        self.update.setEnabled(can_start_job and recipe is not None and not upstream_unavailable and has_checkout)
        self.see_changes.setVisible(not self.selected.bundle)
        self.see_changes.setEnabled(can_start_job and recipe is not None and not upstream_unavailable and has_checkout)
        by_hand = self.selected.bundle and self.selected.release is None
        self.update.setText("Import newer zip && build" if by_hand else "Update && build")
        self.update.setToolTip(upstream_unavailable or (
            "Download the newest release from GitHub if it is newer, import it, then set it up."
            if self.selected.release is not None else
            f"Choose the folder a newer {self.selected.bundle_name} zip was extracted to, import it, then compile."
            if by_hand else "Fetch upstream changes, fast-forward the checkout, then compile."
        ))
        self.delete.setEnabled(can_start_job and recipe is not None and self.library.has_build_record(self.selected))
        cache_supported = recipe is not None and recipe.shader_cache is not None
        cache_size = self.shader_sizes.get(self.selected.key)
        self.shader_cache_size.setText(
            "Not measured" if cache_size is None else QLocale().formattedDataSize(cache_size, 1)
        )
        self.shader_section.setVisible(cache_supported or bool(recipe and recipe.warmup))
        self.shader_row.setVisible(cache_supported or bool(recipe and recipe.warmup))
        self.shader_cache_size.setVisible(cache_supported)
        self.clear_shaders.setVisible(cache_supported)
        self.measure_shaders.setVisible(cache_supported)
        self.measure_shaders.setEnabled(can_start_job and cache_supported)
        self.open_warmup.setVisible(recipe is not None and bool(recipe.warmup))
        if self.build_tools_card is not None:
            self.build_tools_card.install.setEnabled(can_start_job)
        for card in self.install_cards.values():
            unavailable = card.project.upstream_unavailable and not (self.library.source(card.project) / ".git").exists()
            card.install.setEnabled(can_start_job and recipe_for(card.project) is not None and not unavailable)
        if hasattr(self, "look_up"):
            self.look_up.setEnabled(can_start_job)
        for card in self.custom_cards.values():
            card.build.setEnabled(can_start_job and recipe_for(card.project) is not None)
            for widget in (card.detect, card.remove, card.edit):
                widget.setEnabled(self.thread is None)
        if hasattr(self, "warm_button"):
            layer = self.warm_layer.currentData()
            layer_recipe = recipe_for(layer) if layer is not None else None
            warm_ready = (
                can_start_job and layer is not None and has_game
                and (layer_recipe.runtime != "proton" or self._chosen_proton() is not None)
            )
            self.warm_button.setEnabled(self.warm_key is not None or bool(warm_ready))
            if self.warm_key is None:  # During a warm-up the card sets Pause or Resume's tip.
                self.warm_button.setToolTip(
                "Choose a shared game path first." if not has_game
                else "Select a Proton version for this layer in Library." if layer_recipe and layer_recipe.runtime == "proton" and self._chosen_proton() is None
                else "Translate this layer's shaders for the shared game, and make its GPU pipelines if ticked below."
                )
        self.clear_shaders.setEnabled(can_start_job and cache_supported and bool(cache_size))
        self.proton.setEnabled(self.proton.count() > 1)
        can_launch = can_start_job and recipe is not None and ready and has_game and (recipe.runtime != "proton" or proton is not None)
        self.launch.setEnabled(can_launch)
        if recipe is None:
            reason = "No build recipe is available for this operating system."
        elif not ready:
            reason = "Build the project before launching."
        elif not has_game:
            reason = "Choose a shared game path."
        elif recipe.runtime == "proton" and proton is None:
            reason = "Select an installed Proton version."
        else:
            reason = "Launch the shared game." if self.selected.game_input == "either" else "Launch the shared game executable."
        self.launch.setToolTip(reason)

    def _shared_game_controls(self) -> QHBoxLayout:
        controls = QHBoxLayout()
        title = label("Shared game path")
        title.setProperty("fieldLabel", True)
        controls.addWidget(title)
        self.game = QLineEdit(self._saved_game_path())
        title.setBuddy(self.game)
        self.game.setPlaceholderText("Choose a game executable for all projects…")
        self.game.setToolTip("All projects share this path. The VIctory-xmem layers can also use a game folder.")
        self.game.textChanged.connect(self._refresh_actions)
        self.game.textChanged.connect(self._update_warm_card)
        self.game.editingFinished.connect(self._save_game)
        controls.addWidget(self.game, 1)
        self.browse = button("Browse…")
        self.browse.clicked.connect(lambda: self._browse_game(self.browse))
        controls.addWidget(self.browse)
        return controls

    def _saved_game_path(self) -> str:
        if self.settings.contains("gamePath"):
            return self.settings.value("gamePath", "", type=str)

        legacy_order = dict.fromkeys((self.selected.key, *(project.key for project in PROJECTS)))
        paths = [self.settings.value(f"game/{key}", "", type=str).strip() for key in legacy_order]
        paths = [path for path in paths if path]
        # An executable can be reused by every project. Keep the selected project's path first among matches.
        path = next((path for path in paths if isfile(expanduser(path))), None)
        if path is None:
            path = next((path for path in paths if isdir(expanduser(path))), paths[0] if paths else "")
        self.settings.setValue("gamePath", path)
        return path

    def _save_game(self):
        self.settings.setValue("gamePath", self.game.text().strip())

    def _save_project_order(self):
        self.settings.setValue("projectOrder", [project.key for project in self.project_list.projects()])
        self.settings.sync()

    def _updatable_projects(self) -> tuple[Project, ...]:
        # A bundle chosen by hand has no upstream to fetch or check: a newer zip is chosen with its own Update.
        return tuple(
            project for project in self._installed_projects()
            if not project.upstream_unavailable and (not project.bundle or project.release is not None)
        )

    def _built_projects(self) -> tuple[Project, ...]:
        return tuple(project for project in self._updatable_projects() if self.library.revision(project))

    def _check_for_updates(self):
        self._start(self._built_projects(), "check")

    def _cached_projects(self) -> tuple[Project, ...]:
        return tuple(project for project in self._installed_projects() if recipe_for(project).shader_cache is not None)

    @Slot()
    def _check_for_updates_on_startup(self):
        if not self.isVisible():
            return
        if built := self._built_projects():
            self._start(built, "check", startup=True)
        else:
            self._scan_shaders_on_startup()

    def _scan_shaders_on_startup(self):
        self._startup_scan_pending = False
        self._start(self._cached_projects(), "shader_scan", startup=True)

    def _confirm_delete(self):
        project = self.selected
        if not self.delete.isEnabled():
            return
        box = QMessageBox(QMessageBox.Icon.Warning, "Delete build", f"Delete the {project.name} build?", parent=self)
        box.setInformativeText("This removes recorded build files. Your game files, source checkout and saves are kept.")
        delete = box.addButton("Delete build", QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        if box.clickedButton() is delete:
            self._start((project,), "delete")

    def _confirm_shader_clear(self):
        if not self.clear_shaders.isEnabled():
            return
        project = self.selected
        box = QMessageBox(QMessageBox.Icon.Warning, "Clear shader cache", f"Clear the {project.name} shader cache?", parent=self)
        message = "The project will regenerate shaders and pipelines as needed on future runs."
        box.setInformativeText(message)
        clear = box.addButton("Clear cache", QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        if box.clickedButton() is clear:
            self._start((project,), "shader_clear")

    def _browse_game(self, anchor: QWidget | None = None):
        anchor = anchor or self.browse
        menu = QMenu(self)
        menu.addAction("Choose a game executable…", lambda: self._pick_game(False))
        menu.addAction("Choose a game folder…", lambda: self._pick_game(True))
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))

    def _pick_game(self, directory: bool):
        existing = self.game.text().strip()
        if directory:
            picked = QFileDialog.getExistingDirectory(self, "Choose a game folder", existing)
        else:
            picked, _ = QFileDialog.getOpenFileName(
                self, "Choose a game executable", existing, "Windows executables (*.exe *.EXE);;All files (*)",
            )
        if picked:
            self.game.setText(picked)
            self._save_game()

    def _chosen_proton(self) -> ProtonInstall | None:
        return self.proton.currentData()

    def _restore_proton(self):
        chosen = self.settings.value(f"proton/{self.selected.key}", "", type=str)
        self.proton.blockSignals(True)
        self.proton.setCurrentIndex(next(
            (idx for idx in range(1, self.proton.count()) if str(self.proton.itemData(idx).executable) == chosen),
            0,
        ))
        self.proton.blockSignals(False)

    def _save_proton(self):
        proton = self._chosen_proton()
        self.settings.setValue(f"proton/{self.selected.key}", str(proton.executable) if proton else "")
        self._refresh_actions()

    def scan_proton(self):
        if not proton_supported():
            return
        by_path = {item.executable: item for item in discover_proton()}
        for path in self.settings.value("proton/customPaths", [], type=list):
            if Path(path) not in by_path:
                try:
                    custom = custom_proton(path)
                except (OSError, ValueError):
                    continue
                by_path[custom.executable] = custom

        self.proton.blockSignals(True)
        self.proton.clear()
        self.proton.addItem("Select an installed version…" if by_path else "No Proton versions found")
        for install in by_path.values():
            self.proton.addItem(f"{install.name} · {install.source}", install)
            self.proton.setItemData(self.proton.count() - 1, str(install.executable), Qt.ItemDataRole.ToolTipRole)
        self.proton.blockSignals(False)
        self._restore_proton()
        self._refresh_actions()

    def _browse_proton(self):
        chosen, _ = QFileDialog.getOpenFileName(self, "Choose the executable proton script")
        if not chosen:
            return
        try:
            install = custom_proton(chosen)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Invalid Proton path", str(error))
            return
        paths = self.settings.value("proton/customPaths", [], type=list)
        path = str(install.executable)
        if path not in paths:
            self.settings.setValue("proton/customPaths", [*paths, path])
        self.settings.setValue(f"proton/{self.selected.key}", path)
        self.scan_proton()

    def _prepared_prefix(self) -> Path | None:
        path = self.settings.value(f"winePrefix/{self.selected.key}", "", type=str)
        return Path(path) if path else None

    def _prefix_action(self):
        recipe = recipe_for(self.selected)
        prefix = self._prepared_prefix()
        active = prefix or self.library.prefix(self.selected)
        if recipe is None or not recipe.prepared_wine_env:
            self._open_folder(active)
            return
        menu = QMenu(self)
        menu.addAction("Choose prepared Wine prefix…", self._choose_prepared_prefix)
        menu.addAction("Open active prefix", lambda: self._open_folder(active)).setEnabled(active.is_dir())
        menu.addAction("Use standard Proton", lambda: self._save_prepared_prefix("")).setEnabled(prefix is not None)
        menu.exec(self.prefix.mapToGlobal(self.prefix.rect().bottomLeft()))

    def _choose_prepared_prefix(self):
        default = self._prepared_prefix() or Path.home()
        chosen = QFileDialog.getExistingDirectory(self, "Choose a prepared Wine prefix", str(default))
        if chosen:
            try:
                prefix = prepared_wine_prefix(Path(chosen))
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Invalid Wine prefix", str(error))
                return
            self._save_prepared_prefix(str(prefix))

    def _save_prepared_prefix(self, path: str):
        self.settings.setValue(f"winePrefix/{self.selected.key}", path)
        self._refresh()

    def _show_setup(self, project: Project):
        recipe = recipe_for(project)
        box = QMessageBox(self)
        box.setWindowTitle(f"{project.name} setup")
        box.setText(f"{project.name} build setup")
        box.setTextFormat(Qt.TextFormat.PlainText)
        instructions = ["Install Git and add the build tools to PATH."]
        if sys.platform == "win32":
            instructions = ["Install missing tools, under Build tools on the Install page, sets up Git, Rust and the "
                            "Visual Studio C++ Build Tools for you."]
        if recipe is None:
            instructions = ["This operating system has no build recipe for this project."]
        else:
            instructions.extend(recipe.requirements)
        box.setInformativeText("\n\n".join(instructions))
        guide = None
        title_guide = None
        if not project.upstream_unavailable and project.setup_url:
            guide = box.addButton("Open upstream guide", QMessageBox.ButtonRole.ActionRole)
            if recipe is not None and recipe.launch_url:
                title_guide = box.addButton("Open launch guide", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if guide is not None and box.clickedButton() is guide:
            open_url(QUrl(project.setup_url))
        elif recipe is not None and title_guide is not None and box.clickedButton() is title_guide:
            open_url(QUrl(recipe.launch_url))

    def _show_preset(self, project: Project):
        """List a layer's built-in settings, so Launch options can override one knowingly."""
        recipe = recipe_for(project)
        if recipe is None:
            return
        entries = list(dict(launch_settings(recipe, gpu_vendor())).items())
        if not entries:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(f"{project.name} preset")
        dialog.resize(560, 520)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label(
            f"{project.name} launches with these {len(entries)} settings from its upstream launcher. To change one, add it with a new value to Launch options, such as VICTORY_LOG=warn.",
            "muted", wrap=True,
        ))
        try:
            overrides = parse_launch_options(self.settings.value(f"launchOptions/{project.key}", "", type=str))[0]
        except OperationError:
            overrides = {}
        lines = [
            f"{key}={overrides[key]}    (yours, preset {value})" if key in overrides else f"{key}={value}"
            for key, value in entries
        ]
        listing = QPlainTextEdit("\n".join(lines))
        listing.setObjectName("log")
        listing.setReadOnly(True)
        listing.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(listing, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        copy = buttons.addButton("Copy all", QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(lambda: QApplication.clipboard().setText(
            " ".join(f"{key}={value}" for key, value in entries)
        ))
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def _open_folder(self, path: Path, *, create: bool = False):
        try:
            if create:
                path.mkdir(parents=True, exist_ok=True)
            if not path.is_dir() or not open_url(QUrl.fromLocalFile(str(path))):
                raise OSError(f"Could not open {path}")
        except OSError as error:
            QMessageBox.warning(self, "Folder unavailable", str(error))

    def _start(
        self, projects: tuple[Project, ...], action: str, *, startup: bool = False, install_tools: bool = False,
        bundle_folder: Path | None = None,
    ):
        if not projects and action != "tools":
            return
        if self.thread is not None and (
            not self._startup_check_running or action == "check" or self._job_after_startup_check is not None
            or self._close_after_startup_check
        ):
            return
        self._save_game()
        self._save_launch_options()
        game = self.game.text().strip()
        options = self.launch_options.text().strip()
        if action in {"launch", "warm"}:
            try:
                self.library.game_path(projects[0], game)
            except (OperationError, OSError, ValueError) as error:
                QMessageBox.warning(self, "Game files unavailable", str(error))
                return
            try:
                parse_launch_options(options)
            except OperationError as error:
                QMessageBox.warning(self, "Launch options", str(error))
                return
        uses_layer = action in {"launch", "warm"}
        dlss = action in {"build", "update"} and self._agree_to_dlss_files(projects)
        amd = action in {"build", "update"} and self._agree_to_amd_files(projects)
        xess = action in {"build", "update"} and self._agree_to_xess_files(projects)
        jobs = self.warm_jobs.currentData() or None
        job = Job(
            self.library, projects, action, game, self._chosen_proton(), self._prepared_prefix(), options,
            console_mode=self.console_mode.currentData() if uses_layer else None,
            display_mode=self.display_mode.currentData() if action == "launch" else None,
            frame_rate=self.frame_rate.currentData() if action == "launch" else None,
            hdr=action == "launch" and bool(self.hdr.currentData()),
            picks={key: control.currentData() for key, control in self.picker_controls.items()} if action == "launch" else None,
            warm_jobs=jobs if uses_layer else None,
            warm_first=action == "launch" and self.warm_before_launch.isChecked() and self._needs_warmup(projects[0], game),
            install_tools=install_tools, dlss=dlss, amd=amd, xess=xess,
            # Only a warm-up started here makes pipelines: a launch should not wait for all of them first.
            warm_pipelines=action == "warm" and self.warm_pipelines.isChecked(),
            bundle_folder=bundle_folder,
        )
        if self.thread is not None:
            self._job_after_startup_check = job
            # A startup measure that a job interrupts runs again once that job ends.
            if self.worker is not None and self.worker.action == "shader_scan":
                self._startup_scan_pending = True
            self._stop()
            self._refresh_actions()
            return
        self._begin_job(job, startup=startup)

    def _begin_job(self, job: Job, *, startup: bool = False):
        action = job.action
        shader_job = action in {"shader_scan", "shader_clear"}
        for project in job.projects:
            if action in {"build", "update", "delete"}:
                self.update_checks.pop(project.key, None)
            if shader_job or action == "launch":
                self.shader_sizes.pop(project.key, None)
            if not shader_job and not startup and action != "detect":
                self.states[project.key] = "Queued"
        if job.install_tools:
            self._show_page(ACTIVITY_PAGE)
        self._set_summary(
            "Installing build tools…" if job.install_tools else "Looking up the repository…" if action == "detect"
            else "Job queued" if not startup else "Measuring shader caches…" if shader_job else "Checking for updates…"
        )
        self.stop.setEnabled(True)

        self._startup_check_running = startup
        self.thread = QThread(self)
        self.worker = job
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.execute)
        self.worker.line.connect(self._write_log)
        self.worker.state.connect(self._job_state)
        self.worker.update_check.connect(self._job_update_check)
        self.worker.shader_usage.connect(self._job_shader_usage)
        self.worker.progress.connect(self._job_progress)
        self.worker.warmed.connect(self._job_warmed)
        self.worker.detected.connect(self._job_detected)
        self.worker.setup.connect(lambda name, message: self._setup_needed.append((name, message)))
        self.worker.scanned.connect(lambda key, revision, findings: self._scanned.append((key, revision, findings)))
        self.worker.changes.connect(lambda key, result: setattr(self, "_changes", (key, result)))
        self.worker.complete.connect(self._job_complete)
        self.worker.complete.connect(self.thread.quit)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self._job_finished)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()
        self._refresh()

    @Slot(str)
    def _write_log(self, message: str):
        bar = self.console.verticalScrollBar()
        follow = bar.value() == bar.maximum()
        cursor = QTextCursor(self.console.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(message)
        if follow:
            bar.setValue(bar.maximum())

    @Slot(str, object)
    def _job_progress(self, key: str, progress: WarmupProgress | None):
        if progress is None:
            self.warm_key = key
            self.warm_outcome = ""
            self.warm_tracker.reset()
            self._refresh_warmup_layers(self._installed_projects())
        else:
            self.warm_tracker.update(progress)
        self._update_warm_card()
        self._update_memory()

    @Slot(str, str, str)
    def _job_warmed(self, key: str, revision: str, game: str):
        prefix = f"warmup/{key}"
        self.settings.setValue(f"{prefix}/revision", revision)
        self.settings.setValue(f"{prefix}/game", game)
        self.settings.setValue(f"{prefix}/time", QLocale().toString(QDateTime.currentDateTime(), QLocale.FormatType.ShortFormat))
        self.warm_outcome = "Warm-up finished"
        self.warm_key = None
        self._update_warm_card()

    @Slot(str, str)
    def _job_state(self, key: str, state: str):
        self.states[key] = state
        if state in {"Building", "Updating", "Running", "Deleting", "Checking", "Warming up"}:
            name = next((project.name for project in all_projects() if project.key == key), key)
            self._set_summary(f"{state} {name}")
        self._refresh()

    @Slot(str, str, str)
    def _job_update_check(self, key: str, status: str, detail: str):
        self.update_checks[key] = (status, detail)

    @Slot(str)
    def _job_complete(self, result: str):
        self._last_result = result
        self._set_summary(result)
        self._write_log(f"\n{result}.\n")

    @Slot(str, object)
    def _job_shader_usage(self, key: str, size: int):
        self.shader_sizes[key] = size
        self._refresh_actions()

    @Slot()
    def _job_finished(self):
        # finished is emitted just before the thread exits. Let it exit before a deferred close quits the app.
        if self.thread is not None:
            self.thread.wait()
        installed_tools = self.worker is not None and self.worker.install_tools
        self.thread = None
        self.worker = None
        if self.pages.currentIndex() == SAVES_PAGE:
            self.saves_page.refresh()
        if installed_tools:
            self._refresh_build_tools()
        self._startup_check_running = False
        self.states = {key: state for key, state in self.states.items() if state in {"Failed", "Needs setup", "Stopped"}}
        self.stop.setEnabled(False)
        if self.warm_key is not None:
            # The warm-up ended without finishing: stopped, failed, or skipped by its launch.
            self.warm_outcome = "Warm-up stopped" if self._last_result == "Stopped" else "Warm-up did not finish"
            self.warm_key = None
        newly_installed = [key for key in self._installing if self.library.revision(self._project(key)) is not None]
        self._installing.clear()
        if newly_installed:
            self._set_summary(f"{self._project(newly_installed[-1]).name} installed")
            self._select(self._project(newly_installed[-1]))
        if self._close_after_startup_check:
            self._close_after_startup_check = False
            self.close()
            return
        if self._detected is not None:
            QTimer.singleShot(0, self, self._show_detected)
        if self._setup_needed:
            QTimer.singleShot(0, self, self._show_setup_needed)
        if self._scanned:
            QTimer.singleShot(0, self, self._show_install_review)
        if self._changes is not None:
            QTimer.singleShot(0, self, self._show_changes)
        job, self._job_after_startup_check = self._job_after_startup_check, None
        if job is not None:
            self._begin_job(job)
            return
        if self._startup_scan_pending and self.isVisible():
            self._scan_shaders_on_startup()
            if self.thread is not None:
                return
        self._refresh()

    def _show_setup_needed(self):
        """Say what a build needs installed and the commands that install it, rather than only in Activity."""
        needed, self._setup_needed = dict(self._setup_needed), []
        if not needed:
            return
        names = ", ".join(needed)
        messages = list(dict.fromkeys(needed.values()))
        box = QMessageBox(QMessageBox.Icon.Information, "Something to install first",
                          f"{names} {'needs' if len(needed) == 1 else 'need'} something installed first.", parent=self)
        box.setInformativeText("\n\n".join(messages))
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        commands = [line.strip() for message in messages for line in message.splitlines() if line.startswith("  ")]
        copy = box.addButton("Copy commands", QMessageBox.ButtonRole.ActionRole) if commands else None
        box.addButton(QMessageBox.StandardButton.Close)

        def clicked(button):
            if button is copy:
                QApplication.clipboard().setText("\n".join(commands))
                self._set_summary("Install commands copied")

        box.buttonClicked.connect(clicked)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setup_box = box
        box.open()

    def _set_summary(self, text: str):
        self.summary.setText(text)
        self.summary.setToolTip(text)

    @staticmethod
    def _project(key: str) -> Project:
        return next(project for project in all_projects() if project.key == key)

    def _stop(self):
        if self.warm_tracker.paused:
            self.warm_tracker.resume()
        if self.worker is not None:
            self.stop.setEnabled(False)
            self._set_summary("Stopping…")
            self.worker.runner.cancel()

    def showEvent(self, event: QShowEvent):
        super().showEvent(event)
        if self._initial_check_pending:
            self._initial_check_pending = False
            QTimer.singleShot(0, self, self._check_for_updates_on_startup)

    def closeEvent(self, event: QCloseEvent):
        if self.thread is not None:
            event.ignore()
            if self._startup_check_running:
                self._close_after_startup_check = True
                self._job_after_startup_check = None
                self._stop()
                self._refresh_actions()
                return
            answer = QMessageBox.question(
                self, "Job still running", "Stop the current job? You can close the launcher once it stops.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._stop()
            return
        self._save_game()
        self._save_launch_options()
        self.settings.sync()
        super().closeEvent(event)
