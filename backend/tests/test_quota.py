from app.worker.quota import DAILY_LIMIT, projected_units


def test_projected_units():
    assert projected_units(2, 30) == 2 * 48 * 101


def test_projected_units_rounds_up():
    assert projected_units(1, 1000) == 2 * 101


def test_daily_limit():
    assert DAILY_LIMIT == 10_000
