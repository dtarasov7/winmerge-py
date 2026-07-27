# winmerge-py

[![Version](https://img.shields.io/badge/version-1.8.0-blue.svg)](CHANGELOG.md)

`winmerge-py` is a Linux terminal file comparison and merge tool inspired by WinMerge. It uses `urwid` to provide a two-panel TUI where changed lines and changed fragments inside lines are highlighted, and individual lines can be synchronized in either direction.

The tool is designed for practical line-by-line work in configuration files, documentation, scripts, and other UTF-8 text files. It also includes a focused single-line editor for cases where replacing a whole line is too coarse and a manual merge is needed.

## Features

- Two-panel side-by-side file comparison.
- Recursive two-directory comparison.
- Include/exclude filters for directory comparison.
- Optional two-panel tree interface for directory and branch comparisons.
- Line-level highlighting for inserted, deleted, and replaced lines.
- Intraline highlighting for changed fragments.
- Optional display of virtual missing-fragment markers.
- Line synchronization from left to right or right to left.
- Delete a line or insert an empty line in the active panel.
- Safe Git ref mode for comparing a working-tree file with another branch, tag, or commit.
- Directory-style Git comparison for a working tree against a ref or two refs against each other.
- Manual single-line editing with live comparison against the other panel.
- Synchronous horizontal scrolling inside the line editor.
- Undo for the last in-memory synchronization, manual edit, line insertion, or line deletion.
- Save the active panel or all changed panels.
- Backup creation before writing files.
- YAML-based color customization.
- Russian keyboard layout aliases for common hotkeys.

## Requirements

- Linux terminal.
- Python 3.8 or newer.
- `urwid` 2.0.1 or newer.
- Python packages listed in [requirements.txt](requirements.txt):

```bash
python3 -m pip install -r requirements.txt
```

## Usage

```bash
./winmerge_py.py LEFT_FILE RIGHT_FILE
```

With explicit encoding:

```bash
./winmerge_py.py --encoding utf-8 LEFT_FILE RIGHT_FILE
```

With a configuration file:

```bash
./winmerge_py.py --config config.example.yaml LEFT_FILE RIGHT_FILE
```

Show the application version:

```bash
./winmerge_py.py --version
```

Compare two directories recursively:

```bash
./winmerge_py.py LEFT_DIR RIGHT_DIR
```

This opens a changed-file list. `Enter` or `F4` opens the selected file pair in the two-panel comparison. `>` copies the selected file from the left directory to the right directory, and `<` copies it from right to left. Existing target files are backed up before overwrite. Press `W` to switch between list and tree views without leaving directory mode.

Use the alternative two-panel tree interface for directories and branch comparisons:

```bash
./winmerge_py.py --directory-view tree LEFT_DIR RIGHT_DIR
./winmerge_py.py --directory-view tree --git-ref master
./winmerge_py.py --directory-view tree --git-branches feature master
```

In tree view, directory rows start collapsed and are sorted by name together with files. `Enter` or `Space` expands or collapses a directory; on a file row, `Enter` or `F4` opens the file comparison. Press `F` to switch between the full tree, including equal files, and a filtered tree with only paths that have differences. Tree panels are framed with centered panel names; the active panel frame is bright, the inactive frame is gray, and both panel names stay bright. The cursor is drawn only in the active panel. Copied files remain visible in the full-tree mode after synchronization and focus stays on the same file after copy/restore. Rows use the same background colors as the file comparison screen. The file/difference statistics are shown inside the lower border of the left panel, the cursor position is shown inside the lower border of the right panel, and operation/error messages are shown on a separate line under the panels. In Git tree view, a missing-side `B [нет]` marker means the file existed at the merge base before branch divergence; `B` is drawn bright so it is easier to distinguish from `[нет]`.

Directory list and tree views share these hotkeys:

| Key | Action |
| --- | --- |
| Arrow keys / `PgUp` / `PgDn` | Navigate rows |
| `Home` / `End` | Move to the first or last row |
| `Tab` | In tree view only, switch the active panel |
| `Enter` / `Space` / `F4` | Toggle a tree directory or open the selected file pair |
| `>` / `.` / `ю` / `Ю` | Copy selected file from left to right, when enabled |
| `<` / `,` / `б` / `Б` | Copy selected file from right to left, or restore `> B` Git-ref rows |
| `W`, `w`, `ц`, `Ц` | Switch between list and tree views |
| `F`, `f`, `а`, `А` | In tree view only, switch between all paths and different paths |
| `F10` | Exit directory mode |

Directory operations and errors are appended to `winmerge-py.log` in the current working directory.

Directory comparison supports include and exclude glob filters:

```bash
./winmerge_py.py --include "*.yaml,*.conf" --exclude ".git,__pycache__,*.pyc" LEFT_DIR RIGHT_DIR
```

By default, `.git` and `__pycache__` directories are excluded. `--include` limits compared files to matching names or relative paths. `--exclude` skips matching files and directories and has priority over `--include`.

Compare a working-tree file with the same file from another Git ref:

```bash
./winmerge_py.py --git-ref master path/to/file.yaml
```

In Git ref mode, the left panel is the working-tree file and the right panel is read-only content loaded with `git show REF:path/to/file.yaml`. The program does not switch branches and never writes to the Git ref side. Synchronize or edit into the left panel, then save the working file with `F2`, `F5`, `s`, or `ы`.

Compare the current working tree with a Git ref as a directory:

```bash
./winmerge_py.py --git-ref master
```

This opens a list of changed paths. `Enter` or `F4` opens the selected path in the two-panel file comparison. After leaving the file comparison with `F10`, the path list is rebuilt so saved changes disappear from the list when they match the ref.

Compare two Git refs as read-only directory trees:

```bash
./winmerge_py.py --git-branches feature master
```

This mode is for review. Both opened file panels are read-only because neither side is the working tree.

To create a demo repository with prepared branch-difference scenarios:

```bash
scripts/create_git_demo_repo.sh /tmp/winmerge-py-demo-repo
cd /tmp/winmerge-py-demo-repo
/path/to/winmerge_py.py --git-ref master
```

## Main Screen

The main screen contains two synchronized panels:

- the left file is shown on the left;
- the right file is shown on the right;
- matching lines use the default terminal colors;
- changed lines are highlighted;
- changed fragments inside a changed line are highlighted separately;
- missing line positions are shown with an empty side and a `-` line number marker.

Both panels are enclosed in frames, with each file name centered in its top border. The active panel frame is visible, while the inactive frame is drawn in the background color. There is no separate vertical divider between the panels. Press `Tab` to switch the active panel.

## Hotkeys

| Key | Action |
| --- | --- |
| `Tab` | Switch active panel |
| Arrow keys / `PgUp` / `PgDn` | Navigate lines |
| `Home` / `End` | Move to the first or last line |
| `n`, `N`, `т`, `Т` | Next difference |
| `p`, `P`, `з`, `З` | Previous difference |
| `>` / `.` / `ю` / `Ю` | Copy/synchronize current line from left to right |
| `<` / `,` / `б` / `Б` | Copy/synchronize current line from right to left |
| `Enter` / `Space` | Synchronize from active panel to the other panel |
| `Insert` | Insert an empty line before the active panel's current position |
| `Delete` | Delete the active panel's current line |
| `e`, `E`, `у`, `У`, `F4` | Open line editor for the active panel |
| `v`, `V`, `м`, `М` | Toggle virtual missing-fragment markers |
| `z`, `Z`, `я`, `Я` | Undo the last in-memory merge/edit operation |
| `F2` | Save the active panel after confirmation |
| `F5`, `s`, `S`, `ы`, `Ы` | Save all changed panels |
| `F10` | Quit, showing a confirmation dialog when there are unsaved changes |

## Line Synchronization

The synchronization commands operate on the current diff row.

- If both panels have a line at the current row, synchronization replaces the target line.
- If only the source panel has a line, synchronization inserts it into the target panel.
- If only the target panel has a line and the source side is empty, synchronization deletes the target line.
- After a successful synchronization, the cursor automatically moves to the next difference, as if `n` had been pressed.

These changes happen in memory first. Use `F2`, `F5`, `s`, or `ы` to write changes to disk.

In Git ref mode, the right panel is read-only. Use `<` or make the right panel active and press `Enter`/`Space` to apply selected lines from the ref into the working file.

In directory-style Git mode, path markers mean:

- `M` - the file exists on both sides and differs;
- `<` - the file exists only on the left side;
- `>` - the file exists only on the right side.
- `B` - the file existed at the merge base, before the refs diverged;
- `+` - the file did not exist at the merge base and was added after divergence;
- `?` - merge-base information is unavailable.

For `--git-ref master`, the left side is the working tree and the right side is `master`, so `>` means "exists only in master".
Only the marker characters are colored; file names use normal row colors to keep long lists readable.

In `--git-ref REF` directory mode, press `<` on a selected `> B` row to restore that file from the right-side ref into the working tree. The file is copied by reading `REF:path` directly; branches are not checked out or switched. If the restored file should become part of the current branch history, stage and commit it with Git after reviewing it.

Examples:

- `> + file.txt` means the file exists only in `master` and was added after the current branch diverged.
- `> B file.txt` means the file existed before divergence and is missing from the working-tree side now.

## Manual Line Editor

Whole-line replacement is not always enough. For example, when one side contains an inserted fragment and the other side contains a different trailing fragment, a manual merge may be needed.

Open the editor with `e` or `F4`.

The editor shows:

- the original line from the active panel;
- the original line from the other panel;
- the editable line.

The other panel's original line is compared against the current editable text. As you type, delete, or move through the text, the highlighted differences are recalculated.

Editor hotkeys:

| Key | Action |
| --- | --- |
| `Left` / `Right` | Move cursor |
| `Home` / `End` | Jump to start/end |
| `Tab` | Insert a tab character |
| `Backspace` / `Delete` | Delete characters |
| `F7` | Switch editor to the other panel on the same diff row |
| `Enter` | Apply the edited line |
| `Esc` | Cancel editing |

Inside the editor, `v`, `V`, `м`, and `М` are normal input characters. The missing-marker toggle is available on the main screen.

## Missing Fragment Markers

The tool can show virtual `[нет]` markers where one side has no matching fragment. These markers are useful for understanding insertions and deletions inside a line, but they can shift visible text and make whitespace-sensitive structures harder to inspect.

Use `v`, `V`, `м`, or `М` on the main screen to toggle these markers.

When markers are disabled:

- virtual `[нет]` text is hidden;
- real changed characters remain highlighted;
- line alignment is less disturbed by virtual text.

## Saving and Backups

Saving creates a backup of the previous file content before writing the new content. If a file is created from a Git ref and does not exist yet in the working tree, no backup is needed.

Backup names are created by appending a timestamp to the original file name:

```text
example.yaml-2026-05-22-14:30:15
```

If a backup with the same timestamp already exists, a numeric suffix is added.

Save options:

- `F2` saves only the active panel after a confirmation dialog.
- `F5`, `s`, `S`, `ы`, or `Ы` saves all changed panels.
- On quit, if there are unsaved changes, a dialog offers to cancel, save the left panel and quit, save the right panel and quit, save both panels and quit, or quit without saving.
- The active-panel save confirmation accepts `Enter`, `Y`, `y`, `Н`, `н`, `Д`, or `д` to save and `Esc`, `N`, `n`, `Т`, or `т` to cancel.
- The quit confirmation accepts `Esc`, `N`, `n`, `Т`, `т`, or `1` to cancel; `L`, `l`, `Д`, `д`, or `2` to save the left panel and quit; `R`, `r`, `К`, `к`, or `3` to save the right panel and quit; `A`, `a`, `Ф`, `ф`, `F5`, `S`, `s`, `Ы`, or `ы` to save both panels and quit; and `F10` or `4` to quit without saving.

## Undo

`z` undoes the last in-memory synchronization, manual line edit, empty-line insertion, or line deletion.

Undo history is cleared after a successful save. This prevents the UI buffer from being rolled back after a file has already been written to disk.

## Color Configuration

Colors can be customized with a YAML file. See [config.example.yaml](config.example.yaml).

Directory comparison filters can also be configured in YAML:

```yaml
directory:
  recursive: true
  exclude:
    - .git
    - __pycache__
    - "*.pyc"
```

Command-line `--include` overrides YAML `directory.include`; command-line `--exclude` is added to the default and YAML exclude lists.

Example:

```yaml
colors:
  changed_line:
    foreground: white
    background: dark gray

  changed_chars:
    foreground: dark red
    background: yellow
    mono: bold
```

Supported friendly color keys:

| Key | Applies To |
| --- | --- |
| `changed_line` | Whole changed rows in the main two-panel view |
| `changed_chars` | Changed fragments in the main view and editor |
| `editor_changed_chars` | Changed fragments only in the line editor |
| `editor_label` | Labels above source lines in the line editor |
| `editor_source_line` | Source/reference lines in the line editor |
| `missing_line` | Missing-line placeholders |
| `git_modified` | Modified-path marker in Git directory view |
| `git_left_only` | Marker for a path that exists only on the left |
| `git_right_only` | Marker for a path that exists only on the right |
| `git_base_new` | Marker for a path added after branch divergence |
| `git_base_existing` | Marker for a path that existed at the merge base |
| `git_base_unknown` | Marker for a path with unknown merge-base state |
| `file_border` | Hidden inactive-panel frame in the main file comparison |
| `file_border_active` | Visible active-panel frame in the main file comparison |
| `file_border_title` | File names inside the main comparison's top borders |
| `tree_border` | Inactive panel border in tree directory view |
| `tree_border_active` | Active panel border in tree directory view |
| `tree_border_title` | Panel names inside tree directory view borders |

You can also override internal palette names directly, such as `replace`, `inline_change`, `edit_inline_change`, `edit_sample`, or `active_focus`.

Color names are standard `urwid` terminal colors, for example `black`, `dark red`, `dark gray`, `yellow`, `white`, and `default`.

## Limitations

- The comparison is line-oriented and uses Python's `difflib.SequenceMatcher`.
- File editing is still two-way; merge-base data is used only to annotate Git directory comparison rows.
- The built-in editor is a single-line editor, not a full text editor.
- Binary files are not supported.
- The program expects text files readable with the selected encoding.

## Project Files

- [winmerge_py.py](winmerge_py.py) - main application.
- [requirements.txt](requirements.txt) - Python dependencies.
- [config.example.yaml](config.example.yaml) - sample color and directory-filter configuration.
- [scripts/create_git_demo_repo.sh](scripts/create_git_demo_repo.sh) - demo Git repository generator.
- [CHANGELOG.md](CHANGELOG.md) - release history.
- [CHANGELOG-rus.md](CHANGELOG-rus.md) - release history in Russian.
- [diagrams](diagrams) - PlantUML architecture and workflow diagrams.

## Author

**Tarasov Dmitry**
- Email: dtarasov7@gmail.com

## Attribution
Parts of this code were generated with assistance
