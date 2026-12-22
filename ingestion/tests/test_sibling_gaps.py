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


def test_bank_holiday_matches_source_but_lost_day_does_not():
    assert not sg.is_gap(14, 14)
    assert sg.is_gap(1, 100)
    assert sg.is_gap(0, 100)
