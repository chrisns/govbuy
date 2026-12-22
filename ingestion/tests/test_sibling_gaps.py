from datetime import date, timedelta
from govbuy_ingest import sibling_gaps as sg

START, END = date(2026, 6, 1), date(2026, 6, 29)
FULL = {START + timedelta(days=i): (300 if (START + timedelta(days=i)).weekday() < 5 else 3) for i in range(28)}


def test_full_corpus_has_no_suspects():
    assert sg.suspect_days(FULL, START, END) == []


def test_lost_weekday_is_suspect():
    assert sg.suspect_days(FULL | {date(2026, 6, 10): 0}, START, END) == [date(2026, 6, 10)]


def test_long_hole_with_stragglers_is_suspect():
    start = date(2025, 1, 1)
    counts = {}
    for i in range(500):
        d = start + timedelta(days=i)
        hole = date(2025, 3, 19) <= d < date(2026, 1, 1)
        counts[d] = 0 if d.weekday() > 4 else (2 if hole else 300)
    found = sg.suspect_days(counts, start, start + timedelta(days=500))
    assert min(found) == date(2025, 3, 19) and max(found) == date(2025, 12, 31)
    assert len(found) == sum(1 for d in counts if d.weekday() < 5 and counts[d] == 2)


def test_gap_means_most_of_the_day_is_absent():
    day = {f"ocds-{i}" for i in range(34)}
    assert not sg.is_gap(day, held=lambda o: 34)
    assert sg.is_gap(day, held=lambda o: 3)


def test_near_empty_day_is_never_a_gap():
    assert not sg.is_gap({"ocds-1"}, held=lambda o: 0)
