from datetime import date

from app.services.solunar import compute_solunar


def test_new_moon_on_solar_eclipse_day():
    # 2026-08-12 is a total solar eclipse — by definition a new moon.
    report = compute_solunar(date(2026, 8, 12), 36.9, -76.3, utc_offset_hours=-4)
    assert report.moon_illumination < 0.05
    assert report.moon_phase == "New Moon"
    assert report.day_rating == 5


def test_full_moon_on_lunar_eclipse_day():
    # 2026-03-03 is a total lunar eclipse — by definition a full moon.
    report = compute_solunar(date(2026, 3, 3), 36.9, -76.3, utc_offset_hours=-5)
    assert report.moon_illumination > 0.95
    assert report.moon_phase == "Full Moon"
    assert report.day_rating == 5


def test_quarter_moon_rates_low():
    # First quarter moon ~2026-08-19+7d... use a day ~7 days after the new moon.
    report = compute_solunar(date(2026, 8, 19), 36.9, -76.3, utc_offset_hours=-4)
    assert 0.2 < report.moon_illumination < 0.8
    assert report.day_rating <= 2


def test_periods_structure():
    report = compute_solunar(date(2026, 8, 12), 36.9, -76.3, utc_offset_hours=-4)
    majors = [p for p in report.periods if p.kind == "major"]
    minors = [p for p in report.periods if p.kind == "minor"]
    # The moon transits (upper or lower) at least once and typically twice a day;
    # rise/set each happen at most once.
    assert 1 <= len(majors) <= 3
    assert len(minors) <= 2
    for p in report.periods:
        assert len(p.start) == 5 and p.start[2] == ":"
        assert len(p.end) == 5 and p.end[2] == ":"
        assert p.trigger in ("moon overhead", "moon underfoot", "moonrise", "moonset")


def test_new_moon_transit_near_midday():
    # On a new moon the moon tracks the sun, so the overhead transit lands mid-day.
    report = compute_solunar(date(2026, 8, 12), 36.9, -76.3, utc_offset_hours=-4)
    overhead = next(p for p in report.periods if p.trigger == "moon overhead")
    start_hour = int(overhead.start[:2])
    assert 10 <= start_hour <= 15
