"""Schema for ``Misc/deprecations.toml``, the source of truth for deprecations.

The TOML file is authored by hand as part of making a deprecation; everything
else (the ``Doc/deprecations/*.rst`` pages, the published JSON consumed by
linters) is generated from it.

Derived from the schema drafted in
https://discuss.python.org/t/machine-readable-specification-for-deprecated-and-removed-apis-of-cpython/92039
and from the dataclasses prototyped in
CAM-Gerlach/cpython@add-structured-deprecation-support.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any, Literal, get_args, get_origin, get_type_hints

SCHEMA_VERSION = "0.1"

#: Namespace the deprecated thing lives in.  ``none`` covers interpreter-wide
#: behaviour that is not attached to any named object.
Domain = Literal["py", "c", "envvar", "option", "none"]

#: What kind of thing is deprecated.  Parameters are *not* listed here; they
#: are expressed with the ``arg`` table, since one entry may target several.
ApiType = Literal[
    "module", "class", "exception", "function", "method", "classmethod",
    "staticmethod", "decorator", "attribute", "property", "constant",
    "enum", "enum_member", "macro", "type", "struct", "member", "variable",
    "other",
]

#: Where the removal stands.  Distinguishing these is what PEP 387 calls a
#: soft deprecation (``notplanned``) versus a hard one (``scheduled``).
RemovalState = Literal["removed", "scheduled", "notscheduled", "notplanned", "tbd"]

#: Why it is deprecated.  Drives the generated wording, and lets consumers
#: rank how urgent a fix is.
Reason = Literal[
    "correctness", "security", "safety", "usability", "obsolete",
    "efficiency", "alias", "defunct", "superseded", "other",
]

#: Which aspect of an argument is deprecated, rather than the argument itself.
#: ``combination`` means only the listed arguments together are deprecated.
#: ``extra`` covers arguments beyond the documented ones, as opposed to
#: ``any``, which covers passing anything at all to something that takes none.
ArgKind = Literal[
    "any", "extra", "keyword", "position", "optional", "default", "combination"
]

#: How narrow the deprecation is.  Consumers must not flag a whole object when
#: this says ``param`` or narrower -- see the concern raised in post 32.
Granularity = Literal["object", "param", "type", "value", "behavior"]

#: Which operation on the named object is deprecated, when the object itself
#: is not.  Enumerated rather than free text so a consumer can act on it.
Behavior = Literal[
    "instantiate", "call", "get", "set", "delete", "iterate", "subclass", "import",
    #: Operators, chaining one descriptor through another, and the protocols
    #: an object may support without them being part of its own API.
    "invert", "chain", "copy", "pickle", "nest", "truth",
]

#: What a deprecation can be conditional on.  Each kind fixes which operands
#: below are required, and negation is spelled by the kind rather than a flag.
ConditionKind = Literal[
    "attribute_set", "attribute_unset",
    "value_contains", "value_lacks",
    "value_matches", "value_unmatched",
    "platform", "implementation", "object_state",
]

#: Warning or exception raised today when the deprecated thing is used.
#: ``false`` means nothing is raised, which a test can also assert.
Raises = Literal[
    "DeprecationWarning", "PendingDeprecationWarning", "FutureWarning",
    "SyntaxWarning", "RuntimeWarning",
]


@dataclass(frozen=True, kw_only=True)
class Arg:
    """An argument, or set of arguments, of the deprecated object."""

    name: list[str] = field(default_factory=list)
    kind: ArgKind = "any"
    type: list[str] = field(default_factory=list)
    value: list[str] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class Version:
    """Lifecycle versions.

    ``deprecated`` is deliberately optional.  Requiring a precise version for
    every entry would put the burden of archaeology on whoever writes the
    entry, and a fair share of existing deprecations never recorded one at all.
    Consumers must therefore cope with it being absent rather than skipping the
    entry: a deprecation with no known version is still a deprecation.

    Open question for the thread: core developers may take the view that a
    version can always be established, in which case this becomes required and
    the existing entries need filling in before the file can be relied upon.
    """

    deprecated: str | None = None
    #: Version the warning started being raised, if later than ``deprecated``.
    warned: str | None = None
    removed: str | None = None
    state: RemovalState = "tbd"


@dataclass(frozen=True, kw_only=True)
class Replace:
    """What to use instead.  A list, since a replacement is often N:M."""

    name: list[str] = field(default_factory=list)
    #: Version the replacement became available.
    version: str | None = None
    #: True only when swapping the name is sufficient, so a fixer may autofix.
    dropin: bool = False
    thirdparty: bool = False


@dataclass(frozen=True, kw_only=True)
class Condition:
    """One clause narrowing when the deprecation applies.

    Every clause of an entry must hold, so a list of them is a conjunction.
    """

    kind: ConditionKind
    #: The other attribute, for attribute_set and attribute_unset.
    module: str | None = None
    name: str | None = None
    #: The argument whose value is inspected, for value_contains and value_lacks.
    arg: str | None = None
    #: Substrings looked for in that argument; any one of them matches.
    token: list[str] = field(default_factory=list)
    #: Regular expression the argument is tested against, when a substring
    #: will not do, such as an extension having to start with a dot.
    pattern: str | None = None
    #: Platforms the deprecation applies to, minus those excluded.
    platform: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    #: Which build, for implementation: "c" or "python".
    implementation: Literal["c", "python"] | None = None
    #: A slug naming the object state, for object_state.
    state: str | None = None


@dataclass(frozen=True, kw_only=True)
class Target:
    """One deprecated object, when a group of them share everything else."""

    module: str | None = None
    name: str | None = None


@dataclass(frozen=True, kw_only=True)
class Deprecation:
    """One deprecation, removal, or scheduled behaviour change."""

    id: str
    domain: Domain = "py"
    #: Shorthand for a group sharing one module, or a module-only entry.
    #: Every name is taken to exist in every module listed.
    module: list[str] = field(default_factory=list)
    name: list[str] = field(default_factory=list)
    #: For a group whose members do *not* share a name, such as the version
    #: attributes, which are spelled differently module by module.
    targets: list[Target] = field(default_factory=list)
    type: ApiType | None = None
    arg: Arg | None = None
    version: Version = field(default_factory=Version)
    reason: Reason = "other"
    granularity: Granularity = "object"
    #: Narrows the deprecation to particular operations on the named object.
    behavior: list[Behavior] = field(default_factory=list)
    #: Narrows it further to the circumstances in which it applies.
    condition: list[Condition] = field(default_factory=list)
    raises: Raises | None = None
    #: Doc reference or URL with migration detail.
    moreinfo: str | None = None
    replace: Replace | None = None
    #: Issue that introduced the deprecation, for the docs footnote.
    gh_issue: int | None = None

    def resolve(self) -> list[Target]:
        """Expand the shorthand into the flat list of deprecated objects."""
        if self.targets:
            return list(self.targets)
        if not self.name:
            return [Target(module=module) for module in self.module]
        if not self.module:
            return [Target(name=name) for name in self.name]
        return [
            Target(module=module, name=name)
            for module in self.module
            for name in self.name
        ]

    def qualified(self) -> list[str]:
        """Dotted paths of every deprecated object, as a linter would spell them."""
        return [
            ".".join(part for part in (target.module, target.name) if part)
            for target in self.resolve()
        ]


class SchemaError(Exception):
    """A ``deprecations.toml`` entry does not match this schema."""


def _coerce(annotation: Any, value: Any, where: str) -> Any:
    """Build *value* into *annotation*, accepting a bare str for a list[str]."""
    if is_dataclass(annotation):
        if not isinstance(value, dict):
            raise SchemaError(f"{where}: expected a table, got {value!r}")
        return _build(annotation, value, where)
    origin = get_origin(annotation)
    if origin is list:
        if isinstance(value, str):
            return [value]
        if not isinstance(value, list):
            raise SchemaError(f"{where}: expected a string or list, got {value!r}")
        (member,) = get_args(annotation)
        return [
            _coerce(member, item, f"{where}[{index}]")
            for index, item in enumerate(value)
        ]
    if origin is Literal:
        if value not in get_args(annotation):
            allowed = ", ".join(map(str, get_args(annotation)))
            raise SchemaError(f"{where}: {value!r} is not one of: {allowed}")
        return value
    # ``X | None``, where X is a Literal, a dataclass or a plain scalar.
    args = [a for a in get_args(annotation) if a is not type(None)]
    if args and value is not None:
        return _coerce(args[0], value, where)
    return value


def _build(cls: type, table: dict[str, Any], where: str) -> Any:
    # ``field.type`` is a string under ``from __future__ import annotations``,
    # so resolve the real types instead.
    hints = get_type_hints(cls)
    known = {f.name for f in fields(cls)}
    if unknown := set(table) - known:
        raise SchemaError(f"{where}: unknown key(s): {', '.join(sorted(unknown))}")
    kwargs = {
        key: _coerce(hints[key], value, f"{where}.{key}")
        for key, value in table.items()
    }
    return cls(**kwargs)


#: Operands each condition kind requires; every other operand must be absent.
CONDITION_OPERANDS: dict[str, tuple[str, ...]] = {
    "attribute_set": ("name",),
    "attribute_unset": ("name",),
    "value_contains": ("arg", "token"),
    "value_lacks": ("arg", "token"),
    "value_matches": ("arg", "pattern"),
    "value_unmatched": ("arg", "pattern"),
    "platform": (),
    "implementation": ("implementation",),
    "object_state": ("state",),
}

#: ``module`` and ``exclude`` refine a kind rather than defining it.
CONDITION_OPTIONAL = {"module", "exclude", "platform"}


def _check_condition(condition: Condition, where: str) -> None:
    # A platform clause may name the platforms it applies to, the ones it does
    # not, or both; "everywhere except Windows" needs only the exclusion.
    if condition.kind == "platform" and not (condition.platform or condition.exclude):
        raise SchemaError(f"{where}: platform needs platform or exclude")
    required = CONDITION_OPERANDS[condition.kind]
    for operand in required:
        if not getattr(condition, operand):
            raise SchemaError(f"{where}: {condition.kind} needs {operand}")
    allowed = set(required) | CONDITION_OPTIONAL | {"kind"}
    for operand in fields(condition):
        if operand.name not in allowed and getattr(condition, operand.name):
            raise SchemaError(
                f"{where}: {condition.kind} has no use for {operand.name}"
            )


def _check(entry: Deprecation) -> None:
    """Apply the rules that span more than one field."""
    where = f"deprecation {entry.id!r}"
    if entry.version.state in {"removed", "scheduled"} and not entry.version.removed:
        state = entry.version.state
        raise SchemaError(f"{where}: state is {state!r}, so version.removed is required")
    if entry.version.state in {"notplanned", "notscheduled"} and entry.version.removed:
        raise SchemaError(f"{where}: no removal version is possible in this state")
    if entry.granularity in {"param", "type", "value"} and entry.arg is None:
        raise SchemaError(f"{where}: granularity {entry.granularity!r} needs an arg table")
    if entry.granularity == "behavior" and not entry.behavior:
        raise SchemaError(f"{where}: granularity 'behavior' needs at least one behavior")
    if entry.behavior and entry.granularity != "behavior":
        raise SchemaError(f"{where}: behavior needs granularity 'behavior'")
    for number, condition in enumerate(entry.condition, start=1):
        _check_condition(condition, f"{where}: condition #{number}")
    if entry.arg is not None and entry.arg.value and not (entry.arg.name or entry.arg.type):
        raise SchemaError(f"{where}: arg.value needs an arg.name or an arg.type")
    if entry.targets and (entry.module or entry.name):
        raise SchemaError(f"{where}: targets replaces module and name, do not mix them")
    if entry.domain != "none":
        if not (entry.module or entry.name or entry.targets):
            raise SchemaError(f"{where}: needs a module or a name")
        # Command-line options and environment variables are their own kind of
        # thing; only objects in the py and c domains have an ApiType.
        if entry.type is None and entry.domain not in {"option", "envvar"}:
            raise SchemaError(f"{where}: needs a type")


def load(path: Path) -> list[Deprecation]:
    """Read and validate a ``deprecations.toml``."""
    with path.open("rb") as source:
        data = tomllib.load(source)
    if (found := data.get("_schema_version")) != SCHEMA_VERSION:
        raise SchemaError(f"{path}: schema version {found!r} is not {SCHEMA_VERSION!r}")
    entries = [
        _build(Deprecation, table, f"{path}: deprecation #{number}")
        for number, table in enumerate(data.get("deprecation", []), start=1)
    ]
    seen: set[str] = set()
    for entry in entries:
        if entry.id in seen:
            raise SchemaError(f"{path}: duplicate id {entry.id!r}")
        seen.add(entry.id)
        _check(entry)
    return entries


if __name__ == "__main__":
    import sys

    root = Path(__file__).resolve().parent.parent.parent
    loaded = load(root / "Misc" / "deprecations.toml")
    print(f"{len(loaded)} deprecations, all valid", file=sys.stderr)
