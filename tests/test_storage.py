import pytest

from app import storage


@pytest.fixture()
def db(tmp_path):
    path = str(tmp_path / "test.db")
    storage.init_db(path)
    return path


def test_watchlist_add_list_remove(db):
    assert storage.list_watchlist(1, db) == []
    assert storage.add_to_watchlist(1, "BTCUSDT", db) is True
    assert storage.add_to_watchlist(1, "ETHUSDT", db) is True
    assert storage.add_to_watchlist(1, "BTCUSDT", db) is False  # duplicate
    assert storage.list_watchlist(1, db) == ["BTCUSDT", "ETHUSDT"]
    assert storage.list_watchlist(2, db) == []  # per-user isolation
    assert storage.remove_from_watchlist(1, "BTCUSDT", db) is True
    assert storage.remove_from_watchlist(1, "BTCUSDT", db) is False
    assert storage.list_watchlist(1, db) == ["ETHUSDT"]


def test_alert_create_list_delete(db):
    alert = storage.create_alert(1, 100, "BTCUSDT", 100000.0, "above", db)
    assert alert.id >= 1
    storage.create_alert(1, 100, "ETHUSDT", 2000.0, "below", db)
    storage.create_alert(2, 200, "SOLUSDT", 300.0, "above", db)

    mine = storage.list_alerts(1, db)
    assert [a.symbol for a in mine] == ["BTCUSDT", "ETHUSDT"]
    assert len(storage.list_all_alerts(db)) == 3

    assert storage.delete_alert(2, alert.id, db) is False  # not the owner
    assert storage.delete_alert(1, alert.id, db) is True
    assert [a.symbol for a in storage.list_alerts(1, db)] == ["ETHUSDT"]


def test_infer_direction():
    assert storage.infer_direction(90000.0, 100000.0) == "above"
    assert storage.infer_direction(90000.0, 80000.0) == "below"
    assert storage.infer_direction(90000.0, 90000.0) == "above"


def test_alert_triggered_and_selection(db):
    above = storage.create_alert(1, 100, "BTCUSDT", 100000.0, "above", db)
    below = storage.create_alert(1, 100, "ETHUSDT", 2000.0, "below", db)
    other = storage.create_alert(1, 100, "SOLUSDT", 300.0, "above", db)

    assert storage.alert_triggered(above, 100000.0) is True
    assert storage.alert_triggered(above, 99999.0) is False
    assert storage.alert_triggered(below, 2000.0) is True
    assert storage.alert_triggered(below, 2001.0) is False

    prices = {"BTCUSDT": 101000.0, "ETHUSDT": 2500.0}  # SOL missing
    triggered = storage.select_triggered([above, below, other], prices)
    assert triggered == [above]


def test_history_logging_and_limit(db):
    assert storage.list_history(1, 10, db) == []
    for i in range(12):
        storage.log_signal(1, "BTCUSDT", "صعودی", 4, 90000.0 + i, db)
    storage.log_signal(2, "ETHUSDT", "نزولی", -4, 3000.0, db)

    entries = storage.list_history(1, 10, db)
    assert len(entries) == 10
    assert entries[0].price == 90011.0  # newest first
    assert entries[0].bias == "صعودی"
    assert entries[0].score == 4
    assert [e.symbol for e in storage.list_history(2, 10, db)] == ["ETHUSDT"]
