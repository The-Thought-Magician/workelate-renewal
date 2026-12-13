"""Draw docs/architecture/architecture.html: the Renewal agent's components and data paths.

Run `python3 docs/architecture/architecture.py`, then export the PNG with the diagram-design skill's
scripts/export_png.py. Edit this script, never the HTML or PNG by hand.
"""
from pathlib import Path

PAPER, INK, MUTED, SOFT = "#ffffff", "#1b2733", "#5b6b7c", "#5b6b7c"
ACCENT, ACCENT_TINT, LINK = "#b4530a", "#fdf3e7", "#2e5aa8"
SANS = "'Geist', system-ui, sans-serif"
MONO = "'Geist Mono', ui-monospace, monospace"
W, H = 1320, 660
BOX_W, BOX_H = 210, 84
ROW1, ROW2 = 120, 400

TREAT = {
    "input": ("rgba(91,107,124,0.10)", SOFT, None),
    "backend": ("#ffffff", INK, None),
    "focal": (ACCENT_TINT, ACCENT, None),
    "store": ("rgba(27,39,51,0.05)", MUTED, None),
    "security": ("rgba(180,83,10,0.05)", "rgba(180,83,10,0.50)", "4,4"),
}

NODES = [
    # key, x, y, w, kind, tag, name, sub1, sub2
    ("fold", 40, ROW1, BOX_W, "backend", "LOAD", "Load and index", "byte offsets · disk cache", "live.py: one event, one room"),
    ("view", 310, ROW1, BOX_W, "focal", "MEMORY", "As-of View", "View(org, room, viewer, T)", "recorded ≤ T · in force at T"),
    ("rules", 580, ROW1, BOX_W, "backend", "CODE", "Rule engine", "5 groups + reminder ledger", "evidence · claims · drafts"),
    ("jsonl", 1090, ROW1, 190, "store", "OUTPUT", "Graded JSONL", "pilot · rollout", "check.py 20/20 both sizes"),
    ("clients", 40, ROW2, BOX_W, "input", "USERS", "CLI and Next.js view", "password-protected", "own Vercel project"),
    ("api", 310, ROW2, BOX_W, "backend", "API", "Python API", "stdlib server on Vercel", "/health /answer · /chat secret"),
    ("tools", 580, ROW2, BOX_W, "backend", "CODE", "Tools run by our code", "8 read-only tools, no model", "viewer and clock in, IDs out"),
    ("agent", 850, ROW2, BOX_W, "backend", "LLM", "Gemini explains", "3.1 Flash-Lite, words only", "cached · cost log · $0.50 cap"),
    ("guard", 1090, ROW2, 190, "security", "GUARD", "Answer guard", "unknown ID or wrong figure", "swaps in a template"),
]


def node(key, x, y, w, kind, tag, name, sub1, sub2):
    fill, stroke, dash = TREAT[kind]
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    tag_w = 8 + 6 * len(tag)
    return f"""
  <g data-node-id="{key}">
    <rect x="{x}" y="{y}" width="{w}" height="{BOX_H}" rx="6" fill="{PAPER}"/>
    <rect x="{x}" y="{y}" width="{w}" height="{BOX_H}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1"{dash_attr}/>
    <rect x="{x + 8}" y="{y + 8}" width="{tag_w}" height="12" rx="2" fill="none" stroke="{stroke}" stroke-opacity="0.5" stroke-width="0.8"/>
    <text x="{x + 8 + tag_w / 2}" y="{y + 17}" text-anchor="middle" font-family="{MONO}" font-size="7" letter-spacing="0.08em" fill="{SOFT}">{tag}</text>
    <text x="{x + 12}" y="{y + 40}" font-family="{SANS}" font-weight="600" font-size="14" fill="{INK}">{name}</text>
    <text x="{x + 12}" y="{y + 58}" font-family="{MONO}" font-size="9.5" fill="{SOFT}">{sub1}</text>
    <text x="{x + 12}" y="{y + 72}" font-family="{MONO}" font-size="9.5" fill="{SOFT}">{sub2}</text>
  </g>"""


def label(cx, cy, text, color=MUTED):
    w = 12 + 6.2 * len(text)
    return f"""
  <rect x="{cx - w / 2:.1f}" y="{cy - 8}" width="{w:.1f}" height="14" rx="2" fill="{PAPER}"/>
  <text x="{cx}" y="{cy + 2.5}" text-anchor="middle" font-family="{MONO}" font-size="8.5" letter-spacing="0.06em" fill="{color}">{text}</text>"""


def path(d, color=MUTED, marker="arrow", dash=None, width=1.2):
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    return f'\n  <path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"{dash_attr} marker-end="url(#{marker})"/>'


def zone(x, y, w, h, text):
    lw = 16 + 6.4 * len(text)
    return f"""
  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="rgba(27,39,51,0.02)" stroke="rgba(27,39,51,0.10)" stroke-width="0.8"/>
  <rect x="{x + 16}" y="{y + 4}" width="{lw:.1f}" height="12" rx="2" fill="{PAPER}"/>
  <text x="{x + 16 + lw / 2:.1f}" y="{y + 13}" text-anchor="middle" font-family="{MONO}" font-size="7.5" letter-spacing="0.14em" fill="{SOFT}">{text}</text>"""


