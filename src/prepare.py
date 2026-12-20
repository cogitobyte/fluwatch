"""Phase 3: turn the forecast into what a hospital should get ready (staff, beds, vaccines, medicines and tests).

Everything here is a PLANNING ESTIMATE built from the hospital's OWN settings (settings.json in its workspace).
There are no invented defaults: a resource whose REQUIRED settings are missing is "not set", never zero; a missing
OPTIONAL setting only hides the part of a card that needs it. The only value pre-filled for every hospital is
3 shifts a day (labelled, editable). Demo hospitals get example settings that are marked "demo": true and are
never loaded for a non-demo workspace. A hospital can also start from a hospital-type PRESET (PHC, CHC, District,
Private): example starting values, saved with "example": true and the preset's name, labelled on the page until
any value is edited.

For each forecast week (h1, h2) and each of low / likely / high flu-like visits V, and the normal-week
baseline V0 (median flu-like visits in the hospital's Normal-band weeks):
    admissions per week         A = V x admit%
    beds in use (week average)  B = A x stay_days / 7
    nurse hours per day         N = B x 24 / patients_per_nurse          (~ N / hours_per_shift shifts)
    clinician hours per week    C = V x minutes_per_visit / 60
    flu test kits per week      T = V x tested%
    antiviral courses per week  R = V x antiviral%
    extra vs a normal week      = value(V) - value(V0)    (shown as "about normal" when it rounds to <= 0)
    bed fit                     B(high) vs beds available: Fits / Tight (> 85%) / Short by N
Vaccines don't scale with the forecast (only their urgency does):
    staff doses still needed    = staff x (1 - vaccinated%)
    patient doses per week      = total visits x offered% x accept%
    weeks of stock              = stock / (patient doses per week + staff doses still needed / 2)
Numbers are calculated unrounded; only what is shown is rounded (whole numbers; hours to 0.5).
"""
import json
import math
from dataclasses import dataclass, field

import numpy as np

SHIFTS_PER_DAY_DEFAULT = 3          # the one pre-filled setting for every hospital (labelled, editable)
TIGHT_SHARE = 0.85                  # bed fit: "Tight" when B(high) is above 85% of the beds available
BASELINE_MIN_WEEKS = 8              # Normal-band weeks needed for the main baseline rule
BASELINE_WINDOW = 52                # ... within the last 52 weeks


# ---------------------------------------------------------------- settings

@dataclass(frozen=True)
class Setting:
    key: str
    group: str
    label: str
    unit: str
    hint: str                        # one line: how to find this number
    lo: float
    hi: float
    whole: bool = False              # whole numbers only (people, beds, doses)


SETTINGS = [
    Setting("admit_pct", "Beds", "Flu-like visits admitted", "%",
            "Of last season's flu-like visits, the share that became an admission.", 0, 100),
    Setting("stay_days", "Beds", "Average stay of a flu admission", "days",
            "From discharge records: mean length of stay for flu or pneumonia admissions.", 0.5, 30),
    Setting("beds_available", "Beds", "Flu beds normally available", "beds",
            "Beds you can usually give to flu patients in a normal week.", 0, 5000, True),
    Setting("patients_per_nurse", "Staff", "Patients per nurse per shift (wards)", "patients",
            "Your usual ward nurse-to-patient ratio.", 1, 20),
    Setting("shifts_per_day", "Staff", "Nurse shifts per day", "shifts",
            "How your day is split into nursing shifts (3 x 8 h is common).", 1, 4, True),
    Setting("minutes_per_visit", "Staff", "Clinician minutes per flu-like visit (OPD/ER)", "minutes",
            "Typical consultation time for a flu-like visit.", 1, 120),
    Setting("tested_pct", "Medicines and tests", "Flu-like visits tested for flu", "%",
            "Tests used last season divided by flu-like visits.", 0, 100),
    Setting("antiviral_pct", "Medicines and tests", "Flu-like visits given antivirals", "%",
            "Antiviral courses given last season divided by flu-like visits.", 0, 100),
    Setting("staff_total", "Vaccines", "Total staff", "people",
            "Everyone who should be offered a staff flu shot.", 1, 100000, True),
    Setting("staff_vaccinated_pct", "Vaccines", "Staff already vaccinated this season", "%",
            "From your staff vaccination log.", 0, 100),
    Setting("offered_pct", "Vaccines", "Visitors offered a flu shot", "%",
            "Share of all visits where a flu shot is offered.", 0, 100),
    Setting("accept_pct", "Vaccines", "Offers accepted", "%",
            "Share of those offered who take the shot.", 0, 100),
    Setting("doses_in_stock", "Vaccines", "Vaccine doses in stock", "doses",
            "Count from your pharmacy or cold store.", 0, 1_000_000, True),
]
BY_KEY = {s.key: s for s in SETTINGS}
GROUPS = ["Beds", "Staff", "Medicines and tests", "Vaccines"]

