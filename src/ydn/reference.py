"""Reference lists the rules depend on (general-education approvals, lab courses, remedial math, aliases).

The data is not in the code. Its source of truth is rules/lists.yaml; the pipeline loads it into Postgres
(rules.rule_list, rules.rule_list_item) and every runtime gets it through configure():
  - the API reads the Postgres tables at start-up
  - the static site reads it from data/rules.json (exported from the same file)
  - tests and the CLI read the YAML directly (load_default)
"""
from __future__ import annotations

from pathlib import Path

_LISTS: dict[str, dict] = {}
DEFAULT_FILE = Path(__file__).resolve().parents[2] / "rules" / "lists.yaml"


def configure(lists: dict) -> None:
    """lists: {name: {"kind": set|mapping|multimap, "items": ...}} (rules/lists.yaml's 'lists' section)."""
    _LISTS.clear()
    for name, spec in lists.items():
        kind, items = spec.get("kind", "set"), spec.get("items", [])
        if kind == "set":
            _LISTS[name] = {"kind": kind, "items": set(items)}
        elif kind == "mapping":
            _LISTS[name] = {"kind": kind, "items": dict(items)}
        elif kind == "multimap":
            _LISTS[name] = {"kind": kind, "items": {k: set(v) for k, v in items.items()}}
        else:
            raise ValueError(f"list {name}: unknown kind {kind!r}")


def from_rows(rows) -> dict:
    """Rebuild the lists section from database rows (list_name, kind, item_key, item_value)."""
    out: dict[str, dict] = {}
    for name, kind, key, value in rows:
        spec = out.setdefault(name, {"kind": kind, "items": [] if kind == "set" else {}})
        if kind == "set":
            spec["items"].append(key)
        elif kind == "mapping":
            spec["items"][key] = value
        else:
            spec["items"].setdefault(key, []).append(value)
    return out


def to_rows(lists: dict):
    """The lists section as rows for rules.rule_list_item: (list_name, item_key, item_value)."""
    for name, spec in lists.items():
        kind, items = spec.get("kind", "set"), spec.get("items", [])
        if kind == "set":
            yield from ((name, str(v), None) for v in items)
        elif kind == "mapping":
            yield from ((name, str(k), str(v)) for k, v in items.items())
        else:
            yield from ((name, str(k), str(v)) for k, vs in items.items() for v in vs)


def load_default(path: Path | None = None) -> dict:
    import yaml
    data = yaml.safe_load(Path(path or DEFAULT_FILE).read_text())["lists"]
    configure(data)
    return data


def _get(name: str, kind: str):
    if not _LISTS:
        load_default()
    spec = _LISTS.get(name)
    if spec is None:
        raise KeyError(f"reference list {name!r} is not loaded")
    if spec["kind"] != kind:
        raise TypeError(f"reference list {name!r} is a {spec['kind']}, not a {kind}")
    return spec["items"]


def as_set(name: str) -> set:
    return _get(name, "set")


def as_map(name: str) -> dict:
    return _get(name, "mapping")


def as_multimap(name: str) -> dict:
    return _get(name, "multimap")
