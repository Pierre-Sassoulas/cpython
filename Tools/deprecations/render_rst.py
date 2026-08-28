"""Generate a Doc/deprecations/pending-removal-in-*.rst page from the TOML."""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phrasing import conditions_phrase  # noqa: E402
from schema import Arg, Deprecation, load  # noqa: E402

#: Entries in the ``none`` domain are grouped under a heading of their own,
#: since they belong to no module.
NO_MODULE_HEADING = "The import system"


#: Domains that are not objects, and so get a role of their own.
DOMAIN_ROLE = {"option": "option", "envvar": "envvar"}


def subject(entry: Deprecation) -> str:
    """The thing being deprecated, as the docs would refer to it."""
    if entry.domain in DOMAIN_ROLE:
        role = DOMAIN_ROLE[entry.domain]
        return ", ".join(f":{role}:`!{name}`" for name in entry.name)
    role = {
        "module": "mod", "class": "class", "exception": "exc",
        "function": "func", "method": "meth", "classmethod": "meth",
        "staticmethod": "meth", "decorator": "deco", "attribute": "attr",
        "property": "attr", "constant": "const",
    }.get(entry.type or "", "obj")
    names = entry.name or entry.module
    qualified = [
        name if entry.type == "module" or not entry.module else f"{entry.module[0]}.{name}"
        for name in names
    ]
    return ", ".join(f":{role}:`!{name}`" for name in qualified)


def argument_phrase(arg: Arg, what: str) -> str:
    """Say what about the arguments of *what* is deprecated."""
    names = ", ".join(f"*{name}*" for name in arg.name)
    match arg.kind:
        case "keyword" if not names:
            phrase = f"Passing keyword arguments to {what}"
        case "keyword":
            phrase = f"Passing {names} to {what} as a keyword argument"
        case "position":
            phrase = f"Passing {names} to {what} as a positional argument"
        case "optional":
            phrase = f"Omitting {names} from {what}"
        case "default":
            phrase = f"Relying on the default value of {names} in {what}"
        case "extra":
            phrase = f"Passing arguments to {what} beyond the documented ones"
        case "combination":
            phrase = f"Passing {names} together to {what}"
        case _:
            phrase = f"Passing {names or 'any argument'} to {what}"
    if arg.value:
        values = ", ".join(f"``{value}``" for value in arg.value)
        if arg.kind == "optional":
            phrase += f", or passing {values},"
        else:
            phrase = f"Passing {values} as {names} to {what}"
    return phrase


def sentence(entry: Deprecation) -> str:
    """Build the deprecation sentence from the structured fields alone."""
    what = subject(entry)
    plural = len(entry.qualified()) > 1
    if entry.behavior:
        doing = " and ".join(BEHAVIOR_PHRASE[behavior] for behavior in entry.behavior)
        what = f"{doing} {what}"
        plural = False
    named_by_condition = {c.arg for c in entry.condition} & set(entry.arg.name if entry.arg else [])
    if entry.arg is not None and not named_by_condition:
        what = argument_phrase(entry.arg, what)
        plural = False
    if entry.condition:
        what = f"{what} {conditions_phrase(entry.condition)}"
    text = what
    if entry.version.deprecated:
        have = "have" if plural else "has"
        text += f" {have} been deprecated since Python {entry.version.deprecated}"
        if entry.version.warned:
            text += f" and warned about since Python {entry.version.warned}"
    else:
        text += " are deprecated" if plural else " is deprecated"
    if entry.version.state == "scheduled":
        due = "are" if plural else "is"
        text += f" and {due} due for removal in Python {entry.version.removed}"
    elif entry.version.state == "notplanned":
        text += ", with removal not planned"
    elif entry.version.state == "tbd":
        text += ", with no removal version decided yet"
    return text + "."


#: How each deprecated operation reads in a sentence.
BEHAVIOR_PHRASE = {
    "instantiate": "Instantiating",
    "call": "Calling",
    "get": "Reading",
    "set": "Setting",
    "delete": "Deleting",
    "iterate": "Iterating over",
    "subclass": "Subclassing",
    "import": "Importing",
    "invert": "Applying ``~`` to",
    "chain": "Chaining",
    "copy": "Copying",
    "pickle": "Pickling",
    "nest": "Nesting",
    "truth": "Testing the truth value of",
}


def body(entry: Deprecation) -> str:
    """The full bullet text, built from the structured fields alone."""
    parts = [sentence(entry)]
    if entry.replace is not None and entry.replace.name:
        names = " or ".join(f":obj:`!{name}`" for name in entry.replace.name)
        instead = f"Use {names} instead"
        if entry.replace.dropin:
            instead += ", which is a drop-in replacement"
        parts.append(instead + ".")
    if entry.moreinfo:
        parts.append(f"See {entry.moreinfo} for details.")
    if entry.gh_issue:
        parts.append(f"(:gh:`{entry.gh_issue}`)")
    return " ".join(parts)


#: The pages that are not keyed by a removal version.
UNVERSIONED = {"future": {"notscheduled", "tbd"}, "soft": {"notplanned"}}

TITLES = {
    "future": "Pending removal in future versions",
    "soft": "Soft deprecations",
}


def render(entries: list[Deprecation], version: str, domain: str = "py") -> str:
    """Render one page: a removal version, or "future" or "soft".

    The C API has pages of its own, so each page holds one domain or the other.
    """
    entries = [e for e in entries if (e.domain == "c") == (domain == "c")]
    if version in UNVERSIONED:
        due = [e for e in entries if e.version.state in UNVERSIONED[version]]
    else:
        due = [e for e in entries if e.version.removed == version]
    # An entry spanning several modules belongs under none of them, so it is
    # listed on its own rather than filed under whichever came first.
    groups: dict[str, list[Deprecation]] = {}
    ungrouped: list[Deprecation] = []
    for entry in due:
        modules = {target.module for target in entry.resolve()} - {None}
        if len(modules) == 1:
            groups.setdefault(modules.pop(), []).append(entry)
        else:
            ungrouped.append(entry)

    title = TITLES.get(version, f"Pending removal in Python {version}")
    # The C API pages are sections of a larger document, so they underline with
    # circumflexes rather than dashes.
    underline = "^" if domain == "c" else "-"
    lines = [title, underline * len(title), ""]
    for module in sorted(groups):
        lines.append(f"* :mod:`{module}`:")
        lines.append("")
        for entry in groups[module]:
            lines.extend(bullet(body(entry), indent="  "))
    for entry in ungrouped:
        lines.extend(bullet(body(entry), indent=""))
    return "\n".join(lines)


def bullet(text: str, indent: str) -> list[str]:
    """Wrap *text* as a reStructuredText list item at the docs' line length."""
    wrapped = textwrap.wrap(
        text,
        width=79,
        initial_indent=f"{indent}* ",
        subsequent_indent=f"{indent}  ",
        break_long_words=False,
        break_on_hyphens=False,
    )
    return [*wrapped, ""]


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent.parent
    domain = sys.argv[2] if len(sys.argv) > 2 else "py"
    print(render(load(root / "Misc" / "deprecations.toml"), sys.argv[1], domain))
