"""The margin beside the sheet: one proofreader's note per issue."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import issues as iss
from . import look
from .i18n import _
from .userdata import LANGUAGE_NAMES, language_of

if TYPE_CHECKING:
    from .app import Window

MAX_NOTES = 150      # beyond this the margin only counts the rest
MAX_CHIPS = 3
INSET = 14           # the current note is grey, this much wider than its words on each side
RING = 3             # room of the ring around a link: its words start in line with the others
_LONG_TOKEN = re.compile(r"\S{24,}")


def shown(text: str) -> str:
    """Make empty or blank text visible."""
    if text == "":
        return _("(delete)")
    return text.replace(" ", "·") if not text.strip() else text


def _elide(widget: QWidget, text: str, pixels: int, mode=Qt.TextElideMode.ElideRight) -> str:
    """``text`` shortened with "…" to fit ``pixels`` in the widget's font."""
    return QFontMetrics(widget.font()).elidedText(text, mode, pixels)


def breakable(text: str) -> str:
    """Let very long words (URLs, file paths) wrap, by allowing breaks inside them."""
    return _LONG_TOKEN.sub(lambda m: "\u200b".join(m.group()[k:k + 12] for k in range(0, len(m.group()), 12)), text)


def _muted(text: str, wrap: bool = True) -> QLabel:
    label = look.role(QLabel(), "muted")
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setText(text)
    label.setWordWrap(wrap)
    if wrap:  # wraps to the width it gets, never asks for more
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


