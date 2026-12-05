"""The Custom page's widgets: a card for each custom layer, and the window that shows a detected recipe to check and
change before it builds."""

from __future__ import annotations

import json
import re
import shlex
import sys
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QScrollArea, QVBoxLayout, QWidget,
)

from .backend import recipe_for
from .catalog import Project, Recipe, Step
from .custom import Finding, Saved, project_from_data, to_data
from .ui import button, initials_badge, label

HOST = "windows" if sys.platform == "win32" else sys.platform
RUNTIMES = (
    ("proton", "A Windows program, run with Proton"),
    ("native", "A program for this system"),
    ("managed", "Its own launcher (it runs Proton itself)"),
) if HOST == "linux" else (
    ("native", "A Windows program"),
    ("managed", "Its own launcher"),
)


class CustomCard(QFrame):
    """A custom layer on the Custom page: what it is, and buttons to build, change, look up again and remove it."""

    def __init__(self, project: Project, kind: str):
        super().__init__()
        self.project = project
        self.setObjectName("installCard")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 13, 14, 13)
        layout.setSpacing(13)
        self.badge = initials_badge(project)
        layout.addWidget(self.badge, alignment=Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        heading = QHBoxLayout()
        heading.setSpacing(9)
        self.title = label(project.name, "rowTitle")
        heading.addWidget(self.title)
        self.kind = label(kind, "rowDetail")
        heading.addWidget(self.kind, 1, Qt.AlignmentFlag.AlignBottom)
        self.status = label("", "status")
        heading.addWidget(self.status)
        text.addLayout(heading)
        self.description = label(project.description, "muted", wrap=True)
        text.addWidget(self.description)
        self.address = label(project.repository + (f" · {project.branch}" if project.branch else ""), "rowDetail")
        self.address.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text.addWidget(self.address)
        actions = QHBoxLayout()
        actions.setSpacing(4)
        self.build = button("Build", primary=True)
        self.edit = button("Edit", quiet=True)
        self.edit.setToolTip("Change how it builds and launches.")
        self.detect = button("Look up again", quiet=True)
        self.detect.setToolTip("Fetch the repository again and work out its recipe anew.")
        self.repository = button("Repository ↗", quiet=True)
        self.remove = button("Remove", quiet=True)
        self.remove.setToolTip("Remove the layer, its build and its checkout.")
        for widget in (self.build, self.edit, self.detect, self.repository, self.remove):
            actions.addWidget(widget)
        actions.addStretch()
        text.addSpacing(6)
        text.addLayout(actions)
        layout.addLayout(text, 1)

    def show_project(self, project: Project, kind: str):
        self.project = project
        self.title.setText(project.name)
        self.kind.setText(kind)
        self.description.setText(project.description)
        self.address.setText(project.repository + (f" · {project.branch}" if project.branch else ""))


def _command_text(command: tuple[str, ...]) -> str:
    """A command as one line, quoting only the parts that need it ({artifact} and the like stay bare)."""
    return " ".join(shlex.quote(part) if not part or re.search(r"[\s'\"\\;&|<>$`]", part) else part for part in command)


def _command(text: str) -> tuple[str, ...]:
    return tuple(shlex.split(text, posix=True)) if text.strip() else ()


class ReviewDialog(QDialog):
    """A layer's recipe for this system, to check before it builds: what detection found, what it guessed, what the
    repository runs and fetches while building, and the fields that decide how it builds and starts."""

    def __init__(self, parent: QWidget | None, saved: Saved, findings: list[Finding] | None, *, revision: str = "",
                 new: bool = True, replaces_edits: bool = False):
        super().__init__(parent)
        self.saved = saved
        self.project = saved.project
        self.build_after = False
        project = saved.project
        self.setWindowTitle(f"Add {project.name}" if new else f"Edit {project.name}")
        self.resize(760, 820)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("installPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 12)
        layout.setSpacing(8)
        scroll.setWidget(page)
        outer.addWidget(scroll, 1)

        layout.addWidget(label(project.name, "projectTitle"))
        detail = " · ".join(filter(None, (saved.kind, project.repository, revision[:10] and f"commit {revision[:10]}")))
        layout.addWidget(label(detail, "rowDetail", wrap=True))
        if replaces_edits:
            layout.addWidget(self._line("This recipe was worked out again: saving it replaces the changes you made.", "#ffcf9a"))

        if saved.found:
            layout.addWidget(self._heading("Found"))
            for line in saved.found:
                layout.addWidget(self._line(f"✓  {line}", "#9ce1ce"))
        if saved.guesses:
            layout.addWidget(self._heading("Check"))
            for line in saved.guesses:
                layout.addWidget(self._line(f"?  {line}", "#ffcf9a"))

        self.trust: QCheckBox | None = None
        if findings is not None:
            layout.addWidget(self._heading("Before you build"))
            layout.addWidget(label(
                "Building runs this repository's code on your PC, with your permissions. The launcher only read its "
                "files for common signs of trouble, which is not a security review: add layers from people you trust.",
                "muted", wrap=True,
            ))
            warnings = [finding for finding in findings if finding.level == "warning"]
            for finding in findings:
                layout.addWidget(self._line(("⚠  " if finding.level == "warning" else "•  ") + finding.text,
                                            "#ffafa8" if finding.level == "warning" else "#d6b8cc"))
            if not findings:
                layout.addWidget(self._line("•  Nothing stood out.", "#d6b8cc"))
            if warnings:
                self.trust = QCheckBox("I looked at the warnings and trust this repository")
                layout.addWidget(self.trust)

        layout.addWidget(self._heading(f"Recipe for {'Windows' if HOST == 'windows' else 'Linux'}"))
        recipe = recipe_for(project)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.name = QLineEdit(project.name)
        self.description = QLineEdit(project.description)
        self.branch = QLineEdit(project.branch)
        self.branch.setPlaceholderText("The repository's default branch")
        self.runtime = QComboBox()
        for value, text in RUNTIMES:
            self.runtime.addItem(text, value)
        self.dependencies = QLineEdit()
        self.dependencies.setPlaceholderText("Programs the build needs on PATH, such as cargo, cmake")
        self.steps = QPlainTextEdit()
        self.steps.setObjectName("log")
        self.steps.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.steps.setFixedHeight(96)
        self.steps.setPlaceholderText("One command a line, run in the checkout")
        self.artifact = QLineEdit()
        self.artifact.setPlaceholderText("The program the build makes, from the checkout: target/release/layer.exe")
        self.command = QLineEdit()
        self.warmup = QLineEdit()
        self.warmup.setPlaceholderText("Optional: a command that makes the shaders ahead")
        self.prefix = QLineEdit()
        self.prefix.setPlaceholderText("What the layer's switches begin with, such as VICTORY_")
        self.game_input = QComboBox()
        self.game_input.addItem("The game's executable", "file")
        self.game_input.addItem("The game's executable or its folder", "either")
        self.settings_summary = label("", "muted", wrap=True)
        self._load(project)
        self.command.setToolTip(
            "{artifact}: the program · {game}: the game's executable · {game_dir}: its folder · {options}: Launch "
            "options' arguments · {console_mode}: the console picked · {venv_python}: the layer's "
            "Python"
        )
        self.warmup.setToolTip(self.command.toolTip())
        for text, widget in (
            ("Name", self.name), ("Description", self.description), ("Branch", self.branch), ("Runs as", self.runtime),
            ("Build tools", self.dependencies), ("Build steps", self.steps), ("Program", self.artifact),
            ("Launch command", self.command), ("Shader warm-up", self.warmup), ("Switch prefix", self.prefix),
            ("Game", self.game_input),
        ):
            caption = label(text)
            caption.setProperty("fieldLabel", True)
            form.addRow(caption, widget)
        layout.addLayout(form)
        layout.addWidget(self._heading("Launch settings"))
        layout.addWidget(self.settings_summary)
        if recipe is None:
            layout.addWidget(self._line(
                "This layer has no recipe for this system yet: fill in the fields above to make one.", "#ffcf9a"))
        layout.addStretch()

        everything = button("Edit everything as JSON…", quiet=True)
        everything.setToolTip("Every field of the layer and its recipes, launch settings included.")
        everything.clicked.connect(self._edit_json)
        cancel = button("Cancel")
        cancel.clicked.connect(self.reject)
        save = button("Save")
        save.setToolTip("Save the layer without building it.")
        save.clicked.connect(lambda: self._finish(False))
        self.save_build = button("Save and build", primary=True)
        self.save_build.clicked.connect(lambda: self._finish(True))
        self.save_build.setDefault(True)
        row = QHBoxLayout()
        row.setContentsMargins(20, 0, 20, 0)
        row.setSpacing(8)
        row.addWidget(everything)
        row.addStretch()
        for widget in (cancel, save, self.save_build):
            row.addWidget(widget)
        outer.addLayout(row)
        if self.trust is not None:
            self.save_build.setEnabled(False)
            self.trust.toggled.connect(self.save_build.setEnabled)

    @staticmethod
    def _heading(text: str) -> QLabel:
        heading = label(text.upper(), "section")
        heading.setContentsMargins(0, 8, 0, 0)
        return heading

    @staticmethod
    def _line(text: str, color: str) -> QLabel:
        widget = label(text, wrap=True)
        widget.setStyleSheet(f"color: {color};")
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        return widget

    def _summarise(self, recipe: Recipe | None):
        settings = recipe.launch_env if recipe is not None else ()
        modes = recipe.console_modes if recipe is not None else ()
        lines = [f"Console picker: {', '.join(modes)}."] if modes else []
        if settings:
            names = ", ".join(f"{key}={value}" for key, value in settings[:12]) + (" …" if len(settings) > 12 else "")
            lines.append(f"Starts with {len(settings)} settings: {names}.")
        lines.append("Launch options in the Library pass switches (NAME=value) and arguments to the layer; "
                     "game settings are the layer's own in-game menu.")
        self.settings_summary.setText(" ".join(lines))

    def _recipe(self, recipe: Recipe | None) -> Recipe:
        """The recipe with the form's fields in it."""
        commands = [_command(line) for line in self.steps.toPlainText().splitlines() if line.strip()]
        earlier = {step.command: step for step in (recipe.steps if recipe is not None else ())}
        steps = tuple(earlier.get(command) or Step(command, f"Run {command[0]}") for command in commands)
        fields = dict(
            dependencies=tuple(part.strip() for part in self.dependencies.text().replace(";", ",").split(",") if part.strip()),
            steps=steps, artifact=self.artifact.text().strip(), command=_command(self.command.text()),
            runtime=self.runtime.currentData(), warmup=_command(self.warmup.text()),
            setting_prefix=self.prefix.text().strip() or "VICTORY_",
        )
        if recipe is None:
            return Recipe(**fields)
        if not fields["warmup"]:
            fields.update(warmup_pipelines=(), warmup_jobs_arg="", warmup_progress="none")
        return replace(recipe, **fields)

    def _edited_project(self) -> Project:
        project = self.project
        recipe = self._recipe(recipe_for(project))
        return replace(
            project, name=self.name.text().strip() or project.name, description=self.description.text().strip(),
            branch=self.branch.text().strip(), game_input=self.game_input.currentData(),
            recipes={**project.recipes, HOST: recipe},
        )

    def _problems(self, project: Project) -> list[str]:
        recipe = project.recipes[HOST]
        problems = []
        if not recipe.artifact:
            problems.append("Say which program the build makes.")
        if not recipe.command:
            problems.append("Give the launch command.")
        elif "{artifact}" not in recipe.command and recipe.runtime != "managed":
            problems.append("The launch command should start the program: put {artifact} in it.")
        if "{game}" not in recipe.command and "{game_dir}" not in recipe.command:
            problems.append("The launch command never names the game: put {game} where it goes.")
        return problems

    def _finish(self, build: bool):
        try:
            project = self._edited_project()
        except ValueError as error:
            QMessageBox.warning(self, "Recipe", f"A command could not be read: {error}")
            return
        if problems := self._problems(project):
            if build:
                QMessageBox.warning(self, "Recipe incomplete", "\n".join(problems))
                return
            answer = QMessageBox.question(
                self, "Recipe incomplete", "\n".join(problems) + "\n\nSave it anyway, to finish it later?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        changed = project != self.saved.project
        self.saved = replace(self.saved, project=project, edited=self.saved.edited or changed)
        self.build_after = build
        self.accept()

    def _edit_json(self):
        try:
            current = self._edited_project()
        except ValueError:
            current = self.project
        dialog = QDialog(self)
        dialog.setWindowTitle(f"{current.name} as JSON")
        dialog.resize(720, 760)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label(
            "Every field of the layer and of its recipes for Linux and Windows. launch_env is what the layer "
            "starts with; Launch options override it.", "muted", wrap=True,
        ))
        editor = QPlainTextEdit(json.dumps(to_data(current), indent=2, ensure_ascii=False))
        editor.setObjectName("log")
        editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(editor, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(buttons)
        buttons.rejected.connect(dialog.reject)

        def apply():
            try:
                data = json.loads(editor.toPlainText())
                if not isinstance(data, dict):
                    raise ValueError("the layer must be a JSON object")
                data["key"] = current.key
                project = project_from_data(data)
            except (ValueError, TypeError) as error:
                QMessageBox.warning(dialog, "Not saved", f"The JSON could not be read: {error}")
                return
            self.project = project
            self._load(project)
            dialog.accept()

        buttons.accepted.connect(apply)
        dialog.exec()

    def _load(self, project: Project):
        """Show a project's fields again, after its JSON was changed."""
        recipe = recipe_for(project)
        self.name.setText(project.name)
        self.description.setText(project.description)
        self.branch.setText(project.branch)
        self.game_input.setCurrentIndex(max(0, self.game_input.findData(project.game_input)))
        if recipe is not None:
            self.runtime.setCurrentIndex(max(0, self.runtime.findData(recipe.runtime)))
            self.dependencies.setText(", ".join(recipe.dependencies))
            self.steps.setPlainText("\n".join(_command_text(step.command) for step in recipe.steps))
            self.artifact.setText(recipe.artifact)
            self.command.setText(_command_text(recipe.command))
            self.warmup.setText(_command_text(recipe.warmup))
            self.prefix.setText(recipe.setting_prefix)
        for field in (self.name, self.description, self.artifact, self.command, self.warmup):
            field.setCursorPosition(0)
        self._summarise(recipe)
