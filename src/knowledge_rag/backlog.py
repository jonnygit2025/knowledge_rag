"""Project backlog ("Problematiche e miglioramenti") stored as YAML in the repository.

The file travels with git, so the state of the work is the same on every computer and can be
read by people (UI page) and by agents (plain YAML). Keys are Italian on purpose: the file is
meant to be read and edited by hand.
"""

import os
import re
import tempfile
from datetime import date
from pathlib import Path

import yaml

TYPES = ("problema", "miglioramento", "step")
DIFFICULTIES = ("bassa", "media", "alta")
PRIORITIES = ("critica", "alta", "media", "bassa")
STATES = ("in corso", "aperto", "chiuso")
FIELDS = (
    "id",
    "titolo",
    "tipo",
    "stato",
    "priorita",
    "difficolta",
    "data_inizio",
    "data_chiusura",
    "descrizione",
    "note",
)
HEADER = (
    "# Problematiche e miglioramenti del progetto Knowledge RAG.\n"
    '# Modificabile dalla pagina "Problematiche e miglioramenti" (http://localhost:8501)\n'
    "# oppure a mano. Valori ammessi:\n"
    f"#   tipo: {' | '.join(TYPES)}\n"
    f"#   stato: {' | '.join(STATES)}\n"
    f"#   priorita: {' | '.join(PRIORITIES)}\n"
    f"#   difficolta: {' | '.join(DIFFICULTIES)}\n"
    "#   date: AAAA-MM-GG oppure vuoto\n\n"
)


class BacklogError(ValueError):
    pass


def _date(value, field, item_id):
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise BacklogError(f"{item_id}: {field} non è una data AAAA-MM-GG") from exc


def validate(item):
    """Normalized copy of one entry; raises BacklogError with a readable message."""
    item_id = str(item.get("id") or "").strip()
    if not re.fullmatch(r"[A-Z]+-\d{3,}", item_id):
        raise BacklogError(f"id non valido: {item_id!r} (formato B-001)")
    value = {"id": item_id}
    value["titolo"] = str(item.get("titolo") or "").strip()
    if not value["titolo"]:
        raise BacklogError(f"{item_id}: titolo mancante")
    for field, allowed in (
        ("tipo", TYPES),
        ("stato", STATES),
        ("priorita", PRIORITIES),
        ("difficolta", DIFFICULTIES),
    ):
        current = str(item.get(field) or "").strip().casefold()
        if current not in allowed:
            raise BacklogError(f"{item_id}: {field}={current!r}, ammessi: {', '.join(allowed)}")
        value[field] = current
    value["data_inizio"] = _date(item.get("data_inizio"), "data_inizio", item_id)
    value["data_chiusura"] = _date(item.get("data_chiusura"), "data_chiusura", item_id)
    if value["data_inizio"] and value["data_chiusura"]:
        if value["data_chiusura"] < value["data_inizio"]:
            raise BacklogError(f"{item_id}: data_chiusura precedente a data_inizio")
    value["descrizione"] = str(item.get("descrizione") or "").strip()
    value["note"] = str(item.get("note") or "").strip()
    return value


def load(path):
    path = Path(path)
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = data.get("voci") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise BacklogError("Il file deve contenere una lista 'voci'")
    items = [validate(entry) for entry in entries]
    ids = [i["id"] for i in items]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise BacklogError(f"id duplicati: {', '.join(duplicates)}")
    return items


class _Dumper(yaml.SafeDumper):
    pass


def _str(dumper, value):
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


def _day(dumper, value):
    return dumper.represent_scalar("tag:yaml.org,2002:timestamp", value.isoformat())


_Dumper.add_representer(str, _str)
_Dumper.add_representer(date, _day)


def dump(items):
    entries = [{field: item.get(field) for field in FIELDS} for item in items]
    body = yaml.dump(
        {"voci": entries}, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=100
    )
    return HEADER + body


def save(path, items):
    """Validate everything, then replace the file atomically."""
    items = [validate(item) for item in items]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(dump(items))
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def next_id(items, prefix="B"):
    numbers = [int(i["id"].split("-")[1]) for i in items if i["id"].startswith(prefix + "-")]
    return f"{prefix}-{max(numbers, default=0) + 1:03d}"


def apply_state(item, state, today=None):
    """Change state and keep the dates coherent: start when work begins, end when closed."""
    today = today or date.today()
    item = {**item, "stato": state}
    if state in ("in corso", "chiuso") and not item.get("data_inizio"):
        item["data_inizio"] = today
    if state == "chiuso" and not item.get("data_chiusura"):
        item["data_chiusura"] = today
    if state != "chiuso":
        item["data_chiusura"] = None
    return item


def sort_key(item):
    return (
        STATES.index(item["stato"]),
        PRIORITIES.index(item["priorita"]),
        item["id"],
    )


def counts(items):
    return {state: sum(1 for i in items if i["stato"] == state) for state in STATES}
