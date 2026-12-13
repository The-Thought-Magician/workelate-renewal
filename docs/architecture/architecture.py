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
    ("logs", 40, ROW1, BOX_W, "input", "INPUT", "Event logs", "any folder with questions.jsonl", "typed fields win over prose"),
    ("fold", 310, ROW1, BOX_W, "backend", "LOAD", "Load and fold", "dedupe by content hash", "UTC times · per org + room"),
    ("view", 580, ROW1, BOX_W, "focal", "MEMORY", "As-of View", "View(org, room, viewer, T)", "recorded ≤ T · in force at T"),
    ("rules", 850, ROW1, BOX_W, "backend", "CODE", "Rule engine", "GUIDE rules, no data patterns", "dependency index for re-runs"),
    ("jsonl", 1120, ROW1, 160, "store", "OUTPUT", "Graded JSONL", "pilot · rollout", "checked by check.py"),
    ("clients", 40, ROW2, BOX_W, "input", "USERS", "CLI and web app", "run · explain · replay · bench", "Next.js on Vercel"),
    ("guard", 310, ROW2, BOX_W, "security", "GUARD", "Answer guard", "cited IDs must be visible", "no limits in supplier draft"),
    ("agent", 580, ROW2, BOX_W, "backend", "LLM", "Haiku 5.5 agent", "claude -p local · API on Vercel", "session: task, clocks, IDs"),
    ("tools", 850, ROW2, BOX_W, "backend", "MCP", "Read-only tools", "8 tools over View + rules", "no write-back to memory"),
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
body.append(zone(20, ROW1 - 36, 1280, BOX_H + 52, "ENGINE · PYTHON 3.9 STANDARD LIBRARY"))
body.append(zone(290, ROW2 - 36, 790, BOX_H + 52, "AGENT LOOP · ONE CHAT TURN"))

# Row 1: the data path into memory (accent) and the scored run.
body.append(path(f"M250,{r1} H306"))
body.append(path(f"M520,{r1} H576", ACCENT, "arrow-accent", width=1.6))
body.append(path(f"M790,{r1} H846", ACCENT, "arrow-accent", width=1.6))
body.append(path(f"M1060,{r1} H1116"))

# View rows reach the tools: down from the View, across, down into Tools.
yb = ROW1 + BOX_H
body.append(path(f"M760,{yb} V{292 - 8} Q760,292 768,292 H{900 - 8} Q900,292 900,{292 + 8} V{ROW2 - 4}"))
body.append(label(830, 278, "ROWS AT T"))
# Rule results reach the tools.
body.append(path(f"M1010,{yb} V{ROW2 - 4}"))
body.append(label(1050, 300, "GROUPS"))

# Agent loop: agent calls tools, tools return facts with record IDs.
body.append(path(f"M790,{r2 - 10} H846"))
body.append(path(f"M850,{r2 + 10} H794", MUTED, "arrow", dash="4,3", width=1))
body.append(path(f"M580,{r2} H524"))
body.append(path(f"M310,{r2} H254"))

# Leena's question enters the agent from below.
yb2 = ROW2 + BOX_H
body.append(path(f"M145,{yb2} V{540 - 8} Q145,540 153,540 H{685 - 8} Q685,540 685,{540 - 8} V{yb2 + 4}", LINK, "arrow-link"))
body.append(label(415, 556, "QUESTION + CLOCK", LINK))

for n in NODES:
    body.append(node(*n))

# Legend strip.
ly = 606
legend = [
    ("focal", "memory everything reads"),
    ("backend", "code"),
    ("input", "data or people"),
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
    (LINK, "arrow-link", None, "user request"),
]:
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    body.append(f'\n  <path d="M{lx},{ly + 6} H{lx + 26}" stroke="{color}" stroke-width="1.2"{dash_attr} marker-end="url(#{marker})"/>')
    body.append(f'\n  <text x="{lx + 34}" y="{ly + 10}" font-family="{MONO}" font-size="9" fill="{SOFT}">{text}</text>')
    lx += 44 + int(5.6 * len(text)) + 20

TITLE = "Renewal agent: code owns the answers, Haiku explains them"
DESC = ("Event logs are folded into an as-of View; a rule engine computes the graded JSON, "
        "and a Haiku agent answers chat questions through read-only tools behind an answer guard.")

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
