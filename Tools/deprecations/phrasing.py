"""Turn structured conditions into a phrase, for the docs and for linters.

The TOML holds no prose, so the wording lives here and both consumers use it:
the generated reStructuredText, and any tool that wants to tell a user *when*
the deprecation bites.  ``markup="plain"`` drops the docs roles for tools whose
output is not reStructuredText.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from schema import Condition  # noqa: E402

IMPLEMENTATION_NAME = {"c": "the C implementation", "python": "the pure Python implementation"}


def _literal(text: str, markup: str) -> str:
    return f"``{text}``" if markup == "rst" else f"'{text}'"


def _emphasis(text: str, markup: str) -> str:
    return f"*{text}*" if markup == "rst" else text


def _qualified(condition: Condition, markup: str) -> str:
    parts = (condition.module, condition.name)
    dotted = ".".join(part for part in parts if part)
    return f":attr:`~{dotted}`" if markup == "rst" else dotted


def _joined(items: list[str], conjunction: str = "or") -> str:
    if len(items) == 1:
        return items[0]
    return f"{', '.join(items[:-1])} {conjunction} {items[-1]}"


def condition_phrase(condition: Condition, markup: str = "rst") -> str:
    """Say when this one clause holds."""
    match condition.kind:
        case "attribute_set":
            return f"while {_qualified(condition, markup)} is set"
        case "attribute_unset":
            return f"while {_qualified(condition, markup)} is not set"
        case "value_contains":
            tokens = _joined([_literal(t, markup) for t in condition.token])
            return f"when {_emphasis(condition.arg, markup)} contains {tokens}"
        case "value_lacks":
            tokens = _joined([_literal(t, markup) for t in condition.token])
            return f"when {_emphasis(condition.arg, markup)} contains no {tokens}"
        case "value_matches":
            pattern = _literal(condition.pattern, markup)
            return f"when {_emphasis(condition.arg, markup)} matches {pattern}"
        case "value_unmatched":
            pattern = _literal(condition.pattern, markup)
            return f"when {_emphasis(condition.arg, markup)} does not match {pattern}"
        case "platform":
            if not condition.platform:
                return f"on platforms other than {_joined(condition.exclude, 'and')}"
            phrase = f"on {_joined(condition.platform, 'and')}"
            if condition.exclude:
                phrase += f", other than {_joined(condition.exclude, 'and')}"
            return phrase
        case "implementation":
            return f"in {IMPLEMENTATION_NAME[condition.implementation]}"
        case "object_state":
            return f"on an object that is already {condition.state}"
    raise AssertionError(f"unhandled condition kind {condition.kind!r}")


def conditions_phrase(conditions: list[Condition], markup: str = "rst") -> str:
    """Say when every clause holds at once.

    Clauses inspecting the same argument are merged, so that a value that must
    be present and one that must be absent read as a single "contains X but no
    Y" rather than as two sentences about the same argument.
    """
    value_kinds = {"value_contains", "value_lacks"}
    args = [c.arg for c in conditions if c.kind in value_kinds]
    phrases, done = [], set()
    for condition in conditions:
        if condition.kind not in value_kinds:
            phrases.append(condition_phrase(condition, markup))
            continue
        if condition.arg in done:
            continue
        done.add(condition.arg)
        if args.count(condition.arg) == 1:
            phrases.append(condition_phrase(condition, markup))
            continue
        same = [c for c in conditions if c.arg == condition.arg and c.kind in value_kinds]
        clauses = []
        for clause in same:
            tokens = _joined([_literal(t, markup) for t in clause.token])
            clauses.append(tokens if clause.kind == "value_contains" else f"no {tokens}")
        joined = " but ".join(clauses)
        phrases.append(f"when {_emphasis(condition.arg, markup)} contains {joined}")
    return " and ".join(phrases)
