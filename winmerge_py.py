#!/usr/bin/env python3
"""Two-panel line merge utility for Linux terminals."""

from __future__ import annotations

import argparse
import difflib
import filecmp
import fnmatch
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

try:
    import urwid
except ImportError as exc:  # pragma: no cover - depends on host environment
    raise SystemExit(
        "Требуется пакет urwid. Установите его командой: "
        "python3 -m pip install urwid"
    ) from exc


__VERSION__ = "1.8.0"
__AUTHOR__ = "Tarasov Dmitry"


LEFT = "left"
RIGHT = "right"

NEXT_DIFF_KEYS = frozenset(("n", "N", "т", "Т"))
PREV_DIFF_KEYS = frozenset(("p", "P", "з", "З"))
SYNC_RIGHT_KEYS = frozenset((">", ".", "ю", "Ю"))
SYNC_LEFT_KEYS = frozenset(("<", ",", "б", "Б"))
UNDO_KEYS = frozenset(("z", "Z", "я", "Я"))
QUIT_KEYS = frozenset(("f10",))
EDIT_KEYS = frozenset(("e", "E", "у", "У"))
DELETE_LINE_KEYS = frozenset(("delete", "delete char"))
INSERT_EMPTY_LINE_KEYS = frozenset(("insert", "insert char"))
TOGGLE_MISSING_KEYS = frozenset(("v", "V", "м", "М"))
TOGGLE_VIEW_KEYS = frozenset(("w", "W", "ц", "Ц"))
TOGGLE_TREE_FILTER_KEYS = frozenset(("f", "F", "а", "А"))
CONFIRM_YES_KEYS = frozenset(("enter", "y", "Y", "н", "Н", "д", "Д"))
CONFIRM_NO_KEYS = frozenset(("esc", "n", "N", "т", "Т"))
QUIT_CANCEL_KEYS = frozenset(("esc", "n", "N", "т", "Т", "1"))
QUIT_SAVE_LEFT_KEYS = frozenset(("l", "L", "д", "Д", "2"))
QUIT_SAVE_RIGHT_KEYS = frozenset(("r", "R", "к", "К", "3"))
QUIT_SAVE_ALL_KEYS = frozenset(("f5", "s", "S", "ы", "Ы", "a", "A", "ф", "Ф"))
QUIT_WITHOUT_SAVE_KEYS = frozenset(("f10", "4"))
EDIT_LEFT_KEYS = frozenset(("left", "cursor left", "ctrl b"))
EDIT_RIGHT_KEYS = frozenset(("right", "cursor right", "ctrl f"))
EDIT_HOME_KEYS = frozenset(("home", "cursor max left", "ctrl a"))
EDIT_END_KEYS = frozenset(("end", "cursor max right", "ctrl e"))
EDIT_BACKSPACE_KEYS = frozenset(("backspace", "ctrl h"))
EDIT_DELETE_KEYS = frozenset(("delete", "delete char"))
SAVE_ALL_KEYS = frozenset(("s", "S", "ы", "Ы", "f5"))

DEFAULT_PALETTE = [
    ("header", "black", "light gray"),
    ("header_active", "white", "dark blue", "bold"),
    ("dialog", "white", "dark blue"),
    ("edit_label", "light gray", "dark blue"),
    ("edit_sample", "white", "dark blue"),
    ("edit_inline_change", "white", "dark red", "bold"),
    ("edit_line", "white", "black"),
    ("edit_cursor", "black", "light gray", "bold"),
    ("edit_missing", "dark gray", "dark blue"),
    ("footer", "black", "light gray"),
    ("status", "yellow", "black"),
    ("equal", "default", "default"),
    ("diff", "black", "dark cyan"),
    ("replace", "black", "yellow"),
    ("inline_change", "white", "dark red", "bold"),
    ("missing", "dark gray", "black"),
    ("git_row", "default", "default"),
    ("git_modified", "yellow", "default", "bold"),
    ("git_left_only", "light cyan", "default", "bold"),
    ("git_right_only", "light red", "default", "bold"),
    ("git_base_new", "light green", "default", "bold"),
    ("git_base_existing", "light blue", "default", "bold"),
    ("git_base_unknown", "light gray", "default"),
    ("focus", "black", "light gray"),
    ("active_focus", "white", "dark blue", "bold"),
    ("file_border", "black", "black"),
    ("file_border_active", "white", "black", "bold"),
    ("file_border_title", "white", "black", "bold"),
    ("tree_border", "dark gray", "black"),
    ("tree_border_active", "white", "black", "bold"),
    ("tree_border_title", "white", "black", "bold"),
]

COLOR_TARGETS = {
    "changed_line": ("diff", "replace"),
    "changed_chars": ("inline_change", "edit_inline_change"),
    "editor_changed_chars": ("edit_inline_change",),
    "editor_label": ("edit_label",),
    "editor_source_line": ("edit_sample",),
    "missing_line": ("missing",),
    "git_modified": ("git_modified",),
    "git_left_only": ("git_left_only",),
    "git_right_only": ("git_right_only",),
    "git_base_new": ("git_base_new",),
    "git_base_existing": ("git_base_existing",),
    "git_base_unknown": ("git_base_unknown",),
    "file_border": ("file_border",),
    "file_border_active": ("file_border_active",),
    "file_border_title": ("file_border_title",),
    "tree_border": ("tree_border",),
    "tree_border_active": ("tree_border_active",),
    "tree_border_title": ("tree_border_title",),
}

TREE_FILLER_ROWS = 2000
FILE_FILLER_ROWS = 2000

DEFAULT_DIRECTORY_EXCLUDES = (".git", "__pycache__")
OPERATION_LOG_FILE = "winmerge-py.log"


def log_operation_event(message: str, error: bool = False) -> Optional[str]:
    """Append one operation or error message to the log file.

    RU: Добавляет сообщение об операции или ошибке в лог-файл.

    Args:
        message: Message text to write.
        error: True to mark the event as an error.

    Returns:
        None on success, otherwise an error description.
    """

    level = "ERROR" if error else "INFO"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_path = Path.cwd() / OPERATION_LOG_FILE
    try:
        with log_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(f"{timestamp} [{level}] {message}\n")
    except OSError as exc:
        return f"Ошибка записи лога {log_path}: {exc}"
    return None


@dataclass
class BufferState:
    """Store one panel buffer and its persistence metadata.

    RU: Хранит буфер панели и метаданные сохранения.

    Attributes:
        path: Path to the backing file or display-only pseudo path.
        lines: File content split into lines with line endings preserved.
        dirty: True when the in-memory buffer differs from disk.
        read_only: True when this panel cannot be modified or saved.
        title: Optional display title used instead of path.
    """

    path: Path
    lines: list[str]
    dirty: bool = False
    read_only: bool = False
    title: Optional[str] = None


@dataclass(frozen=True)
class DirectoryFilterConfig:
    """Store recursive directory comparison filters.

    RU: Хранит фильтры рекурсивного сравнения каталогов.

    Attributes:
        recursive: True to scan subdirectories.
        include: Optional glob patterns for files to include.
        exclude: Glob patterns for files or directories to skip.
    """

    recursive: bool = True
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = DEFAULT_DIRECTORY_EXCLUDES


@dataclass(frozen=True)
class AppConfig:
    """Store parsed application configuration.

    RU: Хранит разобранную конфигурацию приложения.

    Attributes:
        palette: urwid palette.
        directory: Directory comparison options.
    """

    palette: list[tuple[str, ...]]
    directory: DirectoryFilterConfig


@dataclass
class UndoState:
    """Store a complete in-memory snapshot for one undo step.

    RU: Хранит полный снимок состояния в памяти для одного шага undo.

    Attributes:
        left_lines: Left buffer lines before a change.
        right_lines: Right buffer lines before a change.
        left_dirty: Previous dirty flag for the left buffer.
        right_dirty: Previous dirty flag for the right buffer.
        focus_position: Diff row focus to restore after undo.
    """

    left_lines: list[str]
    right_lines: list[str]
    left_dirty: bool
    right_dirty: bool
    focus_position: int


@dataclass
class LineEditState:
    """Track modal single-line editor state.

    RU: Хранит состояние модального редактора одной строки.

    Attributes:
        side: Edited panel side.
        index: Line index in the edited buffer.
        focus_position: Diff row focus to restore after closing the editor.
        original_active: Original text from the edited side, without line ending.
        original_other: Original text from the other side, without line ending.
        text: Current editable text, without line ending.
        ending: Original line ending to preserve on apply.
        cursor: Cursor position in text.
        scroll: Horizontal scroll offset shared by reference rows.
    """

    side: str
    index: int
    focus_position: int
    original_active: str
    original_other: Optional[str]
    text: str
    ending: str
    cursor: int
    scroll: int = 0


@dataclass(frozen=True)
class DiffRow:
    """Represent one aligned row in the side-by-side diff view.

    RU: Описывает одну выровненную строку в двухпанельном diff-представлении.

    Attributes:
        left_index: Left file line index, or None when the row is absent.
        right_index: Right file line index, or None when the row is absent.
        left_line: Left line text with line ending, or None.
        right_line: Right line text with line ending, or None.
        kind: Diff kind: equal, replace, insert, or delete.
    """

    left_index: Optional[int]
    right_index: Optional[int]
    left_line: Optional[str]
    right_line: Optional[str]
    kind: str

    @property
    def is_difference(self) -> bool:
        """Return whether this row represents a difference.

        RU: Возвращает, представляет ли строка различие.

        Returns:
            True for insert, delete, or replace rows.
        """

        return self.kind != "equal"


@dataclass(frozen=True)
class GitCompareRow:
    """Represent one changed path in a Git directory-style comparison.

    RU: Описывает один измененный путь в Git-сравнении в стиле каталогов.

    Attributes:
        path: Repository-relative file path.
        status: Difference kind: modified, left_only, or right_only.
        left_exists: True when the path exists on the left side.
        right_exists: True when the path exists on the right side.
        existed_in_base: True when the path existed at the merge base.
    """

    path: str
    status: str
    left_exists: bool
    right_exists: bool
    existed_in_base: Optional[bool] = None


@dataclass(frozen=True)
class GitDirectoryAction:
    """Represent a requested action from the Git directory comparison UI.

    RU: Описывает действие, выбранное в UI Git-сравнения каталогов.

    Attributes:
        kind: Action kind, for example open/copy/restore_from_right/toggle_view/toggle_tree_filter.
        row: Changed path row for the action, if applicable.
    """

    kind: str
    row: Optional[GitCompareRow]


@dataclass
class DirectoryTreeNode:
    """Represent one file or directory in the two-panel tree view.

    RU: Описывает файл или каталог в двухпанельном дереве.

    Attributes:
        name: Display name of the node.
        path: POSIX path relative to the compared root.
        is_dir: True for directory nodes.
        children: Child nodes by basename.
        row: Source file comparison row for file nodes.
        status: Difference kind: modified, left_only, or right_only.
        left_exists: True when the node exists on the left side.
        right_exists: True when the node exists on the right side.
        existed_in_base: Merge-base marker for Git rows.
    """

    name: str
    path: str
    is_dir: bool
    children: dict[str, "DirectoryTreeNode"] = field(default_factory=dict)
    row: Optional[GitCompareRow] = None
    status: str = "modified"
    left_exists: bool = False
    right_exists: bool = False
    existed_in_base: Optional[bool] = None


class SelectableText(urwid.Text):
    """Text widget that can receive ListBox focus.

    RU: Текстовый виджет, который может получать фокус ListBox.
    """

    def selectable(self) -> bool:
        """Return that this text can be focused.

        RU: Сообщает, что текст может получать фокус.

        Returns:
            Always True.
        """

        return True

    def keypress(self, size: tuple[int, ...], key: str) -> str:
        """Return unhandled keys to the parent ListBox.

        RU: Возвращает необработанные клавиши родительскому ListBox.

        Args:
            size: Available widget size from urwid.
            key: urwid key name or typed character.

        Returns:
            The original key.
        """

        return key


def read_lines(path: Path, encoding: str) -> list[str]:
    """Read a text file while preserving line endings.

    RU: Читает текстовый файл с сохранением окончаний строк.

    Args:
        path: File path to read.
        encoding: Text encoding used for decoding.

    Returns:
        Lines including their original line endings.

    Raises:
        OSError: If the file cannot be opened.
        UnicodeError: If the file cannot be decoded with encoding.
    """

    with path.open("r", encoding=encoding, newline="") as handle:
        return handle.read().splitlines(keepends=True)