r1 = ROW1 + BOX_H // 2  # row 1 centre line
r2 = ROW2 + BOX_H // 2
body = []
body.append(zone(20, ROW1 - 36, 1280, BOX_H + 52, "ENGINE · PYTHON STANDARD LIBRARY · ONE PARTITION AT A TIME"))
body.append(zone(290, ROW2 - 36, 1010, BOX_H + 52, "ANSWER PATH · ONE CHAT TURN"))

# Row 1: the data path into memory (accent) and the scored run.
body.append(path(f"M250,{r1} H306", ACCENT, "arrow-accent", width=1.6))
body.append(path(f"M520,{r1} H576", ACCENT, "arrow-accent", width=1.6))
body.append(path(f"M790,{r1} H1086"))
body.append(label(938, r1 - 12, "SCORED RUN"))

# The tools read the View rows and the rule results.
yb = ROW1 + BOX_H
body.append(path(f"M450,{yb} V{292 - 8} Q450,292 458,292 H{640 - 8} Q640,292 640,{292 + 8} V{ROW2 - 4}"))
body.append(label(545, 278, "ROWS AT T"))
body.append(path(f"M730,{yb} V{ROW2 - 4}"))
body.append(label(770, 300, "GROUPS"))

# Answer path: request, tools, explanation, guard.
body.append(path(f"M250,{r2} H306", LINK, "arrow-link"))
body.append(path(f"M520,{r2} H576"))
body.append(path(f"M790,{r2} H846"))
body.append(path(f"M1060,{r2} H1086"))

# The guarded answer returns to the viewer along the bottom.
yb2 = ROW2 + BOX_H
body.append(path(f"M1185,{yb2} V{540 - 8} Q1185,540 1177,540 H{145 + 8} Q145,540 145,{540 - 8} V{yb2 + 4}", MUTED, "arrow", dash="4,3", width=1))
body.append(label(660, 556, "ANSWER + EVIDENCE, NEVER SENT"))

for n in NODES:
    body.append(node(*n))

# Legend strip.
ly = 606
legend = [
    ("focal", "memory everything reads"),
    ("backend", "code"),
    ("input", "people"),
    ("store", "graded output"),
    ("security", "guard"),
]
lx = 40
for kind, text in legend:
    fill, stroke, dash = TREAT[kind]
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    body.append(f'\n  <rect x="{lx}" y="{ly}" width="16" height="12" rx="2" fill="{fill}" stroke="{stroke}"{dash_attr}/>')
    body.append(f'\n  <text x="{lx + 22}" y="{ly + 10}" font-family="{MONO}" font-size="9" fill="{SOFT}">{text}</text>')
    lx += 34 + int(5.6 * len(text)) + 20
for color, marker, dash, text in [
    (ACCENT, "arrow-accent", None, "data into memory"),
    (MUTED, "arrow", None, "call"),
    (MUTED, "arrow", "4,3", "return"),
    (LINK, "arrow-link", None, "HTTP request"),
]:
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    body.append(f'\n  <path d="M{lx},{ly + 6} H{lx + 26}" stroke="{color}" stroke-width="1.2"{dash_attr} marker-end="url(#{marker})"/>')
    body.append(f'\n  <text x="{lx + 34}" y="{ly + 10}" font-family="{MONO}" font-size="9" fill="{SOFT}">{text}</text>')
    lx += 44 + int(5.6 * len(text)) + 20

TITLE = "Renewal agent: code owns the answers, the model explains them"
DESC = ("Event logs are indexed by org and room into an as-of View; a rule engine computes the graded JSON. "
        "In chat, a Python API runs read-only tools in code, Gemini writes the explanation and an answer guard checks it.")

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{TITLE}</title>
  <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: {SANS}; background: {PAPER}; color: {INK}; display: flex; justify-content: center; padding: 3rem 2rem; }}
    .frame {{ max-width: {W}px; width: 100%; }}
    .diagram-container {{ width: 100%; overflow-x: auto; }}
    .eyebrow {{ font-family: {MONO}; font-size: 0.66rem; font-weight: 500; letter-spacing: 0.18em; text-transform: uppercase; color: {MUTED}; margin-bottom: 0.5rem; }}
    h1 {{ font-family: 'Instrument Serif', serif; font-size: 2rem; font-weight: 400; letter-spacing: -0.02em; line-height: 1.15; margin-bottom: 1.5rem; }}
    svg {{ width: 100%; min-width: {W}px; display: block; }}
    @media print {{ .diagram-container {{ overflow-x: visible; }} svg {{ min-width: 0; }} }}
  </style>
</head>
<body>
  <div class="frame">
    <p class="eyebrow">Architecture · WorkElate Renewal</p>
    <h1>{TITLE}</h1>
    <div class="diagram-container">
      <svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="architecture-title architecture-desc">
        <title id="architecture-title">Renewal agent architecture</title>
        <desc id="architecture-desc">{DESC}</desc>
        <defs>
          <marker id="arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{MUTED}"/></marker>
          <marker id="arrow-accent" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{ACCENT}"/></marker>
          <marker id="arrow-link" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{LINK}"/></marker>
        </defs>
        <rect width="100%" height="100%" fill="{PAPER}"/>{''.join(body)}
      </svg>
    </div>
  </div>
</body>
</html>
"""

Path(__file__).with_name("architecture.html").write_text(html, encoding="utf-8")
