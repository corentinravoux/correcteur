"""Written by onelook from look.toml. Do not edit: change look.toml and write again."""
# fmt: off

import re
from functools import cache
from pathlib import Path

HERE = Path(__file__).parent

FONT = 'Barlow'
FONT_CODE = 'IBM Plex Mono'
WEIGHT = {'normal': 400, 'medium': 500, 'strong': 600}
TEXT = {'figure': 24, 'title': 28, 'lead': 20, 'section': 17, 'item': 16, 'body': 15, 'small': 14}
SPACE = {'xs': 4, 's': 8, 'm': 12, 'l': 16, 'xl': 20, 'xxl': 32}
CORNER = {'panel': 10, 'control': 7, 'check': 5}
SIZE = {'control': 38, 'control_small': 30, 'touch': 50, 'menu_row': 34, 'menu_width': 208, 'bar': 60, 'page_top': 28, 'page_side': 40, 'icon': 20, 'outline': 1.5}
THEMES = {
    'dark': {
        'ground': '#181818',
        'surface': '#101010',
        'desk': '#181818',
        'raised': '#1F1F1E',
        'selected': '#2B2B2B',
        'on_selected': '#F0EFEC',
        'button': '#2B2B2B',
        'hover': '#383838',
        'track': '#363636',
        'line': '#303030',
        'outline': 'transparent',
        'ink': '#F0EFEC',
        'muted': '#A5A49F',
        'disabled': '#7C7C79',
        'select': '#8CC4D2',
        'good': '#5CCB8E',
        'warning': '#E9B45A',
        'bad': '#F0857A',
        'highlight': '#4A4526',
        'action': '#F0EFEC',
        'on_action': '#181818',
        'action_hover': '#FFFFFF',
        'mark': '#F290A2',
        'mark_fill': '#F290A2',
        'mark_paper': '#AE5366',
    },
    'light': {
        'ground': '#FFFFFF',
        'surface': '#F2F2F0',
        'desk': '#E6E6E4',
        'raised': '#FFFFFF',
        'selected': '#E3E3E0',
        'on_selected': '#1B1B1A',
        'button': '#E5E5E4',
        'hover': '#D6D6D4',
        'track': '#DCDCDB',
        'line': '#E4E4E1',
        'outline': 'transparent',
        'ink': '#1B1B1A',
        'muted': '#63625E',
        'disabled': '#8A8985',
        'select': '#1F7A92',
        'good': '#187343',
        'warning': '#8F5A00',
        'bad': '#B93327',
        'highlight': '#FBF0B5',
        'action': '#1B1B1A',
        'on_action': '#FFFFFF',
        'action_hover': '#3B3B39',
        'mark': '#AE5366',
        'mark_fill': '#F290A2',
        'mark_paper': '#AE5366',
    },
    'eink': {
        'ground': '#FFFFFF',
        'surface': '#FFFFFF',
        'desk': '#FFFFFF',
        'raised': '#FFFFFF',
        'selected': '#000000',
        'on_selected': '#FFFFFF',
        'button': '#FFFFFF',
        'hover': '#FFFFFF',
        'track': '#CCCCCC',
        'line': '#BBBBBB',
        'outline': '#000000',
        'ink': '#000000',
        'muted': '#000000',
        'disabled': '#767676',
        'select': '#000000',
        'good': '#000000',
        'warning': '#000000',
        'bad': '#000000',
        'highlight': '#DDDDDD',
        'action': '#000000',
        'on_action': '#FFFFFF',
        'action_hover': '#000000',
        'mark': '#000000',
        'mark_fill': '#000000',
        'mark_paper': '#000000',
    },
}


@cache
def load_fonts(folder=HERE / "fonts"):
    """Gives Qt the font files next to this module. Call it after QApplication."""
    from PySide6.QtGui import QFontDatabase

    for file in sorted(Path(folder).glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(file))


def current():
    """The theme of the system: "dark" or "light"."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication

    return "dark" if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"


_now = "light"


def color(name):
    """A colour of the theme in use, for what the app paints itself: QColor(look.color("mark")).

    Ask at each painting, never once for all: the theme can change.
    """
    return THEMES[_now][name]


def font(size="body", weight="normal"):
    """The letters of a text that the app paints itself. Its figures all have the same width, so a count does not jump."""
    from PySide6.QtGui import QFont

    made = QFont(FONT)
    made.setPixelSize(TEXT[size])
    made.setWeight(QFont.Weight(WEIGHT[weight]))
    if hasattr(QFont, "Tag"):  # Qt 6.7
        made.setFeature(QFont.Tag("tnum"), 1)
    return made


@cache
def _roles():
    return set(re.findall(r'\[look="(\w+)"\]', stylesheet("light")))


def role(widget, name):
    """Gives a widget its role (the list is in `stylesheet`), also when it is already on the screen. Returns the widget."""
    if name is not None and name not in _roles():
        raise ValueError(f"no role {name!r} in the look; there are: {', '.join(sorted(_roles()))}")
    widget.setProperty("look", name)
    return refresh(widget)


def refresh(widget):
    """To call after a property that the style sheet reads has changed. Returns the widget."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    return widget


