"""Export Misc/deprecations.toml as the JSON published for tooling.

The JSON is what linters and type checkers consume, so it carries the resolved
dotted paths rather than the authoring shorthand, and keeps the free-form
reStructuredText out of the way in a single field consumers may ignore.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phrasing import conditions_phrase  # noqa: E402
from schema import SCHEMA_VERSION, Deprecation, load  # noqa: E402


def as_entry(entry: Deprecation) -> dict:
    """One deprecation, with empty and defaulted fields dropped."""
    data = asdict(entry)
    data["targets"] = [
        {"module": target.module, "name": target.name} for target in entry.resolve()
    ]
    data["qualified"] = entry.qualified()
    # Generated, not authored: consumers show it rather than re-deriving it.
    if entry.condition:
        data["condition_text"] = conditions_phrase(entry.condition, markup="plain")
    data.pop("module")
    data.pop("name")
    return {key: value for key, value in data.items() if value not in (None, [], {})}


def export(entries: list[Deprecation]) -> dict:
    return {
        "_schema_version": SCHEMA_VERSION,
        "deprecations": [as_entry(entry) for entry in entries],
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent.parent
    json.dump(export(load(root / "Misc" / "deprecations.toml")), sys.stdout, indent=2)
    print()
