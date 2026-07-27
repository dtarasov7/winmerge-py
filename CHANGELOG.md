# Changelog

All notable changes to this project will be documented in this file.

This project uses semantic versioning.

## [1.8.0] - 2026-07-24

### Added

- The quit dialog can save both changed panels before exiting.
- The active panel can delete its current line with `Delete` or insert an empty line before it with `Insert`.

### Changed

- The main file comparison shows two centered-title frames: the active panel frame is visible while the inactive one is drawn in the background color.
- After synchronizing a row, the cursor automatically moves to the next difference.
- Documentation and PlantUML diagrams now match the current code.
- Version badge now points to 1.8.0.

### Fixed

- The main comparison cursor now moves within the visible viewport before scrolling begins at its edge.

## [1.7.5] - 2026-05-22

### Changed

- Tree view now draws side borders through empty body space below the last file row.
- Tree view keeps inactive panel titles bright while inactive panel borders remain gray.
- Tree view now displays file/difference statistics inside the lower border of the left panel.
- Version badge now points to 1.7.5.

## [1.7.4] - 2026-05-22

### Changed

- Tree view now draws permanent panel borders with centered panel names.
- Tree view highlights focus only in the active panel.
- Tree view uses bright active borders and gray inactive borders.
- Version badge now points to 1.7.4.

## [1.7.3] - 2026-05-22

### Fixed

- Tree view now restores focus to the same file after copy, restore, or file comparison actions.

### Changed

- Version badge now points to 1.7.3.

## [1.7.2] - 2026-05-22

### Changed

- Tree view now builds from the full compared file set, including equal files.
- Tree view keeps expanded directories after opening, copying, or restoring files.
- Version badge now points to 1.7.2.

### Fixed

- Copied files no longer disappear from tree view just because they became equal.
- Directories containing only equal files on one side are no longer shown as missing.

## [1.7.1] - 2026-05-22

### Changed

- Tree view now uses the same row background colors as the file comparison screen.
- Tree view no longer shows status marker characters in file and directory rows.
- Tree view header was simplified to panel names only.
- Version badge now points to 1.7.1.

### Fixed

- Focused tree rows now show a visible blue cursor on the active panel.

## [1.7.0] - 2026-05-22

### Added

- Alternative two-panel tree interface for directory and branch comparisons via `--directory-view tree`.
- Collapsible directory rows in tree view, initially closed and sorted by name with files.
- Tree view support for existing open, copy, and Git restore actions.

### Changed

- Version badge now points to 1.7.0.

## [1.6.0] - 2026-05-22

### Added

- Include and exclude glob filters for recursive directory comparison.
- YAML `directory` section with `recursive`, `include`, and `exclude` settings.
- Default directory exclusions for `.git` and `__pycache__`.

### Changed

- Version badge now points to 1.6.0.

## [1.5.0] - 2026-05-22

### Added

- Recursive comparison of two filesystem directories.
- Directory comparison list with `Enter`/`F4` to open selected file pairs.
- Whole-file copy from left to right or right to left in directory comparison mode.

### Changed

- Version badge now points to 1.5.0.

## [1.4.0] - 2026-05-22

### Added

- Restore selected `> B` files from the right-side Git ref into the working tree from the Git directory comparison list.
- Demo Git repository generator for checking Git comparison modes.

### Changed

- Version badge now points to 1.4.0.

## [1.3.1] - 2026-05-22

### Changed

- Git directory comparison now colors only the status and merge-base marker characters, not whole rows.
- Version badge now points to 1.3.1.

## [1.3.0] - 2026-05-22

### Added

- Merge-base awareness in Git directory comparison rows.
- `B`, `+`, and `?` path markers showing whether a file existed before branch divergence, was added after divergence, or has unknown base status.

### Changed

- Version badge now points to 1.3.0.

## [1.2.2] - 2026-05-22

### Fixed

- Mouse click events no longer crash the file comparison or Git directory comparison screens.

### Changed

- Mouse tracking is disabled because the current UI is keyboard-driven.
- Version badge now points to 1.2.2.

## [1.2.1] - 2026-05-22

### Fixed

- Arrow-key navigation in the Git directory comparison list.
- Low-contrast right-only Git path rows.

### Changed

- Git directory comparison rows now use dedicated colors for modified, left-only, and right-only paths.
- Version badge now points to 1.2.1.

## [1.2.0] - 2026-05-22

### Added

- Directory-style Git comparison for the current working tree against a ref with `--git-ref REF`.
- Read-only directory-style comparison between two refs with `--git-branches LEFT_REF RIGHT_REF`.
- Changed-path list UI with `M`, `<`, and `>` markers and `Enter`/`F4` to open the selected file comparison.
- Support for creating a missing working-tree file by applying lines from a Git ref.

### Changed

- Version badge now points to 1.2.0.
- Saving now skips backup creation when the target file does not exist yet.

## [1.1.0] - 2026-05-22

### Added

- Safe `--git-ref REF FILE` mode for comparing a working-tree file with the same file from another branch, tag, or commit.
- Read-only reference panel in Git ref mode, loaded through `git show` without checkout or branch switching.
- `--version` command-line option.

### Changed

- Version badge now points to 1.1.0.

## [1.0.0] - 2026-05-22

### Added

- Initial public release.
- Two-panel side-by-side file comparison for Linux terminals.
- Line-level highlighting for inserted, deleted, and replaced lines.
- Intraline highlighting for changed fragments.
- Optional virtual `[нет]` markers for absent fragments.
- Selective line synchronization from left to right or right to left.
- Manual single-line editor with live comparison against the opposite panel.
- Synchronized horizontal scrolling in the line editor.
- Hotkeys for next/previous difference navigation, undo, saving, and exit.
- Save confirmation dialogs and timestamped backup files before overwriting.
- YAML-based color customization.
- Russian keyboard layout aliases for common hotkeys.
- English and Russian README files.
- PlantUML architecture and workflow diagrams.
