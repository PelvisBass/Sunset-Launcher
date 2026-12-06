"""Windows that show what a layer's source holds before it builds: the scan a catalog layer gets on install, and the
changes an update would bring."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget,
)

from .backend import Changes
from .catalog import Project
from .custom import Finding
from .ui import button, label

CAUTION = ("Building runs this source's code on your PC, with your permissions. The launcher only read its files for "
           "common signs of trouble, which is not a security review.")


def _heading(text: str) -> QLabel:
    heading = label(text.upper(), "section")
    heading.setContentsMargins(0, 8, 0, 0)
    return heading


def _line(text: str, color: str) -> QLabel:
    widget = label(text, wrap=True)
    widget.setStyleSheet(f"color: {color};")
    return widget


def add_findings(layout: QVBoxLayout, findings: list[Finding], quiet: str = "Nothing stood out.") -> bool:
    """List findings, warnings first. True when there is a warning to acknowledge."""
    ordered = sorted(findings, key=lambda finding: finding.level != "warning")
    for finding in ordered:
        warning = finding.level == "warning"
        layout.addWidget(_line(("⚠  " if warning else "•  ") + finding.text, "#ffafa8" if warning else "#d6b8cc"))
    if not findings:
        layout.addWidget(_line(f"•  {quiet}", "#d6b8cc"))
    return any(finding.level == "warning" for finding in findings)


def _listing(lines: tuple[str, ...] | list[str], height: int) -> QPlainTextEdit:
    widget = QPlainTextEdit("\n".join(lines))
    widget.setObjectName("log")
    widget.setReadOnly(True)
    widget.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    widget.setMinimumHeight(height)
    return widget


class _Window(QDialog):
    def __init__(self, parent: QWidget | None, title: str, size: tuple[int, int]):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(*size)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("installPage")
        self.body = QVBoxLayout(page)
        self.body.setContentsMargins(20, 18, 20, 12)
        self.body.setSpacing(8)
        scroll.setWidget(page)
        outer.addWidget(scroll, 1)
        self.buttons = QHBoxLayout()
        self.buttons.setContentsMargins(20, 0, 20, 0)
        self.buttons.addStretch()
        outer.addLayout(self.buttons)
        self.trust: QCheckBox | None = None

    def _finish(self, go_text: str, warned: bool):
        cancel = button("Cancel", quiet=True)
        cancel.clicked.connect(self.reject)
        self.go = button(go_text, primary=True)
        self.go.clicked.connect(self.accept)
        self.buttons.addWidget(cancel)
        self.buttons.addWidget(self.go)
        if warned:
            self.trust = QCheckBox("I looked at the warnings and trust this source")
            self.body.addWidget(self.trust)
            self.go.setEnabled(False)
            self.trust.toggled.connect(self.go.setEnabled)
        self.body.addStretch()


class InstallReview(_Window):
    """Each layer's source as cloned or imported, scanned before anything of it runs."""

    def __init__(self, parent: QWidget | None, entries: list[tuple[Project, str, list[Finding]]]):
        names = ", ".join(project.name for project, _, _ in entries)
        super().__init__(parent, f"Install {names}", (720, 560))
        self.body.addWidget(label("Before you build", "projectTitle"))
        self.body.addWidget(label(CAUTION, "muted", wrap=True))
        warned = False
        for project, revision, findings in entries:
            self.body.addWidget(_heading(project.name))
            where = project.repository or f"the {project.bundle_name or project.name} zip"
            self.body.addWidget(label(" · ".join(filter(None, (where, revision[:10] and f"commit {revision[:10]}"))),
                                      "rowDetail", wrap=True))
            warned = add_findings(self.body, findings) or warned
        self._finish("Build", warned)


class ChangesWindow(_Window):
    """What an update would bring: upstream's commits since the build, the files they change and what stands out in
    the lines they add."""

    def __init__(self, parent: QWidget | None, project: Project, changes: Changes, findings: list[Finding]):
        super().__init__(parent, f"{project.name} changes", (820, 720))
        count = len(changes.commits) + changes.more
        self.body.addWidget(label(project.name, "projectTitle"))
        self.body.addWidget(label(
            f"Built from {changes.current[:10]} · upstream at {changes.latest[:10]}", "rowDetail", wrap=True))
        if not count:
            self.body.addWidget(_line("•  Your build is up to date: upstream has nothing new.", "#9ce1ce"))
            close = button("Close", primary=True)
            close.clicked.connect(self.reject)
            self.buttons.addWidget(close)
            self.body.addStretch()
            self.go = None
            return
        self.body.addWidget(_heading(f"{count} new commit{'s' if count != 1 else ''}"))
        commits = list(changes.commits)
        if changes.more:
            commits.append(f"… and {changes.more} earlier")
        self.body.addWidget(_listing(commits, 180))
        self.body.addWidget(_heading("Files changed"))
        self.body.addWidget(_listing(changes.files, 150))
        self.body.addWidget(_heading("Before you update"))
        self.body.addWidget(label(CAUTION, "muted", wrap=True))
        warned = add_findings(self.body, findings, "Nothing stood out in the added lines.")
        if changes.truncated:
            self.body.addWidget(_line("•  This update is too large to read all of it: only its first 8 MB of changes "
                                      "were checked.", "#ffcf9a"))
        self._finish("Update && build", warned)