# which settings each resource card NEEDS (staff nurse hours come from beds in use, so they need the beds ratios)
NEEDS = {
    "beds": ["admit_pct", "stay_days"],
    "staff": ["admit_pct", "stay_days", "patients_per_nurse", "shifts_per_day", "minutes_per_visit"],
    "medicines": ["tested_pct", "antiviral_pct"],
    "vaccines": ["staff_total", "staff_vaccinated_pct"],
}
# OPTIONAL settings: without them the card still shows its main number and hides only the part that needs them
#   beds_available                     -> the bed fit chip (Fits / Tight / Short by N)
#   offered_pct, accept_pct            -> patient doses a week (and so the weeks of stock)
#   doses_in_stock                     -> the weeks of stock
OPTIONAL = {"beds": ["beds_available"], "staff": [], "medicines": [],
            "vaccines": ["offered_pct", "accept_pct", "doses_in_stock"]}

# Hospital-type PRESETS: EXAMPLE starting values (not official norms), in the form's own terms (counts "out of
# 100", staff vaccinated as a count). One click saves them as example values; edit any of them to make them yours.
PRESET_ORDER = ["phc", "chc", "district", "private"]
PRESET_LABELS = {"phc": "Primary Health Centre (PHC)", "chc": "Community Health Centre (CHC)",
                 "district": "District Hospital", "private": "Private multi-speciality hospital"}
PRESET_SHORT = {"phc": "PHC", "chc": "CHC", "district": "District", "private": "Private"}   # for the page pill
PRESETS = {   #                               PHC   CHC   District  Private
    "admit_pct":          dict(zip(PRESET_ORDER, (2,    5,    8,        10))),    # admitted per 100 flu-like
    "stay_days":          dict(zip(PRESET_ORDER, (2,    3,    4,        4))),
    "patients_per_nurse": dict(zip(PRESET_ORDER, (6,    6,    5,        4))),
    "minutes_per_visit":  dict(zip(PRESET_ORDER, (8,    10,   12,       15))),
    "tested_pct":         dict(zip(PRESET_ORDER, (10,   30,   50,       70))),    # tested per 100
    "antiviral_pct":      dict(zip(PRESET_ORDER, (10,   20,   30,       30))),    # antivirals per 100
    "beds_available":     dict(zip(PRESET_ORDER, (2,    6,    20,       15))),
    "staff_total":        dict(zip(PRESET_ORDER, (20,   60,   400,      300))),
    "staff_vaccinated":   dict(zip(PRESET_ORDER, (5,    20,   150,      180))),   # a count of staff
    "shifts_per_day":     dict(zip(PRESET_ORDER, (3,    3,    3,        3))),
    "offered_pct":        dict(zip(PRESET_ORDER, (5,    8,    10,       15))),    # visitors offered per 100
    "accept_pct":         dict(zip(PRESET_ORDER, (40,   40,   40,       50))),    # of those, accept per 100
    "doses_in_stock":     dict(zip(PRESET_ORDER, (20,   60,   150,      200))),
}


