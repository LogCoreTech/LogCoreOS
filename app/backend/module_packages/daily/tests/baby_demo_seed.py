"""Demo rows for the baby History screens (picture sheets). THROWAWAY BRAIN ONLY: this
writes into the family store, so never run it against the family's real data."""

from datetime import datetime, timezone

from module_packages.daily.backend import baby, baby_health, baby_medical, baby_profile

PDF = b"%PDF-1.4 demo"


def seed(user: dict, now: datetime | None = None) -> None:
    now = now or datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)
    baby_profile.update(user, {"name": "Baby girl", "sex": "girl", "birth_date": "2026-12-25", "birth_time": "6:32 PM"})
    baby_medical.set_birth(user, {"at": "2026-12-25T18:32", "hospital": "Demo Hospital", "doctor": "Demo", "apgar_1": 8, "apgar_5": 9,
                                  "gestational_weeks": 39, "delivery_type": "vaginal"}, now=now)
    baby_medical.log_procedure(user, "vitamin_k", dose="1 mg", at="2026-12-25T19:00", now=now)
    baby_medical.log_procedure(user, "eye_ointment", at="2026-12-25T19:02", now=now)
    baby_medical.log_procedure(user, "hepb_birth", at="2026-12-25T19:10", now=now)
    baby_medical.log_body_event(user, "first_pee", at="2026-12-25T20:10", now=now)
    baby_medical.log_body_event(user, "first_meconium", at="2026-12-25T21:00", now=now)
    glu = baby_medical.log_lab(user, "glucose", "88", where="Demo Hospital nursery", at="2026-12-25T21:30", now=now)
    baby_medical.add_document(user, PDF, "application/pdf", "Lab printout", "lab_printout", attach_to=glu["id"], now=now)
    baby_medical.log_lab(user, "glucose", "41", range="45-99", at="2026-12-25T23:10", now=now)
    baby_medical.log_lab(user, "bilirubin_skin", "6.1", at="2026-12-26T08:00", now=now)
    baby_medical.log_screen(user, "hearing", left="pass", right="pass", at="2026-12-26T10:00", now=now)
    baby_medical.log_screen(user, "cchd", result="pass", at="2026-12-26T11:00", now=now)
    baby_medical.log_screen(user, "blood_spot", status="sent", at="2026-12-26T11:30", now=now)
    baby_medical.log_allergy(user, "Baby wipes", "red patch on cheek", "mild", at="2026-12-26T14:00", now=now)
    baby_health.log_temp(user, 98.9, at="2026-12-26T15:00", now=now)
    baby_health.log_weight(user, lb=6, oz=2, on="2026-12-26", now=now)
    baby_medical.log_body_event(user, "discharge", at="2026-12-27T11:00", now=now)
    baby.add_entry(user, "feed", at="2026-12-27T11:30", side="L", minutes=12, now=now)
    baby.add_entry(user, "diaper", at="2026-12-27T12:00", diaper="wet", now=now)