class FlowLayout(QLayout):
    """Lays its widgets out left to right, starting a new line when the width runs out."""

    def __init__(self, spacing: int = 8, line_spacing: int = 6):
        super().__init__()
        self._items = []
        self._spacing, self._line_spacing = spacing, line_spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._arrange(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._arrange(rect, move=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _arrange(self, rect: QRect, move: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            hint = item.sizeHint().boundedTo(QSize(rect.width(), 10 ** 6))
            if x > rect.x() and x + hint.width() > rect.right() + 1:
                x, y, line = rect.x(), y + line + self._line_spacing, 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line = max(line, hint.height())
        return y + line - rect.y()


class Note(QFrame):
    """What to write, what it replaces, the kind of mistake, and why. Its actions show on the current one."""

    def __init__(self, issue: iss.Issue, word: str, window: Window, width: int):
        super().__init__()
        self.issue, self.window_ = issue, window
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(_("Show in the text"))

        layout = QVBoxLayout(self)
        layout.setSpacing(5)
        high = look.SIZE["control_small"]

        kind = _muted(_(issue.kind), wrap=False)
        kind.setMinimumHeight(high)
        kind.setStyleSheet(f"font-size: {look.TEXT['small']}px")
        kind.ensurePolished()
        room = width - kind.sizeHint().width() - look.SPACE["m"]

        words = FlowLayout()
        for replacement in issue.replacements[:MAX_CHIPS]:
            chip = look.role(QPushButton(), "small")
            chip.ensurePolished()
            chip.setText(_elide(chip, shown(replacement), room - 26).replace("&", "&&"))
            chip.setToolTip(_("Replace with “{replacement}”", replacement=replacement))
            chip.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            chip.clicked.connect(lambda _=False, r=replacement: window.apply(issue, r))
            words.addWidget(chip)
        flagged = _muted("", wrap=False)
        flagged.setProperty("struck", "true" if issue.replacements else "false")
        flagged.setMinimumHeight(high)
        flagged.ensurePolished()
        flagged.setText(_elide(flagged, shown(word), room, Qt.TextElideMode.ElideMiddle))
        if flagged.text() != shown(word):
            flagged.setToolTip(word)
        words.addWidget(flagged)
        first = QHBoxLayout()
        first.setContentsMargins(RING, 0, 0, 0)
        first.setSpacing(look.SPACE["m"])
        first.addLayout(words, 1)
        first.addWidget(kind, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(first)

        text = issue.message if issue.source == "LanguageTool" else f"{issue.message} ({issue.source})"
        if text:
            message = _muted(breakable(text))
            message.setContentsMargins(RING, 0, 0, 0)
            layout.addWidget(message)

        self.actions = look.role(QWidget(), "clear")
        links = FlowLayout(spacing=look.SPACE["m"], line_spacing=0)
        self.actions.setLayout(links)
        for label, tip, slot in self._actions(word):
            button = look.role(QPushButton(label), "link")
            button.setToolTip(tip)
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            button.clicked.connect(slot)
            links.addWidget(button)
        layout.addWidget(self.actions)
        self.set_current(False)

    def set_current(self, current: bool) -> None:
        self.setProperty("current", current)
        look.role(self, "note" if current else None)
        self.actions.setVisible(current)
        above = look.SPACE["m"] if current else 0
        self.layout().setContentsMargins(INSET - RING, above, INSET, above)

    def _actions(self, word: str):
        yield _("Ignore"), _("Never flag this again for this text"), lambda: self.window_.ignore(self.issue)
        if self.issue.kind == "spelling" and word.strip():
            lang = language_of(self.issue.language)
            yield (_("Add to the dictionary"),
                   _("Add “{word}” to the {language} dictionary", word=word, language=_(LANGUAGE_NAMES[lang]))
                   if lang else _("Add “{word}” to the dictionary of all languages", word=word),
                   lambda: self.window_.add_word(word, lang))
        if self.issue.kind != "spelling":  # one rule covers all spelling: never offer to turn it off
            yield _("Turn off the rule"), _("Never apply this rule again"), lambda: self.window_.turn_off(self.issue)

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self.window_.reveal(self.issue)
        super().mousePressEvent(e)


class Margin(QScrollArea):
    def __init__(self, window: Window):
        super().__init__()
        self.window_ = window
        self.notes_width = 0
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clear()

    def set_room(self, notes: int, right: int) -> None:
        """The width of the notes, and the blank at their right, where the scroll bar goes."""
        self.setFixedWidth(notes + right)
        if notes != self.notes_width:
            self.notes_width = notes
            if self.widget().findChild(Note):  # their words were shortened for another width
                self.window_.margin_timer.start()
        self._keep_width()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._keep_width()

    def _keep_width(self) -> None:
        right = max(0, self.viewport().width() - self.notes_width)  # with or without the scroll bar
        self.widget().layout().setContentsMargins(0, 36, right, look.SIZE["page_top"])

    def _fresh(self) -> QVBoxLayout:
        """A new, empty page; :meth:`_attach` shows it once it is filled."""
        self._page = inner = QWidget()  # held until attached, or Python frees it
        layout = QVBoxLayout(inner)
        layout.setSpacing(look.SPACE["m"])
        return layout

    def _attach(self, layout: QVBoxLayout) -> None:
        # Attach after filling: the scroll area sizes the page when it receives it.
        layout.addStretch()
        self.setWidget(self._page)
        self._keep_width()

    def clear(self) -> None:
        self._attach(self._fresh())

    def set_current(self, issue: iss.Issue | None) -> None:
        """Highlight the note of ``issue`` and scroll to it."""
        for note in self.widget().findChildren(Note):
            current = note.issue == issue
            if note.property("current") != current:
                note.set_current(current)
            if current:
                self.widget().layout().activate()
                self.ensureWidgetVisible(note, 0, 40)

    def show_issues(self, issues: list[iss.Issue], text: str) -> None:
        layout = self._fresh()
        counts = [(k, sum(i.kind == k for i in issues)) for k in iss.KINDS]
        count = FlowLayout(spacing=2, line_spacing=0)
        count.addWidget(look.role(QLabel(_("{n} to review", n=len(issues)) if issues else _("Nothing to correct")),
                                  "section"))
        parts = [f"{n} {_(k)}" for k, n in counts if n]
        for k, part in enumerate(parts):
            label = _muted(part + ("," if k < len(parts) - 1 else ""), wrap=False)
            label.setContentsMargins(0 if k else 14, 3, 0, 0)
            count.addWidget(label)
        head = QHBoxLayout()
        head.setContentsMargins(INSET, 0, INSET, 0)
        head.addLayout(count)
        layout.addLayout(head)

        for issue in issues[:MAX_NOTES]:
            layout.addWidget(Note(issue, iss.u16_slice(text, issue.offset, issue.end), self.window_,
                                  self.notes_width - 2 * INSET))
        if len(issues) > MAX_NOTES:
            more = _muted(_("{n} more, shown in the text.", n=len(issues) - MAX_NOTES))
            more.setContentsMargins(INSET, 0, INSET, 0)
            layout.addWidget(more)
        self._attach(layout)