def preset_answers(key):
    """A preset as form answers (counts), e.g. {'admit_pct': 8, 'staff_vaccinated': 150, ...}."""
    return {q: col[key] for q, col in PRESETS.items()}


def preset_values(key):
    """A preset as stored settings (rates): 150 of 400 staff vaccinated -> 37.5%."""
    values, errors = from_answers(preset_answers(key))
    assert not errors, errors
    clean, errors = validate(values)
    assert not errors, errors
    return clean


def apply_preset(workspace, key):
    """Save a hospital-type preset as this hospital's settings, labelled as example values for that type.
    (On a demo hospital it replaces the demo settings: they are no longer marked demo.)"""
    return save_settings(workspace, preset_values(key), example=True, preset=key)


@dataclass
class Settings:
    values: dict                     # key -> number (missing keys are "not set")
    demo: bool = False               # a demo hospital's own example settings
    example: bool = False            # example values (a hospital-type preset), not yet edited
    preset: str | None = None        # which preset the example values came from (PRESET_LABELS key)

    def get(self, key):
        return self.values.get(key)

    def missing(self, keys):
        return [k for k in keys if self.values.get(k) is None]


def validate(values):
    """{key: number or None} -> (clean values, {key: error message}). Empty = not set (allowed)."""
    clean, errors = {}, {}
    for key, v in values.items():
        s = BY_KEY.get(key)
        if s is None or v is None or v == "":
            continue
        try:
            x = float(v)
        except (TypeError, ValueError):
            errors[key] = f"{s.label}: enter a number."
            continue
        if not s.lo <= x <= s.hi:
            errors[key] = f"{s.label}: must be between {s.lo:g} and {s.hi:g} {s.unit}."
        elif s.whole and x != int(x):
            errors[key] = f"{s.label}: enter a whole number."
        else:
            clean[key] = int(x) if s.whole else x
    return clean, errors


def load_settings(workspace):
    """The hospital's settings. Demo example values load ONLY for a demo workspace; anything else marked
    demo is ignored (so a demo file copied into a real workspace can never show its numbers)."""
    raw = json.loads(workspace.read_text("settings.json")) if workspace.exists("settings.json") else {}
    if raw.get("demo") and not workspace.is_demo:
        raw = {}
    values, _ = validate(raw.get("values", {}))
    values.setdefault("shifts_per_day", SHIFTS_PER_DAY_DEFAULT)
    example = bool(raw.get("example"))
    preset = raw.get("preset") if example and raw.get("preset") in PRESET_LABELS else None
    return Settings(values, demo=bool(raw.get("demo")) and workspace.is_demo, example=example, preset=preset)


def save_settings(workspace, values, demo=False, example=False, preset=None):
    """Validate and save. Returns {key: error}; nothing is saved if there are errors.
    demo:    a demo hospital's own example settings (only ever honoured in a demo workspace).
    example: example values saved WITHOUT any edit (a hospital-type preset): still labelled as examples
             (any workspace). Your own numbers clear both.
    preset:  the hospital type those example values came from (kept only with example=True)."""
    clean, errors = validate(values)
    if errors:
        return errors
    workspace.write_text("settings.json",
        json.dumps({"demo": bool(demo), "example": bool(example) and not demo,
                    "preset": preset if example and not demo and preset in PRESET_LABELS else None,
                    "values": clean}, indent=2))
    return {}


# ---------------------------------------------------------------- plain questions (what the form asks)
#
# The form asks in COUNTS ("out of 100 flu-like patients, how many ...?", "how many staff are vaccinated?");
# settings.json keeps the same rates as before, so every formula and test above is unchanged.
#   "out of 100" answers  <-> the same number as a %       (8 of 100 -> 8%)
#   staff vaccinated count <-> % of total staff             (220 of 400 -> 55%)

