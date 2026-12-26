"""The window: paste text, check it, fix it, copy it back."""

from __future__ import annotations

import sys
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import (
    QEvent,
    QLibraryInfo,
    QObject,
    QPoint,
    QPointF,
    QRectF,
    QSettings,
    Qt,
    QTime,
    QTimer,
    QTranslator,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QHelpEvent,
    QIcon,
    QKeySequence,
    QPainter,
    QPen,
    QShortcut,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextDocumentLayout,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from . import i18n, look
from . import issues as iss
from .config import Config, load
from .dialogs import ExceptionsDialog
from .engine import CheckResult, EngineError, LanguageTool
from .i18n import _, language_name, ngettext
from .latex import looks_like_latex
from .margin import INSET, Margin, breakable, shown
from .userdata import LANGUAGE_NAMES, UserData, language_of

ICON = Path(__file__).parent / "icon.svg"
LANGUAGES = [("Auto", "auto"), ("Français", "fr"), ("English (US)", "en-US"), ("English (UK)", "en-GB")]
MAX_SUGGESTIONS = 7
NOT_A_WORD = "Not added: a dictionary entry is one word, without spaces, not starting with #."
LINE = round(look.TEXT["lead"] * 1.75)   # from one line of the text to the next
TOP = 34                                 # above the text, and at least on its sides
TEXT_WIDTH = 720                         # a longer line is hard to read


def rules(theme: str) -> str:
    """What only this app has, beside the common look."""
    c = look.THEMES[theme]
    return f"""
QPlainTextEdit, QPlainTextEdit:focus {{ background: {c['ground']}; border: 0; border-radius: 0; padding: 0;
  font-size: {look.TEXT['lead']}px; placeholder-text-color: {c['muted']}; }}
QScrollArea {{ border: 0; }}
QLabel[struck="true"] {{ text-decoration: line-through; }}
QFrame[look="note"] {{ margin: 2px 0; }}
"""


class Bridge(QObject):
    """Carries results from the worker thread back to the window."""
    ready = Signal()
    failed = Signal(str)
    checked = Signal(str, object)
    check_failed = Signal(str)


class Spaced(QPlainTextDocumentLayout):
    """Lines of text further apart. The text and its undo history know nothing of it."""

    def blockBoundingRect(self, block):
        rect = super().blockBoundingRect(block)
        layout = block.layout()
        if not layout.lineCount() or self.document().isEmpty():  # empty: the caret stays on the words of the empty page
            return rect
        if layout.lineAt(0).y() == 0:  # laid out by Qt since the last time
            y = 0.0
            for k in range(layout.lineCount()):
                line = layout.lineAt(k)
                pitch = max(LINE, line.height())
                line.setPosition(QPointF(line.x(), y + (pitch - line.height()) / 2 + 0.01))
                y += pitch
            rect = super().blockBoundingRect(block)
        last = layout.lineAt(layout.lineCount() - 1)
        rect.setHeight(rect.height() + max(0, LINE - last.height()) / 2)
        return rect


class Editor(QPlainTextEdit):
    def __init__(self, window: Window):
        super().__init__()
        self.window_ = window
        self.issues: list[iss.Issue] = []
        self.document().setDocumentLayout(Spaced(self.document()))
        self.document().setDocumentMargin(TOP)
        self.document().contentsChange.connect(self._follow_edit)

    def set_issues(self, issues: list[iss.Issue]) -> None:
        self.issues = issues
        self.viewport().update()

    def _follow_edit(self, pos: int, removed: int, added: int) -> None:
        if self.issues:
            self.issues = iss.shift(self.issues, pos, removed, added)
            self.viewport().update()
        self.window_.text_edited()

    def marks(self) -> list[tuple[iss.Issue, QRectF]]:
        """The issues in view, each with the place of its words: one for each line they are on."""
        found = []
        block, origin = self.firstVisibleBlock(), self.contentOffset()
        ordered = sorted((i for i in self.issues if i.length and i.end > block.position()), key=lambda i: i.offset)
        starts = [i.offset for i in ordered]
        while block.isValid():
            place = self.blockBoundingGeometry(block).translated(origin)
            if place.top() > self.viewport().height():
                break
            layout, first = block.layout(), block.position()
            for issue in ordered[:bisect_right(starts, first + block.length())]:
                if issue.end <= first:
                    continue
                for k in range(layout.lineCount()):
                    line = layout.lineAt(k)
                    start = max(issue.offset - first, line.textStart())
                    end = min(issue.end - first, line.textStart() + line.textLength())
                    if start < end:
                        left, right = sorted((line.cursorToX(start)[0], line.cursorToX(end)[0]))
                        right = min(right, line.x() + line.naturalTextWidth())  # not the space where a line turns
                        found.append((issue, QRectF(place.left() + left, place.top() + line.y(),
                                                    right - left, line.height())))
            block = block.next()
        return found

    def paintEvent(self, e) -> None:
        marks, current = self.marks(), self.window_.current_issue()
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(look.color("selected")))
        for issue, place in marks:
            if issue == current:  # grey behind the word one is on
                painter.drawRoundedRect(place.adjusted(-3, -2, 3, 3), 3, 3)
        painter.end()
        super().paintEvent(e)
        painter.begin(self.viewport())
        painter.setPen(QPen(QColor(look.color("mark")), 2))
        for _issue, place in marks:
            y = round(place.bottom()) + 1
            painter.drawLine(QPointF(place.left(), y), QPointF(place.right(), y))
        painter.end()

    def span(self, issue: iss.Issue) -> QTextCursor:
        cursor = QTextCursor(self.document())
        cursor.setPosition(issue.offset)
        cursor.setPosition(issue.end, QTextCursor.MoveMode.KeepAnchor)
        return cursor

    def issue_at(self, point: QPoint) -> iss.Issue | None:
        pos = self.cursorForPosition(point).position()
        return next((i for i in self.issues if i.offset <= pos <= i.end and i.length), None)

    def event(self, e: QEvent) -> bool:
        if e.type() == QEvent.Type.ToolTip and isinstance(e, QHelpEvent):
            issue = self.issue_at(self.viewport().mapFromGlobal(e.globalPos()))
            if issue:
                QToolTip.showText(e.globalPos(), issue.message, self)
            else:
                QToolTip.hideText()
            return True
        return super().event(e)

    def mouseReleaseEvent(self, e) -> None:
        super().mouseReleaseEvent(e)
        if e.button() == Qt.MouseButton.LeftButton and not self.textCursor().hasSelection():
            issue = self.issue_at(e.position().toPoint())
            if issue:
                below = self.cursorRect(self.span(issue)).bottomLeft()
                self.window_.show_menu(issue, self.viewport().mapToGlobal(below))

    def contextMenuEvent(self, e) -> None:
        if e.reason() == e.Reason.Keyboard:  # the Menu key or Shift+F10: the issue at the cursor
            issue = self.window_.current_issue()
            if issue:
                self.window_.show_menu(issue, self.window_.below(issue), keyboard=True)
                return
        issue = self.issue_at(e.pos())
        if issue:
            self.window_.show_menu(issue, e.globalPos())
        else:
            super().contextMenuEvent(e)


