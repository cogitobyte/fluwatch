"""UI v4 "pastel bento" design tokens + the CSS injected on every hospital-flow page (UI_SPEC_V4.md section 1).

Only LOOK lives here: colours, sizes, fonts and widget restyling. No numbers, no data.
Cards that hold real Streamlit widgets are made with st.container(key="...") and styled through the
`.st-key-<key>` class Streamlit adds to them:
    key starts with "wcard"  -> white card            key starts with "lcard"  -> lilac card
    key starts with "hero"   -> hero card (lilac / white-with-coral-border variants below)
The legacy US-state pages do NOT call inject(): they keep their own style (app/style.py).
"""
import streamlit as st

# ---------------------------------------------------------------- tokens
BG = "#FBF6EE"            # cream page
INK = "#1B1530"           # text, dark cards, primary buttons
INK_SOFT = "#4A4360"      # secondary text
CARD = "#FFFFFF"
CARD_BORDER = "#EEE6DA"
LILAC = "#E6E0FF"
LILAC_TEXT = "#3E3566"
LILAC_SOFT = "#F6F1FF"
PURPLE = "#5B3FD6"
AMBER_LINE = "#E0A800"    # the normal (epidemic) line in charts

# bands (display names). `fill` = card/zone colour, `text` = text on it, `deco` = the hero's two decorative circles
BANDS = {
    "Normal":   {"fill": "#C9F2DD", "text": "#24513B", "deco": ("#A6E6C6", "#E2F9ED"), "line": "#3FAF7A"},
    "Elevated": {"fill": "#FFD24A", "text": INK,       "deco": ("#FFB72E", "#FFE59A"), "line": "#E0A800"},
    "High":     {"fill": "#FF6B57", "text": INK,       "deco": ("#FF4F3A", "#FF9C8E"), "line": "#FF6B57"},
}
HIGH_TRACK = "#FFE1DB"    # ring track
CORAL = BANDS["High"]["fill"]
MINT = BANDS["Normal"]["fill"]
YELLOW = BANDS["Elevated"]["fill"]
YELLOW_SOFT = "#FFF0C2"   # pale yellow card / forecast zone on Home

R_HERO, R_CARD, R_TILE = 32, 28, 20
PAD, GAP = 24, 18

DISPLAY_FONT = "'Unbounded', 'Outfit', system-ui, sans-serif"
BODY_FONT = "'Outfit', system-ui, -apple-system, 'Segoe UI', sans-serif"

# Bundled fonts (app/static/fonts, served by Streamlit static serving) with Google Fonts as the online fallback.
# On Streamlit Community Cloud the app is served through a proxy path, so there the same two files are
# embedded in the CSS instead (_fonts below): they always load, whatever URL the app is at.
_FONTS = """
@font-face { font-family: 'Unbounded'; font-weight: 200 900; font-display: swap;
  src: url('app/static/fonts/unbounded-latin.woff2') format('woff2'),
       url('https://fonts.gstatic.com/s/unbounded/v12/Yq6W-LOTXCb04q32xlpwu8Zf.woff2') format('woff2'); }
@font-face { font-family: 'Outfit'; font-weight: 100 900; font-display: swap;
  src: url('app/static/fonts/outfit-latin.woff2') format('woff2'),
       url('https://fonts.gstatic.com/s/outfit/v15/QGYvz_MVcBeNP4NJtEtq.woff2') format('woff2'); }
"""