def palette(theme):
    """The colours for what a style sheet does not reach: the caret, an empty field, a system dialog."""
    from PySide6.QtGui import QColor, QPalette

    c, role, colors = THEMES[theme], QPalette.ColorRole, QPalette()
    for name, parts in {
        "ground": (role.Window,), "surface": (role.Base, role.AlternateBase), "button": (role.Button,),
        "raised": (role.ToolTipBase,), "selected": (role.Highlight,), "on_selected": (role.HighlightedText,),
        "ink": (role.WindowText, role.Text, role.ButtonText, role.ToolTipText, role.Link), "muted": (role.PlaceholderText,),
    }.items():
        for part in parts:
            colors.setColor(part, QColor(c[name]))
    for part in (role.WindowText, role.Text, role.ButtonText):
        colors.setColor(QPalette.ColorGroup.Disabled, part, QColor(c["disabled"]))
    return colors


def apply(app, theme=None, more=None):
    """The whole look on a QApplication; without a theme, the one of the system. Returns the theme.

    `more` is a function that receives the theme and returns the style sheet of what only this app has.
    To follow the system: app.styleHints().colorSchemeChanged.connect(lambda: look.apply(app))
    """
    global _now
    _now = theme = theme or current()
    load_fonts()
    app.setStyle("Fusion")
    app.setPalette(palette(theme))
    app.setStyleSheet(stylesheet(theme) + (more(theme) if more else ""))
    return theme