def _install_qt_french() -> None:
    """Translate Qt's own words, such as "Close" in dialogs, once per application."""
    app = QApplication.instance()
    if app is None or app.property("correcteur_fr"):
        return
    translator = QTranslator(app)
    if translator.load("qtbase_fr", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
        app.setProperty("correcteur_fr", True)


def _row(role: str) -> tuple[QFrame, QHBoxLayout]:
    """The bar above the text, or the foot below it."""
    frame = look.role(QFrame(), role)
    row = QHBoxLayout(frame)
    row.setContentsMargins(24, 0, look.SPACE["xl"], 0)
    row.setSpacing(look.SPACE["s"])
    return frame, row


class Languages(QWidget):
    """The languages side by side. The list holds the choice; it shows itself where there is no room for them all."""

    def __init__(self, choice: QComboBox):
        super().__init__()
        look.role(self, "clear")
        self.group = QButtonGroup(self)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        for k in range(choice.count()):
            tab = look.role(QPushButton(choice.itemText(k)), "tab")
            tab.setCheckable(True)
            tab.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            tab.setToolTip(choice.toolTip())
            self.group.addButton(tab, k)
            row.addWidget(tab)
        choice.currentIndexChanged.connect(lambda k: self.group.button(k).setChecked(True))
        self.group.button(choice.currentIndex()).setChecked(True)
        self.group.idToggled.connect(lambda k, on: choice.setCurrentIndex(k) if on else None)


class Trouble(QWidget):
    """What is wrong, in words, above the text; under it what to do, or what the engine said."""

    def __init__(self):
        super().__init__()
        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setStyleSheet(f"font-size: {look.TEXT['section']}px")
        self.detail = look.role(QLabel(), "muted")
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignTop)
        for label in (self.title, self.detail):
            label.setTextFormat(Qt.TextFormat.PlainText)
        self.area = QScrollArea()  # the last lines of the server can be long
        self.area.setWidgetResizable(True)
        self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area.setWidget(self.detail)
        column = QVBoxLayout(self)
        column.setSpacing(2)
        column.addWidget(self.title)
        column.addWidget(self.area)
        self.set_sides(TOP, TOP)
        self.hide()

    def set_sides(self, left: int, right: int) -> None:
        self.layout().setContentsMargins(left + 34, look.SIZE["page_top"], right, 0)
        self._fit()

    def say(self, title: str, detail: str) -> None:
        self.title.setText(title)
        self.detail.setText(detail.expandtabs(4))
        self.show()
        self._fit()

    def _fit(self) -> None:
        sides = self.layout().contentsMargins()
        width = max(100, self.width() - sides.left() - sides.right())
        self.area.setFixedHeight(max(0, min(self.detail.heightForWidth(width), 7 * self.detail.fontMetrics().height())))

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._fit()

    def paintEvent(self, e) -> None:
        super().paintEvent(e)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(look.color("bad")), 1.75))
        x, y = self.layout().contentsMargins().left() - 25, self.title.y() + 11
        painter.drawEllipse(QPointF(x, y), 8, 8)
        painter.drawLine(QPointF(x, y - 4), QPointF(x, y + 0.5))
        painter.drawPoint(QPointF(x, y + 3.75))