def write_lines(path: Path, lines: list[str], encoding: str) -> None:
    """Write lines to a text file without altering line endings.

    RU: Записывает строки в файл без преобразования окончаний строк.

    Args:
        path: File path to write.
        lines: Lines to write, including desired line endings.
        encoding: Text encoding used for encoding.

    Raises:
        OSError: If the file cannot be written.
        UnicodeError: If text cannot be encoded with encoding.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=encoding, newline="") as handle:
        handle.write("".join(lines))


def make_backup(path: Path) -> Path:
    """Copy the current file to a timestamped backup path.

    RU: Копирует текущий файл в backup с timestamp в имени.

    Args:
        path: Existing file to copy before overwriting.

    Returns:
        Path to the created backup file.

    Raises:
        OSError: If the source file cannot be copied or backup cannot be created.
    """

    stamp = datetime.now().strftime("%Y-%m-%d-%H:%M:%S")
    backup = path.with_name(f"{path.name}-{stamp}")
    counter = 1
    while backup.exists():
        backup = path.with_name(f"{path.name}-{stamp}-{counter}")
        counter += 1
    shutil.copy2(path, backup)
    return backup


def write_lines_with_optional_backup(
    path: Path,
    lines: list[str],
    encoding: str,
) -> None:
    """Write lines and back up the previous file when it exists.

    RU: Записывает строки и создает backup прежнего файла, если он существует.

    Args:
        path: File path to write.
        lines: Lines to write.
        encoding: Text encoding used for writing.

    Raises:
        OSError: If the backup or write operation fails.
        UnicodeError: If text cannot be encoded with encoding.
    """

    if path.exists():
        make_backup(path)
    write_lines(path, lines, encoding)


class GitRefError(RuntimeError):
    """Report a failure while reading a file from a Git ref.

    RU: Сообщает об ошибке чтения файла из Git ref.
    """


def run_git_command(args: list[str], cwd: Path) -> bytes:
    """Run a Git command without invoking a shell.

    RU: Запускает команду Git без shell.

    Args:
        args: Git arguments after the git executable.
        cwd: Directory passed to git with -C.

    Returns:
        Standard output bytes from Git.

    Raises:
        GitRefError: If Git cannot be executed or exits with an error.
    """

    try:
        result = subprocess.run(
            ["git", "-C", str(cwd), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError as exc:
        raise GitRefError(f"Не удалось запустить git: {exc}") from exc

    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        if not message:
            message = f"git завершился с кодом {result.returncode}"
        raise GitRefError(message)

    return result.stdout


def git_repository_root(file_path: Path) -> Path:
    """Find the repository root for a working-tree file.

    RU: Находит корень репозитория для файла рабочего дерева.

    Args:
        file_path: Existing file inside a Git working tree.

    Returns:
        Absolute repository root path.

    Raises:
        GitRefError: If the file is not inside a Git working tree.
    """

    output = run_git_command(
        ["rev-parse", "--show-toplevel"],
        file_path.parent,
    )
    return Path(output.decode("utf-8", errors="replace").strip())


def git_repository_root_for_cwd(cwd: Path) -> Path:
    """Find the repository root for a directory.

    RU: Находит корень Git-репозитория для каталога.

    Args:
        cwd: Directory inside a Git working tree.

    Returns:
        Absolute repository root path.

    Raises:
        GitRefError: If cwd is not inside a Git working tree.
    """

    output = run_git_command(["rev-parse", "--show-toplevel"], cwd)
    return Path(output.decode("utf-8", errors="replace").strip())


def read_git_path_lines(
    ref: str,
    root: Path,
    relative_path: str,
    encoding: str,
) -> tuple[list[str], str]:
    """Read one repository-relative path from a Git ref.

    RU: Читает один путь относительно репозитория из Git ref.

    Args:
        ref: Git ref, branch, tag, or commit to read from.
        root: Repository root.
        relative_path: Repository-relative file path.
        encoding: Text encoding used to decode Git object bytes.

    Returns:
        Pair of lines with preserved endings and a display title.

    Raises:
        GitRefError: If Git cannot read the requested object.
        UnicodeError: If the object cannot be decoded with encoding.
    """

    if not ref:
        raise GitRefError("Git ref не должен быть пустым")

    content, title = read_git_path_bytes(ref, root, relative_path)
    return content.decode(encoding).splitlines(keepends=True), title


def read_git_path_bytes(ref: str, root: Path, relative_path: str) -> tuple[bytes, str]:
    """Read one repository-relative path from a Git ref as bytes.

    RU: Читает один путь относительно репозитория из Git ref как bytes.

    Args:
        ref: Git ref, branch, tag, or commit to read from.
        root: Repository root.
        relative_path: Repository-relative file path.

    Returns:
        Pair of raw file bytes and a display title.

    Raises:
        GitRefError: If Git cannot read the requested object.
    """

    if not ref:
        raise GitRefError("Git ref не должен быть пустым")

    title = f"{ref}:{relative_path}"
    return run_git_command(["show", title], root), title


def git_path_exists(ref: str, root: Path, relative_path: str) -> bool:
    """Return whether a path exists in a Git ref.

    RU: Возвращает, существует ли путь в Git ref.

    Args:
        ref: Git ref to inspect.
        root: Repository root.
        relative_path: Repository-relative file path.

    Returns:
        True when the path exists in the ref.
    """

    try:
        run_git_command(["cat-file", "-e", f"{ref}:{relative_path}"], root)
    except GitRefError:
        return False
    return True


def read_git_ref_lines(ref: str, file_path: Path, encoding: str) -> tuple[list[str], str]:
    """Read one file version from a Git ref without checking it out.

    RU: Читает версию файла из Git ref без checkout.

    Args:
        ref: Git ref, branch, tag, or commit to read from.
        file_path: Working-tree file whose repository-relative path is used.
        encoding: Text encoding used to decode Git object bytes.

    Returns:
        Pair of lines with preserved endings and a display title.

    Raises:
        GitRefError: If Git cannot read the requested object.
        UnicodeError: If the object cannot be decoded with encoding.
        ValueError: If file_path is outside the repository root.
    """

    if not ref:
        raise GitRefError("Git ref не должен быть пустым")

    absolute_path = file_path.resolve()
    root = git_repository_root(absolute_path)
    try:
        relative_path = absolute_path.relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f"Файл не находится внутри репозитория: {file_path}") from exc

    return read_git_path_lines(ref, root, relative_path, encoding)


def working_tree_path(root: Path, relative_path: str) -> Path:
    """Build a safe working-tree path from a repository-relative path.

    RU: Создает безопасный путь рабочего дерева из пути относительно репозитория.

    Args:
        root: Repository root.
        relative_path: Repository-relative file path.

    Returns:
        Absolute path inside root.

    Raises:
        ValueError: If relative_path escapes the repository root.
    """

    root_path = root.resolve()
    path = (root_path / relative_path).resolve()
    try:
        path.relative_to(root_path)
    except ValueError as exc:
        raise ValueError(f"Путь выходит за пределы репозитория: {relative_path}") from exc
    return path


def git_merge_base(left_ref: str, right_ref: str, root: Path) -> Optional[str]:
    """Return the merge base commit for two refs.

    RU: Возвращает merge base commit для двух ref.

    Args:
        left_ref: Left Git ref.
        right_ref: Right Git ref.
        root: Repository root.

    Returns:
        Merge base commit hash, or None when Git cannot find one.
    """

    try:
        output = run_git_command(["merge-base", left_ref, right_ref], root)
    except GitRefError:
        return None
    base = output.decode("utf-8", errors="replace").strip()
    return base or None


def git_base_path_set(base_ref: Optional[str], root: Path) -> set[str]:
    """List files that existed at the merge base.

    RU: Возвращает набор файлов, существовавших в merge base.

    Args:
        base_ref: Merge base commit hash, or None.
        root: Repository root.

    Returns:
        Set of repository-relative paths present in the base tree.
    """

    if base_ref is None:
        return set()
    output = run_git_command(["ls-tree", "-r", "--name-only", base_ref], root)
    return set(output.decode("utf-8", errors="replace").splitlines())


def git_ref_path_set(ref: str, root: Path) -> set[str]:
    """List files present in a Git ref.

    RU: Возвращает файлы, существующие в Git ref.

    Args:
        ref: Git ref to inspect.
        root: Repository root.

    Returns:
        Set of repository-relative file paths.
    """

    output = run_git_command(["ls-tree", "-r", "--name-only", ref], root)
    return set(output.decode("utf-8", errors="replace").splitlines())


def git_worktree_path_set(root: Path) -> set[str]:
    """List tracked and untracked files present in the working tree.

    RU: Возвращает tracked и untracked файлы, существующие в рабочем дереве.

    Args:
        root: Repository root.

    Returns:
        Set of repository-relative file paths that exist on disk.
    """

    output = run_git_command(
        ["ls-files", "--cached", "--others", "--exclude-standard"],
        root,
    )
    paths = output.decode("utf-8", errors="replace").splitlines()
    return {path for path in paths if path and working_tree_path(root, path).is_file()}


def add_base_presence(
    rows: list[GitCompareRow],
    base_paths: set[str],
    has_base: bool,
) -> list[GitCompareRow]:
    """Attach merge-base presence information to changed rows.

    RU: Добавляет к строкам сведения о наличии пути в merge base.

    Args:
        rows: Changed path rows.
        base_paths: Paths present in merge base.
        has_base: True when a merge base was available.

    Returns:
        Rows with existed_in_base populated.
    """

    if not has_base:
        return rows
    return [
        GitCompareRow(
            row.path,
            row.status,
            row.left_exists,
            row.right_exists,
            row.path in base_paths,
        )
        for row in rows
    ]


def normalize_worktree_rows_against_ref(
    root: Path,
    ref: str,
    rows: list[GitCompareRow],
) -> list[GitCompareRow]:
    """Adjust Git diff rows to reflect files that exist on disk.

    RU: Уточняет строки git diff с учетом файлов, реально лежащих на диске.

    Args:
        root: Repository root.
        ref: Right-side Git ref.
        rows: Parsed diff rows.

    Returns:
        Rows adjusted for untracked restored files.

    Raises:
        OSError: If an existing working-tree file cannot be read.
        GitRefError: If Git cannot read a right-side ref file.
    """

    adjusted: list[GitCompareRow] = []
    for row in rows:
        if row.status != "right_only":
            adjusted.append(row)
            continue

        path = working_tree_path(root, row.path)
        if not path.is_file():
            adjusted.append(row)
            continue

        ref_content, _title = read_git_path_bytes(ref, root, row.path)
        if path.read_bytes() == ref_content:
            continue
        adjusted.append(GitCompareRow(row.path, "modified", True, True))

    return adjusted


def parse_git_name_status(output: bytes, left_is_worktree: bool) -> list[GitCompareRow]:
    """Parse git diff --name-status output into comparison rows.

    RU: Разбирает вывод git diff --name-status в строки сравнения.

    Args:
        output: Raw Git output bytes.
        left_is_worktree: True when diff direction is REF -> working tree.

    Returns:
        List of changed path rows.
    """

    rows: list[GitCompareRow] = []
    text = output.decode("utf-8", errors="replace")
    for line in text.splitlines():
        if not line:
            continue
        parts = line.split("\t")
        status = parts[0]
        path = parts[-1]
        code = status[:1]
        if code == "A":
            kind = "left_only" if left_is_worktree else "right_only"
        elif code == "D":
            kind = "right_only" if left_is_worktree else "left_only"
        else:
            kind = "modified"
        rows.append(
            GitCompareRow(
                path,
                kind,
                left_exists=kind != "right_only",
                right_exists=kind != "left_only",
            )
        )
    return rows


def merge_git_rows(rows: list[GitCompareRow]) -> list[GitCompareRow]:
    """Sort rows and remove duplicate paths, preferring explicit diff rows.

    RU: Сортирует строки и удаляет дубли путей, сохраняя явные diff-строки.

    Args:
        rows: Raw comparison rows.

    Returns:
        Stable sorted comparison rows.
    """

    by_path: dict[str, GitCompareRow] = {}
    for row in rows:
        by_path[row.path] = row
    return [by_path[path] for path in sorted(by_path)]


def git_worktree_compare_rows(ref: str, cwd: Path) -> tuple[Path, list[GitCompareRow]]:
    """Compare the current working tree with a Git ref.

    RU: Сравнивает текущее рабочее дерево с Git ref.

    Args:
        ref: Git ref used as the right read-only side.
        cwd: Directory inside the repository.

    Returns:
        Repository root and changed file rows.

    Raises:
        GitRefError: If Git cannot compute the comparison.
    """

    root = git_repository_root_for_cwd(cwd)
    base = git_merge_base("HEAD", ref, root)
    base_paths = git_base_path_set(base, root)
    rows = parse_git_name_status(
        run_git_command(["diff", "--name-status", "--no-renames", ref, "--"], root),
        left_is_worktree=True,
    )
    rows = normalize_worktree_rows_against_ref(root, ref, rows)
    untracked = run_git_command(
        ["ls-files", "--others", "--exclude-standard"],
        root,
    ).decode("utf-8", errors="replace")
    existing = {row.path for row in rows}
    for path in untracked.splitlines():
        if not path or path in existing:
            continue
        if git_path_exists(ref, root, path):
            ref_content, _title = read_git_path_bytes(ref, root, path)
            worktree_content = working_tree_path(root, path).read_bytes()
            if worktree_content != ref_content:
                rows.append(GitCompareRow(path, "modified", True, True))
        else:
            rows.append(GitCompareRow(path, "left_only", True, False))
    return root, add_base_presence(merge_git_rows(rows), base_paths, base is not None)


def git_worktree_compare_all_rows(
    ref: str,
    cwd: Path,
    include_equal: bool,
) -> tuple[Path, list[GitCompareRow]]:
    """Compare working tree and a Git ref, optionally keeping equal files.

    RU: Сравнивает рабочее дерево и Git ref, при необходимости сохраняя совпадения.

    Args:
        ref: Git ref used as the right side.
        cwd: Directory inside the repository.
        include_equal: True to include identical files.

    Returns:
        Repository root and file rows.

    Raises:
        GitRefError: If Git cannot read the ref.
        OSError: If a working-tree file cannot be read.
    """

    root = git_repository_root_for_cwd(cwd)
    base = git_merge_base("HEAD", ref, root)
    base_paths = git_base_path_set(base, root)
    left_paths = git_worktree_path_set(root)
    right_paths = git_ref_path_set(ref, root)
    rows: list[GitCompareRow] = []

    for path in sorted(left_paths | right_paths):
        left_exists = path in left_paths
        right_exists = path in right_paths
        if left_exists and right_exists:
            left_bytes = working_tree_path(root, path).read_bytes()
            right_bytes, _title = read_git_path_bytes(ref, root, path)
            status = "equal" if left_bytes == right_bytes else "modified"
            if include_equal or status != "equal":
                rows.append(GitCompareRow(path, status, True, True))
        elif left_exists:
            rows.append(GitCompareRow(path, "left_only", True, False))
        else:
            rows.append(GitCompareRow(path, "right_only", False, True))

    return root, add_base_presence(rows, base_paths, base is not None)


def git_ref_compare_rows(
    left_ref: str,
    right_ref: str,
    cwd: Path,
) -> tuple[Path, list[GitCompareRow]]:
    """Compare two Git refs as directory trees.

    RU: Сравнивает два Git ref как деревья каталогов.

    Args:
        left_ref: Left Git ref.
        right_ref: Right Git ref.
        cwd: Directory inside the repository.

    Returns:
        Repository root and changed file rows.

    Raises:
        GitRefError: If Git cannot compute the comparison.
    """

    root = git_repository_root_for_cwd(cwd)
    base = git_merge_base(left_ref, right_ref, root)
    base_paths = git_base_path_set(base, root)
    rows = parse_git_name_status(
        run_git_command(
            ["diff", "--name-status", "--no-renames", left_ref, right_ref, "--"],
            root,
        ),
        left_is_worktree=False,
    )
    return root, add_base_presence(merge_git_rows(rows), base_paths, base is not None)


def git_ref_compare_all_rows(
    left_ref: str,
    right_ref: str,
    cwd: Path,
    include_equal: bool,
) -> tuple[Path, list[GitCompareRow]]:
    """Compare two Git refs as full file trees.

    RU: Сравнивает два Git ref как полные файловые деревья.

    Args:
        left_ref: Left Git ref.
        right_ref: Right Git ref.
        cwd: Directory inside the repository.
        include_equal: True to include identical files.

    Returns:
        Repository root and file rows.

    Raises:
        GitRefError: If Git cannot read either ref.
    """

    root = git_repository_root_for_cwd(cwd)
    base = git_merge_base(left_ref, right_ref, root)
    base_paths = git_base_path_set(base, root)
    left_paths = git_ref_path_set(left_ref, root)
    right_paths = git_ref_path_set(right_ref, root)
    rows: list[GitCompareRow] = []

    for path in sorted(left_paths | right_paths):
        left_exists = path in left_paths
        right_exists = path in right_paths
        if left_exists and right_exists:
            left_bytes, _left_title = read_git_path_bytes(left_ref, root, path)
            right_bytes, _right_title = read_git_path_bytes(right_ref, root, path)
            status = "equal" if left_bytes == right_bytes else "modified"
            if include_equal or status != "equal":
                rows.append(GitCompareRow(path, status, True, True))
        elif left_exists:
            rows.append(GitCompareRow(path, "left_only", True, False))
        else:
            rows.append(GitCompareRow(path, "right_only", False, True))

    return root, add_base_presence(rows, base_paths, base is not None)


def restore_git_ref_file_to_worktree(root: Path, ref: str, row: GitCompareRow) -> Path:
    """Copy one right-only base-existing Git ref file into the working tree.

    RU: Копирует один файл `> B` из Git ref в рабочее дерево.

    Args:
        root: Repository root.
        ref: Source Git ref.
        row: Selected changed path row.

    Returns:
        Restored working-tree file path.

    Raises:
        GitRefError: If the row is not eligible or Git cannot read the file.
        OSError: If the target file cannot be written.
        ValueError: If the target path escapes the repository root.
    """

    if row.status != "right_only" or row.existed_in_base is not True:
        raise GitRefError("Восстановление доступно только для строк > B")
    if not row.right_exists:
        raise GitRefError(f"Файл отсутствует в {ref}: {row.path}")

    content, _title = read_git_path_bytes(ref, root, row.path)
    target = working_tree_path(root, row.path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        make_backup(target)
    with target.open("wb") as handle:
        handle.write(content)
    return target


def split_glob_patterns(raw_patterns: Optional[str]) -> tuple[str, ...]:
    """Parse comma-separated command-line glob patterns.

    RU: Разбирает glob-шаблоны командной строки, разделенные запятыми.

    Args:
        raw_patterns: Comma-separated patterns, or None.

    Returns:
        Tuple of normalized non-empty patterns.
    """

    if raw_patterns is None:
        return ()
    return normalize_glob_patterns(raw_patterns.split(","), "CLI-фильтр")


def normalize_glob_patterns(raw_patterns: object, field_name: str) -> tuple[str, ...]:
    """Normalize YAML or CLI glob pattern lists.

    RU: Нормализует списки glob-шаблонов из YAML или CLI.

    Args:
        raw_patterns: String, list, tuple, or None.
        field_name: Human-readable field name for errors.

    Returns:
        Tuple of stripped patterns.

    Raises:
        ValueError: If the value cannot be interpreted as patterns.
    """

    if raw_patterns is None:
        return ()
    if isinstance(raw_patterns, str):
        items = raw_patterns.split(",")
    elif isinstance(raw_patterns, (list, tuple)):
        items = raw_patterns
    else:
        raise ValueError(f"{field_name} должен быть строкой или списком строк")

    patterns = []
    for item in items:
        if not isinstance(item, str):
            raise ValueError(f"{field_name} должен содержать только строки")
        pattern = item.strip().replace("\\", "/")
        if pattern:
            patterns.append(pattern)
    return tuple(patterns)


def merge_directory_filters(
    config: DirectoryFilterConfig,
    include_arg: Optional[str],
    exclude_arg: Optional[str],
) -> DirectoryFilterConfig:
    """Combine default, YAML, and command-line directory filters.

    RU: Объединяет фильтры каталогов из умолчаний, YAML и CLI.

    Args:
        config: YAML-derived directory config.
        include_arg: Optional CLI include list.
        exclude_arg: Optional CLI exclude list.

    Returns:
        Effective directory filter configuration.
    """

    include = split_glob_patterns(include_arg) if include_arg is not None else config.include
    exclude = unique_patterns(
        (*DEFAULT_DIRECTORY_EXCLUDES, *config.exclude, *split_glob_patterns(exclude_arg))
    )
    return DirectoryFilterConfig(config.recursive, include, exclude)


def unique_patterns(patterns: tuple[str, ...]) -> tuple[str, ...]:
    """Remove duplicate glob patterns while preserving order.

    RU: Удаляет повторяющиеся glob-шаблоны с сохранением порядка.

    Args:
        patterns: Patterns to deduplicate.

    Returns:
        Deduplicated patterns.
    """

    seen: set[str] = set()
    result = []
    for pattern in patterns:
        if pattern in seen:
            continue
        seen.add(pattern)
        result.append(pattern)
    return tuple(result)


def pattern_matches_path(pattern: str, relative_path: str) -> bool:
    """Return True if a glob pattern matches a relative path or its basename.

    RU: Проверяет glob-шаблон по относительному пути или basename.

    Args:
        pattern: Glob pattern.
        relative_path: POSIX relative path.

    Returns:
        True when pattern matches the path.
    """

    clean_path = relative_path.strip("/")
    clean_pattern = pattern.strip("/")
    if "/" in clean_pattern:
        return fnmatch.fnmatchcase(clean_path, clean_pattern)
    basename = clean_path.rsplit("/", 1)[-1]
    return fnmatch.fnmatchcase(basename, clean_pattern)


def path_matches_any(relative_path: str, patterns: tuple[str, ...]) -> bool:
    """Check whether any pattern matches a relative path.

    RU: Проверяет, совпадает ли относительный путь с любым шаблоном.

    Args:
        relative_path: POSIX relative path.
        patterns: Glob patterns.

    Returns:
        True when at least one pattern matches.
    """

    return any(pattern_matches_path(pattern, relative_path) for pattern in patterns)


def directory_file_allowed(relative_path: str, filters: DirectoryFilterConfig) -> bool:
    """Return True when a file passes include and exclude filters.

    RU: Возвращает True, если файл проходит include/exclude-фильтры.

    Args:
        relative_path: POSIX path relative to the compared directory.
        filters: Effective directory filters.

    Returns:
        True when the file should be compared.
    """

    if path_matches_any(relative_path, filters.exclude):
        return False
    if filters.include and not path_matches_any(relative_path, filters.include):
        return False
    return True


def directory_file_map(root: Path, filters: DirectoryFilterConfig) -> dict[str, Path]:
    """Build a repository-style relative file map for a directory.

    RU: Создает карту файлов каталога с относительными путями.

    Args:
        root: Directory root to scan recursively.
        filters: Include/exclude and recursion settings.

    Returns:
        Mapping from POSIX relative path to absolute file path.
    """

    files: dict[str, Path] = {}
    root = root.resolve()

    if not filters.recursive:
        for path in root.iterdir():
            if path.is_file():
                relative_path = path.relative_to(root).as_posix()
                if directory_file_allowed(relative_path, filters):
                    files[relative_path] = path
        return files

    # English: os.walk lets us prune excluded directories before descending.
    # Русский: os.walk позволяет вырезать исключенные каталоги до спуска внутрь.
    for current, dirnames, filenames in os.walk(root):
        current_path = Path(current)
        kept_dirnames = []
        for dirname in dirnames:
            relative_dir = (current_path / dirname).relative_to(root).as_posix()
            if not path_matches_any(relative_dir, filters.exclude):
                kept_dirnames.append(dirname)
        dirnames[:] = kept_dirnames

        for filename in filenames:
            path = current_path / filename
            relative_path = path.relative_to(root).as_posix()
            if directory_file_allowed(relative_path, filters):
                files[relative_path] = path
    return files


def directory_compare_rows(
    left_dir: Path,
    right_dir: Path,
    filters: DirectoryFilterConfig,
) -> list[GitCompareRow]:
    """Compare two directories recursively by file content.

    RU: Рекурсивно сравнивает два каталога по содержимому файлов.

    Args:
        left_dir: Left directory root.
        right_dir: Right directory root.
        filters: Include/exclude and recursion settings.

    Returns:
        Changed file rows.
    """

    return directory_compare_all_rows(left_dir, right_dir, filters, include_equal=False)


def directory_compare_all_rows(
    left_dir: Path,
    right_dir: Path,
    filters: DirectoryFilterConfig,
    include_equal: bool,
) -> list[GitCompareRow]:
    """Compare two directories and optionally keep equal files.

    RU: Сравнивает два каталога и при необходимости сохраняет совпадающие файлы.

    Args:
        left_dir: Left directory root.
        right_dir: Right directory root.
        filters: Include/exclude and recursion settings.
        include_equal: True to include files that are identical on both sides.

    Returns:
        File rows for the requested tree or changed-file view.
    """

    left_files = directory_file_map(left_dir, filters)
    right_files = directory_file_map(right_dir, filters)
    rows: list[GitCompareRow] = []
    for path in sorted(set(left_files) | set(right_files)):
        left_path = left_files.get(path)
        right_path = right_files.get(path)
        if left_path is not None and right_path is not None:
            status = (
                "equal"
                if filecmp.cmp(left_path, right_path, shallow=False)
                else "modified"
            )
            if include_equal or status != "equal":
                rows.append(GitCompareRow(path, status, True, True))
        elif left_path is not None:
            rows.append(GitCompareRow(path, "left_only", True, False))
        else:
            rows.append(GitCompareRow(path, "right_only", False, True))

    return rows


def changed_row_count(rows: list[GitCompareRow]) -> int:
    """Count rows that represent actual differences.

    RU: Считает строки, представляющие реальные различия.

    Args:
        rows: File comparison rows.

    Returns:
        Number of non-equal rows.
    """

    return sum(1 for row in rows if row.status != "equal")


def build_directory_tree(rows: list[GitCompareRow]) -> DirectoryTreeNode:
    """Build a collapsible tree from changed file rows.

    RU: Строит раскрываемое дерево из строк измененных файлов.

    Args:
        rows: Changed file rows.

    Returns:
        Root tree node with aggregated directory status.
    """

    root = DirectoryTreeNode("", "", True)
    for row in rows:
        parts = [part for part in row.path.split("/") if part]
        if not parts:
            continue
        parent = root
        path_parts = []
        for part in parts[:-1]:
            path_parts.append(part)
            path = "/".join(path_parts) + "/"
            dir_key = f"{part}/"
            child = parent.children.get(dir_key)
            if child is None:
                child = DirectoryTreeNode(part, path, True)
                parent.children[dir_key] = child
            parent = child

        file_name = parts[-1]
        parent.children[file_name] = DirectoryTreeNode(
            file_name,
            row.path,
            False,
            row=row,
            status=row.status,
            left_exists=row.left_exists,
            right_exists=row.right_exists,
            existed_in_base=row.existed_in_base,
        )

    aggregate_directory_tree(root)
    return root


def aggregate_directory_tree(node: DirectoryTreeNode) -> None:
    """Compute aggregate status for directory nodes.

    RU: Вычисляет сводный статус для узлов-каталогов.

    Args:
        node: Directory tree node to update recursively.
    """

    if not node.is_dir:
        return

    for child in node.children.values():
        aggregate_directory_tree(child)

    children = list(node.children.values())
    node.left_exists = any(child.left_exists for child in children)
    node.right_exists = any(child.right_exists for child in children)
    if node.left_exists and not node.right_exists:
        node.status = "left_only"
    elif node.right_exists and not node.left_exists:
        node.status = "right_only"
    elif any(child.status != "equal" for child in children):
        node.status = "modified"
    else:
        node.status = "equal"

    base_values = {
        child.existed_in_base
        for child in children
        if child.existed_in_base is not None
    }
    node.existed_in_base = base_values.pop() if len(base_values) == 1 else None


def sorted_tree_children(node: DirectoryTreeNode) -> list[DirectoryTreeNode]:
    """Return node children sorted by display name.

    RU: Возвращает дочерние узлы, отсортированные по имени.

    Args:
        node: Parent tree node.

    Returns:
        Sorted child nodes.
    """

    return sorted(
        node.children.values(),
        key=lambda child: (child.name.lower(), not child.is_dir, child.name),
    )


def flatten_directory_tree(
    root: DirectoryTreeNode,
    expanded_paths: set[str],
) -> list[tuple[DirectoryTreeNode, int]]:
    """Return visible tree nodes with depth.

    RU: Возвращает видимые узлы дерева с глубиной.

    Args:
        root: Root tree node.
        expanded_paths: Directory paths currently expanded.

    Returns:
        List of visible nodes and indentation depths.
    """

    visible: list[tuple[DirectoryTreeNode, int]] = []

    def walk(node: DirectoryTreeNode, depth: int) -> None:
        for child in sorted_tree_children(node):
            visible.append((child, depth))
            if child.is_dir and child.path in expanded_paths:
                walk(child, depth + 1)

    walk(root, 0)
    return visible


def directory_row_path(root: Path, relative_path: str) -> Path:
    """Build a safe path inside a compared directory.

    RU: Создает безопасный путь внутри сравниваемого каталога.

    Args:
        root: Compared directory root.
        relative_path: Relative path from a comparison row.

    Returns:
        Absolute path inside root.

    Raises:
        ValueError: If relative_path escapes root.
    """

    root_path = root.resolve()
    path = (root_path / relative_path).resolve()
    try:
        path.relative_to(root_path)
    except ValueError as exc:
        raise ValueError(f"Путь выходит за пределы каталога: {relative_path}") from exc
    return path


def copy_directory_row(
    left_dir: Path,
    right_dir: Path,
    row: GitCompareRow,
    source_side: str,
) -> tuple[Path, Path]:
    """Copy one compared-directory file to the opposite side.

    RU: Копирует один файл сравниваемых каталогов в противоположную сторону.

    Args:
        left_dir: Left directory root.
        right_dir: Right directory root.
        row: Selected changed path row.
        source_side: Side to copy from.

    Returns:
        Source and destination paths.

    Raises:
        OSError: If the source cannot be copied or destination cannot be written.
        ValueError: If the path escapes either directory.
    """

    if source_side == LEFT:
        if not row.left_exists:
            raise ValueError("Нет файла слева для копирования")
        source = directory_row_path(left_dir, row.path)
        target = directory_row_path(right_dir, row.path)
    else:
        if not row.right_exists:
            raise ValueError("Нет файла справа для копирования")
        source = directory_row_path(right_dir, row.path)
        target = directory_row_path(left_dir, row.path)

    if not source.is_file():
        raise OSError(f"Источник не является файлом: {source}")
    if target.exists() and not target.is_file():
        raise OSError(f"Цель существует и не является файлом: {target}")

    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        make_backup(target)
    shutil.copy2(source, target)
    return source, target


def load_config_data(config_path: Optional[Path]) -> dict[object, object]:
    """Load raw YAML configuration data.

    RU: Загружает сырые данные YAML-конфигурации.

    Args:
        config_path: Optional YAML configuration path.

    Returns:
        Parsed YAML mapping, or an empty mapping.

    Raises:
        OSError: If the config file cannot be read.
        RuntimeError: If PyYAML is required but not installed.
        ValueError: If the YAML root is not a mapping.
    """

    if config_path is None:
        return {}

    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError(
            "Для --config требуется PyYAML. Установите зависимости: "
            "python3 -m pip install -r requirements.txt"
        ) from exc

    with config_path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}

    if not isinstance(data, dict):
        raise ValueError("YAML-конфиг должен быть словарем")
    return data


def parse_directory_config(data: dict[object, object]) -> DirectoryFilterConfig:
    """Parse directory comparison settings from YAML data.

    RU: Разбирает настройки сравнения каталогов из YAML.

    Args:
        data: Full YAML configuration mapping.

    Returns:
        Directory filter configuration.

    Raises:
        ValueError: If the directory section has invalid types.
    """

    raw_directory = data.get("directory", {})
    if raw_directory is None:
        raw_directory = {}
    if not isinstance(raw_directory, dict):
        raise ValueError("Секция directory должна быть словарем")

    recursive = raw_directory.get("recursive", True)
    if not isinstance(recursive, bool):
        raise ValueError("directory.recursive должен быть true или false")

    include = normalize_glob_patterns(raw_directory.get("include"), "directory.include")
    exclude = unique_patterns(
        (
            *DEFAULT_DIRECTORY_EXCLUDES,
            *normalize_glob_patterns(raw_directory.get("exclude"), "directory.exclude"),
        )
    )
    return DirectoryFilterConfig(recursive, include, exclude)


def load_app_config(config_path: Optional[Path]) -> AppConfig:
    """Load application configuration from YAML.

    RU: Загружает конфигурацию приложения из YAML.

    Args:
        config_path: Optional YAML configuration path.

    Returns:
        Parsed palette and directory comparison settings.

    Raises:
        OSError: If the config file cannot be read.
        RuntimeError: If PyYAML is required but not installed.
        ValueError: If the YAML structure is invalid.
    """

    palette = [tuple(entry) for entry in DEFAULT_PALETTE]
    data = load_config_data(config_path)

    colors = data.get("colors", data.get("palette", {}))
    if not isinstance(colors, dict):
        raise ValueError("Секция colors/palette должна быть словарем")

    return AppConfig(apply_color_config(palette, colors), parse_directory_config(data))


def load_palette(config_path: Optional[Path]) -> list[tuple[str, ...]]:
    """Load the urwid palette and apply optional YAML overrides.

    RU: Загружает палитру urwid и применяет необязательные YAML-переопределения.

    Args:
        config_path: Optional YAML configuration path.

    Returns:
        Palette entries suitable for urwid.MainLoop.

    Raises:
        OSError: If the config file cannot be read.
        RuntimeError: If PyYAML is required but not installed.
        ValueError: If the YAML structure is invalid.
    """

    return load_app_config(config_path).palette


def apply_color_config(
    palette: list[tuple[str, ...]],
    colors: dict[object, object],
) -> list[tuple[str, ...]]:
    """Apply friendly and internal color keys to a palette.

    RU: Применяет удобные и внутренние ключи цветов к палитре.

    Args:
        palette: Base urwid palette.
        colors: Parsed YAML color mapping.

    Returns:
        New palette with requested overrides.

    Raises:
        ValueError: If a color key or color spec is invalid.
    """

    entries = {entry[0]: entry for entry in palette}
    valid_names = set(entries) | set(COLOR_TARGETS)

    for raw_name, raw_spec in colors.items():
        name = str(raw_name)
        if name not in valid_names:
            valid = ", ".join(sorted(valid_names))
            raise ValueError(f"Неизвестный цветовой ключ '{name}'. Доступны: {valid}")
        if not isinstance(raw_spec, dict):
            raise ValueError(f"Цветовой ключ '{name}' должен быть словарем")

        targets = COLOR_TARGETS.get(name, (name,))
        for target in targets:
            entries[target] = update_palette_entry(entries[target], raw_spec)

    return [entries[entry[0]] for entry in palette]


def update_palette_entry(entry: tuple[str, ...], spec: dict[object, object]) -> tuple[str, ...]:
    """Return one palette entry with foreground/background overrides.

    RU: Возвращает элемент палитры с переопределенными цветами текста и фона.

    Args:
        entry: Existing urwid palette tuple.
        spec: Mapping with foreground/background or fg/bg keys.

    Returns:
        Updated palette tuple.
    """

    name, old_foreground, old_background, *rest = entry
    foreground = str(spec.get("foreground", spec.get("fg", old_foreground)))
    background = str(spec.get("background", spec.get("bg", old_background)))

    if "mono" in spec:
        mono = spec["mono"]
        if mono is None or mono is False:
            rest = []
        else:
            rest = [str(mono), *rest[1:]]

    return tuple([name, foreground, background, *rest])


def visible_line(line: Optional[str]) -> str:
    """Convert an optional stored line into display text.

    RU: Преобразует сохраненную строку или None в текст для показа.

    Args:
        line: Line with a possible line ending, or None.

    Returns:
        Displayable text without line ending.
    """

    if line is None:
        return ""
    return split_visible_line(line)[0]


def split_visible_line(line: str) -> tuple[str, str]:
    """Split a stored line into display text and line-ending label.

    RU: Разделяет строку на отображаемый текст и метку окончания строки.

    Args:
        line: Line text with an optional line ending.

    Returns:
        Tuple of expanded display text and ending label.
    """

    if line.endswith("\r\n"):
        return line[:-2].expandtabs(4), "CRLF"
    if line.endswith("\n"):
        return line[:-1].expandtabs(4), "LF"
    if line.endswith("\r"):
        return line[:-1].expandtabs(4), "CR"
    return line.expandtabs(4), "no-eol"


def split_raw_line(line: str) -> tuple[str, str]:
    """Split a stored line into editable text and raw line ending.

    RU: Разделяет строку на редактируемый текст и исходное окончание строки.

    Args:
        line: Line text with an optional line ending.

    Returns:
        Tuple of raw text without line ending and the exact line ending.
    """

    if line.endswith("\r\n"):
        return line[:-2], "\r\n"
    if line.endswith("\n"):
        return line[:-1], "\n"
    if line.endswith("\r"):
        return line[:-1], "\r"
    return line, ""


def emphasized_text(text: str) -> str:
    """Make whitespace visible inside highlighted fragments.

    RU: Делает пробелы видимыми внутри подсвеченных фрагментов.

    Args:
        text: Fragment to display.

    Returns:
        Text where spaces are replaced with a visible middle dot.
    """

    return text.replace(" ", "·")


def edit_display(text: str) -> str:
    """Prepare editor text for terminal display.

    RU: Готовит текст редактора к отображению в терминале.

    Args:
        text: Raw editor text.

    Returns:
        Text with tab characters replaced by a visible marker.
    """

    return text.replace("\t", "⇥")


def edit_diff_display(text: str) -> str:
    """Prepare highlighted editor text for display.

    RU: Готовит подсвеченный текст редактора к отображению.

    Args:
        text: Raw highlighted fragment.

    Returns:
        Display text with visible tabs and spaces.
    """

    return edit_display(emphasized_text(text))


def edit_difference_markup(
    reference_text: str,
    sample_text: str,
    show_missing_markers: bool,
) -> list[object]:
    """Build markup for a sample line compared to editable text.

    RU: Строит разметку строки-образца относительно редактируемого текста.

    Args:
        reference_text: Current editable text.
        sample_text: Text from the other panel shown as a reference.
        show_missing_markers: Whether virtual missing-fragment markers are shown.

    Returns:
        urwid text markup for the reference line.
    """

    matcher = difflib.SequenceMatcher(None, reference_text, sample_text, autojunk=False)
    markup: list[object] = []

    # English: Insert [нет] only as virtual UI markup; it is never part of the file.
    # Русский: [нет] добавляется только как виртуальная разметка UI и не попадает в файл.
    for tag, ref_start, ref_end, sample_start, sample_end in matcher.get_opcodes():
        segment = sample_text[sample_start:sample_end]
        if not segment:
            if tag != "equal" and show_missing_markers:
                markup.append(("edit_inline_change", "[нет]"))
            continue
        if tag == "equal":
            markup.append(("edit_sample", edit_display(segment)))
        else:
            if tag == "replace" and ref_start != ref_end and show_missing_markers:
                markup.append(("edit_inline_change", "[нет]"))
            markup.append(("edit_inline_change", edit_diff_display(segment)))

    return markup


def edit_text_attrs(edit_text: str, other_text: Optional[str]) -> list[str]:
    """Calculate per-character attributes for editable text.

    RU: Вычисляет атрибуты подсветки для каждого символа редактируемой строки.

    Args:
        edit_text: Current editable text.
        other_text: Reference text from the other panel, or None.

    Returns:
        Attribute name for each character of edit_text.
    """

    attrs = ["edit_line"] * len(edit_text)
    if other_text is None:
        return ["edit_inline_change"] * len(edit_text)

    matcher = difflib.SequenceMatcher(None, other_text, edit_text, autojunk=False)
    for tag, other_start, other_end, edit_start, edit_end in matcher.get_opcodes():
        if tag == "equal":
            continue
        for index in range(edit_start, edit_end):
            attrs[index] = "edit_inline_change"

    return attrs


def intraline_markup(
    left_line: str,
    right_line: str,
    side: str,
    show_missing_markers: bool,
) -> list[object]:
    """Build intraline diff markup for one side of a replaced row.

    RU: Строит внутристочную diff-разметку для одной стороны замененной строки.

    Args:
        left_line: Left row text with line ending.
        right_line: Right row text with line ending.
        side: Side whose text should be returned.
        show_missing_markers: Whether virtual missing-fragment markers are shown.

    Returns:
        urwid text markup for the selected side.
    """

    left_text, left_ending = split_visible_line(left_line)
    right_text, right_ending = split_visible_line(right_line)
    matcher = difflib.SequenceMatcher(None, left_text, right_text, autojunk=False)
    markup: list[object] = []

    for tag, left_start, left_end, right_start, right_end in matcher.get_opcodes():
        if side == LEFT:
            segment = left_text[left_start:left_end]
        else:
            segment = right_text[right_start:right_end]

        if not segment:
            if tag != "equal" and show_missing_markers:
                markup.append(("inline_change", "[нет]"))
            continue
        if tag == "equal":
            markup.append(segment)
        else:
            markup.append(("inline_change", emphasized_text(segment)))

    if left_ending != right_ending:
        ending = left_ending if side == LEFT else right_ending
        markup.append(("inline_change", f" [{ending}]"))

    return markup


def make_rows(left_lines: list[str], right_lines: list[str]) -> list[DiffRow]:
    """Align two line buffers into renderable diff rows.

    RU: Выравнивает два строковых буфера в diff-строки для отображения.

    Args:
        left_lines: Left file lines with line endings.
        right_lines: Right file lines with line endings.

    Returns:
        Ordered DiffRow objects covering both buffers.
    """

    rows: list[DiffRow] = []
    matcher = difflib.SequenceMatcher(None, left_lines, right_lines, autojunk=False)

    # English: difflib opcodes are expanded into one visual row per aligned line.
    # Русский: opcodes из difflib разворачиваются в визуальные строки с выравниванием.
    for tag, left_start, left_end, right_start, right_end in matcher.get_opcodes():
        if tag == "equal":
            for left_index, right_index in zip(
                range(left_start, left_end), range(right_start, right_end)
            ):
                rows.append(
                    DiffRow(
                        left_index,
                        right_index,
                        left_lines[left_index],
                        right_lines[right_index],
                        "equal",
                    )
                )
            continue

        left_count = left_end - left_start
        right_count = right_end - right_start
        row_count = max(left_count, right_count)
        for offset in range(row_count):
            left_index = left_start + offset if offset < left_count else None
            right_index = right_start + offset if offset < right_count else None
            if left_index is not None and right_index is not None:
                kind = "replace"
            elif left_index is not None:
                kind = "delete"
            else:
                kind = "insert"

            rows.append(
                DiffRow(
                    left_index,
                    right_index,
                    left_lines[left_index] if left_index is not None else None,
                    right_lines[right_index] if right_index is not None else None,
                    kind,
                )
            )

    return rows


class DiffLineWidget(urwid.WidgetWrap):
    """Render one side-by-side diff row.

    RU: Отрисовывает одну строку двухпанельного diff-представления.
    """

    def __init__(self, app: "MergeApp", row: DiffRow) -> None:
        """Create a widget for one diff row.

        RU: Создает виджет для одной diff-строки.

        Args:
            app: Owning MergeApp instance.
            row: Aligned diff row to render.
        """

        self.app = app
        self.row = row
        super().__init__(self._build(focus=False))

    def selectable(self) -> bool:
        """Allow ListBox focus on diff rows.

        RU: Разрешает фокус ListBox на diff-строках.

        Returns:
            Always True.
        """

        return True

    def keypress(self, size: tuple[int, ...], key: str) -> Optional[str]:
        """Return keys to MergeApp for centralized handling.

        RU: Возвращает клавиши в MergeApp для централизованной обработки.

        Args:
            size: Current widget size.
            key: Pressed key name.

        Returns:
            The same key, meaning it was not consumed here.
        """

        return key

    def render(
        self, size: tuple[int, ...], focus: bool = False
    ) -> urwid.CompositeCanvas:
        """Render the row with current active-panel styling.

        RU: Отрисовывает строку с учетом текущей активной панели.

        Args:
            size: Available terminal cell size.
            focus: Whether this row currently has focus.

        Returns:
            Rendered urwid canvas.
        """

        self._w = self._build(focus)
        return self._w.render(size, focus)

    def _build(self, focus: bool) -> urwid.Columns:
        """Build framed left and right cells.

        RU: Создает левую и правую ячейки с боковыми рамками.

        Args:
            focus: Whether this row currently has focus.

        Returns:
            Columns widget for the row.
        """

        return urwid.Columns(
            [
                self._panel_widget(LEFT, focus),
                self._panel_widget(RIGHT, focus),
            ],
            dividechars=0,
        )

    def _panel_widget(self, side: str, focus: bool) -> urwid.Columns:
        """Build one diff cell with its panel side borders.

        RU: Создает одну diff-ячейку с боковыми границами панели.

        Args:
            side: LEFT or RIGHT.
            focus: Whether this row currently has focus.

        Returns:
            Framed panel row.
        """

        border_attr = self.app._border_attr(side)
        return urwid.Columns(
            [
                (1, urwid.AttrMap(urwid.Text("│"), border_attr)),
                urwid.AttrMap(
                    urwid.Text(self._cell_markup(side), wrap="clip"),
                    self._panel_attr(side, focus),
                ),
                (1, urwid.AttrMap(urwid.Text("│"), border_attr)),
            ],
            dividechars=0,
        )

    def _panel_attr(self, side: str, focus: bool) -> str:
        """Choose palette attribute for one side of the row.

        RU: Выбирает атрибут палитры для одной стороны строки.

        Args:
            side: Panel side to style.
            focus: Whether this row currently has focus.

        Returns:
            Palette attribute name.
        """

        if focus and self.app.active_side == side:
            return "active_focus"
        if focus:
            return "focus"
        if self.row.kind == "equal":
            return "equal"
        if side == LEFT and self.row.left_index is None:
            return "missing"
        if side == RIGHT and self.row.right_index is None:
            return "missing"
        if self.row.kind == "replace":
            return "replace"
        return "diff"

    def _cell_markup(self, side: str) -> list[object]:
        """Build line number, marker, and text markup for one cell.

        RU: Создает разметку номера, маркера и текста для одной ячейки.

        Args:
            side: Panel side to render.

        Returns:
            urwid text markup list.
        """

        if side == LEFT:
            index = self.row.left_index
            line = self.row.left_line
            marker = "-" if self.row.left_index is not None and self.row.right_index is None else " "
        else:
            index = self.row.right_index
            line = self.row.right_line
            marker = "+" if self.row.right_index is not None and self.row.left_index is None else " "

        number = f"{index + 1:>6}" if index is not None else "     -"
        if self.row.kind == "replace" and index is not None:
            marker = "!"

        prefix = f"{number} {marker} "
        markup: list[object] = [prefix]

        if (
            self.row.kind == "replace"
            and self.row.left_line is not None
            and self.row.right_line is not None
        ):
            markup.extend(
                intraline_markup(
                    self.row.left_line,
                    self.row.right_line,
                    side,
                    self.app.show_missing_markers,
                )
            )
        elif line is not None and self.row.kind != "equal":
            markup.append(("inline_change", emphasized_text(visible_line(line))))
        elif line is not None:
            markup.append(visible_line(line))

        return markup


class DiffBlankLineWidget(urwid.WidgetWrap):
    """Render one non-selectable blank row inside both file-panel frames.

    RU: Отрисовывает пустую неселективную строку внутри рамок файловых панелей.
    """

    def __init__(self, app: "MergeApp") -> None:
        """Create a blank row bound to the merge application.

        RU: Создает пустую строку, связанную с приложением сравнения.

        Args:
            app: Owning MergeApp instance.
        """

        self.app = app
        super().__init__(self._build())

    def render(
        self, size: tuple[int, ...], focus: bool = False
    ) -> urwid.CompositeCanvas:
        """Render the row with the current active-panel border styles.

        RU: Отрисовывает строку с текущими стилями рамок панелей.

        Args:
            size: Available terminal cell size.
            focus: Whether this widget currently has focus.

        Returns:
            Rendered urwid canvas.
        """

        self._w = self._build()
        return self._w.render(size, focus)

    def _build(self) -> urwid.Columns:
        """Build two empty panel cells with side borders.

        RU: Создает две пустые ячейки панелей с боковыми границами.

        Returns:
            Two-panel blank row.
        """

        return urwid.Columns(
            [
                self._panel_widget(LEFT),
                self._panel_widget(RIGHT),
            ],
            dividechars=0,
        )

    def _panel_widget(self, side: str) -> urwid.Columns:
        """Build one empty panel cell.

        RU: Создает одну пустую ячейку панели.

        Args:
            side: LEFT or RIGHT.

        Returns:
            Framed empty cell.
        """

        border_attr = self.app._border_attr(side)
        return urwid.Columns(
            [
                (1, urwid.AttrMap(urwid.Text("│"), border_attr)),
                urwid.Text(" ", wrap="clip"),
                (1, urwid.AttrMap(urwid.Text("│"), border_attr)),
            ],
            dividechars=0,
        )


class DiffListBox(urwid.ListBox):
    """Keep navigation inside real diff rows while filler rows draw borders.

    RU: Ограничивает навигацию diff-строками, пока заполнители рисуют рамки.
    """

    def __init__(
        self,
        app: "MergeApp",
        body: urwid.SimpleFocusListWalker,
    ) -> None:
        """Create a diff listbox bound to one merge application.

        RU: Создает diff-listbox, связанный с приложением сравнения.

        Args:
            app: Owning MergeApp instance.
            body: Diff row walker including visual filler rows.
        """

        self.app = app
        super().__init__(body)

    def keypress(self, size: tuple[int, int], key: str) -> Optional[str]:
        """Handle navigation without entering visual filler rows.

        RU: Обрабатывает навигацию без перехода на строки-заполнители.

        Args:
            size: Available listbox size `(maxcol, maxrow)`.
            key: Pressed key name.

        Returns:
            None if handled here, otherwise the unhandled key.
        """

        key_name = key.lower()
        if key_name in ("up", "cursor up"):
            self.app._set_focus(self.app._focus_position() - 1)
            return None
        if key_name in ("down", "cursor down"):
            self.app._set_focus(self.app._focus_position() + 1)
            return None
        if key_name in ("page up", "cursor page up"):
            self.app._set_focus(self.app._focus_position() - max(size[1] - 1, 1))
            return None
        if key_name in ("page down", "cursor page down"):
            self.app._set_focus(self.app._focus_position() + max(size[1] - 1, 1))
            return None
        if key_name == "home":
            self.app._set_focus(0)
            return None
        if key_name == "end":
            self.app._set_focus(len(self.app.rows) - 1)
            return None
        return super().keypress(size, key)


class LineEditDialog(urwid.WidgetWrap):
    """Render and handle the modal single-line editor.

    RU: Отрисовывает и обслуживает модальный редактор одной строки.
    """

    def __init__(self, app: "MergeApp") -> None:
        """Create the editor dialog bound to an application state.

        RU: Создает диалог редактора, связанный с состоянием приложения.

        Args:
            app: Owning MergeApp instance.
        """

        self.app = app
        super().__init__(urwid.SolidFill(" "))

    def selectable(self) -> bool:
        """Allow the overlay to route keypresses directly here.

        RU: Позволяет overlay передавать клавиши прямо в этот виджет.

        Returns:
            Always True.
        """

        return True

    def keypress(self, size: tuple[int, ...], key: str) -> Optional[str]:
        """Forward editor keypresses to MergeApp.

        RU: Передает клавиши редактора в MergeApp.

        Args:
            size: Current widget size.
            key: Pressed key name.

        Returns:
            None because the key is consumed by the editor.
        """

        self.app._handle_edit_key(key)
        return None

    def render(
        self, size: tuple[int, ...], focus: bool = False
    ) -> urwid.CompositeCanvas:
        """Render the editor with current scroll and diff markup.

        RU: Отрисовывает редактор с текущей прокруткой и diff-разметкой.

        Args:
            size: Available terminal cell size.
            focus: Whether the editor has focus.

        Returns:
            Rendered urwid canvas.
        """

        maxcol = size[0] if size else 80
        self._w = self._build(maxcol)
        return self._w.render(size, focus)

    def _build(self, width: int) -> urwid.Filler:
        """Build the editor body for the current terminal width.

        RU: Создает содержимое редактора для текущей ширины терминала.

        Args:
            width: Available width in terminal cells.

        Returns:
            Filler widget containing the editor UI.
        """

        state = self.app.edit_state
        if state is None:
            return urwid.Filler(urwid.Text("Редактор строки закрыт"))

        view_width = max(width - 2, 10)
        self.app._ensure_edit_cursor_visible(view_width)
        other_text = state.original_other if state.original_other is not None else "[нет строки]"
        other_attr = "edit_missing" if state.original_other is None else "edit_sample"
        buffer = self.app._buffer_for_side(state.side)
        other_buffer = self.app._buffer_for_side(self.app._other_side(state.side))
        path_label = self.app._buffer_label(buffer)
        path_name = self.app._buffer_short_label(buffer)
        other_path_name = self.app._buffer_short_label(other_buffer)

        content = urwid.Pile(
            [
                urwid.Text(
                    f"Редактирование: {self.app._side_name(state.side)}, строка {state.index + 1}",
                    wrap="clip",
                ),
                urwid.Text(path_label, wrap="clip"),
                urwid.Divider(),
                urwid.AttrMap(
                    urwid.Text(
                        f"Исходная строка активной панели ({path_name}):",
                        wrap="clip",
                    ),
                    "edit_label",
                ),
                urwid.AttrMap(
                    urwid.Text(self._sample_markup(state.original_active), wrap="clip"),
                    "edit_sample",
                ),
                urwid.AttrMap(
                    urwid.Text(
                        f"Исходная строка другой панели ({other_path_name}):",
                        wrap="clip",
                    ),
                    "edit_label",
                ),
                urwid.AttrMap(
                    urwid.Text(self._other_sample_markup(other_text), wrap="clip"),
                    other_attr,
                ),
                urwid.Text("Редактируемая строка:", wrap="clip"),
                urwid.AttrMap(
                    urwid.Text(self._edit_markup(), wrap="clip"),
                    "edit_line",
                ),
                urwid.Divider(),
                urwid.Text(
                    "Left/Right Home/End Backspace/Delete | F7 другая панель | Enter применить | Esc отменить",
                    wrap="clip",
                ),
            ]
        )
        return urwid.Filler(content, valign="top")

    def _sample_markup(self, text: str) -> list[object]:
        """Build markup for the active-panel original line.

        RU: Создает разметку исходной строки активной панели.

        Args:
            text: Original line text without line ending.

        Returns:
            urwid text markup list.
        """

        state = self.app.edit_state
        if state is None:
            return []
        return [("edit_sample", edit_display(text[state.scroll :]))]

    def _other_sample_markup(self, text: str) -> list[object]:
        """Build live diff markup for the other-panel original line.

        RU: Создает живую diff-разметку исходной строки другой панели.

        Args:
            text: Other-panel line text without line ending.

        Returns:
            urwid text markup list.
        """

        state = self.app.edit_state
        if state is None:
            return []
        if state.original_other is None:
            return [("edit_missing", text)]
        return edit_difference_markup(
            state.text[state.scroll :],
            text[state.scroll :],
            self.app.show_missing_markers,
        )

    def _edit_markup(self) -> list[object]:
        """Build markup for the editable text and cursor.

        RU: Создает разметку редактируемого текста и курсора.

        Returns:
            urwid text markup list.
        """

        state = self.app.edit_state
        if state is None:
            return []

        scroll = state.scroll
        cursor = state.cursor
        text = state.text
        attrs = edit_text_attrs(text, state.original_other)
        markup: list[object] = []
        index = scroll

        while index < len(text):
            if index == cursor:
                markup.append(("edit_cursor", self._cursor_text(text[index], attrs[index])))
                index += 1
                continue

            attr = attrs[index]
            end = index + 1
            while end < len(text) and attrs[end] == attr and end != cursor:
                end += 1
            segment = text[index:end]
            display = edit_diff_display(segment) if attr == "edit_inline_change" else edit_display(segment)
            markup.append((attr, display))
            index = end

        if cursor >= len(text):
            markup.append(("edit_cursor", " "))

        return markup

    @staticmethod
    def _cursor_text(char: str, attr: str) -> str:
        """Format the character currently under the editor cursor.

        RU: Форматирует символ под курсором редактора.

        Args:
            char: Character under the cursor.
            attr: Attribute assigned to the character.

        Returns:
            Display text for the cursor cell.
        """

        return edit_diff_display(char) if attr == "edit_inline_change" else edit_display(char)


class MergeApp:
    """Coordinate buffers, diff rows, dialogs, and keyboard handling.

    RU: Координирует буферы, diff-строки, диалоги и обработку клавиатуры.
    """

    def __init__(
        self,
        left_path: Path,
        right_path: Path,
        encoding: str,
        palette: Optional[list[tuple[str, ...]]] = None,
        left_lines: Optional[list[str]] = None,
        left_title: Optional[str] = None,
        left_read_only: bool = False,
        right_lines: Optional[list[str]] = None,
        right_title: Optional[str] = None,
        right_read_only: bool = False,
        initial_status: str = "Готово",
    ) -> None:
        """Initialize the merge application.

        RU: Инициализирует приложение сравнения и слияния.

        Args:
            left_path: Path to the left file.
            right_path: Path to the right file.
            encoding: Text encoding for both files.
            palette: Optional urwid palette; defaults to DEFAULT_PALETTE.
            left_lines: Optional preloaded left-panel content.
            left_title: Optional left-panel display title.
            left_read_only: True when the left panel is reference-only.
            right_lines: Optional preloaded right-panel content.
            right_title: Optional right-panel display title.
            right_read_only: True when the right panel is reference-only.
            initial_status: Initial status line text.

        Raises:
            OSError: If input files cannot be read.
            UnicodeError: If input files cannot be decoded.
        """

        self.encoding = encoding
        loaded_left_lines = (
            read_lines(left_path, encoding) if left_lines is None else left_lines
        )
        self.left = BufferState(
            left_path,
            loaded_left_lines,
            read_only=left_read_only,
            title=left_title,
        )
        loaded_right_lines = (
            read_lines(right_path, encoding) if right_lines is None else right_lines
        )
        self.right = BufferState(
            right_path,
            loaded_right_lines,
            read_only=right_read_only,
            title=right_title,
        )
        self.rows: list[DiffRow] = []
        self.active_side = LEFT
        self.status = initial_status
        self.pending_quit = False
        self.pending_save_side: Optional[str] = None
        self.edit_state: Optional[LineEditState] = None
        self.edit_dialog: Optional[LineEditDialog] = None
        self.show_missing_markers = True
        self.undo_stack: list[UndoState] = []
        self.walker = urwid.SimpleFocusListWalker([])
        self.listbox = DiffListBox(self, self.walker)
        self.frame = urwid.Frame(
            header=self._make_header(),
            body=self.listbox,
            footer=self._make_footer(),
        )
        self.loop = urwid.MainLoop(
            self.frame,
            DEFAULT_PALETTE if palette is None else palette,
            handle_mouse=False,
            unhandled_input=self.handle_key,
        )
        self._rebuild_rows(0)

    def run(self) -> None:
        """Run the urwid event loop.

        RU: Запускает цикл событий urwid.
        """

        self.loop.run()

    def _set_loop_widget(self, widget: urwid.Widget) -> None:
        """Replace the root widget using attributes available in old urwid.

        RU: Заменяет корневой виджет через атрибуты, доступные в старом urwid.

        Args:
            widget: New root widget for MainLoop.
        """

        self.loop.widget = widget
        # English: urwid 2.0.x stores the root widget in private fields used by
        # the event loop; keep them synchronized when the attributes exist.
        # Русский: urwid 2.0.x хранит корневой виджет в приватных полях цикла;
        # синхронизируем их, если эти поля есть.
        if hasattr(self.loop, "_widget"):
            self.loop._widget = widget
        if hasattr(self.loop, "_topmost_widget"):
            self.loop._topmost_widget = widget

    def _current_loop_widget(self) -> urwid.Widget:
        """Return the current root widget across urwid versions.

        RU: Возвращает текущий корневой виджет для разных версий urwid.

        Returns:
            Active MainLoop root widget.
        """

        return getattr(
            self.loop,
            "widget",
            getattr(self.loop, "_topmost_widget", self.frame),
        )

    def handle_key(self, key: object) -> None:
        """Dispatch one keypress according to the current UI mode.

        RU: Направляет нажатую клавишу обработчику текущего режима UI.

        Args:
            key: urwid key name, typed character, or ignored mouse event.

        Raises:
            urwid.ExitMainLoop: When the key confirms application exit.
        """

        if not isinstance(key, str):
            return

        # English: Modal states take priority over the main two-panel keymap.
        # Русский: Модальные состояния имеют приоритет над основной картой клавиш.
        if self.edit_state is not None:
            self._handle_edit_key(key)
            return

        if self.pending_quit:
            self._handle_quit_confirm_key(key)
            return

        if self.pending_save_side is not None:
            self._handle_save_confirm_key(key)
            return

        if key == "tab":
            self.active_side = RIGHT if self.active_side == LEFT else LEFT
            self.status = f"Активная панель: {self._side_name(self.active_side)}"
            self._invalidate_rows()
            self._refresh_chrome()
        elif key in QUIT_KEYS:
            self._quit()
        elif key in UNDO_KEYS:
            self._undo()
        elif key.lower() in DELETE_LINE_KEYS:
            self._delete_active_line()
        elif key.lower() in INSERT_EMPTY_LINE_KEYS:
            self._insert_empty_line()
        elif key in TOGGLE_MISSING_KEYS:
            self._toggle_missing_markers()
        elif key.lower() == "f4" or key in EDIT_KEYS:
            self._open_line_editor()
        elif key.lower() == "f2":
            self._confirm_save_current()
        elif key in SAVE_ALL_KEYS:
            self._save()
        elif key in SYNC_RIGHT_KEYS:
            self._sync(LEFT, RIGHT)
        elif key in SYNC_LEFT_KEYS:
            self._sync(RIGHT, LEFT)
        elif key in ("enter", " "):
            source = self.active_side
            target = RIGHT if source == LEFT else LEFT
            self._sync(source, target)
        elif key in NEXT_DIFF_KEYS:
            self._jump_difference(1)
        elif key in PREV_DIFF_KEYS:
            self._jump_difference(-1)
        elif key == "home":
            self._set_focus(0)
        elif key == "end":
            self._set_focus(len(self.rows) - 1)

    def _quit(self) -> None:
        """Quit immediately or open confirmation when buffers are dirty.

        RU: Выходит сразу или открывает подтверждение при измененных буферах.

        Raises:
            urwid.ExitMainLoop: If the application can exit immediately.
        """

        if self.left.dirty or self.right.dirty:
            self._confirm_quit()
            return
        raise urwid.ExitMainLoop()

    def _confirm_quit(self) -> None:
        """Show the unsaved-changes quit confirmation dialog.

        RU: Показывает диалог подтверждения выхода при несохраненных изменениях.
        """

        self.pending_quit = True
        rows: list[urwid.Widget] = [
            urwid.Text("Есть несохраненные изменения."),
            urwid.Divider(),
            urwid.Text(self._dirty_panel_line(LEFT, self.left), wrap="clip"),
            urwid.Text(self._dirty_panel_line(RIGHT, self.right), wrap="clip"),
            urwid.Divider(),
            urwid.Text("1 / Esc / N / Т - не выходить"),
        ]
        if self.left.dirty:
            rows.append(urwid.Text("2 / L / Д - сохранить левую панель и выйти"))
        if self.right.dirty and not self.right.read_only:
            rows.append(urwid.Text("3 / R / К - сохранить правую панель и выйти"))
        if (
            self.left.dirty
            and not self.left.read_only
            and self.right.dirty
            and not self.right.read_only
        ):
            rows.append(
                urwid.Text(
                    "A / Ф / F5 / S / Ы - сохранить обе панели и выйти"
                )
            )
        rows.append(urwid.Text("4 / F10 - выйти без сохранения"))

        dialog = urwid.LineBox(
            urwid.Padding(
                urwid.Filler(urwid.Pile(rows), valign="middle"),
                left=2,
                right=2,
            ),
            title="Подтверждение выхода",
        )
        self._set_loop_widget(
            urwid.Overlay(
                urwid.AttrMap(dialog, "dialog"),
                self.frame,
                align="center",
                width=("relative", 70),
                valign="middle",
                height=13,
            )
        )
        self._draw_screen_now()

    def _handle_quit_confirm_key(self, key: str) -> None:
        """Handle a key while the quit confirmation dialog is open.

        RU: Обрабатывает клавишу в диалоге подтверждения выхода.

        Args:
            key: urwid key name or typed character.

        Raises:
            urwid.ExitMainLoop: If the user confirms exit.
        """

        if key in QUIT_CANCEL_KEYS:
            self._close_quit_dialog()
            self.status = "Выход отменен"
            self._refresh_chrome()
            return
        if key in QUIT_SAVE_LEFT_KEYS:
            self._quit_saving_side(LEFT)
            return
        if key in QUIT_SAVE_RIGHT_KEYS:
            self._quit_saving_side(RIGHT)
            return
        if key in QUIT_SAVE_ALL_KEYS:
            self._quit_saving_all()
            return
        if key in QUIT_WITHOUT_SAVE_KEYS:
            self.pending_quit = False
            raise urwid.ExitMainLoop()

    def _quit_saving_side(self, side: str) -> None:
        """Save one changed side and then exit.

        RU: Сохраняет одну измененную сторону и затем выходит.

        Args:
            side: Panel side to save.

        Raises:
            urwid.ExitMainLoop: If saving succeeds and exit is confirmed.
        """

        buffer = self._buffer_for_side(side)
        if buffer.read_only:
            self.status = f"{self._side_name(side).capitalize()} только для чтения"
            self._close_quit_dialog()
            self._refresh_chrome()
            return

        if not buffer.dirty:
            self.status = f"{self._side_name(side).capitalize()} не изменена"
            self._close_quit_dialog()
            self._refresh_chrome()
            return

        try:
            write_lines_with_optional_backup(buffer.path, buffer.lines, self.encoding)
        except (OSError, UnicodeError) as exc:
            self.status = f"Ошибка сохранения {self._side_name(side)}: {exc}"
            self._close_quit_dialog()
            self._refresh_chrome()
            return

        buffer.dirty = False
        self.undo_stack.clear()
        self.pending_quit = False
        raise urwid.ExitMainLoop()

    def _quit_saving_all(self) -> None:
        """Save all changed panels and then exit.

        RU: Сохраняет все измененные панели и затем выходит.

        Raises:
            urwid.ExitMainLoop: If every changed panel is saved successfully.
        """

        self._save()
        unsaved = [
            side
            for side, buffer in ((LEFT, self.left), (RIGHT, self.right))
            if buffer.dirty
        ]
        if unsaved:
            if any(self._buffer_for_side(side).read_only for side in unsaved):
                self.status = "Не все измененные панели доступны для записи"
            self._close_quit_dialog()
            self._refresh_chrome()
            return

        self.pending_quit = False
        raise urwid.ExitMainLoop()

    def _close_quit_dialog(self) -> None:
        """Close the quit confirmation dialog without exiting.

        RU: Закрывает диалог подтверждения выхода без завершения программы.
        """

        self.pending_quit = False
        self._set_loop_widget(self.frame)
        self._draw_screen_now()

    def _save(self) -> None:
        """Save all dirty buffers, creating backups first.

        RU: Сохраняет все измененные буферы с предварительным созданием backup.
        """

        dirty_sides = self._dirty_side_names()
        if not dirty_sides:
            self.status = "Нет изменений для сохранения"
            self._refresh_chrome()
            return

        saved_any = False
        try:
            # English: Backups are made immediately before each file write.
            # Русский: Backup создается непосредственно перед записью каждого файла.
            if self.left.dirty and not self.left.read_only:
                write_lines_with_optional_backup(
                    self.left.path,
                    self.left.lines,
                    self.encoding,
                )
                self.left.dirty = False
                saved_any = True
            if self.right.dirty and not self.right.read_only:
                write_lines_with_optional_backup(
                    self.right.path,
                    self.right.lines,
                    self.encoding,
                )
                self.right.dirty = False
                saved_any = True
        except (OSError, UnicodeError) as exc:
            self.status = f"Ошибка сохранения: {exc}"
        else:
            self.status = f"Сохранено: {', '.join(dirty_sides)}"
        finally:
            if saved_any:
                self.undo_stack.clear()
        self._refresh_chrome()

    def _confirm_save_current(self) -> None:
        """Show a confirmation dialog for saving the active panel.

        RU: Показывает подтверждение сохранения активной панели.
        """

        side = self.active_side
        buffer = self._buffer_for_side(side)
        if buffer.read_only:
            self.status = f"{self._side_name(side).capitalize()} только для чтения"
            self._refresh_chrome()
            return

        self.pending_save_side = side
        side_name = self._side_name(side)
        dirty_note = "Есть несохраненные изменения." if buffer.dirty else "Изменений нет, файл будет перезаписан."
        dialog = urwid.LineBox(
            urwid.Padding(
                urwid.Filler(
                    urwid.Pile(
                        [
                            urwid.Text(f"Сохранить файл в {side_name}?"),
                            urwid.Divider(),
                            urwid.Text(self._buffer_label(buffer), wrap="clip"),
                            urwid.Text(dirty_note),
                            urwid.Divider(),
                            urwid.Text(
                                "Enter/Y/Н/Д - сохранить, Esc/N/Т - отменить"
                            ),
                        ]
                    ),
                    valign="middle",
                ),
                left=2,
                right=2,
            ),
            title="Подтверждение",
        )
        self._set_loop_widget(
            urwid.Overlay(
                urwid.AttrMap(dialog, "dialog"),
                self.frame,
                align="center",
                width=("relative", 60),
                valign="middle",
                height=9,
            )
        )
        self._draw_screen_now()

    def _handle_save_confirm_key(self, key: str) -> None:
        """Handle a key while the active-panel save dialog is open.

        RU: Обрабатывает клавишу в диалоге сохранения активной панели.

        Args:
            key: urwid key name or typed character.
        """

        if key in CONFIRM_YES_KEYS:
            side = self.pending_save_side
            self._close_dialog()
            if side is not None:
                self._save_side(side)
            return

        if key in CONFIRM_NO_KEYS:
            side = self.pending_save_side
            self._close_dialog()
            if side is not None:
                self.status = f"Сохранение {self._side_name(side)} отменено"
                self._refresh_chrome()
            return

    def _close_dialog(self) -> None:
        """Close the active-panel save dialog.

        RU: Закрывает диалог сохранения активной панели.
        """

        self.pending_save_side = None
        self._set_loop_widget(self.frame)
        self._draw_screen_now()

    def _save_side(self, side: str) -> None:
        """Save one panel buffer, creating a backup first.

        RU: Сохраняет один буфер панели с предварительным созданием backup.

        Args:
            side: Panel side to save.
        """

        buffer = self._buffer_for_side(side)
        if buffer.read_only:
            self.status = f"{self._side_name(side).capitalize()} только для чтения"
            self._refresh_chrome()
            return

        try:
            write_lines_with_optional_backup(buffer.path, buffer.lines, self.encoding)
        except (OSError, UnicodeError) as exc:
            self.status = f"Ошибка сохранения {self._side_name(side)}: {exc}"
        else:
            buffer.dirty = False
            self.undo_stack.clear()
            self.status = f"Сохранено: {self._side_name(side)}"
        self._refresh_chrome()

    def _open_line_editor(self) -> None:
        """Open the modal editor for the current active-panel line.

        RU: Открывает модальный редактор для строки активной панели.
        """

        active_buffer = self._buffer_for_side(self.active_side)
        if active_buffer.read_only:
            self.status = f"{self._side_name(self.active_side).capitalize()} только для чтения"
            self._refresh_chrome()
            return

        row = self._current_row()
        if row is None:
            self.status = "Нет строки для редактирования"
            self._refresh_chrome()
            return

        focus = self._focus_position()
        if self.active_side == LEFT:
            index = row.left_index
            line = row.left_line
            other_line = row.right_line
        else:
            index = row.right_index
            line = row.right_line
            other_line = row.left_line

        if index is None or line is None:
            self.status = f"В {self._side_name(self.active_side)} нет строки для редактирования"
            self._refresh_chrome()
            return

        text, ending = split_raw_line(line)
        other_text = split_raw_line(other_line)[0] if other_line is not None else None
        self.edit_state = LineEditState(
            side=self.active_side,
            index=index,
            focus_position=focus,
            original_active=text,
            original_other=other_text,
            text=text,
            ending=ending,
            cursor=len(text),
        )
        self.edit_dialog = LineEditDialog(self)
        dialog = urwid.LineBox(
            urwid.Padding(self.edit_dialog, left=2, right=2),
            title="Редактирование строки",
        )
        self._set_loop_widget(
            urwid.Overlay(
                urwid.AttrMap(dialog, "dialog"),
                self.frame,
                align="center",
                width=("relative", 80),
                valign="middle",
                height=15,
            )
        )
        self._draw_screen_now()

    def _handle_edit_key(self, key: str) -> None:
        """Handle one keypress inside the line editor.

        RU: Обрабатывает одну клавишу внутри редактора строки.

        Args:
            key: urwid key name or typed character.
        """

        if not isinstance(key, str):
            return

        state = self.edit_state
        if state is None:
            return

        key_name = key.lower()

        if key_name == "esc":
            self._close_line_editor()
            self.status = "Редактирование строки отменено"
            self._refresh_chrome()
            return
        if key_name == "f7":
            self._switch_line_editor_side()
            return
        if key_name == "enter":
            self._apply_line_edit()
            return
        if key_name in EDIT_LEFT_KEYS:
            state.cursor = max(0, state.cursor - 1)
        elif key_name in EDIT_RIGHT_KEYS:
            state.cursor = min(len(state.text), state.cursor + 1)
        elif key_name in EDIT_HOME_KEYS:
            state.cursor = 0
        elif key_name in EDIT_END_KEYS:
            state.cursor = len(state.text)
        elif key_name in EDIT_BACKSPACE_KEYS:
            if state.cursor > 0:
                state.text = state.text[: state.cursor - 1] + state.text[state.cursor :]
                state.cursor -= 1
        elif key_name in EDIT_DELETE_KEYS:
            if state.cursor < len(state.text):
                state.text = state.text[: state.cursor] + state.text[state.cursor + 1 :]
        elif key_name == "tab":
            self._insert_edit_text("\t")
        elif len(key) == 1 and ord(key) >= 32:
            self._insert_edit_text(key)
        else:
            return

        self._refresh_edit_dialog()

    def _insert_edit_text(self, text: str) -> None:
        """Insert text at the editor cursor.

        RU: Вставляет текст в позицию курсора редактора.

        Args:
            text: Text to insert.
        """

        state = self.edit_state
        if state is None:
            return
        state.text = state.text[: state.cursor] + text + state.text[state.cursor :]
        state.cursor += len(text)

    def _apply_line_edit(self) -> None:
        """Apply editor text to the active buffer and rebuild the diff.

        RU: Применяет текст редактора к активному буферу и перестраивает diff.
        """

        state = self.edit_state
        if state is None:
            return

        buffer = self._buffer_for_side(state.side)
        if buffer.read_only:
            self._close_line_editor()
            self.status = f"{self._side_name(state.side).capitalize()} только для чтения"
            self._refresh_chrome()
            return

        new_line = state.text + state.ending
        if buffer.lines[state.index] == new_line:
            self._close_line_editor()
            self.status = "Строка не изменилась"
            self._refresh_chrome()
            return

        self._push_undo(state.focus_position)
        buffer.lines[state.index] = new_line
        buffer.dirty = True
        focus = state.focus_position
        self._close_line_editor()
        self.status = f"Строка изменена в {self._side_name(state.side)}"
        self._rebuild_rows(focus)

    def _close_line_editor(self) -> None:
        """Close the line editor without applying pending text.

        RU: Закрывает редактор строки без применения текущего текста.
        """

        self.edit_state = None
        self.edit_dialog = None
        self._set_loop_widget(self.frame)
        self._draw_screen_now()

    def _switch_line_editor_side(self) -> None:
        """Reopen the editor for the other panel on the same diff row.

        RU: Переоткрывает редактор для другой панели на той же diff-строке.
        """

        state = self.edit_state
        if state is None:
            return

        focus = state.focus_position
        target_side = self._other_side(self.active_side)
        if self._buffer_for_side(target_side).read_only:
            self.status = f"{self._side_name(target_side).capitalize()} только для чтения"
            self._refresh_chrome()
            self._refresh_edit_dialog()
            return

        self._close_line_editor()
        self.active_side = target_side
        self._set_focus(focus)
        self._invalidate_rows()
        self._refresh_chrome()
        self._open_line_editor()

    def _sync(self, source_side: str, target_side: str) -> None:
        """Synchronize the focused row from source side to target side.

        RU: Синхронизирует текущую строку из исходной стороны в целевую.

        Args:
            source_side: Side used as the source.
            target_side: Side modified by the operation.
        """

        focus = self._focus_position()
        row = self._current_row()
        if row is None:
            self.status = "Нет строк для синхронизации"
            self._refresh_chrome()
            return

        source_index = row.left_index if source_side == LEFT else row.right_index
        target_index = row.right_index if target_side == RIGHT else row.left_index
        source_buffer = self.left if source_side == LEFT else self.right
        target_buffer = self.right if target_side == RIGHT else self.left
        if target_buffer.read_only:
            self.status = f"{self._side_name(target_side).capitalize()} только для чтения"
            self._refresh_chrome()
            return

        changed = False
        action = "Строки уже одинаковые"

        # English: A missing source means "delete target"; a missing target means "insert source".
        # Русский: Пустой источник означает удаление цели, пустая цель - вставку из источника.
        if source_index is None:
            if target_index is not None:
                self._push_undo(focus)
                del target_buffer.lines[target_index]
                target_buffer.dirty = True
                changed = True
                action = f"Удалена строка в {self._side_name(target_side)}"
        elif target_index is None:
            insert_at = self._insert_position(target_side, focus)
            self._push_undo(focus)
            target_buffer.lines.insert(insert_at, source_buffer.lines[source_index])
            target_buffer.dirty = True
            changed = True
            action = (
                f"Строка вставлена в {self._side_name(target_side)} "
                f"перед позицией {insert_at + 1}"
            )
        elif target_buffer.lines[target_index] != source_buffer.lines[source_index]:
            self._push_undo(focus)
            target_buffer.lines[target_index] = source_buffer.lines[source_index]
            target_buffer.dirty = True
            changed = True
            action = f"Строка заменена в {self._side_name(target_side)}"

        if changed:
            self.status = (
                f"{action}: {self._side_name(source_side)} → "
                f"{self._side_name(target_side)}. F5/s сохранит все измененные панели."
            )
            self._rebuild_rows(focus)
            next_difference = self._find_difference(focus, 1)
            if next_difference is not None:
                self._set_focus(next_difference)
        else:
            self.status = action
            self._refresh_chrome()

    def _delete_active_line(self) -> None:
        """Delete the focused line from the active panel.

        RU: Удаляет текущую строку из активной панели.
        """

        side = self.active_side
        buffer = self._buffer_for_side(side)
        if buffer.read_only:
            self.status = f"{self._side_name(side).capitalize()} только для чтения"
            self._refresh_chrome()
            return

        row = self._current_row()
        line_index = None
        if row is not None:
            line_index = row.left_index if side == LEFT else row.right_index
        if line_index is None:
            self.status = f"В {self._side_name(side)} нет строки для удаления"
            self._refresh_chrome()
            return

        focus = self._focus_position()
        self._push_undo(focus)
        del buffer.lines[line_index]
        buffer.dirty = True
        self.status = (
            f"Удалена строка {line_index + 1} в {self._side_name(side)}. "
            "F5/s сохранит все измененные панели."
        )
        self._rebuild_rows(focus)

    def _insert_empty_line(self) -> None:
        """Insert an empty line before the active panel's focused position.

        RU: Вставляет пустую строку перед текущей позицией активной панели.
        """

        side = self.active_side
        buffer = self._buffer_for_side(side)
        if buffer.read_only:
            self.status = f"{self._side_name(side).capitalize()} только для чтения"
            self._refresh_chrome()
            return

        focus = self._focus_position()
        row = self._current_row()
        line_index = None
        if row is not None:
            line_index = row.left_index if side == LEFT else row.right_index
        insert_at = (
            line_index
            if line_index is not None
            else self._insert_position(side, focus)
        )

        self._push_undo(focus)
        ending = self._line_ending_for_insert(buffer, insert_at)
        buffer.lines.insert(insert_at, ending)
        buffer.dirty = True
        self.status = (
            f"Вставлена пустая строка {insert_at + 1} в "
            f"{self._side_name(side)}. F5/s сохранит все измененные панели."
        )
        self._rebuild_rows(focus)

    @staticmethod
    def _line_ending_for_insert(buffer: BufferState, position: int) -> str:
        """Choose a nearby line ending for a newly inserted empty line.

        RU: Выбирает ближайшее окончание для новой пустой строки.

        Args:
            buffer: Active panel buffer.
            position: Insertion index inside the buffer.

        Returns:
            Existing nearby line ending, or LF when none is available.
        """

        for index in (position, position - 1):
            if 0 <= index < len(buffer.lines):
                ending = split_raw_line(buffer.lines[index])[1]
                if ending:
                    return ending
        return "\n"

    def _insert_position(self, side: str, row_position: int) -> int:
        """Find where to insert a missing row in the target buffer.

        RU: Находит позицию вставки отсутствующей строки в целевом буфере.

        Args:
            side: Target panel side.
            row_position: Current diff row position.

        Returns:
            Line index where the new row should be inserted.
        """

        for row in self.rows[row_position + 1 :]:
            index = row.right_index if side == RIGHT else row.left_index
            if index is not None:
                return index
        return len(self.right.lines if side == RIGHT else self.left.lines)

    def _jump_difference(self, direction: int) -> None:
        """Move focus to the next or previous changed row.

        RU: Перемещает фокус к следующей или предыдущей измененной строке.

        Args:
            direction: 1 for next, -1 for previous.
        """

        if not self.rows:
            self.status = "Нет строк"
            self._refresh_chrome()
            return

        index = self._find_difference(self._focus_position() + direction, direction)
        if index is not None:
            self._set_focus(index)
            self.status = f"Различие {index + 1}/{len(self.rows)}"
            self._refresh_chrome()
            return
        self.status = "Больше различий нет"
        self._refresh_chrome()

    def _find_difference(self, start: int, direction: int) -> Optional[int]:
        """Find a changed row from an explicit position.

        RU: Находит измененную строку, начиная с явной позиции.

        Args:
            start: First diff-row index to inspect.
            direction: 1 to search forward, -1 to search backward.

        Returns:
            Matching row index, or None when no difference remains.
        """

        if direction > 0:
            indexes = range(max(start, 0), len(self.rows))
        else:
            indexes = range(min(start, len(self.rows) - 1), -1, -1)
        return next(
            (index for index in indexes if self.rows[index].is_difference),
            None,
        )

    def _push_undo(self, focus_position: int) -> None:
        """Store the current in-memory state before a mutating operation.

        RU: Сохраняет текущее состояние памяти перед изменяющей операцией.

        Args:
            focus_position: Diff row focus to restore if undo is used.
        """

        self.undo_stack.append(
            UndoState(
                list(self.left.lines),
                list(self.right.lines),
                self.left.dirty,
                self.right.dirty,
                focus_position,
            )
        )

    def _undo(self) -> None:
        """Restore the latest undo snapshot.

        RU: Восстанавливает последний снимок undo.
        """

        if not self.undo_stack:
            self.status = "Нет действий для undo"
            self._refresh_chrome()
            return

        state = self.undo_stack.pop()
        self.left.lines = state.left_lines
        self.right.lines = state.right_lines
        self.left.dirty = state.left_dirty
        self.right.dirty = state.right_dirty
        self.status = "Отменено последнее изменение"
        self._rebuild_rows(state.focus_position)

    def _toggle_missing_markers(self) -> None:
        """Toggle virtual missing-fragment markers in rendered diffs.

        RU: Переключает виртуальные маркеры отсутствующих фрагментов в diff.
        """

        self.show_missing_markers = not self.show_missing_markers
        state = "включены" if self.show_missing_markers else "выключены"
        self.status = f"Маркеры отсутствия {state}"
        self._invalidate_rows()
        self._refresh_edit_dialog()
        self._refresh_chrome()

    def _rebuild_rows(self, focus_position: int) -> None:
        """Recompute diff rows and recreate list widgets.

        RU: Пересчитывает diff-строки и пересоздает виджеты списка.

        Args:
            focus_position: Preferred focus row after rebuild.
        """

        self.rows = make_rows(self.left.lines, self.right.lines)
        widgets = [DiffLineWidget(self, row) for row in self.rows]
        widgets.extend(
            DiffBlankLineWidget(self) for _index in range(FILE_FILLER_ROWS)
        )

        self.walker[:] = widgets
        self._set_focus(min(max(focus_position, 0), len(widgets) - 1))
        self._refresh_chrome()

    def _set_focus(self, position: int) -> None:
        """Set ListBox focus while clamping to valid rows.

        RU: Устанавливает фокус ListBox с ограничением по допустимым строкам.

        Args:
            position: Desired row index.
        """

        if not self.walker:
            return
        last_row = max(len(self.rows) - 1, 0)
        target_position = min(max(position, 0), last_row)
        current_position = self._focus_position()
        if target_position == current_position:
            return

        coming_from = "above" if target_position > current_position else "below"
        self.listbox.set_focus(target_position, coming_from=coming_from)

    def _focus_position(self) -> int:
        """Return the current ListBox focus index.

        RU: Возвращает текущий индекс фокуса ListBox.

        Returns:
            Focus index, or 0 when the list is empty.
        """

        if not self.walker:
            return 0
        return self.walker.focus

    def _current_row(self) -> Optional[DiffRow]:
        """Return the currently focused diff row.

        RU: Возвращает текущую diff-строку под фокусом.

        Returns:
            DiffRow at the focus position, or None.
        """

        if not self.rows:
            return None
        position = self._focus_position()
        if position < 0 or position >= len(self.rows):
            return None
        return self.rows[position]

    def _make_header(self) -> urwid.Pile:
        """Build the title-bearing top borders of both panels.

        RU: Создает верхние рамки обеих панелей с именами файлов.

        Returns:
            Header widget.
        """

        return urwid.Pile(
            [
                urwid.Columns(
                    [
                        PanelBorderLineWidget(self, LEFT, True),
                        PanelBorderLineWidget(self, RIGHT, True),
                    ],
                    dividechars=0,
                )
            ]
        )

    def _make_footer(self) -> urwid.Pile:
        """Build bottom panel borders, status, and hotkey footer.

        RU: Создает нижние рамки панелей, строку статуса и подсказки.

        Returns:
            Footer widget.
        """

        keys = (
            "TAB панель | ↑↓ PgUp/PgDn строка | n/p различия | </> синхр. | "
            "Ins пустая | Del удалить | e/F4 редакт. | v маркеры | z undo | "
            "F2 сохранить | F5/s/ы все | F10 выход"
        )
        return urwid.Pile(
            [
                urwid.Columns(
                    [
                        PanelBorderLineWidget(self, LEFT, False),
                        PanelBorderLineWidget(self, RIGHT, False),
                    ],
                    dividechars=0,
                ),
                urwid.AttrMap(urwid.Text(self.status, wrap="clip"), "status"),
                urwid.AttrMap(urwid.Text(keys, wrap="clip"), "footer"),
            ]
        )

    def _refresh_chrome(self) -> None:
        """Refresh header and footer widgets.

        RU: Обновляет виджеты заголовка и нижней панели.
        """

        self.frame.header = self._make_header()
        self.frame.footer = self._make_footer()

    def _invalidate_rows(self) -> None:
        """Invalidate cached row canvases after style-affecting state changes.

        RU: Инвалидирует кэш строк после изменений состояния, влияющих на стиль.
        """

        for widget in self.walker:
            widget._invalidate()
        self.listbox._invalidate()

    def _draw_screen_now(self) -> None:
        """Redraw immediately when the urwid screen is active.

        RU: Немедленно перерисовывает экран, если urwid-экран активен.
        """

        started = getattr(
            self.loop.screen,
            "started",
            getattr(self.loop.screen, "_started", False),
        )
        if started:
            self.loop.draw_screen()

    def _refresh_edit_dialog(self) -> None:
        """Refresh the line editor after cursor or text changes.

        RU: Обновляет редактор строки после изменения курсора или текста.
        """

        self._ensure_edit_cursor_visible(80)
        if self.edit_dialog is not None:
            self.edit_dialog._invalidate()
        widget = self._current_loop_widget()
        if widget is not self.frame:
            widget._invalidate()
        self._draw_screen_now()

    def _ensure_edit_cursor_visible(self, width: int) -> None:
        """Adjust editor horizontal scroll so the cursor stays visible.

        RU: Подстраивает горизонтальную прокрутку редактора, чтобы курсор был виден.

        Args:
            width: Visible editor width in terminal cells.
        """

        state = self.edit_state
        if state is None:
            return
        width = max(width, 1)
        state.cursor = min(max(state.cursor, 0), len(state.text))
        if state.cursor < state.scroll:
            state.scroll = state.cursor
        elif state.cursor >= state.scroll + width:
            state.scroll = state.cursor - width + 1
        state.scroll = max(state.scroll, 0)

    def _panel_title(self, buffer: BufferState) -> str:
        """Build a file-panel title with persistence-state markers.

        RU: Формирует заголовок файловой панели с признаками состояния.

        Args:
            buffer: Buffer displayed in the panel.

        Returns:
            Header text for the panel.
        """

        dirty = " [изменен]" if buffer.dirty else ""
        read_only = " [только чтение]" if buffer.read_only else ""
        return f"{self._buffer_short_label(buffer)}{dirty}{read_only}"

    def _border_attr(self, side: str) -> str:
        """Choose visible or hidden file-panel border style.

        RU: Выбирает видимый или скрытый стиль рамки файловой панели.

        Args:
            side: Panel side.

        Returns:
            Active or inactive file border palette attribute.
        """

        return "file_border_active" if self.active_side == side else "file_border"

    @staticmethod
    def _border_title_attr(side: str) -> str:
        """Return the file-panel border-title style.

        RU: Возвращает стиль имени файла внутри верхней рамки панели.

        Args:
            side: LEFT or RIGHT.

        Returns:
            File border title palette attribute.
        """

        return "file_border_title"

    @staticmethod
    def _bottom_border_label(side: str) -> tuple[str, str]:
        """Return an empty file-panel bottom-border label.

        RU: Возвращает пустую подпись нижней рамки файловой панели.

        Args:
            side: LEFT or RIGHT.

        Returns:
            Empty label and its unused palette attribute.
        """

        return "", "file_border_title"

    def _panel_label(self, side: str) -> str:
        """Return the file label displayed in a panel's top border.

        RU: Возвращает имя файла для верхней рамки панели.

        Args:
            side: LEFT or RIGHT.

        Returns:
            File label including dirty and read-only markers.
        """

        return self._panel_title(self._buffer_for_side(side))

    def _dirty_side_names(self) -> list[str]:
        """Return human-readable names of dirty panels.

        RU: Возвращает человекочитаемые имена измененных панелей.

        Returns:
            List of Russian panel names marked dirty.
        """

        names = []
        if self.left.dirty and not self.left.read_only:
            names.append("левая панель")
        if self.right.dirty and not self.right.read_only:
            names.append("правая панель")
        return names

    def _dirty_panel_line(self, side: str, buffer: BufferState) -> str:
        """Build one status line for the quit confirmation dialog.

        RU: Формирует строку состояния панели для диалога выхода.

        Args:
            side: Panel side.
            buffer: Buffer displayed in the panel.

        Returns:
            Dialog status text for the panel.
        """

        name = "Левая панель" if side == LEFT else "Правая панель"
        if buffer.read_only:
            state = "только чтение"
        else:
            state = "изменена" if buffer.dirty else "без изменений"
        return f"{name}: {state} - {self._buffer_label(buffer)}"

    @staticmethod
    def _buffer_label(buffer: BufferState) -> str:
        """Return a display label for a buffer.

        RU: Возвращает отображаемое имя буфера.

        Args:
            buffer: Buffer to describe.

        Returns:
            Title override or path text.
        """

        return buffer.title if buffer.title is not None else str(buffer.path)

    @staticmethod
    def _buffer_short_label(buffer: BufferState) -> str:
        """Return a compact display label for a buffer.

        RU: Возвращает короткое отображаемое имя буфера.

        Args:
            buffer: Buffer to describe.

        Returns:
            Last path component or title tail.
        """

        label = MergeApp._buffer_label(buffer)
        if buffer.title is None:
            return buffer.path.name
        tail = label.rsplit("/", 1)[-1]
        return tail.rsplit(":", 1)[-1]

    def _buffer_for_side(self, side: str) -> BufferState:
        """Return the buffer for a panel side.

        RU: Возвращает буфер для указанной стороны панели.

        Args:
            side: Panel side.

        Returns:
            Matching BufferState.
        """

        return self.left if side == LEFT else self.right

    @staticmethod
    def _other_side(side: str) -> str:
        """Return the opposite panel side.

        RU: Возвращает противоположную сторону панели.

        Args:
            side: Current panel side.

        Returns:
            Opposite side constant.
        """

        return RIGHT if side == LEFT else LEFT

    @staticmethod
    def _side_name(side: str) -> str:
        """Return a Russian human-readable side name.

        RU: Возвращает русское человекочитаемое имя стороны.

        Args:
            side: Panel side.

        Returns:
            Side name in Russian.
        """

        return "левой панели" if side == LEFT else "правой панели"


class GitDirectoryCompareApp:
    """Render a directory-style list of changed file paths.

    RU: Отрисовывает список измененных путей в стиле сравнения каталогов.
    """

    def __init__(
        self,
        left_label: str,
        right_label: str,
        rows: list[GitCompareRow],
        palette: list[tuple[str, ...]],
        status: str,
        title: str = "Git compare",
        show_base_marker: bool = True,
        allow_copy_left_to_right: bool = False,
        allow_copy_right_to_left: bool = False,
        allow_restore: bool = False,
    ) -> None:
        """Initialize the changed-path list UI.

        RU: Инициализирует UI списка измененных путей.

        Args:
            left_label: Label for the left comparison side.
            right_label: Label for the right comparison side.
            rows: Changed path rows.
            palette: urwid palette.
            status: Initial status text.
            title: Header title.
            show_base_marker: True to show B/+/? markers.
            allow_copy_left_to_right: True to enable > copy action.
            allow_copy_right_to_left: True to enable < copy action.
            allow_restore: True to allow restoring selected > B files.
        """

        self.title = title
        self.left_label = left_label
        self.right_label = right_label
        self.rows = rows
        self.status = status
        self.show_base_marker = show_base_marker
        self.allow_copy_left_to_right = allow_copy_left_to_right
        self.allow_copy_right_to_left = allow_copy_right_to_left
        self.allow_restore = allow_restore
        self.action: Optional[GitDirectoryAction] = None
        self.walker = urwid.SimpleFocusListWalker(self._make_widgets())
        self.listbox = urwid.ListBox(self.walker)
        self.frame = urwid.Frame(
            header=self._make_header(),
            body=self.listbox,
            footer=self._make_footer(),
        )
        self.loop = urwid.MainLoop(
            self.frame,
            palette,
            handle_mouse=False,
            unhandled_input=self.handle_key,
        )

    def run(self) -> Optional[GitDirectoryAction]:
        """Run the directory comparison UI.

        RU: Запускает UI сравнения каталогов.

        Returns:
            Requested action, or None if the user exits.
        """

        self.loop.run()
        return self.action

    def handle_key(self, key: object) -> None:
        """Handle one key in the directory comparison UI.

        RU: Обрабатывает клавишу в UI сравнения каталогов.

        Args:
            key: urwid key name, typed character, or ignored mouse event.

        Raises:
            urwid.ExitMainLoop: When the user exits or opens a file.
        """

        if not isinstance(key, str):
            return

        key_name = key.lower()
        if key_name == "f10":
            raise urwid.ExitMainLoop()
        if key in TOGGLE_VIEW_KEYS:
            self.action = GitDirectoryAction("toggle_view", None)
            raise urwid.ExitMainLoop()
        if key_name in ("enter", "f4"):
            self._select_current("open")
            return
        if key in SYNC_RIGHT_KEYS:
            self._copy_current("copy_left_to_right")
            return
        if key in SYNC_LEFT_KEYS:
            if self.allow_restore:
                self._restore_current()
            else:
                self._copy_current("copy_right_to_left")
            return
        if key_name in ("up", "cursor up"):
            self._move_focus(-1)
            return
        if key_name in ("down", "cursor down"):
            self._move_focus(1)
            return
        if key_name == "home":
            self._set_focus(0)
            return
        if key_name == "end":
            self._set_focus(len(self.walker) - 1)

    def _select_current(self, action_kind: str) -> None:
        """Select the focused changed path and close the list.

        RU: Выбирает текущий измененный путь и закрывает список.

        Args:
            action_kind: Action kind to return to the caller.

        Raises:
            urwid.ExitMainLoop: Always after a selectable row is chosen.
        """

        if not self.rows:
            self._set_status("Нет файлов для открытия")
            return
        position = self._focus_position()
        if position >= len(self.rows):
            return
        self.action = GitDirectoryAction(action_kind, self.rows[position])
        raise urwid.ExitMainLoop()

    def _restore_current(self) -> None:
        """Request restoration of the focused right-only base file.

        RU: Запрашивает восстановление текущего файла `> B`.

        Raises:
            urwid.ExitMainLoop: When an eligible row is chosen for restoration.
        """

        if not self.allow_restore:
            self._set_status("Восстановление доступно только в режиме --git-ref")
            return
        if not self.rows:
            self._set_status("Нет файлов для восстановления")
            return

        row = self.rows[self._focus_position()]
        if row.status != "right_only" or row.existed_in_base is not True:
            self._set_status("Восстановить можно только выбранный файл > B")
            return

        self.action = GitDirectoryAction("restore_from_right", row)
        raise urwid.ExitMainLoop()

    def _copy_current(self, action_kind: str) -> None:
        """Request copying the focused file between compared directories.

        RU: Запрашивает копирование текущего файла между сравниваемыми каталогами.

        Args:
            action_kind: copy_left_to_right or copy_right_to_left.

        Raises:
            urwid.ExitMainLoop: When a valid row is chosen for copying.
        """

        if action_kind == "copy_left_to_right":
            if not self.allow_copy_left_to_right:
                self._set_status("Копирование слева направо недоступно")
                return
            source_exists = self.rows and self.rows[self._focus_position()].left_exists
            message = "Нет файла слева для копирования"
        else:
            if not self.allow_copy_right_to_left:
                self._set_status("Копирование справа налево недоступно")
                return
            source_exists = self.rows and self.rows[self._focus_position()].right_exists
            message = "Нет файла справа для копирования"

        if not self.rows:
            self._set_status("Нет файлов для копирования")
            return
        if not source_exists:
            self._set_status(message)
            return

        self.action = GitDirectoryAction(action_kind, self.rows[self._focus_position()])
        raise urwid.ExitMainLoop()

    def _set_status(self, status: str) -> None:
        """Update the status line.

        RU: Обновляет строку статуса.

        Args:
            status: New status text.
        """

        log_error = log_operation_event(status, error=status.startswith("Ошибка"))
        if log_error is not None:
            self.status = f"{status} | {log_error}"
        else:
            self.status = status
        self.frame.footer = self._make_footer()

    def _make_header(self) -> urwid.Pile:
        """Build the comparison header.

        RU: Создает заголовок сравнения.

        Returns:
            Header widget.
        """

        return urwid.Pile(
            [
                urwid.AttrMap(
                    urwid.Text(
                        f"{self.title}: {self.left_label} <-> {self.right_label}",
                        wrap="clip",
                    ),
                    "header_active",
                ),
                urwid.AttrMap(
                    urwid.Text(
                        self._legend_text(),
                        wrap="clip",
                    ),
                    "header",
                ),
            ]
        )

    def _make_footer(self) -> urwid.Pile:
        """Build the status and hotkey footer.

        RU: Создает статус и нижнюю подсказку.

        Returns:
            Footer widget.
        """

        help_text = (
            "↑↓ PgUp/PgDn строка | Enter/F4 открыть файл | W list/tree | F10 выход"
        )
        if self.allow_restore:
            help_text = (
                "↑↓ PgUp/PgDn строка | Enter/F4 открыть файл | "
                "< восстановить >B | W list/tree | F10 выход"
            )
        elif self.allow_copy_left_to_right or self.allow_copy_right_to_left:
            help_text = (
                "↑↓ PgUp/PgDn строка | Enter/F4 открыть файл | "
                "</> копировать файл | W list/tree | F10 выход"
            )
        return urwid.Pile(
            [
                urwid.AttrMap(urwid.Text(self.status, wrap="clip"), "status"),
                urwid.AttrMap(
                    urwid.Text(help_text, wrap="clip"),
                    "footer",
                ),
            ]
        )

    def _make_widgets(self) -> list[urwid.Widget]:
        """Build list widgets for changed paths.

        RU: Создает виджеты списка измененных путей.

        Returns:
            ListBox body widgets.
        """

        if not self.rows:
            return [urwid.Text("Нет различий", wrap="clip")]
        return [self._make_row_widget(row) for row in self.rows]

    def _legend_text(self) -> str:
        """Build the path marker legend.

        RU: Создает легенду маркеров путей.

        Returns:
            Header legend text.
        """

        text = f"M различается | < только {self.left_label} | > только {self.right_label}"
        if self.show_base_marker:
            text += " | + новый | B был в base"
        return text

    def _make_row_widget(self, row: GitCompareRow) -> urwid.AttrMap:
        """Build one changed-path row widget.

        RU: Создает виджет одной измененной строки пути.

        Args:
            row: Changed path row.

        Returns:
            Focus-aware row widget.
        """

        marker = {"modified": "M", "left_only": "<", "right_only": ">"}.get(
            row.status,
            "?",
        )
        marker_attr = {
            "modified": "git_modified",
            "left_only": "git_left_only",
            "right_only": "git_right_only",
        }.get(row.status, "equal")
        markup = [
            " ",
            (marker_attr, marker),
        ]
        if self.show_base_marker:
            markup.extend([" ", (self._base_attr(row), self._base_marker(row))])
        markup.extend(["  ", row.path])
        return urwid.AttrMap(
            SelectableText(markup, wrap="clip"),
            "git_row",
            "active_focus",
        )

    @staticmethod
    def _base_marker(row: GitCompareRow) -> str:
        """Return the merge-base marker for a path row.

        RU: Возвращает маркер merge-base для строки пути.

        Args:
            row: Changed path row.

        Returns:
            B for base-existing paths, + for post-branch paths, or ? if unknown.
        """

        if row.existed_in_base is None:
            return "?"
        return "B" if row.existed_in_base else "+"

    @staticmethod
    def _base_attr(row: GitCompareRow) -> str:
        """Return the palette attribute for the merge-base marker.

        RU: Возвращает атрибут палитры для маркера merge-base.

        Args:
            row: Changed path row.

        Returns:
            Palette attribute name for B, +, or ?.
        """

        if row.existed_in_base is None:
            return "git_base_unknown"
        if row.existed_in_base:
            return "git_base_existing"
        return "git_base_new"

    def _move_focus(self, delta: int) -> None:
        """Move focus by a relative number of rows.

        RU: Перемещает фокус на относительное число строк.

        Args:
            delta: Negative for up, positive for down.
        """

        if not self.rows:
            return
        self._set_focus(self._focus_position() + delta)

    def _set_focus(self, position: int) -> None:
        """Set ListBox focus while clamping to the list bounds.

        RU: Устанавливает фокус ListBox с ограничением по размеру списка.

        Args:
            position: Desired row position.
        """

        if not self.walker:
            return
        self.walker.set_focus(min(max(position, 0), len(self.walker) - 1))

    def _focus_position(self) -> int:
        """Return the current list focus position.

        RU: Возвращает текущую позицию фокуса списка.

        Returns:
            Focus index, or 0 for an empty list.
        """

        if not self.walker:
            return 0
        return self.walker.focus

    def focused_path(self) -> Optional[str]:
        """Return the currently focused changed-path row path.

        RU: Возвращает путь текущей строки списка под фокусом.

        Returns:
            Focused path, or None when the list is empty.
        """

        if not self.rows:
            return None
        position = self._focus_position()
        if position < 0 or position >= len(self.rows):
            return None
        return self.rows[position].path


class DirectoryTreeListBox(urwid.ListBox):
    """Clamp tree navigation to visible nodes and disable raw browser-like scroll.

    RU: Ограничивает навигацию дерева видимыми узлами и отключает сырой скролл.
    """

    def __init__(
        self,
        app: "DirectoryTreeCompareApp",
        body: urwid.ListWalker,
    ) -> None:
        """Create a tree listbox bound to one app state.

        RU: Создает listbox дерева, связанный с состоянием приложения.

        Args:
            app: Owning DirectoryTreeCompareApp instance.
            body: Tree body walker.
        """

        self.app = app
        super().__init__(body)

    def keypress(self, size: tuple[int, int], key: str) -> Optional[str]:
        """Handle tree navigation keys with explicit focus clamping.

        RU: Обрабатывает навигацию дерева с явным ограничением фокуса.

        Args:
            size: Available listbox size `(maxcol, maxrow)`.
            key: Pressed key name.

        Returns:
            None if handled here, otherwise the unhandled key from ListBox.
        """

        key_name = key.lower()
        if key_name in ("up", "cursor up"):
            self.app._move_focus(-1)
            return None
        if key_name in ("down", "cursor down"):
            self.app._move_focus(1)
            return None
        if key_name in ("page up", "cursor page up"):
            self.app._move_focus_page(size, -1)
            return None
        if key_name in ("page down", "cursor page down"):
            self.app._move_focus_page(size, 1)
            return None
        if key_name == "home":
            self.app._set_focus(0)
            return None
        if key_name == "end":
            self.app._set_focus(len(self.app.visible_nodes) - 1)
            return None
        return super().keypress(size, key)


class DirectoryTreeLineWidget(urwid.WidgetWrap):
    """Render one row in the two-panel directory tree.

    RU: Отрисовывает одну строку двухпанельного дерева каталогов.
    """

    def __init__(
        self,
        app: "DirectoryTreeCompareApp",
        node: DirectoryTreeNode,
        depth: int,
    ) -> None:
        """Create a tree row widget.

        RU: Создает виджет строки дерева.

        Args:
            app: Owning DirectoryTreeCompareApp instance.
            node: Tree node to render.
            depth: Visible tree depth.
        """

        self.app = app
        self.node = node
        self.depth = depth
        super().__init__(self._build(focus=False))

    def selectable(self) -> bool:
        """Allow ListBox focus on tree rows.

        RU: Разрешает фокус ListBox на строках дерева.

        Returns:
            Always True.
        """

        return True

    def keypress(self, size: tuple[int, ...], key: str) -> str:
        """Return keys to the parent handler.

        RU: Возвращает клавиши родительскому обработчику.

        Args:
            size: Current widget size.
            key: Pressed key name.

        Returns:
            The original key.
        """

        return key

    def render(
        self, size: tuple[int, ...], focus: bool = False
    ) -> urwid.CompositeCanvas:
        """Render the row with current focus and active-panel styling.

        RU: Отрисовывает строку с учетом фокуса и активной панели.

        Args:
            size: Available terminal cell size.
            focus: Whether this row currently has focus.

        Returns:
            Rendered urwid canvas.
        """

        self._w = self._build(focus)
        return self._w.render(size, focus)

    def _build(self, focus: bool) -> urwid.Columns:
        """Build framed left and right tree cells.

        RU: Создает левую и правую ячейки дерева с рамками.

        Args:
            focus: Whether this row currently has focus.

        Returns:
            Columns widget for the row.
        """

        return urwid.Columns(
            [
                self._panel_widget(LEFT, focus),
                self._panel_widget(RIGHT, focus),
            ],
            dividechars=0,
        )

    def _panel_widget(self, side: str, focus: bool) -> urwid.Columns:
        """Build one bordered side of the tree row.

        RU: Создает одну сторону строки дерева с боковыми границами.

        Args:
            side: LEFT or RIGHT.
            focus: Whether this row currently has focus.

        Returns:
            Columns widget for one panel row.
        """

        border_attr = self.app._border_attr(side)
        return urwid.Columns(
            [
                (1, urwid.AttrMap(urwid.Text("│"), border_attr)),
                urwid.AttrMap(
                    urwid.Text(
                        self.app._side_markup(self.node, self.depth, side),
                        wrap="clip",
                    ),
                    self.app._panel_attr(self.node, side, focus),
                ),
                (1, urwid.AttrMap(urwid.Text("│"), border_attr)),
            ],
            dividechars=0,
        )


class DirectoryTreeBlankLineWidget(urwid.WidgetWrap):
    """Render an empty framed tree body row.

    RU: Отрисовывает пустую строку тела дерева с рамками.
    """

    def __init__(self, app: "DirectoryTreeCompareApp") -> None:
        """Create an empty body row.

        RU: Создает пустую строку тела панели.

        Args:
            app: Owning DirectoryTreeCompareApp instance.
        """

        self.app = app
        super().__init__(self._build())

    def render(
        self, size: tuple[int, ...], focus: bool = False
    ) -> urwid.CompositeCanvas:
        """Render the empty row with current active-panel border styling.

        RU: Отрисовывает пустую строку с текущим стилем рамки активной панели.

        Args:
            size: Available terminal cell size.
            focus: Whether this widget currently has focus.

        Returns:
            Rendered urwid canvas.
        """

        self._w = self._build()
        return self._w.render(size, focus)

    def _build(self) -> urwid.Columns:
        """Build empty left and right panel rows with side borders.

        RU: Создает пустые строки левой и правой панелей с боковыми рамками.

        Returns:
            Columns widget for a blank framed row.
        """

        return urwid.Columns(
            [
                self._panel_widget(LEFT),
                self._panel_widget(RIGHT),
            ],
            dividechars=0,
        )

    def _panel_widget(self, side: str) -> urwid.Columns:
        """Build one empty bordered panel cell.

        RU: Создает одну пустую ячейку панели с рамкой.

        Args:
            side: LEFT or RIGHT.

        Returns:
            Columns widget for one blank panel row.
        """

        border_attr = self.app._border_attr(side)
        return urwid.Columns(
            [
                (1, urwid.AttrMap(urwid.Text("│"), border_attr)),
                urwid.AttrMap(urwid.Text(" ", wrap="clip"), "equal"),
                (1, urwid.AttrMap(urwid.Text("│"), border_attr)),
            ],
            dividechars=0,
        )


class PanelBorderLineWidget(urwid.Widget):
    """Render one dynamic-width panel border line.

    RU: Отрисовывает одну строку рамки панели с динамической шириной.
    """

    def __init__(
        self,
        app: "MergeApp | DirectoryTreeCompareApp",
        side: str,
        top: bool,
    ) -> None:
        """Create a top or bottom border line.

        RU: Создает верхнюю или нижнюю строку рамки.

        Args:
            app: Owning file or directory comparison application.
            side: LEFT or RIGHT.
            top: True for a title-bearing top border.
        """

        self.app = app
        self.side = side
        self.top = top

    def rows(self, size: tuple[int, ...], focus: bool = False) -> int:
        """Return that a border line occupies one terminal row.

        RU: Сообщает, что строка рамки занимает одну строку терминала.

        Args:
            size: Available widget size.
            focus: Whether this widget has focus.

        Returns:
            Always 1.
        """

        return 1

    def render(
        self,
        size: tuple[int, ...],
        focus: bool = False,
    ) -> urwid.CompositeCanvas:
        """Render a centered-title top border or plain bottom border.

        RU: Отрисовывает верхнюю рамку с заголовком по центру или нижнюю рамку.

        Args:
            size: Available widget size.
            focus: Whether this widget has focus.

        Returns:
            Rendered urwid canvas.
        """

        width = size[0]
        markup = self._top_markup(width) if self.top else self._bottom_markup(width)
        return urwid.Text(markup, wrap="clip").render(size, focus)

    def _top_markup(self, width: int) -> list[tuple[str, str]]:
        """Build a top border with a centered panel label.

        RU: Создает верхнюю рамку с названием панели по центру.

        Args:
            width: Available terminal cells.

        Returns:
            urwid markup for the border.
        """

        if width <= 0:
            return []
        if width == 1:
            return [(self.app._border_attr(self.side), "┌")]

        inner_width = max(width - 2, 0)
        label = f" {self.app._panel_label(self.side)} "
        if len(label) > inner_width:
            label = label[:inner_width]
        left_width = (inner_width - len(label)) // 2
        right_width = inner_width - len(label) - left_width
        border_attr = self.app._border_attr(self.side)
        return [
            (border_attr, "┌" + ("─" * left_width)),
            (self.app._border_title_attr(self.side), label),
            (border_attr, ("─" * right_width) + "┐"),
        ]

    def _bottom_markup(self, width: int) -> list[tuple[str, str]]:
        """Build a plain bottom border.

        RU: Создает нижнюю строку рамки.

        Args:
            width: Available terminal cells.

        Returns:
            urwid markup for the border.
        """

        if width <= 0:
            return []
        if width == 1:
            return [(self.app._border_attr(self.side), "└")]

        label, label_attr = self.app._bottom_border_label(self.side)
        return self._labeled_border_markup(width, "└", "┘", label, label_attr)

    def _labeled_border_markup(
        self,
        width: int,
        left_corner: str,
        right_corner: str,
        label: str,
        label_attr: str,
    ) -> list[tuple[str, str]]:
        """Build a border line with an optional centered label.

        RU: Создает строку рамки с необязательной подписью по центру.

        Args:
            width: Available terminal cells.
            left_corner: Left border corner.
            right_corner: Right border corner.
            label: Label to place inside the border.
            label_attr: Palette attribute for the label.

        Returns:
            urwid markup for the border.
        """

        border_attr = self.app._border_attr(self.side)
        inner_width = max(width - 2, 0)
        if not label:
            return [(border_attr, left_corner + ("─" * inner_width) + right_corner)]

        text = f" {label} "
        if len(text) > inner_width:
            text = text[:inner_width]
        left_width = (inner_width - len(text)) // 2
        right_width = inner_width - len(text) - left_width
        return [
            (border_attr, left_corner + ("─" * left_width)),
            (label_attr, text),
            (border_attr, ("─" * right_width) + right_corner),
        ]


class DirectoryTreeCompareApp:
    """Render a two-panel collapsible tree of changed paths.

    RU: Отрисовывает двухпанельное раскрываемое дерево измененных путей.
    """

    def __init__(
        self,
        left_label: str,
        right_label: str,
        rows: list[GitCompareRow],
        palette: list[tuple[str, ...]],
        status: str,
        operation_message: str = "",
        initial_active_side: str = LEFT,
        title: str = "Directory tree compare",
        show_base_marker: bool = True,
        allow_copy_left_to_right: bool = False,
        allow_copy_right_to_left: bool = False,
        allow_restore: bool = False,
        initial_expanded_paths: Optional[set[str]] = None,
        initial_focus_path: Optional[str] = None,
    ) -> None:
        """Initialize the two-panel directory tree UI.

        RU: Инициализирует двухпанельный UI дерева каталогов.

        Args:
            left_label: Label for the left comparison side.
            right_label: Label for the right comparison side.
            rows: Changed file rows.
            palette: urwid palette.
            status: Initial left-panel border text.
            operation_message: Initial operation or error message under panels.
            initial_active_side: Initially active panel side.
            title: Header title.
            show_base_marker: True to show B/+/? markers for Git file rows.
            allow_copy_left_to_right: True to enable > copy action.
            allow_copy_right_to_left: True to enable < copy action.
            allow_restore: True to allow restoring selected > B files.
            initial_expanded_paths: Directory paths to start expanded.
            initial_focus_path: Path to focus after initial rendering.
        """

        self.title = title
        self.left_label = left_label
        self.right_label = right_label
        self.rows = rows
        self.tree = build_directory_tree(rows)
        self.expanded_paths: set[str] = set(initial_expanded_paths or set())
        self.visible_nodes: list[tuple[DirectoryTreeNode, int]] = []
        self.panel_status = status
        self.operation_message = operation_message
        self.show_base_marker = show_base_marker
        self.allow_copy_left_to_right = allow_copy_left_to_right
        self.allow_copy_right_to_left = allow_copy_right_to_left
        self.allow_restore = allow_restore
        self.active_side = (
            initial_active_side if initial_active_side in (LEFT, RIGHT) else LEFT
        )
        self.action: Optional[GitDirectoryAction] = None
        self.walker = urwid.SimpleFocusListWalker(self._make_widgets())
        self.listbox = DirectoryTreeListBox(self, self.walker)
        self._set_focus_for_path(initial_focus_path)
        self.frame = urwid.Frame(
            header=self._make_header(),
            body=self.listbox,
            footer=self._make_footer(),
        )
        self.loop = urwid.MainLoop(
            self.frame,
            palette,
            handle_mouse=False,
            unhandled_input=self.handle_key,
        )

    def run(self) -> Optional[GitDirectoryAction]:
        """Run the two-panel directory tree UI.

        RU: Запускает двухпанельный UI дерева каталогов.

        Returns:
            Requested action, or None if the user exits.
        """

        self.loop.run()
        return self.action

    def handle_key(self, key: object) -> None:
        """Handle one key in the tree comparison UI.

        RU: Обрабатывает клавишу в UI дерева сравнения.

        Args:
            key: urwid key name, typed character, or ignored mouse event.

        Raises:
            urwid.ExitMainLoop: When the user exits or opens a file.
        """

        if not isinstance(key, str):
            return

        key_name = key.lower()
        if key_name == "f10":
            raise urwid.ExitMainLoop()
        if key in TOGGLE_TREE_FILTER_KEYS:
            self.action = GitDirectoryAction("toggle_tree_filter", None)
            raise urwid.ExitMainLoop()
        if key in TOGGLE_VIEW_KEYS:
            self.action = GitDirectoryAction("toggle_view", None)
            raise urwid.ExitMainLoop()
        if key_name == "tab":
            self.active_side = RIGHT if self.active_side == LEFT else LEFT
            self.frame.header = self._make_header()
            self.frame.footer = self._make_footer()
            self._invalidate_rows()
            return
        if key_name in ("enter", "f4", " "):
            self._select_current("open")
            return
        if key in SYNC_RIGHT_KEYS:
            self._copy_current("copy_left_to_right")
            return
        if key in SYNC_LEFT_KEYS:
            if self.allow_restore:
                self._restore_current()
            else:
                self._copy_current("copy_right_to_left")
            return
        if key_name in ("up", "cursor up"):
            self._move_focus(-1)
            return
        if key_name in ("down", "cursor down"):
            self._move_focus(1)
            return
        if key_name == "home":
            self._set_focus(0)
            return
        if key_name == "end":
            self._set_focus(len(self.walker) - 1)

    def _select_current(self, action_kind: str) -> None:
        """Open a focused file or toggle a focused directory.

        RU: Открывает выбранный файл или сворачивает/разворачивает каталог.

        Args:
            action_kind: Action kind to return for file nodes.

        Raises:
            urwid.ExitMainLoop: When a file row is chosen.
        """

        node = self._current_node()
        if node is None:
            self._set_status("Нет файлов для открытия")
            return
        if node.is_dir:
            self._toggle_directory(node)
            return
        if node.row is None:
            self._set_status("Нет файла для открытия")
            return
        self.action = GitDirectoryAction(action_kind, node.row)
        raise urwid.ExitMainLoop()

    def _restore_current(self) -> None:
        """Request restoration of the focused right-only base file.

        RU: Запрашивает восстановление текущего файла `> B`.

        Raises:
            urwid.ExitMainLoop: When an eligible file row is chosen.
        """

        if not self.allow_restore:
            self._set_status("Восстановление доступно только в режиме --git-ref")
            return
        node = self._current_node()
        if node is None or node.is_dir or node.row is None:
            self._set_status("Выберите файл для восстановления")
            return
        row = node.row
        if row.status != "right_only" or row.existed_in_base is not True:
            self._set_status("Восстановить можно только выбранный файл > B")
            return

        self.action = GitDirectoryAction("restore_from_right", row)
        raise urwid.ExitMainLoop()

    def _copy_current(self, action_kind: str) -> None:
        """Request copying the focused file between compared directories.

        RU: Запрашивает копирование выбранного файла между каталогами.

        Args:
            action_kind: copy_left_to_right or copy_right_to_left.

        Raises:
            urwid.ExitMainLoop: When a valid file row is chosen for copying.
        """

        node = self._current_node()
        if node is None:
            self._set_status("Нет файлов для копирования")
            return
        if node.is_dir or node.row is None:
            self._set_status("Выберите файл для копирования")
            return

        row = node.row
        if row.status == "equal":
            self._set_status("Файлы уже одинаковые")
            return
        if action_kind == "copy_left_to_right":
            if not self.allow_copy_left_to_right:
                self._set_status("Копирование слева направо недоступно")
                return
            if not row.left_exists:
                self._set_status("Нет файла слева для копирования")
                return
        else:
            if not self.allow_copy_right_to_left:
                self._set_status("Копирование справа налево недоступно")
                return
            if not row.right_exists:
                self._set_status("Нет файла справа для копирования")
                return

        self.action = GitDirectoryAction(action_kind, row)
        raise urwid.ExitMainLoop()

    def _toggle_directory(self, node: DirectoryTreeNode) -> None:
        """Toggle one directory and keep focus on it.

        RU: Сворачивает или разворачивает каталог, сохраняя на нем фокус.

        Args:
            node: Directory node to toggle.
        """

        if node.path in self.expanded_paths:
            self.expanded_paths.remove(node.path)
            self._set_status(f"Свернут каталог: {node.path}")
        else:
            self.expanded_paths.add(node.path)
            self._set_status(f"Развернут каталог: {node.path}")
        self._refresh_tree(node.path)

    def _refresh_tree(self, preferred_path: Optional[str]) -> None:
        """Rebuild visible tree rows after expansion state changes.

        RU: Перестраивает видимые строки дерева после изменения раскрытия.

        Args:
            preferred_path: Path to keep focused when possible.
        """

        self.walker[:] = self._make_widgets()
        if preferred_path is not None:
            for index, (node, _depth) in enumerate(self.visible_nodes):
                if node.path == preferred_path:
                    self._set_focus(index)
                    break
        self.frame.footer = self._make_footer()

    def _set_status(self, status: str) -> None:
        """Update the operation message line.

        RU: Обновляет строку операции под панелями.

        Args:
            status: New status text.
        """

        log_error = log_operation_event(status, error=status.startswith("Ошибка"))
        if log_error is not None:
            self.operation_message = f"{status} | {log_error}"
        else:
            self.operation_message = status
        self.frame.footer = self._make_footer()

    def _make_header(self) -> urwid.Pile:
        """Build the two-panel tree header.

        RU: Создает заголовок двухпанельного дерева.

        Returns:
            Header widget.
        """

        return urwid.Pile(
            [
                urwid.Columns(
                    [
                        PanelBorderLineWidget(self, LEFT, True),
                        PanelBorderLineWidget(self, RIGHT, True),
                    ],
                    dividechars=0,
                )
            ]
        )

    def _make_footer(self) -> urwid.Pile:
        """Build the border, operation message, and hotkey footer.

        RU: Создает нижнюю рамку, строку операции и подсказку клавиш.

        Returns:
            Footer widget.
        """

        help_text = (
            "TAB панель | ↑↓ PgUp/PgDn строка | Enter/Space раскрыть или открыть | "
            "F4 открыть файл | F все/различия | W list/tree | F10 выход"
        )
        if self.allow_restore:
            help_text = (
                "TAB панель | ↑↓ PgUp/PgDn строка | Enter/Space раскрыть или открыть | "
                "< восстановить >B | F все/различия | W list/tree | F10 выход"
            )
        elif self.allow_copy_left_to_right or self.allow_copy_right_to_left:
            help_text = (
                "TAB панель | ↑↓ PgUp/PgDn строка | Enter/Space раскрыть или открыть | "
                "</> копировать файл | F все/различия | W list/tree | F10 выход"
            )
        return urwid.Pile(
            [
                urwid.Columns(
                    [
                        PanelBorderLineWidget(self, LEFT, False),
                        PanelBorderLineWidget(self, RIGHT, False),
                    ],
                    dividechars=0,
                ),
                urwid.AttrMap(
                    urwid.Text(self.operation_message, wrap="clip"),
                    "status",
                ),
                urwid.AttrMap(urwid.Text(help_text, wrap="clip"), "footer"),
            ]
        )

    def _make_widgets(self) -> list[urwid.Widget]:
        """Build visible row widgets for the tree.

        RU: Создает виджеты видимых строк дерева.

        Returns:
            ListBox body widgets.
        """

        self.visible_nodes = flatten_directory_tree(self.tree, self.expanded_paths)
        if not self.visible_nodes:
            widgets: list[urwid.Widget] = [
                DirectoryTreeBlankLineWidget(self) for _index in range(TREE_FILLER_ROWS)
            ]
            return widgets

        widgets = [
            DirectoryTreeLineWidget(self, node, depth)
            for node, depth in self.visible_nodes
        ]
        widgets.extend(
            DirectoryTreeBlankLineWidget(self) for _index in range(TREE_FILLER_ROWS)
        )
        return widgets

    def _side_markup(
        self,
        node: DirectoryTreeNode,
        depth: int,
        side: str,
    ) -> list[object]:
        """Build one side of a two-panel tree row.

        RU: Создает разметку одной стороны строки двухпанельного дерева.

        Args:
            node: Tree node to render.
            depth: Visible tree depth.
            side: LEFT or RIGHT.

        Returns:
            urwid text markup.
        """

        exists = node.left_exists if side == LEFT else node.right_exists
        indent = "  " * depth
        if node.is_dir:
            toggle = "- " if node.path in self.expanded_paths else "+ "
            name = f"{node.name}/"
        else:
            toggle = "  "
            name = node.name

        if not exists:
            missing_markup: list[object] = [indent, toggle]
            if (
                self.show_base_marker
                and node.row is not None
                and node.existed_in_base is True
            ):
                missing_markup.append(("tree_border_title", "B "))
            missing_markup.append("[нет]")
            return missing_markup

        return [indent, toggle, name]

    def _panel_attr(
        self,
        node: DirectoryTreeNode,
        side: str,
        focus: bool,
    ) -> str:
        """Choose palette attribute for one side of a tree row.

        RU: Выбирает атрибут палитры для одной стороны строки дерева.

        Args:
            node: Tree node to style.
            side: LEFT or RIGHT.
            focus: Whether this row currently has focus.

        Returns:
            Palette attribute name.
        """

        if focus and self.active_side == side:
            return "active_focus"
        exists = node.left_exists if side == LEFT else node.right_exists
        if not exists:
            return "missing"
        if node.status == "equal":
            return "equal"
        if node.status == "modified":
            return "replace"
        return "diff"

    def _invalidate_rows(self) -> None:
        """Invalidate visible tree rows after style-affecting state changes.

        RU: Инвалидирует видимые строки дерева после изменения стиля.
        """

        for widget in self.walker:
            widget._invalidate()
        self.listbox._invalidate()

    def _border_attr(self, side: str) -> str:
        """Choose border style for one panel.

        RU: Выбирает стиль рамки для одной панели.

        Args:
            side: LEFT or RIGHT.

        Returns:
            Palette attribute name.
        """

        return "tree_border_active" if self.active_side == side else "tree_border"

    @staticmethod
    def _border_title_attr(side: str) -> str:
        """Return the tree panel-title style.

        RU: Возвращает стиль имени панели в верхней рамке дерева.

        Args:
            side: LEFT or RIGHT.

        Returns:
            Tree border title palette attribute.
        """

        return "tree_border_title"

    def _bottom_border_label(self, side: str) -> tuple[str, str]:
        """Return tree metadata displayed inside one bottom border.

        RU: Возвращает метаданные дерева внутри нижней рамки панели.

        Args:
            side: LEFT or RIGHT.

        Returns:
            Label text and its palette attribute.
        """

        if side == LEFT:
            return self.panel_status, "status"
        return self._right_border_label(), "tree_border_title"

    @staticmethod
    def _base_marker(node: DirectoryTreeNode) -> str:
        """Return the merge-base marker for a file node.

        RU: Возвращает маркер merge-base для файлового узла.

        Args:
            node: Tree node.

        Returns:
            B for base-existing paths, + for post-branch paths, or ? if unknown.
        """

        if node.existed_in_base is None:
            return "?"
        return "B" if node.existed_in_base else "+"

    @staticmethod
    def _base_attr(node: DirectoryTreeNode) -> str:
        """Return the palette attribute for the merge-base marker.

        RU: Возвращает атрибут палитры для маркера merge-base.

        Args:
            node: Tree node.

        Returns:
            Palette attribute name for B, +, or ?.
        """

        if node.existed_in_base is None:
            return "git_base_unknown"
        if node.existed_in_base:
            return "git_base_existing"
        return "git_base_new"

    def _move_focus(self, delta: int) -> None:
        """Move focus by a relative number of rows.

        RU: Перемещает фокус на относительное число строк.

        Args:
            delta: Negative for up, positive for down.
        """

        if not self.visible_nodes:
            return
        self._set_focus(self._focus_position() + delta)

    def _move_focus_page(self, size: tuple[int, int], direction: int) -> None:
        """Move focus by one visible page with bounds clamping.

        RU: Перемещает фокус на одну страницу видимых строк с ограничением границ.

        Args:
            size: Available listbox size `(maxcol, maxrow)`.
            direction: -1 for page up, +1 for page down.
        """

        page_rows = max(size[1] - 1, 1)
        self._move_focus(page_rows * direction)

    def _set_focus(self, position: int) -> None:
        """Set ListBox focus while clamping to visible rows.

        RU: Устанавливает фокус ListBox с ограничением по видимым строкам.

        Args:
            position: Desired row position.
        """

        if not self.walker:
            return
        if not self.visible_nodes:
            self.walker.set_focus(0)
            if hasattr(self, "frame"):
                self.frame.footer = self._make_footer()
            return
        last_position = max(len(self.visible_nodes) - 1, 0)
        target_position = min(max(position, 0), last_position)
        current_position = self._focus_position()
        if target_position == current_position:
            return

        coming_from: Optional[str] = None
        if target_position > current_position:
            coming_from = "above"
        elif target_position < current_position:
            coming_from = "below"
        self.listbox.set_focus(target_position, coming_from=coming_from)
        if hasattr(self, "frame"):
            self.frame.footer = self._make_footer()

    def _set_focus_for_path(self, path: Optional[str]) -> None:
        """Set focus to a visible tree path when it exists.

        RU: Устанавливает фокус на видимый путь дерева, если он существует.

        Args:
            path: Tree node path to focus, or None.
        """

        if path is None:
            return
        for index, (node, _depth) in enumerate(self.visible_nodes):
            if node.path == path:
                self._set_focus(index)
                return

    def _focus_position(self) -> int:
        """Return the current list focus position.

        RU: Возвращает текущую позицию фокуса списка.

        Returns:
            Focus index, or 0 for an empty list.
        """

        if not self.walker:
            return 0
        return self.walker.focus

    def focused_path(self) -> Optional[str]:
        """Return the currently focused tree path.

        RU: Возвращает текущий путь дерева под фокусом.

        Returns:
            Focused tree path, or None when there is no current node.
        """

        node = self._current_node()
        return None if node is None else node.path

    def _current_node(self) -> Optional[DirectoryTreeNode]:
        """Return the currently focused tree node.

        RU: Возвращает текущий узел дерева под фокусом.

        Returns:
            Tree node, or None when the list is empty.
        """

        position = self._focus_position()
        if position < 0 or position >= len(self.visible_nodes):
            return None
        return self.visible_nodes[position][0]

    def _right_border_label(self) -> str:
        """Build right bottom-border metadata for cursor position.

        RU: Формирует правую нижнюю подпись с положением курсора.

        Returns:
            Label like `5/12`.
        """

        current_row, total_rows = self._focused_row_position()
        return f"{current_row}/{total_rows}"

    def _focused_row_position(self) -> tuple[int, int]:
        """Return focused row index and total visible row count.

        RU: Возвращает индекс строки под курсором и общее число видимых строк.

        Returns:
            Tuple `(current, total)` where `current` starts from 1.
        """

        if not self.visible_nodes:
            return 0, 0

        total_rows = len(self.visible_nodes)
        current_row = min(max(self._focus_position(), 0), total_rows - 1) + 1
        return current_row, total_rows

    def _panel_label(self, side: str) -> str:
        """Return one panel label for the border title.

        RU: Возвращает название панели для заголовка рамки.

        Args:
            side: LEFT or RIGHT.

        Returns:
            Panel label text.
        """

        return self.left_label if side == LEFT else self.right_label


def run_worktree_ref_file_compare(
    root: Path,
    ref: str,
    row: GitCompareRow,
    encoding: str,
    palette: list[tuple[str, ...]],
) -> None:
    """Open one working-tree versus Git-ref file comparison.

    RU: Открывает сравнение одного файла рабочего дерева с Git ref.

    Args:
        root: Repository root.
        ref: Right-side Git ref.
        row: Selected changed path row.
        encoding: Text encoding for both sides.
        palette: urwid palette.

    Raises:
        OSError: If the working file cannot be read.
        GitRefError: If the Git ref file cannot be read.
        UnicodeError: If either side cannot be decoded.
        ValueError: If the path escapes the repository root.
    """

    left_path = working_tree_path(root, row.path)
    left_lines = None if row.left_exists else []
    if row.right_exists:
        right_lines, right_title = read_git_path_lines(ref, root, row.path, encoding)
    else:
        right_title = f"{ref}:{row.path} [нет]"
        right_lines = []

    MergeApp(
        left_path,
        Path(right_title),
        encoding,
        palette,
        left_lines=left_lines,
        right_lines=right_lines,
        right_title=right_title,
        right_read_only=True,
        initial_status=f"Git ref {ref} открыт справа только для чтения",
    ).run()


def run_ref_pair_file_compare(
    root: Path,
    left_ref: str,
    right_ref: str,
    row: GitCompareRow,
    encoding: str,
    palette: list[tuple[str, ...]],
) -> None:
    """Open one read-only file comparison between two Git refs.

    RU: Открывает read-only сравнение одного файла между двумя Git ref.

    Args:
        root: Repository root.
        left_ref: Left Git ref.
        right_ref: Right Git ref.
        row: Selected changed path row.
        encoding: Text encoding for both sides.
        palette: urwid palette.

    Raises:
        GitRefError: If a Git ref file cannot be read.
        UnicodeError: If either side cannot be decoded.
    """

    if row.left_exists:
        left_lines, left_title = read_git_path_lines(left_ref, root, row.path, encoding)
    else:
        left_title = f"{left_ref}:{row.path} [нет]"
        left_lines = []

    if row.right_exists:
        right_lines, right_title = read_git_path_lines(right_ref, root, row.path, encoding)
    else:
        right_title = f"{right_ref}:{row.path} [нет]"
        right_lines = []

    MergeApp(
        Path(left_title),
        Path(right_title),
        encoding,
        palette,
        left_lines=left_lines,
        left_title=left_title,
        left_read_only=True,
        right_lines=right_lines,
        right_title=right_title,
        right_read_only=True,
        initial_status="Обе стороны Git ref открыты только для чтения",
    ).run()


def run_directory_file_compare(
    left_dir: Path,
    right_dir: Path,
    row: GitCompareRow,
    encoding: str,
    palette: list[tuple[str, ...]],
) -> None:
    """Open one file comparison from a directory comparison row.

    RU: Открывает сравнение одного файла из строки сравнения каталогов.

    Args:
        left_dir: Left directory root.
        right_dir: Right directory root.
        row: Selected changed path row.
        encoding: Text encoding for opened files.
        palette: urwid palette.

    Raises:
        OSError: If an existing file cannot be read.
        UnicodeError: If an existing file cannot be decoded.
        ValueError: If the path escapes either directory.
    """

    left_path = directory_row_path(left_dir, row.path)
    right_path = directory_row_path(right_dir, row.path)
    left_lines = None if row.left_exists else []
    right_lines = None if row.right_exists else []

    MergeApp(
        left_path,
        right_path,
        encoding,
        palette,
        left_lines=left_lines,
        right_lines=right_lines,
        initial_status="Сравнение каталогов",
    ).run()


def run_worktree_ref_directory_mode(
    ref: str,
    encoding: str,
    palette: list[tuple[str, ...]],
    directory_view: str,
) -> None:
    """Run directory-style comparison between working tree and a Git ref.

    RU: Запускает сравнение рабочего дерева с Git ref в стиле каталогов.

    Args:
        ref: Right-side Git ref.
        encoding: Text encoding for opened files.
        palette: urwid palette.
        directory_view: Directory UI kind: list or tree.

    Raises:
        GitRefError: If Git cannot compute the comparison.
        UnicodeError: If an opened file cannot be decoded.
        OSError: If an opened working-tree file cannot be read.
    """

    current_view = directory_view
    show_all_tree_rows = True
    operation_message = ""
    expanded_paths: set[str] = set()
    focus_path: Optional[str] = None
    active_side = LEFT
    while True:
        if current_view == "tree":
            root, rows = git_worktree_compare_all_rows(
                ref,
                Path.cwd(),
                show_all_tree_rows,
            )
            if show_all_tree_rows:
                default_status = (
                    f"Файлов: {len(rows)}, различий: {changed_row_count(rows)}"
                )
            else:
                default_status = f"Различающихся файлов: {len(rows)}"
            app = DirectoryTreeCompareApp(
                "working tree",
                ref,
                rows,
                palette,
                default_status,
                operation_message=operation_message,
                initial_active_side=active_side,
                allow_restore=True,
                initial_expanded_paths=expanded_paths,
                initial_focus_path=focus_path,
            )
        else:
            root, rows = git_worktree_compare_rows(ref, Path.cwd())
            app = GitDirectoryCompareApp(
                "working tree",
                ref,
                rows,
                palette,
                (
                    operation_message
                    if operation_message
                    else f"Различающихся файлов: {len(rows)}"
                ),
                allow_restore=True,
            )
        action = app.run()
        if isinstance(app, DirectoryTreeCompareApp):
            expanded_paths = set(app.expanded_paths)
            focus_path = app.focused_path()
            active_side = app.active_side
        elif isinstance(app, GitDirectoryCompareApp):
            focus_path = app.focused_path()
        if action is None:
            return
        if action.kind == "toggle_view":
            current_view = "list" if current_view == "tree" else "tree"
            continue
        if action.kind == "toggle_tree_filter":
            show_all_tree_rows = not show_all_tree_rows
            continue
        if action.kind == "restore_from_right":
            try:
                if action.row is None:
                    operation_message = "Ошибка восстановления: отсутствует выбранный файл"
                    log_error = log_operation_event(operation_message, error=True)
                    if log_error is not None:
                        operation_message = f"{operation_message} | {log_error}"
                    continue
                restored = restore_git_ref_file_to_worktree(root, ref, action.row)
            except (GitRefError, OSError, ValueError) as exc:
                operation_message = f"Ошибка восстановления {action.row.path}: {exc}"
                log_error = log_operation_event(operation_message, error=True)
            else:
                source = f"{ref}:{action.row.path}"
                operation_message = f"Восстановлено {source} в {restored}"
                log_error = log_operation_event(operation_message)
            if log_error is not None:
                operation_message = f"{operation_message} | {log_error}"
            continue

        if action.row is None:
            operation_message = "Ошибка открытия: отсутствует выбранный файл"
            log_error = log_operation_event(operation_message, error=True)
            if log_error is not None:
                operation_message = f"{operation_message} | {log_error}"
            continue
        run_worktree_ref_file_compare(root, ref, action.row, encoding, palette)


def run_ref_pair_directory_mode(
    left_ref: str,
    right_ref: str,
    encoding: str,
    palette: list[tuple[str, ...]],
    directory_view: str,
) -> None:
    """Run directory-style comparison between two Git refs.

    RU: Запускает сравнение двух Git ref в стиле каталогов.

    Args:
        left_ref: Left Git ref.
        right_ref: Right Git ref.
        encoding: Text encoding for opened files.
        palette: urwid palette.
        directory_view: Directory UI kind: list or tree.

    Raises:
        GitRefError: If Git cannot compute the comparison.
        UnicodeError: If an opened file cannot be decoded.
    """

    current_view = directory_view
    show_all_tree_rows = True
    expanded_paths: set[str] = set()
    focus_path: Optional[str] = None
    active_side = LEFT
    while True:
        if current_view == "tree":
            root, rows = git_ref_compare_all_rows(
                left_ref,
                right_ref,
                Path.cwd(),
                show_all_tree_rows,
            )
            if show_all_tree_rows:
                status = f"Файлов: {len(rows)}, различий: {changed_row_count(rows)}"
            else:
                status = f"Различающихся файлов: {len(rows)}"
            app = DirectoryTreeCompareApp(
                left_ref,
                right_ref,
                rows,
                palette,
                status,
                initial_active_side=active_side,
                initial_expanded_paths=expanded_paths,
                initial_focus_path=focus_path,
            )
        else:
            root, rows = git_ref_compare_rows(left_ref, right_ref, Path.cwd())
            app = GitDirectoryCompareApp(
                left_ref,
                right_ref,
                rows,
                palette,
                f"Различающихся файлов: {len(rows)}",
            )
        action = app.run()
        if isinstance(app, DirectoryTreeCompareApp):
            expanded_paths = set(app.expanded_paths)
            focus_path = app.focused_path()
            active_side = app.active_side
        elif isinstance(app, GitDirectoryCompareApp):
            focus_path = app.focused_path()
        if action is None:
            return
        if action.kind == "toggle_view":
            current_view = "list" if current_view == "tree" else "tree"
            continue
        if action.kind == "toggle_tree_filter":
            show_all_tree_rows = not show_all_tree_rows
            continue
        if action.row is None:
            continue
        run_ref_pair_file_compare(root, left_ref, right_ref, action.row, encoding, palette)


def run_plain_directory_mode(
    left_dir: Path,
    right_dir: Path,
    encoding: str,
    palette: list[tuple[str, ...]],
    filters: DirectoryFilterConfig,
    directory_view: str,
) -> None:
    """Run recursive two-directory comparison.

    RU: Запускает рекурсивное сравнение двух каталогов.

    Args:
        left_dir: Left directory root.
        right_dir: Right directory root.
        encoding: Text encoding for opened files.
        palette: urwid palette.
        filters: Effective directory filters.
        directory_view: Directory UI kind: list or tree.

    Raises:
        OSError: If files cannot be copied or read.
        UnicodeError: If an opened file cannot be decoded.
        ValueError: If a compared path escapes a directory.
    """

    current_view = directory_view
    show_all_tree_rows = True
    operation_message = ""
    expanded_paths: set[str] = set()
    focus_path: Optional[str] = None
    active_side = LEFT
    while True:
        if current_view == "tree":
            rows = directory_compare_all_rows(
                left_dir,
                right_dir,
                filters,
                show_all_tree_rows,
            )
            if show_all_tree_rows:
                default_status = (
                    f"Файлов: {len(rows)}, различий: {changed_row_count(rows)}"
                )
            else:
                default_status = f"Различающихся файлов: {len(rows)}"
            app = DirectoryTreeCompareApp(
                str(left_dir),
                str(right_dir),
                rows,
                palette,
                default_status,
                operation_message=operation_message,
                initial_active_side=active_side,
                title="Directory compare",
                show_base_marker=False,
                allow_copy_left_to_right=True,
                allow_copy_right_to_left=True,
                initial_expanded_paths=expanded_paths,
                initial_focus_path=focus_path,
            )
        else:
            rows = directory_compare_rows(left_dir, right_dir, filters)
            app = GitDirectoryCompareApp(
                str(left_dir),
                str(right_dir),
                rows,
                palette,
                (
                    operation_message
                    if operation_message
                    else f"Различающихся файлов: {len(rows)}"
                ),
                title="Directory compare",
                show_base_marker=False,
                allow_copy_left_to_right=True,
                allow_copy_right_to_left=True,
            )
        action = app.run()
        if isinstance(app, DirectoryTreeCompareApp):
            expanded_paths = set(app.expanded_paths)
            focus_path = app.focused_path()
            active_side = app.active_side
        elif isinstance(app, GitDirectoryCompareApp):
            focus_path = app.focused_path()
        if action is None:
            return
        if action.kind == "toggle_view":
            current_view = "list" if current_view == "tree" else "tree"
            continue
        if action.kind == "toggle_tree_filter":
            show_all_tree_rows = not show_all_tree_rows
            continue
        if action.kind == "copy_left_to_right":
            try:
                if action.row is None:
                    operation_message = "Ошибка копирования: отсутствует выбранный файл"
                    log_error = log_operation_event(operation_message, error=True)
                    if log_error is not None:
                        operation_message = f"{operation_message} | {log_error}"
                    continue
                source, target = copy_directory_row(left_dir, right_dir, action.row, LEFT)
            except (OSError, ValueError) as exc:
                operation_message = f"Ошибка копирования {action.row.path}: {exc}"
                log_error = log_operation_event(operation_message, error=True)
            else:
                operation_message = f"Скопировано {source} в {target}"
                log_error = log_operation_event(operation_message)
            if log_error is not None:
                operation_message = f"{operation_message} | {log_error}"
            continue
        if action.kind == "copy_right_to_left":
            try:
                if action.row is None:
                    operation_message = "Ошибка копирования: отсутствует выбранный файл"
                    log_error = log_operation_event(operation_message, error=True)
                    if log_error is not None:
                        operation_message = f"{operation_message} | {log_error}"
                    continue
                source, target = copy_directory_row(left_dir, right_dir, action.row, RIGHT)
            except (OSError, ValueError) as exc:
                operation_message = f"Ошибка копирования {action.row.path}: {exc}"
                log_error = log_operation_event(operation_message, error=True)
            else:
                operation_message = f"Скопировано {source} в {target}"
                log_error = log_operation_event(operation_message)
            if log_error is not None:
                operation_message = f"{operation_message} | {log_error}"
            continue

        if action.row is None:
            operation_message = "Ошибка открытия: отсутствует выбранный файл"
            log_error = log_operation_event(operation_message, error=True)
            if log_error is not None:
                operation_message = f"{operation_message} | {log_error}"
            continue
        run_directory_file_compare(left_dir, right_dir, action.row, encoding, palette)


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse command-line arguments.

    RU: Разбирает аргументы командной строки.

    Args:
        argv: Command-line arguments without the executable name.

    Returns:
        argparse namespace with paths, encoding, filters, config, and Git options.
    """

    parser = argparse.ArgumentParser(
        description="Двухпанельное сравнение и построчная синхронизация файлов."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        metavar="PATH",
        help="два файла, два каталога, один файл с --git-ref или пусто для Git directory mode",
    )
    parser.add_argument(
        "--encoding",
        default="utf-8",
        help="кодировка файлов, по умолчанию utf-8",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="YAML-файл с настройками цветов и сравнения каталогов",
    )
    parser.add_argument(
        "--include",
        metavar="GLOBS",
        help=(
            "в режиме сравнения каталогов сравнивать только файлы по glob-списку, "
            "например '*.yaml,*.conf'"
        ),
    )
    parser.add_argument(
        "--exclude",
        metavar="GLOBS",
        help=(
            "в режиме сравнения каталогов исключить файлы/каталоги по glob-списку, "
            "например '.git,__pycache__,*.pyc'"
        ),
    )
    parser.add_argument(
        "--directory-view",
        choices=("list", "tree"),
        default="list",
        help=(
            "интерфейс сравнения каталогов и веток: list - плоский список, "
            "tree - двухпанельное дерево"
        ),
    )
    parser.add_argument(
        "--git-ref",
        metavar="REF",
        help=(
            "сравнить файл или рабочее дерево с версией из Git ref без checkout"
        ),
    )
    parser.add_argument(
        "--git-branches",
        nargs=2,
        metavar=("LEFT_REF", "RIGHT_REF"),
        help="сравнить два Git ref как каталоги без checkout",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__VERSION__}",
    )

    args = parser.parse_args(argv)
    if args.git_ref is not None and args.git_branches is not None:
        parser.error("--git-ref и --git-branches нельзя использовать вместе")
    if args.git_branches is not None and args.paths:
        parser.error("с --git-branches не нужно указывать файлы")
    if args.git_ref is None and args.git_branches is None and len(args.paths) != 2:
        parser.error(
            "без Git-режима нужно указать два файла или два каталога: LEFT RIGHT"
        )
    if args.git_ref is not None and len(args.paths) > 1:
        parser.error("с --git-ref нужно указать один рабочий файл или ни одного")
    return args


