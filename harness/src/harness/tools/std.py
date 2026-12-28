"""Standard tools — calc, bash, read_file_viewport, edit_lines (Ch 4, Ch 13).

Ch 4 ships calc and bash; Ch 13 replaces the whole-file `read_file` /
`write_file` pair with a viewport reader and a line-range editor.
`STANDARD_TOOLS` is the curated list the harness exposes by default.
"""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

from .decorator import tool


# ----------------------------------------------------------------------
# calc — allowlist AST evaluator (Ch 4 revised).
# ----------------------------------------------------------------------


_CALC_ALLOWED_NODES: tuple[type[ast.AST], ...] = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    ast.operator,
    ast.unaryop,
    ast.Load,
)


@tool(side_effects={"read"})
def calc(expression: str) -> str:
    """Evaluate a Python arithmetic expression.

    Accepts: +, -, *, /, **, %, //, parentheses, integer and float literals.
    Does NOT allow function calls, imports, attribute access, subscripts,
    comprehensions, names, or anything else not explicitly listed here.
    Side effects: none. Safe to retry.
    """
    tree = ast.parse(expression, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _CALC_ALLOWED_NODES):
            raise ValueError(
                f"forbidden in expression: {type(node).__name__}"
            )
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
            raise ValueError("only numbers are allowed")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            # 9**9**9 would pin a CPU for hours; a literal exponent cannot.
            exponent = node.right
            if not (isinstance(exponent, ast.Constant)
                    and isinstance(exponent.value, (int, float))
                    and abs(exponent.value) <= 1000):
                raise ValueError("exponent must be a literal between 0 and 1000")
        if isinstance(node, ast.operator) and isinstance(node, (ast.LShift, ast.RShift)):
            raise ValueError("shift operators are not allowed")
    return str(
        eval(compile(tree, "<expr>", mode="eval"), {"__builtins__": {}}, {})
    )


# ----------------------------------------------------------------------
# bash — Ch 4 baseline + Ch 13 truncation envelope.
# ----------------------------------------------------------------------


BASH_OUTPUT_LIMIT = 4000  # characters
BASH_STDERR_LIMIT = BASH_OUTPUT_LIMIT // 2
BASH_TIMEOUT_CAP = 300  # seconds


@tool(side_effects={"network", "mutate"})  # a shell can do anything
def bash(command: str, timeout_seconds: int = 30) -> str:
    """Run a shell command in the current working directory.

    command: a shell command line.
    timeout_seconds: hard time limit; default 30, capped at 300.

    Side effects: MAY read/write files, MAY make network calls — depends
    on the command. Caller is responsible for the blast radius. Chapter
    14's sandbox narrows this; until then, treat with caution.

    Returns combined stdout+stderr with the exit code appended. Output is
    truncated at 4000 chars (stdout) / 2000 chars (stderr). If truncated,
    the message names the cutoff and suggests using head/tail/grep or
    saving to a file and reading it back with read_file_viewport.
    """
    timeout = min(max(1, int(timeout_seconds)), BASH_TIMEOUT_CAP)
    result = subprocess.run(
        command,
        shell=True,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    out = result.stdout or ""
    err = result.stderr or ""

    out_truncated = len(out) > BASH_OUTPUT_LIMIT
    err_truncated = len(err) > BASH_STDERR_LIMIT
    if out_truncated:
        out = out[:BASH_OUTPUT_LIMIT] + f"\n...[truncated at {BASH_OUTPUT_LIMIT} chars]"
    if err_truncated:
        err = err[:BASH_STDERR_LIMIT] + f"\n...[truncated at {BASH_STDERR_LIMIT} chars]"

    note = ""
    if out_truncated or err_truncated:
        note = (
            "\n[note: output was truncated. For large output, pipe through "
            "`head`, `tail`, `grep`, or save to a file and use "
            "read_file_viewport.]"
        )

    return (
        f"exit={result.returncode}\n"
        f"---stdout---\n{out}\n"
        f"---stderr---\n{err}"
        + note
    )


# ----------------------------------------------------------------------
# read_file_viewport — Ch 13.
# ----------------------------------------------------------------------


VIEWPORT_DEFAULT = 100
VIEWPORT_MAX = 500


@tool(side_effects={"read", "filesystem"})
def read_file_viewport(
    path: str,
    offset: int = 0,
    limit: int = VIEWPORT_DEFAULT,
) -> str:
    """Read a slice of a text file, like `less` or `head -n ... | tail -n ...`.

    path: filesystem path.
    offset: zero-based line number to start reading from. Default 0.
    limit: max lines to return. Default 100, max 500.

    Returns a rendered viewport with line numbers. The footer line
    describes what's visible and what's NOT so you can call this tool
    again with a different offset to keep reading.

    Side effects: reads the filesystem.

    Use this in preference to reading whole files. For files under 50
    lines, the whole file fits in one call.
    """
    limit = min(max(1, int(limit)), VIEWPORT_MAX)
    offset = max(0, int(offset))

    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"file does not exist: {path}")
    if not p.is_file():
        raise IsADirectoryError(f"not a regular file: {path}")

    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    total = len(lines)
    start = min(offset, total)
    end = min(total, start + limit)
    visible = lines[start:end]

    width = max(1, len(str(total)))
    numbered = [
        f"{i + 1:>{width}}  {line}"
        for i, line in enumerate(visible, start=start)
    ]
    body = "\n".join(numbered)

    parts = [f"file {path}; lines {start + 1}-{end} of {total}"]
    if end < total:
        parts.append(f"MORE below — call with offset={end}")
    else:
        parts.append("end of file")
    if start > 0:
        parts.append("MORE above — call with offset=0")
    footer = "\n[" + "; ".join(parts) + "]"

    return body + footer