class Page(QWidget):
    """The text, and the corrections in its margin. The blank sides give way first in a small window."""

    def __init__(self, trouble: Trouble, editor: Editor, margin: Margin):
        super().__init__()
        self.parts = trouble, editor, margin
        row = QHBoxLayout()
        row.setSpacing(0)
        row.addWidget(editor, 1)
        row.addWidget(margin)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(trouble)
        column.addLayout(row, 1)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        trouble, editor, margin = self.parts
        room = min(1.0, max(0.0, (self.width() - 720) / 520))  # from the smallest window to the usual one
        left, gap, right = (round(small + room * (wide - small)) for small, wide in ((TOP, 88), (TOP, 74), (14, 34)))
        notes = round(300 + room * 184)
        spare = max(0, self.width() - left - TEXT_WIDTH - gap - notes - right) // 2
        editor.setViewportMargins(left + spare - TOP, 0, gap - TOP, 0)
        margin.set_room(notes, right + spare)
        trouble.set_sides(left + spare, right + spare + INSET)


class Window(QMainWindow):
    def __init__(self, config: Config, engine: LanguageTool | None = None):
        super().__init__()
        if i18n.setup(config.interface) == "fr":
            _install_qt_french()
        self.config = config
        self.engine = engine or LanguageTool(config)
        self.pool = ThreadPoolExecutor(max_workers=1)  # one worker: checks run in order, after start-up
        self.engine_state = "starting"  # starting, ready, failed
        self.language = ""
        self.checked_at = ""
        self.note = ""
        self.checked_text, self.checked_issues = "", []  # the last check, to come back to after an undo
        self.stale = False      # edited by hand since the last check
        self.checking = False   # a check is queued or running
        self._closing = False
        self._own_edit = False  # an edit made by applying a suggestion
        self.user = UserData(config)
        self.settings = QSettings("correcteur", "correcteur")

        self.bridge = Bridge()
        self.bridge.ready.connect(self._engine_ready)
        self.bridge.failed.connect(self._engine_failed)
        self.bridge.checked.connect(self._checked)
        self.bridge.check_failed.connect(self._check_failed)

        self.margin_timer = QTimer(self, singleShot=True, interval=150)
        self.margin_timer.timeout.connect(self.refresh_margin)

        self._build()
        self.apply_theme()
        QGuiApplication.styleHints().colorSchemeChanged.connect(lambda _: self.apply_theme())
        self._start_engine()

    # ----- layout -------------------------------------------------------
    def _build(self) -> None:
        self.setWindowTitle("Correcteur")
        self.setWindowIcon(QIcon(str(ICON)))
        self.setMinimumSize(720, 460)
        self.resize(1240, 800)
        if geometry := self.settings.value("geometry"):
            self.restoreGeometry(geometry)

        self.editor = Editor(self)
        self.editor.setPlaceholderText(_("Paste your text here, then press Check.\n\n"
                                         "The mistakes are underlined, and their corrections appear in the margin. "
                                         "Click one to correct it."))
        self.margin = Margin(self)

        self.lang_box = QComboBox()
        for label, code in LANGUAGES:
            self.lang_box.addItem(_(label), code)
        self.lang_box.setCurrentIndex(self.settings.value("language", 0, type=int))
        self.lang_box.setToolTip(_("Auto detects the language of each paragraph"))
        self.picky_box = QCheckBox(_("Style"))
        self.picky_box.setToolTip(_("Also flag wordiness, repetitions and other matters of style"))
        self.picky_box.setChecked(self.settings.value("picky", "false") == "true")
        self.latex_box = QCheckBox("LaTeX")
        self.latex_box.setToolTip(_("Skip LaTeX commands, maths and comments; check only the prose.\n"
                                    "Ticked automatically when pasted text looks like LaTeX."))
        self.latex_box.setChecked(self.settings.value("latex", "false") == "true")

        self.paste_button = self._button(_("Paste and check"), _("Replace the text with the clipboard and check it"),
                                         "Ctrl+Shift+V", self.paste_and_check)
        self.check_button = self._button(_("Check"), _("Check the text"), "Ctrl+Return", self.check)
        self.accept_button = self._button(_("Accept all"), _("Apply the first suggestion of every issue; "
                                                             "Ctrl+Z undoes it"), None, self.accept_all)
        self.copy_button = self._button(_("Copy the text"), _("Copy the whole text to the clipboard"),
                                        "Ctrl+Shift+C", self.copy)
        self.status = look.role(QLabel(), "muted")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.exceptions_button = self._button(_("Exceptions"), _("Rules turned off, ignored issues and dictionary words"),
                                              None, lambda: ExceptionsDialog(self).exec())

        logo = QLabel()
        logo.setPixmap(QIcon(str(ICON)).pixmap(28, 28))
        self.name = look.role(QLabel("correcteur"), "name")
        look.role(self.lang_box, "small")
        self.lang_box.hide()
        self.languages = Languages(self.lang_box)
        self.bar, bar = _row("bar")
        bar.addWidget(logo)
        bar.addSpacing(4)
        bar.addWidget(self.name)
        bar.addSpacing(look.SPACE["l"])
        bar.addWidget(self.languages)
        bar.addWidget(self.lang_box)
        bar.addSpacing(18)
        bar.addWidget(self.picky_box)
        bar.addSpacing(18)
        bar.addWidget(self.latex_box)
        bar.addStretch()
        bar.addWidget(self.paste_button)
        bar.addWidget(self.check_button)
        self.bar.setMinimumWidth(1)  # a narrow window folds the languages, see _fold

        foot, row = _row("foot")
        row.addWidget(self.status, 1)
        row.addSpacing(look.SPACE["m"])
        for button in (self.exceptions_button, self.accept_button, self.copy_button):
            row.addWidget(button)

        self.trouble = Trouble()
        whole = QWidget()
        layout = QVBoxLayout(whole)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.bar)
        layout.addWidget(Page(self.trouble, self.editor, self.margin), 1)
        layout.addWidget(foot)
        self.setCentralWidget(whole)

        QShortcut(QKeySequence("Ctrl+Enter"), self, self.check)  # keypad Enter
        QShortcut(QKeySequence("F8"), self, lambda: self.next_issue(menu=True))
        QShortcut(QKeySequence("Shift+F8"), self, lambda: self.next_issue(backwards=True, menu=True))
        self.editor.cursorPositionChanged.connect(self._cursor_moved)
        self.editor.setFocus()
        self.update_status()

    def _button(self, label: str, tip: str, keys: str | None, slot) -> QPushButton:
        button = QPushButton(label)
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # a click leaves the keyboard to the text
        if keys:
            QShortcut(QKeySequence(keys), self, slot)
            tip += f" ({QKeySequence(keys).toString(QKeySequence.SequenceFormat.NativeText)})"
        button.setToolTip(tip)
        button.clicked.connect(slot)
        return button

    def apply_theme(self, theme: str | None = None) -> None:
        """The look, dark or light; without a theme, as the system is."""
        app = QApplication.instance()
        if isinstance(app, QApplication):
            look.apply(app, theme, more=rules)
        self.editor.viewport().update()
        self.trouble.update()
        self.refresh_margin()
        self._fold()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._fold()

    def _fold(self) -> None:
        """Without room for the four languages side by side, they become a list."""
        wide = self.bar.layout().sizeHint().width()
        if self.languages.isHidden():
            wide += (self.languages.sizeHint().width() + self.name.sizeHint().width() + look.SPACE["s"]
                     - self.lang_box.sizeHint().width())
        folded = wide > self.width()
        self.languages.setHidden(folded)
        self.name.setHidden(folded)
        self.lang_box.setHidden(not folded)

    def _cursor_moved(self) -> None:
        self.margin.set_current(self.current_issue())
        self.editor.viewport().update()

    # ----- engine -------------------------------------------------------
    def _emit(self, signal, *args) -> None:
        try:
            signal.emit(*args)
        except RuntimeError:  # the window was closed while the worker was busy
            pass

    def _start_engine(self) -> None:
        try:
            self.engine.start()  # from the main thread, so the server lives as long as the app
        except EngineError as e:
            self._engine_failed(str(e))
            return
        self.pool.submit(self._wait_engine)

    def _wait_engine(self) -> None:
        try:
            self.engine.wait_ready()
            self.engine.warm_up()
        except Exception as e:
            self._emit(self.bridge.failed, str(e))
        else:
            self._emit(self.bridge.ready)

    def _engine_ready(self) -> None:
        if self.engine_state == "starting":
            self.engine_state = "ready"
        self.update_status(keep_note=self.note == _("Starting LanguageTool, then checking…"))

    def _engine_failed(self, message: str) -> None:
        if self._closing:
            return
        self.engine_state = "failed"
        self.update_status()
        self.trouble.say(_("LanguageTool did not start"),
                         f"{message}\n{_('Close Correcteur and open it again.')}")

    # ----- checking -----------------------------------------------------
    def check(self) -> None:
        text = self.editor.toPlainText()
        if self.engine_state == "failed":
            self.note = _("LanguageTool is not running. Close Correcteur and open it again.")
        elif not text.strip():
            self.note = _("Nothing to check yet: paste or type some text.")
        elif self.checking:  # one at a time; a text changed meanwhile is caught when the result arrives
            return
        else:
            self.note = _("Checking…") if self.engine_state == "ready" else _("Starting LanguageTool, then checking…")
            self.checking = True
            self.trouble.hide()
            self.check_button.setEnabled(False)
            self.pool.submit(self._run_check, text, self.lang_box.currentData(), self.picky_box.isChecked(),
                             set(self.user.rules), self.latex_box.isChecked())
        self.update_status(keep_note=True)

    def _run_check(self, text: str, language: str, picky: bool, disabled: set[str], tex: bool) -> None:
        try:
            result = self.engine.check(text, language, picky, disabled, tex)
        except Exception as e:
            self._emit(self.bridge.check_failed, str(e))
        else:
            self._emit(self.bridge.checked, text, result)

    def _checked(self, text: str, result: CheckResult) -> None:
        self.checking = False
        self.check_button.setEnabled(True)
        if self.editor.toPlainText() != text:
            self.note = _("The text changed during the check. Press Check again.")
            self.update_status(keep_note=True)
            return
        self.checked_text, self.checked_issues, self.stale = text, result.issues, False
        self.editor.set_issues(self.user.filter(result.issues, text))
        self.language = result.language
        self.checked_at = QTime.currentTime().toString("HH:mm")
        self.note = _("Some results are missing: the text may be too long.") if result.incomplete else ""
        self.update_status(keep_note=bool(self.note))
        self.refresh_margin()

    def _check_failed(self, message: str) -> None:
        self.checking = False
        self.check_button.setEnabled(True)
        if self._closing:  # the engine was stopped under a running check
            return
        self.note = _("The check failed.")
        self.update_status(keep_note=True)
        self.trouble.say(_("The check failed"), message)

    # ----- fixing -------------------------------------------------------
    def show_menu(self, issue: iss.Issue, where: QPoint, keyboard: bool = False) -> None:
        """The issue's menu. From the keyboard, Enter applies the first suggestion and
        the next issue's menu opens; Esc stops."""
        menu = QMenu(self)
        header = look.role(QWidget(), "clear")
        lines = QVBoxLayout(header)
        lines.setContentsMargins(look.SPACE["m"], 6, look.SPACE["m"], 6)
        lines.setSpacing(2)
        message = QLabel(breakable(issue.message))
        message.setTextFormat(Qt.TextFormat.PlainText)
        message.ensurePolished()
        message.setFixedWidth(min(400, message.sizeHint().width()))
        message.setWordWrap(True)
        message.setFixedHeight(message.heightForWidth(message.width()))
        lines.addWidget(message)
        lines.addWidget(look.role(QLabel(_(issue.kind)), "muted"))
        action = QWidgetAction(menu)
        action.setDefaultWidget(header)
        menu.addAction(action)
        menu.addSeparator()
        strong = look.font("body", "strong")
        first = None
        for replacement in issue.replacements[:MAX_SUGGESTIONS]:
            act = menu.addAction(shown(replacement).replace("&", "&&"))
            act.setFont(strong)
            act.triggered.connect(lambda _=False, r=replacement: self.apply(issue, r))
            first = first or act
        if not issue.replacements:
            menu.addAction(_("No suggestion")).setEnabled(False)
        menu.addSeparator()
        if keyboard:
            menu.addAction(_("&Skip"), lambda: None)
        menu.addAction(_("&Ignore"), lambda: self.ignore(issue))
        word = iss.u16_slice(self.editor.toPlainText(), issue.offset, issue.end)
        quoted = word.replace("&", "&&")
        if issue.kind == "spelling" and word.strip():
            lang = language_of(issue.language)
            if lang:
                menu.addAction(_("&Add “{word}” to the {language} dictionary", word=quoted,
                                 language=_(LANGUAGE_NAMES[lang])), lambda: self.add_word(word, lang))
            menu.addAction(_("Add “{word}” to the dictionary of all &languages", word=quoted),
                           lambda: self.add_word(word, ""))
        if issue.kind != "spelling":  # one rule covers all spelling: never offer to turn it off
            menu.addAction(_("&Turn off this rule"), lambda: self.turn_off(issue))
        if keyboard and first:
            menu.setActiveAction(first)
        chosen = self.run_menu(menu, where)
        if keyboard and chosen is not None:
            QTimer.singleShot(0, lambda: self.next_issue(menu=True))

    def run_menu(self, menu: QMenu, where: QPoint):
        """Show ``menu`` and return the chosen action (a seam for the tests)."""
        return menu.exec(where)

    def apply(self, issue: iss.Issue, replacement: str) -> None:
        if issue.end > self.editor.document().characterCount() - 1:  # outdated: beyond the text
            return
        self._own_edit = True
        try:
            self.editor.span(issue).insertText(replacement)
        finally:
            self._own_edit = False

    def reveal(self, issue: iss.Issue) -> None:
        """Select the issue's text in the sheet and scroll to it."""
        self.editor.setTextCursor(self.editor.span(issue))
        self.editor.ensureCursorVisible()
        self.editor.setFocus()

    def next_issue(self, backwards: bool = False, menu: bool = False) -> None:
        """Select the next (or previous) issue, wrapping around; with ``menu``, open its menu."""
        if not self.editor.issues:
            if menu:
                self.note = _("No issue left.")
                self.update_status(keep_note=True)
            return
        cursor = self.editor.textCursor()
        ordered = sorted(self.editor.issues, key=lambda i: i.offset)
        if backwards:
            before = [i for i in ordered if i.offset < cursor.selectionStart()]
            target = before[-1] if before else ordered[-1]
        else:
            after = [i for i in ordered if i.offset >= cursor.selectionEnd()]
            target = after[0] if after else ordered[0]
        self.reveal(target)
        if menu:
            self.note = _("Enter applies the suggestion, the arrows choose another, Esc stops.")
            self.update_status(keep_note=True)
            QTimer.singleShot(0, lambda: self.show_menu(target, self.below(target), keyboard=True))

    def current_issue(self) -> iss.Issue | None:
        """The issue under the cursor or selection."""
        cursor = self.editor.textCursor()
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        return next((i for i in self.editor.issues if i.offset <= start and end <= i.end), None)

    def below(self, issue: iss.Issue) -> QPoint:
        return self.editor.viewport().mapToGlobal(self.editor.cursorRect(self.editor.span(issue)).bottomLeft())

    def accept_all(self) -> None:
        chosen = iss.non_overlapping(self.editor.issues)
        if not chosen:
            self.note = _("No suggestion to apply.")
            self.update_status(keep_note=True)
            return
        cursor = QTextCursor(self.editor.document())
        self._own_edit = True
        cursor.beginEditBlock()
        for issue in chosen:  # last first, so earlier offsets stay valid
            span = self.editor.span(issue)
            cursor.setPosition(span.anchor())
            cursor.setPosition(span.position(), QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(issue.replacements[0])
        cursor.endEditBlock()
        self._own_edit = False
        self.note = ngettext("Applied {n} suggestion. Ctrl+Z undoes it.",
                             "Applied {n} suggestions. Ctrl+Z undoes them.", len(chosen))
        self.update_status(keep_note=True)

    def ignore(self, issue: iss.Issue) -> None:
        word = iss.u16_slice(self.editor.toPlainText(), issue.offset, issue.end)
        self.user.ignore(issue.rule_id, word, issue.description or issue.message)
        self.refilter()

    def add_word(self, word: str, lang: str = "") -> None:
        """Add ``word`` to the dictionary of ``lang``, or of all languages."""
        if not self.user.add_word(word, lang):
            self.note = _(NOT_A_WORD)
            self.update_status(keep_note=True)
            return
        self.refilter()

    def turn_off(self, issue: iss.Issue) -> None:
        self.user.disable_rule(issue.rule_id, issue.description or issue.message)
        self.refilter()
        self.note = _("Turned off “{rule}”.", rule=issue.description or issue.rule_id)
        self.update_status(keep_note=True)

    def refilter(self) -> None:
        """Hide the issues the user's exceptions now cover."""
        self.editor.set_issues(self.user.filter(self.editor.issues, self.editor.toPlainText()))
        self.issues_changed()

    def exceptions_changed(self) -> None:
        self.refilter()

    def text_edited(self) -> None:
        """Follow any edit: back at the checked text (an undo), the checked issues return."""
        if self.language and self.editor.toPlainText() == self.checked_text:
            self.stale = False
            restored = self.user.filter(self.checked_issues, self.checked_text)
            if restored != self.editor.issues:
                self.editor.set_issues(restored)
        elif self.language and not self._own_edit:
            self.stale = True
        self.issues_changed()

    def issues_changed(self) -> None:
        self.update_status()
        self.margin_timer.start()

    def refresh_margin(self) -> None:
        self.margin_timer.stop()
        if not self.language:
            self.margin.clear()
        else:
            self.margin.show_issues(self.editor.issues, self.editor.toPlainText())
            self.margin.set_current(self.current_issue())

    # ----- clipboard ----------------------------------------------------
    def paste_and_check(self) -> None:
        text = QGuiApplication.clipboard().text()
        if not text:
            self.note = _("The clipboard is empty.")
            self.update_status(keep_note=True)
            return
        self.editor.set_issues([])
        self.language = ""  # the old result no longer applies
        self.editor.setPlainText(text)
        self.refresh_margin()
        detected = not self.latex_box.isChecked() and looks_like_latex(text)
        if detected:
            self.latex_box.setChecked(True)
        self.check()
        if detected:
            self.note = _("LaTeX detected: commands and maths are skipped. Checking…")
            self.update_status(keep_note=True)

    def copy(self) -> None:
        QGuiApplication.clipboard().setText(self.editor.toPlainText())
        self.note = _("Text copied.")
        self.update_status(keep_note=True)

    # ----- status -------------------------------------------------------
    def update_status(self, keep_note: bool = False) -> None:
        if not keep_note:
            self.note = ""
        if self.note:
            text = self.note
        elif self.engine_state == "failed":
            text = _("LanguageTool is not running.")
        elif self.engine_state == "starting" and not self.language:
            text = _("Starting LanguageTool…")
        elif not self.language:
            engines = getattr(self.engine, "engines", ["LanguageTool"])
            text = _("Ready to check with {engines}.", engines=_(" and ").join(engines))
        else:
            language = _(" and ").join(language_name(x) for x in self.language.split(" + "))
            text = _("Checked at {time}, in {language}", time=self.checked_at, language=language)
            if self.stale:
                text += _(" (text edited since the check)")
        self.status.setText(text)
        n = len(self.user.rules) + len(self.user.ignored)
        self.exceptions_button.setText(_("Exceptions ({n})", n=n) if n else _("Exceptions"))
        self.accept_button.setEnabled(any(i.replacements for i in self.editor.issues))
        self.check_button.setText(_("Check again") if self.language else _("Check"))
        # The main button is the next thing to do: bring a text, then take it back.
        main, other = self.copy_button, self.paste_button
        if self.editor.document().isEmpty():
            main, other = other, main
        if main.property("look") != "main":
            look.role(main, "main")
            look.role(other, None)
        self._fold()

    def closeEvent(self, e) -> None:
        self._closing = True
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("language", self.lang_box.currentIndex())
        self.settings.setValue("picky", "true" if self.picky_box.isChecked() else "false")
        self.settings.setValue("latex", "true" if self.latex_box.isChecked() else "false")
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.engine.stop()
        super().closeEvent(e)


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Correcteur")
    app.setDesktopFileName("correcteur")
    app.setWindowIcon(QIcon(str(ICON)))
    look.apply(app, more=rules)
    try:
        config = load()
    except (ValueError, OSError) as e:
        QMessageBox.critical(None, _("Configuration error"), str(e))
        sys.exit(1)
    window = Window(config)
    window.show()
    sys.exit(app.exec())
