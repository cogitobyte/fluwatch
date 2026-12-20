"""Static readiness text, alert wording and source links for FluWatch.

Everything here is a PLANNING PROMPT. We have no hospital, staffing or stock data, so the text
never gives quantities (no "order 500 kits").

How a state gets its tier (see readiness_tier below):
  High likely           : predicted High next week OR predicted High in 2 weeks
  Medium, watch closely : predicted Medium next week AND chance of High in 2 weeks >= watch threshold
  Medium                : predicted Medium next week AND chance of High in 2 weeks <  watch threshold
  Low                   : predicted Low next week
"""
import math

# ---------------------------------------------------------------------------
# Thresholds (named so they are easy to explain and change)
# ---------------------------------------------------------------------------
WATCH_P_HIGH_H2 = 0.30
"""Default chance of High in 2 weeks at or above which a Medium state becomes "Medium, watch closely".
About a 1 in 3 chance: worth preparing for, but NOT enough on its own to activate surge plans
(that would overstate it; 2 out of 3 times High would not happen). Settings can move it (20-50%)."""

HIGH_BAND = "High"   # a predicted High at +1 OR +2 weeks -> "High likely"

# tier keys
LOW, MEDIUM, WATCH, HIGH = "low", "medium", "watch", "high"

TIER_NAMES = {LOW: "Low", MEDIUM: "Medium", WATCH: "Medium, watch closely", HIGH: "High likely"}
TIER_BAND = {LOW: "Low", MEDIUM: "Medium", WATCH: "Medium", HIGH: "High"}   # colour used for the tier chip

# ---------------------------------------------------------------------------
# Sources (each link was opened and checked on 14 Dec 2026)
# ---------------------------------------------------------------------------
SOURCES = {
    "prevention": ("CDC: Preventing seasonal flu", "https://www.cdc.gov/flu/prevention/index.html"),
    "hcp": ("CDC: Infection control in healthcare settings (flu)",
            "https://www.cdc.gov/flu/hcp/infection-control/healthcare-settings.html"),
    "season": ("CDC: Actions for respiratory virus season",
               "https://www.cdc.gov/patient-safety/stories/actions-for-respiratory-virus-season.html"),
    "symptoms": ("CDC: Signs and symptoms of flu", "https://www.cdc.gov/flu/signs-symptoms/index.html"),
    "data": ("CDC FluView / ILINet", "https://www.cdc.gov/fluview/"),
}
FACILITY_SOURCES = ["hcp", "season"]
PUBLIC_SOURCES = ["prevention", "symptoms"]


# ---------------------------------------------------------------------------
# Choosing the tier
# ---------------------------------------------------------------------------
def _missing(x):
    return x is None or (isinstance(x, float) and math.isnan(x))


def readiness_tier(pred_h1, pred_h2, p_high_h2, watch=WATCH_P_HIGH_H2):
    """Return LOW / MEDIUM / WATCH / HIGH, or None if the forecast is missing.

    Order matters: a High forecast at either horizon wins, then the Medium split, then Low.
    `watch` is the "watch closely" threshold (default 30%, adjustable in Settings).
    """
    if pred_h1 == HIGH_BAND or pred_h2 == HIGH_BAND:
        return HIGH
    if pred_h1 == "Medium":
        if not _missing(p_high_h2) and p_high_h2 >= watch:
            return WATCH
        return MEDIUM
    if pred_h1 == "Low":
        return LOW
    return None


def chance_in_words(p):
    """0.31 -> 'about 1 in 3'. Picks the closest simple fraction so the number is easy to grasp."""
    if _missing(p):
        return "an unknown"
    fractions = [(1, 10), (1, 5), (1, 4), (3, 10), (1, 3), (2, 5), (1, 2), (3, 5), (2, 3), (7, 10), (3, 4),
                 (4, 5), (9, 10)]                                    # 29% -> "about 3 in 10", 42% -> "about 2 in 5"
    a, b = min(fractions, key=lambda f: abs(f[0] / f[1] - p))
    return f"about {a} in {b}"


# ---------------------------------------------------------------------------
# Facility view: recommended actions (shown as a checklist)
# ---------------------------------------------------------------------------
HEALTH_TEAM = {
    LOW: {
        "title": "Routine monitoring",
        "actions": [
            "Continue routine weekly monitoring of flu activity and lab results.",
            "Plan the vaccination campaign calendar (dates, sites, outreach groups).",
            "Review last season's after-action notes while activity is quiet.",
        ],
    },
    MEDIUM: {
        "title": "Get ready",
        "actions": [
            "Review staffing rosters for the coming weeks.",
            "Check availability of flu test kits and antivirals with your suppliers.",
            "Prepare public messages so they are ready if activity rises.",
            "Check this outlook again next week.",
        ],
    },
    WATCH: {
        "title": "Prepare, but do not escalate yet",
        "actions": [
            "Review staffing rosters for the coming weeks.",
            "Check availability of flu test kits and antivirals with your suppliers.",
            "Prepare public messages, but do not send them yet.",
            "Check this outlook again as soon as next week's data arrives.",
        ],
    },
    HIGH: {
        "title": "Act now",
        "actions": [
            "Activate surge plans (staffing, beds, triage) as set out in your local plan.",
            "Send public messages on prevention and when to seek care.",
            "Coordinate with nearby facilities and the state health department.",
            "Check this outlook weekly to see when activity eases.",
        ],
    },
}