@dataclass(frozen=True)
class Question:
    key: str                         # the answer key (same as the setting key, except staff_vaccinated)
    group: str
    text: str
    hint: str
    unit: str
    lo: float
    hi: float
    step: float = 1.0


QUESTIONS = [
    Question("admit_pct", "Beds", "Out of 100 flu-like patients, how many do you admit?",
             "Count last season's flu-like patients who became an admission, per 100.", "of 100", 0, 100),
    Question("stay_days", "Beds", "How many days does a flu patient usually stay?",
             "Average length of stay for flu or pneumonia admissions.", "days", 0.5, 30, 0.5),
    Question("beds_available", "Beds", "Flu beds you can normally use",
             "Beds you can usually give to flu patients in a normal week.", "beds", 0, 5000),
    Question("patients_per_nurse", "Staff", "One nurse looks after how many patients?",
             "Your usual ward ratio per shift.", "patients", 1, 20),
    Question("shifts_per_day", "Staff", "Nurse shifts per day",
             "3 shifts of 8 hours is common.", "shifts", 1, 4),
    Question("minutes_per_visit", "Staff", "How many minutes does a doctor spend per flu patient?",
             "Typical OPD or ER consultation time.", "minutes", 1, 120),
    Question("tested_pct", "Medicines and tests", "Out of 100 flu-like patients, how many get a flu test?",
             "Tests used last season per 100 flu-like patients.", "of 100", 0, 100),
    Question("antiviral_pct", "Medicines and tests", "Out of 100 flu-like patients, how many get antiviral medicine?",
             "Antiviral courses given last season per 100 flu-like patients.", "of 100", 0, 100),
    Question("staff_total", "Vaccines", "How many staff do you have?",
             "Everyone who should be offered a staff flu shot.", "staff", 1, 100000),
    Question("staff_vaccinated", "Vaccines", "How many staff are already vaccinated?",
             "A count from your staff vaccination log (not a percentage).", "staff", 0, 100000),
    Question("offered_pct", "Vaccines", "Out of 100 visitors, how many are offered a flu shot?",
             "How often a flu shot is offered at a visit.", "of 100", 0, 100),
    Question("accept_pct", "Vaccines", "Of those 100 offered, how many say yes?",
             "Uptake among those offered.", "of 100", 0, 100),
    Question("doses_in_stock", "Vaccines", "Flu vaccine doses in stock",
             "Count from your pharmacy or cold store.", "doses", 0, 1_000_000),
]
QUESTIONS_BY_GROUP = {g: [q for q in QUESTIONS if q.group == g] for g in GROUPS}


def to_answers(values):
    """Stored settings -> form answers (counts). 55% of 400 staff -> 220 staff vaccinated."""
    ans = {k: v for k, v in values.items() if k != "staff_vaccinated_pct"}
    pct, staff = values.get("staff_vaccinated_pct"), values.get("staff_total")
    if pct is not None and staff is not None:
        ans["staff_vaccinated"] = int(round(pct * staff / 100))
    return ans


def from_answers(answers):
    """Form answers (counts) -> stored settings (rates). Returns (values, {key: error}).
    8 of 100 -> 8 (%); 220 of 400 staff vaccinated -> 55 (%). Empty answers are 'not set'."""
    values, errors = {}, {}
    for q in QUESTIONS:
        v = answers.get(q.key)
        if v is None or v == "":
            continue
        if q.key == "staff_vaccinated":
            staff = answers.get("staff_total")
            if staff in (None, "") or float(staff) <= 0:
                errors[q.key] = "Enter how many staff you have first."
            elif float(v) > float(staff):
                errors[q.key] = f"Staff vaccinated ({v:g}) can't be more than total staff ({float(staff):g})."
            else:
                values["staff_vaccinated_pct"] = 100 * float(v) / float(staff)
            continue
        values[q.key] = v                                         # "out of 100" answers are already a %
    return values, errors


# ---------------------------------------------------------------- numbers