_CSS = f"""
/* ---- Streamlit chrome off: header, toolbar, Deploy, menu, footer, sidebar ---- */
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stAppDeployButton"], #MainMenu, footer, [data-testid="stStatusWidget"],
section[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stSidebarNav"]
  {{ display: none !important; }}

/* ---- page ---- */
.stApp {{ background: {BG}; color: {INK}; }}
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button, .stApp div[data-testid="stMarkdownContainer"]
  {{ font-family: {BODY_FONT}; }}
[data-testid="stMainBlockContainer"], .block-container
  {{ max-width: 1280px; padding: 28px 24px 24px 24px !important; }}
[data-testid="stHorizontalBlock"] {{ gap: {GAP}px; }}
[data-testid="stMain"] [data-testid="stVerticalBlock"] {{ gap: {GAP}px; }}
.stApp p, .stApp li {{ font-size: 15px; }}
.stApp h1, .stApp h2, .stApp h3 {{ font-family: {DISPLAY_FONT}; letter-spacing: -0.02em; color: {INK}; }}
a {{ color: {PURPLE}; }}

/* ---- buttons as pills ---- */
.stButton button, .stDownloadButton button, .stFormSubmitButton button, [data-testid="stPageLink"] a {{
  border-radius: 999px !important; min-height: 44px; padding: 0 20px !important; font-weight: 600;
  font-family: {BODY_FONT}; box-shadow: none !important; transition: transform .08s ease;
}}
.stButton button:active, .stFormSubmitButton button:active {{ transform: scale(0.98); }}
button[kind="primary"], button[kind="primaryFormSubmit"], [data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-primaryFormSubmit"] {{
  background: {INK} !important; color: #FFFFFF !important; border: 1px solid {INK} !important;
}}
button[kind="secondary"], button[kind="secondaryFormSubmit"], [data-testid="stBaseButton-secondary"],
[data-testid="stBaseButton-secondaryFormSubmit"] {{
  background: #FFFFFF !important; color: {INK} !important; border: 1px solid {CARD_BORDER} !important;
}}
button[kind="secondary"]:hover {{ border-color: {INK} !important; }}
/* a "link" button: plain underlined text, used for "Full history ->" */
.st-key-fullhist button {{ background: transparent !important; border: none !important; min-height: 28px;
  padding: 0 !important; text-decoration: underline; color: {INK} !important; font-size: 13px; }}

/* ---- inputs: rounded, 50px, white ---- */
[data-testid="stTextInput"] div[data-baseweb="input"], [data-testid="stNumberInputContainer"],
[data-testid="stDateInput"] div[data-baseweb="input"] {{
  border-radius: 999px !important; min-height: 50px; background: #FFFFFF !important;
  border: 1px solid {CARD_BORDER} !important; padding-left: 10px;
}}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input, [data-testid="stDateInput"] input
  {{ background: #FFFFFF !important; font-size: 15px; }}
div[data-baseweb="input"]:focus-within, [data-testid="stNumberInputContainer"]:focus-within {{ border-color: {PURPLE} !important; box-shadow: 0 0 0 3px {LILAC} !important; }}
[data-testid="stNumberInput"] button {{ display: none !important; }}   /* no +/- steppers: type the number */
/* ...except in the Prepare question form: round +/- steppers inside the pill-shaped box */
.st-key-wcard_settings [data-testid="stNumberInput"] button, [data-testid="stDialog"] [data-testid="stNumberInput"] button {{
  display: flex !important; align-items: center; justify-content: center; width: 38px; height: 38px;
  margin: auto 3px; border-radius: 999px !important; border: none !important; background: {LILAC_SOFT} !important;
  color: {INK} !important; }}
.st-key-wcard_settings [data-testid="stNumberInput"] button:hover,
[data-testid="stDialog"] [data-testid="stNumberInput"] button:hover {{ background: {LILAC} !important; }}
.st-key-wcard_settings [data-testid="stNumberInputContainer"],
[data-testid="stDialog"] [data-testid="stNumberInputContainer"] {{ padding-right: 4px; }}
/* ...and in each Prepare card's own number boxes (inside its Details toggle) */
div[class*="st-key-edit_"] [data-testid="stNumberInput"] button {{
  display: flex !important; align-items: center; justify-content: center; width: 38px; height: 38px;
  margin: auto 3px; border-radius: 999px !important; border: none !important; background: {LILAC_SOFT} !important;
  color: {INK} !important; }}
div[class*="st-key-edit_"] [data-testid="stNumberInput"] button:hover {{ background: {LILAC} !important; }}
[data-testid="stPopoverBody"] {{ min-width: min(440px, 92vw); }}
/* Prepare: hospital-type option cards (one click fills example starting values) */
div[class*="st-key-preset_opt_"] button {{ width: 100%; min-height: 96px; border-radius: 22px !important;
  background: {LILAC_SOFT} !important; border: 2px solid transparent !important; text-align: left;
  justify-content: flex-start; padding: 14px 18px !important; }}
div[class*="st-key-preset_opt_"] button > div {{ width: 100%; justify-content: flex-start; }}
div[class*="st-key-preset_opt_"] button:hover {{ border-color: {PURPLE} !important; background: {LILAC} !important; }}
div[class*="st-key-preset_opt_"] button p {{ font-family: 'Unbounded', 'Outfit', sans-serif; font-weight: 700;
  font-size: 16px; letter-spacing: -0.02em; color: {INK}; white-space: normal; text-align: left; }}
/* Prepare hero: the one settings pill + its small "Change" pop-up button */
.st-key-ptags [data-testid="stPopover"] button {{ min-height: 32px; padding: 0 14px !important; background: rgba(255,255,255,0.7); }}
.st-key-ptags [data-testid="stPopover"] button p {{ font-size: 13px; font-weight: 600; }}
/* Forecast: the Track record card (mint, holds a Details toggle); Row B cards share a height */
div[class*="st-key-mcard"] {{ background: {MINT}; border-radius: {R_CARD}px; padding: {PAD}px; min-height: 220px; }}
.fw-sr {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }}
.fw-hint {{ margin-top: -10px; margin-bottom: 4px; }}
.fw-preview {{ background: {LILAC_SOFT}; border-radius: 16px; padding: 12px 16px; font-size: 15px; font-weight: 600;
  color: {INK}; margin: 6px 0 4px; }}
[data-testid="stNumberInputContainer"] div[data-baseweb="input"] {{ border: none !important; background: transparent !important; }}

/* ---- checkboxes as lilac rows (prep list) ---- */
[data-testid="stCheckbox"] {{ background: {LILAC_SOFT}; border-radius: 16px; padding: 12px 16px; width: 100%; }}
[data-testid="stCheckbox"] label p {{ font-size: 15px; color: {INK}; }}
[data-testid="stCheckbox"] label > span:first-child {{ border: 2px solid #8C85A6 !important; border-radius: 6px !important;
  background-color: #FFFFFF !important; width: 20px; height: 20px; }}
[data-testid="stCheckbox"] label:has(input:checked) > span:first-child {{ background-color: {PURPLE} !important;
  border-color: {PURPLE} !important; }}

/* ---- file uploader: rounded dashed lilac box ---- */
[data-testid="stFileUploaderDropzone"] {{
  background: {LILAC_SOFT} !important; border: 2px dashed #B9ACF2 !important; border-radius: {R_TILE}px !important;
}}

/* ---- expanders and tabs ---- */
[data-testid="stExpander"] details {{ background: #FFFFFF; border: 1px solid {CARD_BORDER} !important;
  border-radius: {R_TILE}px !important; }}
[data-testid="stExpander"] summary p {{ font-weight: 600; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 8px; }}
.stTabs [data-baseweb="tab"] {{ border-radius: 999px; padding: 6px 16px; background: {LILAC_SOFT}; height: 40px; }}
.stTabs [aria-selected="true"] {{ background: {INK} !important; }}
.stTabs [aria-selected="true"] p {{ color: #FFFFFF !important; }}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{ display: none; }}

/* ---- pill navigation (st.page_link) ---- */
.st-key-pillnav {{ background: #FFFFFF; border: 1px solid {CARD_BORDER}; border-radius: 999px; padding: 5px;
  width: fit-content !important; margin: 0 auto; gap: 4px !important; }}
.st-key-pillnav [data-testid="stPageLink"] a {{ min-height: 38px; background: transparent; border: none; }}
.st-key-pillnav [data-testid="stPageLink"] a p {{ font-size: 14px; font-weight: 600; color: {INK}; }}
.st-key-pillnav [class*="st-key-nav_on"] [data-testid="stPageLink"] a {{ background: {INK}; }}
.st-key-pillnav [class*="st-key-nav_on"] [data-testid="stPageLink"] a p {{ color: #FFFFFF; }}

/* ---- step bar (components.step_bar): 4 pill buttons, locked steps faded ---- */
.st-key-stepbar {{ background: #FFFFFF; border: 1px solid {CARD_BORDER}; border-radius: 999px; padding: 5px;
  width: fit-content !important; margin: 0 auto; gap: 4px !important; flex-wrap: nowrap !important; }}
.st-key-stepbar button {{ min-height: 38px !important; border: none !important; white-space: nowrap; }}
.st-key-stepbar button[kind="secondary"] {{ background: transparent !important; }}
.st-key-stepbar button p {{ font-size: 14px; font-weight: 600; }}
.st-key-stepbar button:disabled {{ opacity: 0.4; }}
@media (max-width: 640px) {{
  .st-key-stepbar {{ padding: 3px; gap: 0 !important; }}
  .st-key-stepbar button {{ padding: 0 8px !important; min-height: 34px !important; }}
  .st-key-stepbar button p {{ font-size: 12px; }}
}}

/* ---- top bar: the logo is a link to Home (an invisible page link laid over it); How it works link ---- */
.st-key-brand {{ position: relative; width: fit-content !important; }}
.st-key-brand .stElementContainer:has([data-testid="stPageLink"]) {{ position: absolute; inset: 0; z-index: 2; margin: 0; }}
.st-key-brand [data-testid="stPageLink"], .st-key-brand [data-testid="stPageLink"] a {{ position: absolute; inset: 0;
  opacity: 0; min-height: 0 !important; }}
div[class*="st-key-toplink"] [data-testid="stPageLink"] a {{ min-height: 38px; background: #FFFFFF;
  border: 1px solid {CARD_BORDER}; }}
div[class*="st-key-toplink"] [data-testid="stPageLink"] a p {{ font-size: 14px; font-weight: 600; color: {INK}; }}
.st-key-toplink_on [data-testid="stPageLink"] a {{ background: {INK}; border-color: {INK}; }}
.st-key-toplink_on [data-testid="stPageLink"] a p {{ color: #FFFFFF; }}

/* ---- bento cards that hold widgets ---- */
div[class*="st-key-wcard"] {{ background: {CARD}; border: 1px solid {CARD_BORDER}; border-radius: {R_CARD}px;
  padding: {PAD}px; }}
div[class*="st-key-lcard"] {{ background: {LILAC}; border-radius: {R_CARD}px; padding: {PAD}px; }}
div[class*="st-key-hero"] {{ border-radius: {R_HERO}px; padding: 32px; min-height: 360px; justify-content: center;
  position: relative; overflow: hidden; }}
div[class*="st-key-hero_lilac"] {{ background: {LILAC}; }}
div[class*="st-key-hero_fix"] {{ background: #FFFFFF; border: 3px solid {CORAL}; }}
/* Prepare hero: a keyed container in the band colour (it holds the week toggle), decorative circle via ::before */
div[class*="st-key-phero"] {{ border-radius: {R_HERO}px; padding: 28px 32px; position: relative; overflow: hidden; }}
div[class*="st-key-phero"]::before {{ content: ''; position: absolute; top: -110px; right: -70px; width: 320px;
  height: 320px; border-radius: 50%; }}
div[class*="st-key-phero"] > div {{ position: relative; z-index: 1; }}
div[class*="st-key-phero_Normal"] {{ background: {BANDS["Normal"]["fill"]}; }}
div[class*="st-key-phero_Normal"]::before {{ background: {BANDS["Normal"]["deco"][0]}; }}
div[class*="st-key-phero_Elevated"] {{ background: {BANDS["Elevated"]["fill"]}; }}
div[class*="st-key-phero_Elevated"]::before {{ background: {BANDS["Elevated"]["deco"][0]}; }}
div[class*="st-key-phero_High"] {{ background: {BANDS["High"]["fill"]}; }}
div[class*="st-key-phero_High"]::before {{ background: {BANDS["High"]["deco"][0]}; }}
div[class*="st-key-phero"] [data-testid="stButtonGroup"] button {{ border-radius: 999px !important;
  background: rgba(255,255,255,0.7); border: none; }}
div[class*="st-key-phero"] [data-testid="stButtonGroup"] button[aria-checked="true"],
div[class*="st-key-phero"] [data-testid="stButtonGroup"] button[kind="segmented_controlActive"] {{
  background: {INK} !important; color: #FFFFFF !important; }}
div[class*="st-key-phero"] [data-testid="stButtonGroup"] button[kind="segmented_controlActive"] p {{ color: #FFFFFF !important; }}
/* the Prepare question form's step pills: same look on the white card / in the dialog */
.st-key-wcard_settings [data-testid="stButtonGroup"] button, [data-testid="stDialog"] [data-testid="stButtonGroup"] button {{
  border-radius: 999px !important; background: {LILAC_SOFT}; border: none; margin-right: 6px; }}
.st-key-wcard_settings [data-testid="stButtonGroup"] button[kind="segmented_controlActive"],
[data-testid="stDialog"] [data-testid="stButtonGroup"] button[kind="segmented_controlActive"] {{
  background: {INK} !important; color: #FFFFFF !important; }}
.st-key-wcard_settings [data-testid="stButtonGroup"] button[kind="segmented_controlActive"] p,
[data-testid="stDialog"] [data-testid="stButtonGroup"] button[kind="segmented_controlActive"] p {{ color: #FFFFFF !important; }}
.st-key-prepare_link [data-testid="stPageLink"] a {{ background: transparent; border: none; min-height: 32px; }}
.st-key-prepare_link [data-testid="stPageLink"] a p {{ color: {PURPLE}; font-weight: 600; text-decoration: underline; }}

div[class*="st-key-wcard"] [data-testid="stVerticalBlock"], div[class*="st-key-lcard"] [data-testid="stVerticalBlock"]
  {{ gap: 10px; }}

/* ---- HTML components (app/components.py) ---- */
.fw-card {{ background: {CARD}; border: 1px solid {CARD_BORDER}; border-radius: {R_CARD}px; padding: {PAD}px;
  height: 100%; box-sizing: border-box; color: {INK}; font-family: {BODY_FONT}; }}
.fw-title {{ font-family: {DISPLAY_FONT}; font-weight: 700; font-size: 18px; letter-spacing: -0.02em; margin: 0 0 4px 0; }}
.fw-label {{ font-size: 14px; font-weight: 500; color: {INK_SOFT}; }}
.fw-small {{ font-size: 13px; color: {INK_SOFT}; }}
.fw-big {{ font-family: {DISPLAY_FONT}; font-weight: 800; font-size: 50px; line-height: 1; letter-spacing: -0.04em; }}
.fw-pill {{ display: inline-block; border-radius: 999px; padding: 6px 14px; font-size: 13px; font-weight: 600;
  white-space: nowrap; }}
.fw-display {{ font-family: {DISPLAY_FONT}; }}
.fw-aside {{ font-family: {BODY_FONT}; font-weight: 500; font-size: 15px; color: {INK_SOFT}; letter-spacing: 0;
  white-space: nowrap; }}
.fw-hero {{ min-height: 420px; }}                      /* = the right column: ring card + visits card (2 x 202 + gap) */
.fw-tiles {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }}
.fw-rowb {{ min-height: 262px; }}                     /* Row B cards share one height */
.fw-tall {{ min-height: 360px; }}                     /* side cards next to a fallback hero (~360px) */
.fw-grid2 {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }}
/* prep checklist: each item a full-width lilac row */
div[class*="st-key-wcard_prep"] .stElementContainer, div[class*="st-key-wcard_prep"] [data-testid="stCheckbox"],
div[class*="st-key-wcard_prep"] [data-testid="stCheckbox"] label {{ width: 100% !important; }}
@media (max-width: 640px) {{
  div[class*="st-key-hero"] {{ min-height: 0; padding: 24px; }}
  .fw-hero {{ min-height: 0; padding: 24px !important; }}
  .fw-hero .fw-display {{ margin-top: 16px; }}
  .fw-tiles {{ grid-template-columns: 1fr; gap: 8px; margin-top: 8px; }}   /* tiles become rows on phones */
  .fw-deco-bottom {{ display: none; }}
  .st-key-pillnav {{ flex-wrap: nowrap !important; padding: 4px; gap: 0 !important; }}   /* 4 pills on one line */
  .st-key-pillnav [data-testid="stPageLink"] a {{ padding: 0 11px !important; min-height: 34px; }}
  .st-key-pillnav [data-testid="stPageLink"] a p {{ font-size: 13px; white-space: nowrap; }}                 /* would show as a pale band under the tile rows */
  .fw-grid2 {{ grid-template-columns: 1fr; }}
  .fw-tile {{ display: flex; justify-content: space-between; align-items: center; padding: 12px 16px !important; }}
  .fw-rowb, .fw-tall {{ min-height: 0; }}
  .fw-big {{ font-size: 42px; }}
}}
"""


_EMBEDDED = None


def _fonts():
    """Local: static-served font files. Cloud: the same files embedded as data URIs (83 KB, built once)."""
    global _EMBEDDED
    from src import storage
    if not storage.cloud_mode():
        return _FONTS
    if _EMBEDDED is None:
        import base64
        from pathlib import Path
        d = Path(__file__).resolve().parent / "static" / "fonts"
        _EMBEDDED = ""
        for fam, f in (("Unbounded", "unbounded-latin.woff2"), ("Outfit", "outfit-latin.woff2")):
            b64 = base64.b64encode((d / f).read_bytes()).decode("ascii")
            _EMBEDDED += (f"@font-face {{ font-family: '{fam}'; font-weight: 100 900; font-display: swap; "
                          f"src: url(data:font/woff2;base64,{b64}) format('woff2'); }}\n")
    return _EMBEDDED


def inject():
    """Fonts + CSS for the hospital-flow pages. Call once per page run (dashboard.py does)."""
    st.html(f"<style>{_fonts()}{_CSS}</style>")
