"""The CDC vaccine schedule for birth to 2 years as upcoming items.

Due dates are worked out from the birth date. Each dose has a window (from /
until, in months after birth); `due` is the start of the window. Source: CDC
"Child and Adolescent Immunization Schedule" (cdc.gov/vaccines/hcp/imz-schedules).
The pediatrician sets the real schedule; this is a plain list of what the CDC
schedule says and what has been marked done. Nothing here is advice."""

import calendar
from datetime import date

SOURCE = "CDC Child and Adolescent Immunization Schedule, birth through 23 months (cdc.gov/vaccines/hcp/imz-schedules)"

# (code, vaccine, dose label, from_months, until_months)
SCHEDULE = [
    ("hepb-1", "Hepatitis B", "dose 1 (birth)", 0, 0),
    ("hepb-2", "Hepatitis B", "dose 2", 1, 2),
    ("hepb-3", "Hepatitis B", "dose 3", 6, 18),
    ("rsv-1", "RSV antibody (nirsevimab; if the mother wasn't vaccinated)", "1 dose", 0, 8),
    ("rv-1", "Rotavirus", "dose 1", 2, 2),
    ("rv-2", "Rotavirus", "dose 2", 4, 4),
    ("rv-3", "Rotavirus", "dose 3 (if the brand needs it)", 6, 6),
    ("dtap-1", "DTaP (diphtheria, tetanus, whooping cough)", "dose 1", 2, 2),
    ("dtap-2", "DTaP (diphtheria, tetanus, whooping cough)", "dose 2", 4, 4),
    ("dtap-3", "DTaP (diphtheria, tetanus, whooping cough)", "dose 3", 6, 6),
    ("dtap-4", "DTaP (diphtheria, tetanus, whooping cough)", "dose 4", 15, 18),
    ("hib-1", "Hib", "dose 1", 2, 2),
    ("hib-2", "Hib", "dose 2", 4, 4),
    ("hib-3", "Hib", "dose 3 (if the brand needs it)", 6, 6),
    ("hib-4", "Hib", "booster", 12, 15),
    ("pcv-1", "Pneumococcal (PCV)", "dose 1", 2, 2),
    ("pcv-2", "Pneumococcal (PCV)", "dose 2", 4, 4),
    ("pcv-3", "Pneumococcal (PCV)", "dose 3", 6, 6),
    ("pcv-4", "Pneumococcal (PCV)", "dose 4", 12, 15),
    ("ipv-1", "Polio (IPV)", "dose 1", 2, 2),
    ("ipv-2", "Polio (IPV)", "dose 2", 4, 4),
    ("ipv-3", "Polio (IPV)", "dose 3", 6, 18),
    ("flu-1", "Flu (every season)", "first season, 2 doses 4 weeks apart", 6, 6),
    ("mmr-1", "MMR (measles, mumps, rubella)", "dose 1", 12, 15),
    ("var-1", "Chickenpox (varicella)", "dose 1", 12, 15),
    ("hepa-1", "Hepatitis A", "dose 1", 12, 23),
    ("hepa-2", "Hepatitis A", "dose 2 (6 months after dose 1)", 18, 23),
]
CODES = {s[0] for s in SCHEDULE}


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def build(birth: str | None, done: dict[str, dict], today: date) -> dict:
    """The schedule with due dates (when birth is known) and done dates."""
    b = date.fromisoformat(birth) if birth else None
    items = []
    for code, vaccine, dose, a, z in SCHEDULE:
        it = {"code": code, "vaccine": vaccine, "dose": dose, "from_months": a, "until_months": z}
        if b:
            due, until = add_months(b, a), add_months(b, z + 1)  # the window runs to the end of month z
            it.update(due=due.isoformat(), until=until.isoformat())
        d = done.get(code)
        if d:
            it.update(status="done", done_on=d["done_on"], note=d.get("note", ""), record_id=d["id"])
        elif b:
            it["status"] = "overdue" if until < today else ("due" if due <= today else "upcoming")
        else:
            it["status"] = "upcoming"
        items.append(it)
    return {"source": SOURCE, "birth_date": birth, "items": items,
            "note": "Your pediatrician sets the real schedule; ask them about COVID-19 and any catch-up."}