def stylesheet(theme):
    """The Qt style sheet of a theme.

    A widget gets a role with role(widget, ...):
    QPushButton: "main", "small" (may be checkable), "bad" (deletes), "link", "tool" (a sign alone), "tab" (checkable).
    QLabel: "title", "name" (of the app), "figure", "section", "muted", "bad", "warning", "error".
    QFrame: "bar" (above a document), "foot" (below it), "desk" (under white paper), "note" (the current one of a list),
    "tools" (a second row under the bar), "rule" (the line between two groups of tools), "result" (on the desk, what will be made).
    QWidget: "clear" (shows what is behind it: any container laid on a bar or a desk).
    QListView, QTreeView, QTableView: "rows" (a line between two rows); without it, thumbnails.
    QLineEdit, QComboBox, QSpinBox: "small". QLineEdit: setProperty("wrong", "true"), refresh(field), beside an "error" label.
    """
    c = THEMES[theme]
    edge = f"{SIZE['outline']}px solid {c['outline']}"
    thin = edge if c["outline"] != "transparent" else f"1px solid {c['track']}"
    # Qt adds the borders to min-height, and draws 1.5 as 2. The ring takes its room from the padding: nothing moves.
    # A button without outline has no border at all: Qt does not paint the background under a transparent one.
    # A QSpinBox adds 3 of its own.
    border = 2 if c["outline"] != "transparent" else 1
    line, around, inside = (edge, 2, 0) if c["outline"] != "transparent" else ("0", 0, 2)
    high, low = SIZE["control"], SIZE["control_small"]
    # A light desk is as grey as a button: there, a button is white.
    on_desk = c["ground"] if theme == "light" else c["button"]
    result = c["track"] if theme == "light" else c["surface"]
    drawn = lambda name: f"url({(HERE / f'{name}-{theme}.svg').as_posix()})"  # noqa: E731
    return f"""
* {{ font-family: "{FONT}"; font-size: {TEXT['body']}px; color: {c['ink']}; }}
QWidget {{ background: {c['ground']}; }}
QWidget[look="clear"], #qt_scrollarea_vcontainer, #qt_scrollarea_hcontainer,
#qt_tabwidget_stackedwidget {{ background: transparent; }}
QLabel, QCheckBox, QRadioButton {{ background: transparent; }}
QLabel[look="title"] {{ font-size: {TEXT['title']}px; font-weight: {WEIGHT['strong']}; }}
QLabel[look="name"] {{ font-size: {TEXT['body']}px; font-weight: {WEIGHT['strong']}; }}
QLabel[look="figure"] {{ font-size: {TEXT['figure']}px; font-weight: {WEIGHT['strong']}; }}
QLabel[look="section"] {{ font-size: {TEXT['section']}px; font-weight: {WEIGHT['strong']}; }}
QLabel[look="muted"] {{ color: {c['muted']}; }}
QLabel[look="bad"] {{ color: {c['bad']}; }}
QLabel[look="warning"] {{ color: {c['warning']}; }}
QLabel[look="error"] {{ color: {c['bad']}; font-size: {TEXT['small']}px; }}

QFrame[look="bar"] {{ background: {c['surface']}; min-height: {SIZE['bar']}px; max-height: {SIZE['bar']}px; }}
QFrame[look="foot"] {{ border-top: 1px solid {c['line']}; min-height: 57px; max-height: 57px; }}
QFrame[look="desk"], QGraphicsView {{ background: {c['desk']}; border: 0; }}
QFrame[look="note"] {{ background: {c['surface']}; border: {edge}; border-radius: {CORNER['control']}px; }}
QFrame[look="tools"] {{ background: {c['surface']}; border-top: 1px solid {c['line']}; min-height: 49px; max-height: 49px; }}
QFrame[look="rule"] {{ background: {c['line']}; min-width: 1px; max-width: 1px; min-height: 20px; max-height: 20px; }}
QFrame[look="result"] {{ background: {result}; }}

QPushButton {{ background: {c['button']}; border: {line}; border-radius: {CORNER['control']}px;
  min-height: {high - 2 * around}px; padding: 0 {SPACE['l'] + inside}px; font-weight: {WEIGHT['medium']}; outline: 0; }}
QPushButton:hover, QPushButton:pressed {{ background: {c['hover']}; }}
QPushButton:disabled {{ color: {c['disabled']}; background: {c['button']}; }}
QPushButton[look="main"] {{ background: {c['action']}; color: {c['on_action']}; }}
QPushButton[look="main"]:hover {{ background: {c['action_hover']}; }}
QPushButton[look="main"]:disabled {{ background: {c['button']}; color: {c['disabled']}; }}
QPushButton[look="bad"] {{ color: {c['bad']}; }}
QPushButton[look="small"] {{ min-height: {low - 2 * around}px; padding: 0 {10 + inside}px; }}
QPushButton[look="small"]:checked {{ border: 2px solid {c['ink']}; min-height: {low - 4}px; padding: 0 10px; }}
QFrame[look="desk"] QPushButton[look="small"] {{ background: {on_desk}; }}
QFrame[look="tools"] QPushButton[look="small"] {{ background: {c['button']}; }}
QFrame[look="desk"] QPushButton[look="small"]:hover, QFrame[look="tools"] QPushButton[look="small"]:hover {{ background: {c['hover']}; }}
QPushButton[look="tab"], QPushButton[look="tool"] {{ background: transparent; border: 0;
  font-weight: {WEIGHT['normal']}; min-height: {low}px; padding: 0 10px; }}
QPushButton[look="tool"] {{ min-width: {low}px; max-width: {low}px; padding: 0; }}
QPushButton[look="tab"]:hover, QPushButton[look="tool"]:hover {{ background: {c['hover']}; }}
QPushButton[look="tab"]:checked, QPushButton[look="tool"]:checked {{ background: {c['selected']};
  color: {c['on_selected']}; font-weight: {WEIGHT['strong']}; }}
QPushButton[look="link"] {{ background: transparent; border: 2px solid transparent; padding: 0 1px; min-height: 18px;
  font-weight: {WEIGHT['normal']}; text-decoration: underline; }}
QPushButton:focus, QPushButton[look="small"]:focus, QPushButton[look="link"]:focus, QPushButton[look="tab"]:focus, QPushButton[look="tool"]:focus {{
  border: 2px solid {c['select']}; }}
QPushButton:focus {{ min-height: {high - 4}px; padding: 0 {SPACE['l']}px; }}
QPushButton[look="small"]:focus {{ min-height: {low - 4}px; padding: 0 10px; }}
QPushButton[look="tab"]:focus {{ min-height: {low - 4}px; padding: 0 8px; }}
QPushButton[look="tool"]:focus {{ min-height: {low - 4}px; min-width: {low - 4}px; max-width: {low - 4}px; padding: 0; }}
QPushButton[look="link"]:focus {{ min-height: 18px; padding: 0 1px; }}

QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox {{ background: {c['surface']}; border: {thin};
  border-radius: {CORNER['control']}px; padding: 0 {SPACE['m']}px;
  selection-background-color: {c['selected']}; selection-color: {c['on_selected']}; }}
QLineEdit, QComboBox, QSpinBox {{ min-height: {high - 2 * border}px; }}
QLineEdit[look="small"], QComboBox[look="small"], QSpinBox[look="small"] {{ min-height: {low - 2 * border}px;
  padding: 0 10px; }}
QPlainTextEdit, QTextEdit {{ padding: {SPACE['s']}px {SPACE['m']}px; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {c['disabled']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 2px solid {c['select']}; }}
QLineEdit[wrong="true"] {{ border: 2px solid {c['bad']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QLineEdit[wrong="true"] {{ min-height: {high - 4}px;
  padding: 0 {SPACE['m'] + border - 2}px; }}
QLineEdit[look="small"]:focus, QComboBox[look="small"]:focus, QSpinBox[look="small"]:focus, QLineEdit[look="small"][wrong="true"] {{
  min-height: {low - 4}px; padding: 0 {8 + border}px; }}
QSpinBox {{ min-height: {high - 2 * border - 3}px; }} QSpinBox:focus {{ min-height: {high - 7}px; }}
QSpinBox[look="small"] {{ min-height: {low - 2 * border - 3}px; }} QSpinBox[look="small"]:focus {{ min-height: {low - 7}px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: 0; }}
QComboBox::drop-down {{ border: 0; width: 28px; }}
QComboBox::down-arrow {{ image: {drawn('arrow')}; width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {c['raised']}; border: {thin}; outline: 0;
  selection-background-color: {c['selected']}; selection-color: {c['on_selected']}; }}

QCheckBox, QRadioButton {{ spacing: 9px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1.5px solid {c['muted']}; border-radius: {CORNER['check']}px; }}
QCheckBox::indicator:focus {{ border-color: {c['select']}; }}
QCheckBox::indicator:checked {{ background: {c['ink']}; border-color: {c['ink']}; image: {drawn('tick')}; }}
QRadioButton::indicator {{ width: 15px; height: 15px; border: 1.5px solid {c['muted']}; border-radius: 8px; }}
QRadioButton::indicator:focus {{ border-color: {c['select']}; }}
QRadioButton::indicator:checked {{ border-color: {c['ink']}; image: {drawn('dot')}; }}

QTabWidget::pane {{ border: 0; border-top: 1px solid {c['line']}; padding-top: {SPACE['m']}px; }}
QTabWidget::tab-bar {{ left: 0; }}
QTabBar {{ background: transparent; qproperty-drawBase: 0; }}
QTabBar::tab {{ background: transparent; border: 2px solid transparent; border-radius: {CORNER['control']}px;
  min-height: {SIZE['control_small'] - 4}px; padding: 0 10px; margin: 0 2px {SPACE['s']}px 0; }}
QTabBar::tab:hover {{ background: {c['hover']}; }}
QTabBar::tab:selected {{ background: {c['selected']}; color: {c['on_selected']}; }}
QTabBar::tab:focus {{ border-color: {c['select']}; }}
QProgressBar {{ background: {c['track']}; border: 0; border-radius: 2px; min-height: 8px; max-height: 8px; }}
QProgressBar::chunk {{ background: {c['ink']}; border-radius: 2px; }}

QListView, QTreeView, QTableView {{ background: transparent; border: 0; outline: 0;
  selection-background-color: {c['selected']}; selection-color: {c['on_selected']}; }}
QListView[look="rows"]::item, QTreeView[look="rows"]::item, QTableView[look="rows"]::item {{
  min-height: 33px; border-top: 1px solid {c['line']}; }}
QListView::item:selected, QTreeView::item:selected, QTableView::item:selected {{ background: {c['selected']};
  color: {c['on_selected']}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: transparent; border: 0; padding: 0 0 7px 3px; color: {c['muted']}; font-size: {TEXT['small']}px; }}

QDialog, QMessageBox {{ background: {c['raised']}; }}
QMessageBox QLabel#qt_msgbox_label {{ font-weight: {WEIGHT['strong']}; }}
QMessageBox QLabel#qt_msgbox_label, QMessageBox QLabel#qt_msgbox_informativelabel {{ min-width: 300px; }}
QMenu, QToolTip {{ background: {c['raised']}; border: {thin}; padding: 6px; }}
QMenu::item {{ padding: 7px {SPACE['m']}px; border-radius: {CORNER['check']}px; }}
QMenu::item:selected {{ background: {c['selected']}; color: {c['on_selected']}; }}
QMenu::item:disabled {{ color: {c['disabled']}; }}
QMenu::separator {{ height: 1px; background: {c['line']}; margin: 6px {SPACE['m']}px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {c['disabled']}; border-radius: 3px; min-height: 32px; min-width: 32px; }}
QScrollBar::handle:hover {{ background: {c['muted']}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
  width: 0; height: 0; background: transparent; }}
"""