def round_step(x, step=1.0):
    """Round half up to a step (1 or 0.5): 5.75 -> 6.0 at 0.5; 2.5 -> 3 at 1."""
    return math.floor(x / step + 0.5) * step


@dataclass
class Quantity:
    """One number on a card, for low / likely / high visits and the normal week (all unrounded)."""
    label: str                       # e.g. "beds", "nurse hours a day"
    low: float
    likely: float
    high: float
    normal: float                    # value at the baseline V0
    step: float = 1.0                # display rounding

    def total(self, which="likely"):
        return round_step(getattr(self, which), self.step)

    def extra(self, which="likely"):
        """Extra vs a normal week, rounded. <= 0 means 'about normal' (never shown as a need)."""
        return round_step(getattr(self, which) - self.normal, self.step)

    def about_normal(self):
        return self.extra("likely") <= 0


@dataclass
class Resource:
    key: str                         # beds / staff / medicines / vaccines
    title: str
    ready: bool                      # False -> "Add your numbers to see this"
    missing: list = field(default_factory=list)
    quantities: list = field(default_factory=list)
    status: str = ""
    status_tone: str = ""            # "ok" (mint) / "warn" (amber) / "bad" (coral)
    how: list = field(default_factory=list)   # "how we got this" lines, with the hospital's numbers
    extra_info: dict = field(default_factory=dict)


@dataclass
class PrepPlan:
    h: int
    week_start: str
    band: str
    visits: dict                     # low / likely / high flu-like visits (likely inside [low, high])
    baseline: float | None
    baseline_note: str
    total_visits: int
    resources: dict                  # key -> Resource
    demo_settings: bool = False
    example_settings: bool = False      # example values (a hospital-type preset), saved unedited
    preset: str | None = None           # ... and which preset

    @property
    def extra_visits(self):
        return None if self.baseline is None else round_step(self.visits["likely"] - self.baseline)

    @property
    def multiple(self):
        """Likely visits / a normal week, 1 decimal (e.g. 2.4)."""
        if not self.baseline:
            return None
        return round(self.visits["likely"] / self.baseline, 1)

    def text_fields(self):
        out = [self.band, self.baseline_note]
        for r in self.resources.values():
            out += [r.title, r.status, *r.how, *[q.label for q in r.quantities]]
        return out


def baseline_visits(feat, epi_now):
    """Normal-week flu-like visits: median over the Normal-band weeks of the last 52 weeks (own or provisional
    lines; estimated gap weeks left out). With fewer than 8 such weeks: median of all observed weeks below the
    CURRENT epidemic line. Returns (value or None, note)."""
    obs = feat[~feat["imputed"].astype(bool)]
    recent = obs.tail(BASELINE_WINDOW)
    normal = recent[recent["label"] == "Low"]                     # internal Low = Normal
    if len(normal) >= BASELINE_MIN_WEEKS:
        return float(normal["flu_like_visits"].median()), f"Median of your {len(normal)} Normal weeks in the last year."
    if epi_now is None or np.isnan(epi_now):
        return None, "Not enough quiet weeks yet to know your normal week."
    quiet = obs[obs["signal"] < epi_now]
    if not len(quiet):
        return None, "Not enough quiet weeks yet to know your normal week."
    return (float(quiet["flu_like_visits"].median()),
            f"Normal week estimated from all {len(quiet)} of your weeks below your normal line.")


def outlook(probs_h1, probs_h2):
    """'up' / 'down' / 'flat': does the probability-weighted band rise from next week to the week after?
    (Normal 0, Elevated 1, High 2; a change of more than 0.05 counts.) Shared by the UI arrow and hero line."""
    rank = {"Normal": 0, "Elevated": 1, "High": 2}
    d = sum(rank[b] * p for b, p in probs_h2.items()) - sum(rank[b] * p for b, p in probs_h1.items())
    return "up" if d > 0.05 else "down" if d < -0.05 else "flat"


