"""Tiny YAML reader fallback for this repo's channel.yaml files.

PyYAML is preferred when installed. This module intentionally supports only
the small YAML subset used by templates/channel.yaml: nested mappings, lists
of scalar values, quoted strings, null, booleans, ints, and floats.
"""
from __future__ import annotations

from typing import Any


def safe_load(text: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any] | list[Any]]] = [(-1, root)]
    pending_key: dict[int, tuple[dict[str, Any], str]] = {}

    for raw_line in text.splitlines():
        line = _strip_comment(raw_line).rstrip()
        if not line.strip():
            continue

        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        while stack and indent <= stack[-1][0]:
            stack.pop()

        if stripped.startswith("- "):
            parent = _ensure_list_parent(stack, pending_key, indent)
            parent.append(_parse_scalar(stripped[2:].strip()))
            continue

        key, sep, value = stripped.partition(":")
        if not sep:
            raise ValueError(f"Unsupported YAML line: {raw_line!r}")
        key = str(_parse_scalar(key.strip()))
        parent = stack[-1][1]
        if not isinstance(parent, dict):
            raise ValueError(f"Cannot assign mapping key under list: {raw_line!r}")

        value = value.strip()
        if value:
            parent[key] = _parse_scalar(value)
            pending_key.pop(indent, None)
        else:
            child: dict[str, Any] = {}
            parent[key] = child
            pending_key[indent + 2] = (parent, key)
            stack.append((indent, child))

    return root


def _ensure_list_parent(
    stack: list[tuple[int, dict[str, Any] | list[Any]]],
    pending_key: dict[int, tuple[dict[str, Any], str]],
    indent: int,
) -> list[Any]:
    parent = stack[-1][1]
    if isinstance(parent, list):
        return parent
    if indent in pending_key:
        mapping, key = pending_key[indent]
        existing = mapping.get(key)
        if not isinstance(existing, list):
            existing = []
            mapping[key] = existing
        if stack[-1][1] is not existing:
            stack.append((indent - 1, existing))
        return existing
    raise ValueError("List item has no pending parent key")


def _strip_comment(line: str) -> str:
    quote: str | None = None
    escaped = False
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch in {"'", '"'}:
            quote = None if quote == ch else (ch if quote is None else quote)
            continue
        if ch == "#" and quote is None:
            return line[:i]
    return line


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if not value:
        return ""
    if (value[0], value[-1]) in {('"', '"'), ("'", "'")}:
        return value[1:-1]
    low = value.lower()
    if low in {"null", "none", "~"}:
        return None
    if low == "true":
        return True
    if low == "false":
        return False
    try:
        if any(ch in value for ch in ".eE"):
            return float(value)
        return int(value)
    except ValueError:
        return value
