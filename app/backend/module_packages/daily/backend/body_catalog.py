"""The body-record catalog: about 120 things worth measuring, from the Blueprint reference list
(ALTAIR library/knowledge/longevity/bryan-johnson-blueprint.md, claimed list, not medical advice).

One row: key, label, group, unit, low, high. low/high are a TYPICAL adult reference range [common, unverified]; a result
printed with its own range always wins (the lab's printed range is the one that counts). None = no range is shown.
Every entry is self-reported by default: the app never diagnoses, it only says "outside the range, ask your doctor"."""

GROUPS = ["Body", "Heart & fitness", "Blood sugar", "Cholesterol & fats", "Hormones", "Organs & inflammation",
          "Vitamins & minerals", "Aging & brain", "Screening"]

_R = [
    # Body
    ("weight", "Weight", "Body", "lb", None, None), ("height", "Height", "Body", "in", None, None),
    ("body_fat_pct", "Body fat", "Body", "%", 8, 25), ("muscle_mass", "Muscle mass (DEXA)", "Body", "lb", None, None),
    ("visceral_fat", "Visceral fat (DEXA)", "Body", "lb", None, None), ("bone_density_t", "Bone density T-score", "Body", "", -1, None),
    ("waist", "Waist", "Body", "in", None, 40), ("hip", "Hip", "Body", "in", None, None), ("neck", "Neck", "Body", "in", None, None),
    ("chest", "Chest", "Body", "in", None, None), ("bicep", "Bicep", "Body", "in", None, None), ("thigh", "Thigh", "Body", "in", None, None),
    ("bmi", "BMI", "Body", "", 18.5, 24.9), ("lean_mass", "Lean mass (DEXA)", "Body", "lb", None, None),
    # Heart & fitness
    ("resting_hr", "Resting heart rate", "Heart & fitness", "bpm", 50, 100), ("bp_sys", "Blood pressure, top number", "Heart & fitness", "mmHg", 90, 129),
    ("bp_dia", "Blood pressure, bottom number", "Heart & fitness", "mmHg", 60, 84), ("hrv", "Heart rate variability", "Heart & fitness", "ms", None, None),
    ("vo2max", "VO2 max", "Heart & fitness", "ml/kg/min", None, None), ("spo2", "Blood oxygen", "Heart & fitness", "%", 95, 100),
    ("grip_left", "Grip strength, left", "Heart & fitness", "lb", None, None), ("grip_right", "Grip strength, right", "Heart & fitness", "lb", None, None),
    ("steps", "Steps", "Heart & fitness", "count", None, None), ("max_hr", "Max heart rate", "Heart & fitness", "bpm", None, None),
    ("hr_recovery", "Heart rate recovery (1 min)", "Heart & fitness", "bpm", 12, None), ("pushups_max", "Push-ups in one set", "Heart & fitness", "reps", None, None),
    ("plank_hold", "Plank hold", "Heart & fitness", "s", None, None), ("mile_time", "Mile run time", "Heart & fitness", "min", None, None),
    ("resp_rate", "Breathing rate", "Heart & fitness", "/min", 12, 20), ("temp_body", "Body temperature", "Heart & fitness", "F", 97, 99.5),
    ("pulse_wave_velocity", "Vascular stiffness (pulse wave)", "Heart & fitness", "m/s", None, 10), ("ejection_fraction", "Heart pumping (echo)", "Heart & fitness", "%", 50, 70),
    # Blood sugar
    ("glucose_fasting", "Fasting glucose", "Blood sugar", "mg/dL", 70, 99), ("a1c", "A1C", "Blood sugar", "%", None, 5.6),
    ("insulin_fasting", "Fasting insulin", "Blood sugar", "uIU/mL", 2, 25), ("glucose_avg_cgm", "Average glucose (CGM)", "Blood sugar", "mg/dL", None, None),
    ("glucose_peak_cgm", "Peak glucose after meal (CGM)", "Blood sugar", "mg/dL", None, 140), ("homa_ir", "HOMA-IR", "Blood sugar", "", None, 2),
    ("fructosamine", "Fructosamine", "Blood sugar", "umol/L", 200, 285), ("c_peptide", "C-peptide", "Blood sugar", "ng/mL", 0.8, 3.1),
    # Cholesterol & fats
    ("ldl", "LDL cholesterol", "Cholesterol & fats", "mg/dL", None, 99), ("hdl", "HDL cholesterol", "Cholesterol & fats", "mg/dL", 40, None),
    ("total_chol", "Total cholesterol", "Cholesterol & fats", "mg/dL", None, 199), ("triglycerides", "Triglycerides", "Cholesterol & fats", "mg/dL", None, 149),
    ("apob", "ApoB", "Cholesterol & fats", "mg/dL", None, 90), ("lpa", "Lp(a)", "Cholesterol & fats", "nmol/L", None, 75),
    ("non_hdl", "Non-HDL cholesterol", "Cholesterol & fats", "mg/dL", None, 129), ("apoa1", "ApoA1", "Cholesterol & fats", "mg/dL", 110, None),
    ("omega3_index", "Omega-3 index", "Cholesterol & fats", "%", 8, None), ("vldl", "VLDL", "Cholesterol & fats", "mg/dL", 2, 30),
    # Hormones
    ("testosterone", "Testosterone, total", "Hormones", "ng/dL", 264, 916), ("free_testosterone", "Testosterone, free", "Hormones", "pg/mL", 50, 210),
    ("shbg", "SHBG", "Hormones", "nmol/L", 10, 57), ("dheas", "DHEA-S", "Hormones", "ug/dL", 80, 560), ("igf1", "IGF-1", "Hormones", "ng/mL", None, None),
    ("tsh", "Thyroid (TSH)", "Hormones", "mIU/L", 0.4, 4.5), ("free_t3", "Free T3", "Hormones", "pg/mL", 2.3, 4.2), ("free_t4", "Free T4", "Hormones", "ng/dL", 0.8, 1.8),
    ("cortisol_am", "Cortisol, morning", "Hormones", "ug/dL", 6, 23), ("estradiol", "Estradiol", "Hormones", "pg/mL", None, None),
    ("progesterone", "Progesterone", "Hormones", "ng/mL", None, None), ("lh", "LH", "Hormones", "mIU/mL", None, None), ("fsh", "FSH", "Hormones", "mIU/mL", None, None),
    ("prolactin", "Prolactin", "Hormones", "ng/mL", 2, 18), ("psa", "PSA", "Hormones", "ng/mL", None, 4),
    # Organs & inflammation
    ("hscrp", "hsCRP", "Organs & inflammation", "mg/L", None, 3), ("alt", "ALT (liver)", "Organs & inflammation", "U/L", 7, 55),
    ("ast", "AST (liver)", "Organs & inflammation", "U/L", 8, 48), ("ggt", "GGT (liver)", "Organs & inflammation", "U/L", 8, 61),
    ("alp", "Alkaline phosphatase", "Organs & inflammation", "U/L", 40, 129), ("bilirubin", "Bilirubin, total", "Organs & inflammation", "mg/dL", 0.1, 1.2),
    ("albumin", "Albumin", "Organs & inflammation", "g/dL", 3.5, 5.0), ("creatinine", "Creatinine", "Organs & inflammation", "mg/dL", 0.7, 1.3),
    ("egfr", "Kidney filtering (eGFR)", "Organs & inflammation", "mL/min", 90, None), ("bun", "BUN", "Organs & inflammation", "mg/dL", 7, 20),
    ("cystatin_c", "Cystatin C", "Organs & inflammation", "mg/L", 0.5, 1.0), ("uric_acid", "Uric acid", "Organs & inflammation", "mg/dL", 3.5, 7.2),
    ("homocysteine", "Homocysteine", "Organs & inflammation", "umol/L", None, 15), ("esr", "ESR", "Organs & inflammation", "mm/hr", None, 20),
    ("wbc", "White blood cells", "Organs & inflammation", "K/uL", 4.5, 11), ("rbc", "Red blood cells", "Organs & inflammation", "M/uL", 4.3, 5.9),
    ("hemoglobin", "Hemoglobin", "Organs & inflammation", "g/dL", 13.5, 17.5), ("hematocrit", "Hematocrit", "Organs & inflammation", "%", 41, 53),
    ("platelets", "Platelets", "Organs & inflammation", "K/uL", 150, 450), ("rdw", "RDW", "Organs & inflammation", "%", 11.5, 14.5),
    ("mcv", "MCV", "Organs & inflammation", "fL", 80, 100), ("sodium", "Sodium", "Organs & inflammation", "mmol/L", 135, 145),
    ("potassium", "Potassium", "Organs & inflammation", "mmol/L", 3.5, 5.1), ("calcium", "Calcium", "Organs & inflammation", "mg/dL", 8.6, 10.3),
    ("urine_acr", "Urine albumin/creatinine", "Organs & inflammation", "mg/g", None, 30),
    # Vitamins & minerals
    ("vitamin_d", "Vitamin D", "Vitamins & minerals", "ng/mL", 30, 100), ("b12", "Vitamin B12", "Vitamins & minerals", "pg/mL", 200, 900),
    ("folate", "Folate", "Vitamins & minerals", "ng/mL", 3, None), ("ferritin", "Ferritin", "Vitamins & minerals", "ng/mL", 30, 400),
    ("iron", "Iron", "Vitamins & minerals", "ug/dL", 65, 175), ("tibc", "Iron binding (TIBC)", "Vitamins & minerals", "ug/dL", 250, 450),
    ("magnesium", "Magnesium", "Vitamins & minerals", "mg/dL", 1.7, 2.2), ("zinc", "Zinc", "Vitamins & minerals", "ug/dL", 60, 120),
    ("copper", "Copper", "Vitamins & minerals", "ug/dL", 70, 140), ("selenium", "Selenium", "Vitamins & minerals", "ug/L", 70, 150),
    ("iodine", "Iodine (urine)", "Vitamins & minerals", "ug/L", 100, 199), ("vitamin_a", "Vitamin A", "Vitamins & minerals", "ug/dL", 30, 95),
    ("vitamin_e", "Vitamin E", "Vitamins & minerals", "mg/L", 5.5, 17), ("vitamin_c", "Vitamin C", "Vitamins & minerals", "mg/dL", 0.4, 2.0),
    ("vitamin_k", "Vitamin K", "Vitamins & minerals", "nmol/L", None, None), ("nad", "NAD", "Vitamins & minerals", "uM", None, None),
    ("glutathione", "Glutathione", "Vitamins & minerals", "uM", None, None), ("coq10", "CoQ10", "Vitamins & minerals", "ug/mL", 0.4, 1.9),
    ("lead", "Lead", "Vitamins & minerals", "ug/dL", None, 3.5), ("mercury", "Mercury", "Vitamins & minerals", "ug/L", None, 10),
    # Aging & brain
    ("pace_aging", "Speed of aging (DunedinPACE)", "Aging & brain", "x", None, None), ("grimage", "Epigenetic age (GrimAge)", "Aging & brain", "years", None, None),
    ("bio_age", "Biological age", "Aging & brain", "years", None, None), ("telomere_length", "Telomere length", "Aging & brain", "kb", None, None),
    ("sleep_hours", "Sleep per night", "Aging & brain", "h", 7, 9), ("sleep_score", "Sleep score", "Aging & brain", "", None, None),
    ("deep_sleep", "Deep sleep", "Aging & brain", "min", None, None), ("rem_sleep", "REM sleep", "Aging & brain", "min", None, None),
    ("sleep_latency", "Time to fall asleep", "Aging & brain", "min", None, 30), ("cognitive_score", "Cognitive test score", "Aging & brain", "", None, None),
    ("reaction_time", "Reaction time", "Aging & brain", "ms", None, None), ("eeg_note", "EEG result", "Aging & brain", "", None, None),
    ("mri_note", "MRI result", "Aging & brain", "", None, None), ("mood_score", "Mood score (1-10)", "Aging & brain", "", None, None),
    ("stress_score", "Stress score (1-10)", "Aging & brain", "", None, None),
    # Screening
    ("colonoscopy", "Colonoscopy (years since)", "Screening", "years", None, None), ("skin_check", "Skin check (years since)", "Screening", "years", None, None),
    ("eye_exam", "Eye exam (years since)", "Screening", "years", None, None), ("dental_exam", "Dental exam (months since)", "Screening", "months", None, 6),
    ("coronary_calcium", "Coronary calcium score", "Screening", "", None, 0), ("carotid_imt", "Carotid wall thickness", "Screening", "mm", None, 0.9),
    ("sperm_count", "Sperm count", "Screening", "M/mL", 15, None), ("toxin_panel", "Toxin panel result", "Screening", "", None, None),
    ("hearing_test", "Hearing test", "Screening", "dB", None, 25), ("lung_fev1", "Lung function (FEV1)", "Screening", "%", 80, None),
]

CATALOG = [{"key": k, "label": l, "group": g, "unit": u, "low": lo, "high": hi, "source": "self-reported", "custom": False}
           for (k, l, g, u, lo, hi) in _R]
BY_KEY = {c["key"]: c for c in CATALOG}
assert len(BY_KEY) == len(CATALOG), "duplicate catalog key"