# ----------------------------------------------------------------------
# edit_lines — Ch 13.
# ----------------------------------------------------------------------


@tool(side_effects={"write", "filesystem"})
def edit_lines(
    path: str,
    start_line: int,
    end_line: int,
    replacement: str,
) -> str:
    """Replace a line range in a file with new content.

    path: filesystem path (file must exist).
    start_line: one-based starting line (inclusive).
    end_line: one-based ending line (inclusive).
    replacement: text to insert in place of the removed lines. Empty string
                 deletes the range without replacement. Include trailing
                 newlines if you want blank lines.

    Returns a confirmation with the diff summary and the lines around the
    edit (for verification).

    Side effects: writes the file. Preserves content outside the range.

    To INSERT new lines at position N without removing: use start_line=N,
    end_line=N-1 and replacement=your_new_content.
    To APPEND: use start_line=last+1, end_line=last.
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"file does not exist: {path}")

    original = p.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    total = len(lines)

    if start_line < 1 or start_line > total + 1:
        raise ValueError(
            f"start_line {start_line} out of range (1..{total + 1})"
        )
    if end_line < start_line - 1 or end_line > total:
        raise ValueError(
            f"end_line {end_line} out of range ({start_line - 1}..{total})"
        )

    # Appending to a file with no final newline must not glue two lines together.
    if start_line == total + 1 and lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"

    s = start_line - 1
    e = end_line  # slice end is exclusive of end_line — works for deletes too

    replacement_lines = replacement.splitlines(keepends=True)
    if replacement and not replacement.endswith("\n"):
        # Preserve the newline boundary with the following line.
        if e < total:
            replacement_lines[-1] = replacement_lines[-1] + "\n"

    new_lines = lines[:s] + replacement_lines + lines[e:]
    p.write_text("".join(new_lines), encoding="utf-8")

    removed = end_line - start_line + 1 if end_line >= start_line else 0
    added = len(replacement_lines)

    context_start = max(0, s - 2)
    context_end = min(len(new_lines), s + len(replacement_lines) + 2)
    preview = "".join(
        f"{i + 1:>5}  {new_lines[i]}" for i in range(context_start, context_end)
    )
    return (
        f"edited {path}: removed {removed} lines, "
        f"added {added} lines at {start_line}..{end_line}\n"
        f"context:\n{preview}"
    )


# ----------------------------------------------------------------------
# The curated standard toolset.
# ----------------------------------------------------------------------


STANDARD_TOOLS = [calc, bash, read_file_viewport, edit_lines]
