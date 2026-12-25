"""Baby growth against the WHO Child Growth Standards (birth to 2 years).

The public WHO LMS tables (weight-, length- and head-circumference-for-age,
boys and girls, one row per day 0..730) are bundled in ../data/who_lms.json,
so nothing is fetched at runtime. A percentile is computed from L, M and S:
z = ((x/M)^L - 1) / (L*S), then the normal curve. Plain facts only: it says
where a measurement sits on the chart, never what to do about it."""

import json
import math
from datetime import date
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "who_lms.json"
METRICS = ("weight_kg", "length_cm", "head_cm")
LINES = (3, 15, 50, 85, 97)  # the percentile lines drawn on the chart
SOURCE = "WHO Child Growth Standards (who.int/tools/child-growth-standards), birth to 2 years"
OZ_KG = 0.45359237 / 16
IN_CM = 2.54


@lru_cache(maxsize=1)
def _lms() -> dict:
    return json.loads(DATA.read_text())


def sex_key(sex: str | None) -> str | None:
    s = (sex or "").strip().lower()
    return {"boy": "boys", "boys": "boys", "male": "boys", "m": "boys",
            "girl": "girls", "girls": "girls", "female": "girls", "f": "girls"}.get(s)


def _row(metric: str, sex: str, day: int) -> list[float]:
    t = _lms()[metric][sex]
    return t[max(0, min(day, len(t) - 1))]


def z_score(metric: str, sex: str, day: int, value: float) -> float:
    l, m, s = _row(metric, sex, day)
    if l == 0:
        return math.log(value / m) / s
    return ((value / m) ** l - 1) / (l * s)


def percentile(metric: str, sex: str, day: int, value: float) -> float:
    z = z_score(metric, sex, day, value)
    return round(50 * (1 + math.erf(z / math.sqrt(2))), 1)


def value_at(metric: str, sex: str, day: int, pct: float) -> float:
    """The measurement on the pct-th percentile line at that age (inverse)."""
    from statistics import NormalDist

    z = NormalDist().inv_cdf(pct / 100)
    l, m, s = _row(metric, sex, day)
    return m * math.exp(s * z) if l == 0 else m * (1 + l * s * z) ** (1 / l)


def curves(metric: str, sex: str, step: int = 14) -> dict:
    days = list(range(0, 731, step))
    if days[-1] != 730:
        days.append(730)
    return {str(p): [[d, round(value_at(metric, sex, d, p), 2)] for d in days] for p in LINES}


def age_days(birth: str, on: str) -> int:
    return (date.fromisoformat(on) - date.fromisoformat(birth)).days


def band(p: float) -> str:
    """Plain words for where it sits; a fact, not a verdict."""
    if p < 3:
        return "below the 3rd percentile line"
    if p > 97:
        return "above the 97th percentile line"
    return "between the 3rd and 97th percentile lines"


def to_metrics(weight_oz=None, length_in=None, head_in=None) -> dict:
    out = {}
    if weight_oz is not None:
        out["weight_kg"] = round(float(weight_oz) * OZ_KG, 3)
    if length_in is not None:
        out["length_cm"] = round(float(length_in) * IN_CM, 1)
    if head_in is not None:
        out["head_cm"] = round(float(head_in) * IN_CM, 1)
    return out


def annotate(point: dict, birth: str | None, sex: str | None) -> dict:
    """Add age in days and a percentile per metric (needs birth date and sex)."""
    key = sex_key(sex)
    out = dict(point)
    if not birth:
        return out
    day = age_days(birth, point["on"])
    out["age_days"] = day
    if key and 0 <= day <= 730:
        for m in METRICS:
            if point.get(m) is not None:
                out[m + "_pct"] = percentile(m, key, day, point[m])
    return out
