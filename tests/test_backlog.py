from datetime import date
from pathlib import Path

import pytest

from knowledge_rag import backlog

REPO_BACKLOG = Path(__file__).resolve().parents[1] / "docs/backlog.yaml"


def entry(**overrides):
    value = {
        "id": "B-001",
        "titolo": "Titolo",
        "tipo": "problema",
        "stato": "aperto",
        "priorita": "media",
        "difficolta": "bassa",
        "descrizione": "Cosa fare:\n1. primo passo\n2. secondo passo",
        "note": "",
    }
    return {**value, **overrides}


def test_repository_backlog_is_valid():
    items = backlog.load(REPO_BACKLOG)
    assert items, "docs/backlog.yaml should not be empty"
    assert all(i["descrizione"] for i in items)


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "docs/backlog.yaml"
    items = [
        entry(),
        entry(
            id="B-002",
            stato="chiuso",
            data_inizio=date(2026, 12, 1),
            data_chiusura=date(2026, 12, 4),
            note="Fatto",
        ),
    ]
    backlog.save(path, items)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Problematiche e miglioramenti")
    assert "descrizione: |-" in text
    assert "data_inizio: 2026-12-01" in text
    loaded = backlog.load(path)
    assert loaded == [backlog.validate(i) for i in items]
    assert loaded[0]["data_inizio"] is None


def test_missing_file_is_empty(tmp_path):
    assert backlog.load(tmp_path / "missing.yaml") == []


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"id": "1"}, "id non valido"),
        ({"titolo": " "}, "titolo mancante"),
        ({"stato": "finito"}, "stato="),
        ({"priorita": "urgente"}, "priorita="),
        ({"data_inizio": "ieri"}, "data_inizio"),
        (
            {"data_inizio": "2026-12-05", "data_chiusura": "2026-12-01"},
            "precedente",
        ),
    ],
)
def test_validate_rejects_bad_entries(overrides, message):
    with pytest.raises(backlog.BacklogError, match=message):
        backlog.validate(entry(**overrides))


def test_load_rejects_duplicates_and_bad_shape(tmp_path):
    path = tmp_path / "backlog.yaml"
    path.write_text(backlog.dump([entry(), entry()]), encoding="utf-8")
    with pytest.raises(backlog.BacklogError, match="duplicati"):
        backlog.load(path)
    path.write_text("voci: nessuna\n", encoding="utf-8")
    with pytest.raises(backlog.BacklogError, match="voci"):
        backlog.load(path)


def test_states_set_and_clear_dates():
    today = date(2026, 12, 9)
    started = backlog.apply_state(entry(), "in corso", today)
    assert started["data_inizio"] == today and started["data_chiusura"] is None
    closed = backlog.apply_state(started, "chiuso", date(2026, 12, 10))
    assert closed["data_inizio"] == today
    assert closed["data_chiusura"] == date(2026, 12, 10)
    reopened = backlog.apply_state(closed, "aperto", date(2026, 12, 11))
    assert reopened["data_inizio"] == today and reopened["data_chiusura"] is None


def test_next_id_sort_and_counts():
    items = [
        backlog.validate(entry(id="B-002", stato="chiuso", priorita="alta")),
        backlog.validate(entry(id="B-007", priorita="bassa")),
        backlog.validate(entry(id="B-003", stato="in corso")),
        backlog.validate(entry(id="B-004", priorita="critica")),
    ]
    assert backlog.next_id(items) == "B-008"
    assert backlog.next_id([]) == "B-001"
    ordered = [i["id"] for i in sorted(items, key=backlog.sort_key)]
    assert ordered == ["B-003", "B-004", "B-007", "B-002"]
    assert backlog.counts(items) == {"in corso": 1, "aperto": 2, "chiuso": 1}