def main(argv: Optional[list[str]] = None) -> int:
    """Validate inputs, load configuration, and run the TUI.

    RU: Проверяет входные данные, загружает конфигурацию и запускает TUI.

    Args:
        argv: Optional argument list for tests; defaults to sys.argv[1:].

    Returns:
        Process exit code.
    """

    args = parse_args(sys.argv[1:] if argv is None else argv)

    input_paths = args.paths
    for path in input_paths:
        if not path.exists():
            print(f"Файл не найден: {path}", file=sys.stderr)
            return 2

    if args.git_ref is not None and args.paths and not args.paths[0].is_file():
        print(f"Не является обычным файлом: {args.paths[0]}", file=sys.stderr)
        return 2

    if args.config is not None and not args.config.is_file():
        print(f"Файл конфигурации не найден: {args.config}", file=sys.stderr)
        return 2

    try:
        app_config = load_app_config(args.config)
        palette = app_config.palette
        directory_filters = merge_directory_filters(
            app_config.directory,
            args.include,
            args.exclude,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Ошибка чтения конфигурации: {exc}", file=sys.stderr)
        return 2

    try:
        if args.git_branches is not None:
            run_ref_pair_directory_mode(
                args.git_branches[0],
                args.git_branches[1],
                args.encoding,
                palette,
                args.directory_view,
            )
        elif args.git_ref is None:
            if args.paths[0].is_file() and args.paths[1].is_file():
                MergeApp(args.paths[0], args.paths[1], args.encoding, palette).run()
            elif args.paths[0].is_dir() and args.paths[1].is_dir():
                run_plain_directory_mode(
                    args.paths[0],
                    args.paths[1],
                    args.encoding,
                    palette,
                    directory_filters,
                    args.directory_view,
                )
            else:
                print(
                    "Оба аргумента должны быть файлами или оба каталогами",
                    file=sys.stderr,
                )
                return 2
        elif not args.paths:
            run_worktree_ref_directory_mode(
                args.git_ref,
                args.encoding,
                palette,
                args.directory_view,
            )
        else:
            right_lines, right_title = read_git_ref_lines(
                args.git_ref,
                args.paths[0],
                args.encoding,
            )
            MergeApp(
                args.paths[0],
                Path(right_title),
                args.encoding,
                palette,
                right_lines=right_lines,
                right_title=right_title,
                right_read_only=True,
                initial_status=(
                    f"Git ref {args.git_ref} открыт справа только для чтения"
                ),
            ).run()
    except (GitRefError, ValueError) as exc:
        print(f"Ошибка Git ref: {exc}", file=sys.stderr)
        return 2
    except UnicodeError as exc:
        print(f"Ошибка чтения файла: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Ошибка чтения файла: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
