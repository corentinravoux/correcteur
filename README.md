# Correcteur

[![tests](https://github.com/corentinravoux/correcteur/actions/workflows/tests.yml/badge.svg)](https://github.com/corentinravoux/correcteur/actions/workflows/tests.yml)

A small desktop grammar checker for French and English. Paste text, press
**Check**, correct what is underlined, copy the result back.

Checking is done by [LanguageTool](https://github.com/languagetool-org/languagetool),
running as a private server on your machine: no account, no subscription, and
the text never leaves your computer. The server starts when the window opens and
stops when it closes, so nothing stays in memory between uses.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshot-dark.png">
  <img alt="Correcteur: a French and an English paragraph with their mistakes underlined, and the corrections in the margin" src="docs/screenshot.png">
</picture>

## Install

Requirements: Linux, Python ≥ 3.11, and a Java runtime ≥ 17. On X11, Qt also
needs `libxcb-cursor0` (Debian/Ubuntu: `sudo apt install libxcb-cursor0`).

```bash
pip install correcteur
correcteur --download --grammalecte --ngrams fr,en   # engines into ~/.local/share/correcteur
correcteur --install-desktop                         # adds "Correcteur" to the application menu
```

`--download` alone fetches LanguageTool (250 MB). The extras are optional:

- `--grammalecte` adds [Grammalecte](https://grammalecte.net) (25 MB), a French
  grammar checker used as a second opinion on French text. When both engines
  flag the same words, Grammalecte's fix is offered first.
- `--ngrams fr,en` improves the detection of confused words (*their/there*,
  *a/à*, *sa/ça*). It is large: French 1.8 GB, English 9 GB to download, 18 GB
  unpacked for both.

`--into DIR` installs somewhere else; point `engine_dir`, `ngrams_dir` and
`grammalecte_dir` at it in the configuration.

## Use

Start **Correcteur** from the menu, or run `correcteur`.

| Action | How |
|---|---|
| Check | **Check** button or `Ctrl+Enter` |
| Paste the clipboard and check it | **Paste and check** or `Ctrl+Shift+V` |
| Fix one issue | click a suggestion in the margin, or click the underlined text |
| See the explanation | read the margin note, or hover the underlined text |
| Review issue by issue | `F8` opens the next issue's menu: `Enter` applies the suggestion and moves on, the arrows pick another, `I` ignores, `Esc` stops (`Shift+F8` goes backwards) |
| Open the menu of the issue at the cursor | the Menu key or `Shift+F10` |
| Apply every first suggestion | **Accept all** (`Ctrl+Z` undoes it) |
| Copy the text | **Copy the text** or `Ctrl+Shift+C` |

Every issue gets a note in the margin: one button per suggestion, the words it
replaces struck through, the kind of mistake (spelling, grammar, style,
typography) and the explanation. The note of the issue at the cursor is grey, and
shows **Ignore** and the other actions; click a note to go to its words. The
window follows the desktop's light or dark setting. In a narrow window, the
languages become a list.

When LanguageTool does not start or a check fails, the reason is written above the
text.

**Style** enables LanguageTool's "picky" rules (wordiness,
repetitions…). In **Auto** mode each paragraph is checked in its own language,
so French and English can be mixed in one text.

**LaTeX** checks only the prose of LaTeX source: commands, maths, citations,
references and comments are skipped, while section titles, emphasis, captions
and footnotes are checked. It is ticked automatically when pasted text looks
like LaTeX. An issue that overlaps a command has no suggestion, so that fixing
it cannot break the command.

**Ignore** and **Turn off the rule**, in a margin note or the menu of an
underline, last across sessions: an ignored issue is never flagged again for the
same text, a rule turned off is never applied. Spelling has no "Turn off the rule":
add the word to the dictionary instead. **Add to the dictionary** adds the word to
the dictionary of the paragraph's language; the menu also offers the dictionary
of all languages. The **Exceptions** button at the bottom lists the rules turned
off, the ignored issues and the dictionary words, each with a way to undo it.

In LaTeX mode, macros without arguments read as what they stand for: those
defined in the pasted text, and those of the files listed in `latex_preamble`
(`\newcommand\mnras{MNRAS}` makes `\mnras` read "MNRAS"; a macro that
stands for maths, such as `\lcdm`, reads as one word).

The interface is in French or English, following the system language, or the
`interface` setting.

**Accept all** takes the first suggestion each time, which is not always the
right one (*des pomme* → *de la pomme* rather than *des pommes*); look over
the result.

Your words and exceptions are plain text, one entry per line, in
`~/.config/correcteur/`: `dictionary.txt` (all languages),
`dictionary-fr.txt`, `dictionary-en.txt`, `ignored.txt` and
`disabled-rules.txt`.

Without the window:

```bash
correcteur --check notes.txt            # prints line:column, issue and suggestion
correcteur --check chapter.tex          # .tex files are read as LaTeX (or force --latex / --no-latex)
echo "Il ont faim." | correcteur --check - --language fr
```

## Configure

Optional, in `~/.config/correcteur/config.toml`:

```toml
engine_dir = "~/Software/languagetool"        # a LanguageTool-X.Y folder, or its parent
ngrams_dir = "~/Software/languagetool/ngrams"  # folder holding en/ and fr/
java = "java"
heap = "1g"                                     # Java memory limit
english_variant = "en-US"                       # used by Auto: en-US or en-GB
dictionary = "~/.config/correcteur/dictionary.txt"
disabled_rules = "~/.config/correcteur/disabled-rules.txt"
ignored = "~/.config/correcteur/ignored.txt"
grammalecte = true                              # use Grammalecte when installed
grammalecte_dir = "~/.local/share/correcteur/grammalecte"
latex_preamble = ["~/thesis/macros.sty"]        # macros LaTeX mode knows
interface = "auto"                              # "fr", "en", or "auto"
```

## Develop

```bash
pip install -e ".[dev]"
pytest          # the integration tests run only when LanguageTool is installed
```

The look (`look.py`, `fonts/` and the drawings `*.svg`) is written by onelook, the
common look of the author's apps, with `onelook write correcteur src/correcteur`.
Do not edit or format these files. Colours and sizes are read from `look.py`; what
only this app has is in `rules` in `app.py`.

### Release

```bash
uvx bump-my-version bump patch   # or minor / major: sets __version__, commits, tags v<version>
git push --follow-tags
```

Date the entry in `CHANGELOG.md` first. The `release` workflow checks that the
tag matches the version, builds, and creates the GitHub release with the sdist
and wheel attached.

## Licence

MIT. LanguageTool (LGPL-2.1) and Grammalecte (GPL-3.0) are downloaded
separately, not bundled. The fonts Barlow and IBM Plex Mono are bundled under the
SIL Open Font License (`src/correcteur/fonts/`).