# Short versions for the hospital Forecast page's "Your prep this week" card (UI v4: one short line each,
# same meaning as the long actions above, still no quantities).
PREP_SHORT = {
    LOW: [
        "Keep checking flu levels weekly",
        "Plan your vaccination dates",
        "Review last season's notes",
    ],
    MEDIUM: [
        "Review staff rosters for the next 2 weeks",
        "Check flu test kits and antivirals",
        "Draft a staff alert",
    ],
    WATCH: [
        "Review staff rosters for the next 2 weeks",
        "Check flu test kits and antivirals",
        "Draft a staff alert, don't send yet",
    ],
    HIGH: [
        "Start your surge plan",
        "Send prevention and care messages",
        "Coordinate with nearby facilities",
        "Check FluWatch again next week",
    ],
}

# Which Prepare-page resource each short item is about, so the Prepare page can attach its number
# (e.g. "Check flu test kits and antivirals: +14 test kits, +7 antiviral courses vs normal").
PREP_RESOURCE = {
    "Review staff rosters for the next 2 weeks": "staff",
    "Check flu test kits and antivirals": "medicines",
    "Plan your vaccination dates": "vaccines",
    "Start your surge plan": "beds",
}

# ---------------------------------------------------------------------------
# Alerts: wording per recipient group and tier (no quantities, ever)
# ---------------------------------------------------------------------------
GROUPS = ["Hospitals", "Pharmacies", "Clinics and health centres", "Schools", "Public"]

ALERT_WORDING = {
    "Hospitals": {
        LOW: "Flu activity is low. Continue routine monitoring and plan staff vaccination.",
        MEDIUM: "Flu activity is moderate. Review staffing rosters and check test-kit and antiviral availability.",
        WATCH: ("Flu activity is moderate and may rise within 2 weeks. Review staffing rosters, check test-kit "
                "and antiviral availability, and review your surge plan so it is ready to use."),
        HIGH: ("Flu activity is high or expected to be high soon. Activate surge plans as set out in your local "
               "plan and coordinate with nearby facilities."),
    },
    "Pharmacies": {
        LOW: "Flu activity is low. A good time to promote annual flu vaccination.",
        MEDIUM: "Flu activity is moderate. Check antiviral and flu-vaccine availability with your suppliers.",
        WATCH: ("Flu activity is moderate and may rise within 2 weeks. Check antiviral and flu-vaccine "
                "availability now and plan for higher demand."),
        HIGH: ("Flu activity is high or expected to be high soon. Expect higher demand for antivirals and "
               "vaccines, and keep customers informed."),
    },
    "Clinics and health centres": {
        LOW: "Flu activity is low. Continue routine care and offer flu vaccination.",
        MEDIUM: "Flu activity is moderate. Review appointment capacity and check flu test-kit availability.",
        WATCH: ("Flu activity is moderate and may rise within 2 weeks. Review appointment capacity, check "
                "flu test-kit availability, and plan triage for respiratory symptoms."),
        HIGH: ("Flu activity is high or expected to be high soon. Use triage for respiratory symptoms and "
               "know your referral routes to hospitals."),
    },
    "Schools": {
        LOW: "Flu activity is low. Remind families about annual flu vaccination.",
        MEDIUM: "Flu activity is moderate. Encourage hand washing and ask sick students and staff to stay home.",
        WATCH: ("Flu activity is moderate and may rise within 2 weeks. Encourage hand washing, ask sick "
                "students and staff to stay home, and review your absence procedures."),
        HIGH: ("Flu activity is high or expected to be high soon. Ask sick students and staff to stay home "
               "and follow guidance from your local health department."),
    },
    "Public": {
        LOW: "Flu activity is low. This is a good time to get your annual flu vaccine.",
        MEDIUM: "Flu activity is moderate. Get your flu vaccine, wash your hands often, and stay home if you are sick.",
        WATCH: ("Flu activity is moderate and may rise in the next 2 weeks. Get your flu vaccine now, wash your "
                "hands often, and stay home if you are sick."),
        HIGH: ("Flu activity is high or expected to be high soon. Stay home when sick and seek medical care "
               "if you have trouble breathing, chest pain or symptoms that get worse."),
    },
}

# ---------------------------------------------------------------------------
# Public view
# ---------------------------------------------------------------------------
PUBLIC_OUTLOOK = {
    LOW: "Flu is low in {state} and expected to stay low next week.",
    MEDIUM: "Flu is moderate in {state} and expected to stay moderate next week.",
    WATCH: "Flu is moderate in {state} and may rise in the next two weeks ({chance} chance of becoming high).",
    HIGH: "Flu is high in {state}, or expected to become high within the next two weeks.",
}

PREVENTION_TIPS = [
    "Get your annual flu vaccine.",
    "Wash your hands often with soap and water.",
    "Stay home when you are sick, and cover coughs and sneezes.",
    "See a doctor if symptoms are severe or getting worse.",
]

# General emergency warning signs, paraphrased from the CDC signs-and-symptoms page (adults)
WHEN_TO_SEE_DOCTOR = ("Get medical care right away for difficulty breathing, ongoing chest pain or pressure, "
                      "confusion or dizziness that won't go away, seizures, or a fever or cough that improves "
                      "and then comes back worse.")
