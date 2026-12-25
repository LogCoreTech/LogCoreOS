"""Source guards for layout bugs that only show in a browser.

The frontend has no unit-test runner, so these read the JSX and fail if a
known overflow bug comes back (found in the 2026-12-25 polish pass).
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"


def test_today_two_column_grid_cannot_be_stretched_by_a_wide_child():
    # `1.2fr_1fr` columns have an automatic minimum (their content's width), so
    # one wide child pushed the Baby card 500 px past a 1280 px screen. Wide
    # screens need minmax(0, ...) columns.
    src = (FRONTEND / "module_packages/daily/frontend/TodayHome.jsx").read_text()
    assert "grid-cols-[1.2fr_1fr]" not in src
    assert "min-[900px]:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]" in src