def vaccine_urgency(forecast):
    """'Push vaccination now' if either forecast week is Elevated or High, or the outlook is rising."""
    bands = {hz.band for hz in forecast.horizons}
    rising = outlook(forecast.horizons[0].probabilities, forecast.horizons[1].probabilities) == "up"
    return ("Push vaccination now", "warn") if bands & {"Elevated", "High"} or rising else ("Keep offering", "ok")


def _pct(x):
    return f"{x:g}%"


def _n(x, d=1):
    return f"{x:,.{d}f}".rstrip("0").rstrip(".") if d else f"{x:,.0f}"


def _beds(v, s):
    return v * s.get("admit_pct") / 100 * s.get("stay_days") / 7


def plan_week(hz, total_visits, baseline, baseline_note, settings, urgency):
    """The PrepPlan for one forecast week."""
    lo, mid, hi = hz.visits_low, hz.visits_mid, hz.visits_high
    visits = {"low": min(lo, mid), "likely": mid, "high": max(hi, mid)}
    v0 = baseline if baseline is not None else 0.0
    s = settings
    res = {}

    def q(label, fn, step=1.0):
        return Quantity(label, fn(visits["low"]), fn(visits["likely"]), fn(visits["high"]), fn(v0), step)

    def not_ready(key, title):
        return Resource(key, title, False, missing=s.missing(NEEDS[key]))

    V = visits["likely"]
    # beds
    if s.missing(NEEDS["beds"]):
        res["beds"] = not_ready("beds", "Beds")
    else:
        beds = q("beds", lambda v: _beds(v, s))
        avail = s.get("beds_available")
        status, tone = "", ""                                    # beds available not set: no fit chip
        if avail is not None:
            if beds.high > avail:
                status, tone = f"Short by {math.ceil(beds.high - avail)}", "bad"
            elif beds.high > TIGHT_SHARE * avail:
                status, tone = "Tight", "warn"
            else:
                status, tone = "Fits", "ok"
        how = [f"{_n(V)} visits × {_pct(s.get('admit_pct'))} admitted × {_n(s.get('stay_days'))} days ÷ 7 "
               f"= {_n(beds.likely)} beds in use (normal week: {_n(v0)} visits → {_n(beds.normal)} beds)."]
        if avail is not None:
            how.append(f"Busiest case: {_n(visits['high'])} visits → {_n(beds.high)} beds, vs {avail} flu beds available.")
        res["beds"] = Resource("beds", "Beds", True, quantities=[beds], status=status, status_tone=tone, how=how,
                               missing=s.missing(OPTIONAL["beds"]))
    # staff
    if s.missing(NEEDS["staff"]):
        res["staff"] = not_ready("staff", "Staff")
    else:
        nurse = q("nurse hours a day", lambda v: _beds(v, s) * 24 / s.get("patients_per_nurse"), 0.5)
        clin = q("clinician hours a week", lambda v: v * s.get("minutes_per_visit") / 60, 0.5)
        hps = round(24 / s.get("shifts_per_day"), 1)
        shifts = round((nurse.likely - nurse.normal) / hps, 1)
        busier = not (nurse.about_normal() and clin.about_normal())
        res["staff"] = Resource(
            "staff", "Staff", True, quantities=[nurse, clin],
            status="Check rosters" if busier else "About normal", status_tone="warn" if busier else "ok",
            extra_info={"shifts": shifts, "hours_per_shift": hps},
            how=[f"{_n(_beds(V, s))} beds × 24 h ÷ {_n(s.get('patients_per_nurse'))} patients per nurse "
                 f"= {_n(nurse.likely)} nurse hours a day (normal week: {_n(nurse.normal)}); "
                 f"extra {_n(nurse.likely - nurse.normal)} h ÷ {_n(hps)} h a shift ≈ {_n(shifts)} shifts.",
                 f"{_n(V)} visits × {_n(s.get('minutes_per_visit'))} min ÷ 60 = {_n(clin.likely)} clinician hours "
                 f"a week (normal week: {_n(clin.normal)})."])
    # medicines and tests
    if s.missing(NEEDS["medicines"]):
        res["medicines"] = not_ready("medicines", "Medicines and tests")
    else:
        kits = q("test kits a week", lambda v: v * s.get("tested_pct") / 100)
        av = q("antiviral courses a week", lambda v: v * s.get("antiviral_pct") / 100)
        busier = not (kits.about_normal() and av.about_normal())
        res["medicines"] = Resource(
            "medicines", "Medicines and tests", True, quantities=[kits, av],
            status="Check stock" if busier else "About normal", status_tone="warn" if busier else "ok",
            how=[f"{_n(V)} visits × {_pct(s.get('tested_pct'))} tested = {_n(kits.likely)} test kits "
                 f"(normal week: {_n(kits.normal)}).",
                 f"{_n(V)} visits × {_pct(s.get('antiviral_pct'))} given antivirals = {_n(av.likely)} courses "
                 f"(normal week: {_n(av.normal)})."])
    # vaccines (don't scale with the forecast; only the urgency comes from it)
    if s.missing(NEEDS["vaccines"]):
        res["vaccines"] = not_ready("vaccines", "Vaccines")
    else:
        staff_left = s.get("staff_total") * (1 - s.get("staff_vaccinated_pct") / 100)
        how = [f"{s.get('staff_total'):,} staff × (100% − {_pct(s.get('staff_vaccinated_pct'))} vaccinated) "
               f"= {_n(staff_left, 0)} staff doses to go."]
        per_week = weeks = None                                  # optional parts: only with their numbers
        if s.get("offered_pct") is not None and s.get("accept_pct") is not None:
            per_week = total_visits * s.get("offered_pct") / 100 * s.get("accept_pct") / 100
            how.append(f"{total_visits:,} visits a week × {_pct(s.get('offered_pct'))} offered × "
                       f"{_pct(s.get('accept_pct'))} accept = {_n(per_week, 0)} patient doses a week.")
            if s.get("doses_in_stock") is not None:
                use = per_week + staff_left / 2
                weeks = s.get("doses_in_stock") / use if use > 0 else float("inf")
                how.append(f"{s.get('doses_in_stock'):,} doses ÷ ({_n(per_week)} a week + {_n(staff_left, 0)} staff "
                           f"doses ÷ 2) = stock for {_n(weeks)} weeks.")
        res["vaccines"] = Resource(
            "vaccines", "Vaccines", True, status=urgency[0], status_tone=urgency[1],
            extra_info={"staff_doses": round_step(staff_left),
                        "patient_doses_week": None if per_week is None else round_step(per_week),
                        "weeks_of_stock": weeks},
            how=how, missing=s.missing(OPTIONAL["vaccines"]))
    return PrepPlan(hz.h, hz.week_start, hz.band, visits, baseline, baseline_note, total_visits, res, s.demo,
                    s.example, s.preset)


def plan_from(forecast, feat, settings):
    """{h: PrepPlan} for both forecast weeks, or {} when there is no forecast."""
    if forecast.status != "forecast":
        return {}
    base, note = baseline_visits(feat, forecast.epi)
    urgency = vaccine_urgency(forecast)
    return {hz.h: plan_week(hz, forecast.expected_total_visits, base, note, settings, urgency)
            for hz in forecast.horizons}


def prepare_hospital(workspace, allow_fetch=True):
    """Forecast + settings -> {h: PrepPlan} for a workspace (convenience for the command line and tests)."""
    from . import hospital as H
    f = H.forecast_hospital(workspace, allow_fetch)
    if f.status != "forecast":
        return f, {}
    series = workspace.series()
    feat, _ = H.prepare(series, workspace.national(int(series["yw"].iloc[-1]), allow_fetch))
    return f, plan_from(f, feat, load_settings(workspace))
