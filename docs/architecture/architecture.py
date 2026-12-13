"""Draw docs/architecture/architecture.html and hosting.html: the Renewal agent as built.

Run `python3 docs/architecture/architecture.py`, then export each PNG with the diagram-design skill's
scripts/export_png.py. Edit this script, never the HTML or PNG by hand.
"""
from pathlib import Path

PAPER, INK, MUTED, SOFT = "#ffffff", "#1b2733", "#5b6b7c", "#5b6b7c"
ACCENT, ACCENT_TINT, LINK = "#b4530a", "#fdf3e7", "#2e5aa8"
SANS = "'Geist', system-ui, sans-serif"
MONO = "'Geist Mono', ui-monospace, monospace"
W, H = 1320, 620
BOX_W, BOX_H = 210, 84
ROW1, ROW2 = 120, 380

TREAT = {
    "input": ("rgba(91,107,124,0.10)", SOFT, None),
    "backend": ("#ffffff", INK, None),
    "focal": (ACCENT_TINT, ACCENT, None),
    "store": ("rgba(27,39,51,0.05)", MUTED, None),
    "guard": ("rgba(27,39,51,0.04)", INK, "4,4"),
    "off": ("#ffffff", MUTED, "2,3"),
}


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


def zone(x, y, w, h, text, right=False):
    lw = 16 + 6.4 * len(text)
    lx = x + w - 16 - lw if right else x + 16
    return f"""
  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="rgba(27,39,51,0.02)" stroke="rgba(27,39,51,0.10)" stroke-width="0.8"/>
  <rect x="{lx}" y="{y + 4}" width="{lw:.1f}" height="12" rx="2" fill="{PAPER}"/>
  <text x="{lx + lw / 2:.1f}" y="{y + 13}" text-anchor="middle" font-family="{MONO}" font-size="7.5" letter-spacing="0.14em" fill="{SOFT}">{text}</text>"""


def legend(ly, kinds, lines):
    out = []
    lx = 40
    for kind, text in kinds:
        fill, stroke, dash = TREAT[kind]
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        out.append(f'\n  <rect x="{lx}" y="{ly}" width="16" height="12" rx="2" fill="{fill}" stroke="{stroke}"{dash_attr}/>')
        out.append(f'\n  <text x="{lx + 22}" y="{ly + 10}" font-family="{MONO}" font-size="9" fill="{SOFT}">{text}</text>')
        lx += 34 + int(5.6 * len(text)) + 20
    for color, marker, dash, text in lines:
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        out.append(f'\n  <path d="M{lx},{ly + 6} H{lx + 26}" stroke="{color}" stroke-width="1.2"{dash_attr} marker-end="url(#{marker})"/>')
        out.append(f'\n  <text x="{lx + 34}" y="{ly + 10}" font-family="{MONO}" font-size="9" fill="{SOFT}">{text}</text>')
        lx += 44 + int(5.6 * len(text)) + 20
    return out


def page(name, title, eyebrow, desc, body):
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title}</title>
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
    <p class="eyebrow">{eyebrow}</p>
    <h1>{title}</h1>
    <div class="diagram-container">
      <svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="{name}-title {name}-desc">
        <title id="{name}-title">{title}</title>
        <desc id="{name}-desc">{desc}</desc>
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
    Path(__file__).with_name(name + ".html").write_text(html, encoding="utf-8")


r1 = ROW1 + BOX_H // 2
r2 = ROW2 + BOX_H // 2
yb = ROW1 + BOX_H
yb2 = ROW2 + BOX_H

# ---------------------------------------------------------------- architecture: graded path and explanation path
nodes = [
    ("live", 40, ROW1, BOX_W, "input", "LIVE", "Live overlay", "events go to an overlay folder", "input never modified · dedupe"),
    ("index", 310, ROW1, BOX_W, "backend", "CODE", "Byte-offset index", "one partition at a time", "reads the folder, no model"),
    ("view", 580, ROW1, BOX_W, "backend", "CODE", "As-of View", "View(org, room, viewer, T)", "recorded ≤ T · in force at T"),
    ("rules", 850, ROW1, BOX_W, "backend", "CODE", "Rule engine", "5 answer groups, in code", "evidence · claims · drafts"),
    ("jsonl", 1090, ROW1, 190, "focal", "GRADED", "Answer file", "605/605 · 6005/6005", "20/20 both sizes · cost 0"),
    ("tools", 310, ROW2, BOX_W, "backend", "CODE", "Read-only tools", "over the as-of View", "viewer and clock in, IDs out"),
    ("facts", 580, ROW2, BOX_W, "backend", "CODE", "Fact lines", "labelled, reserved first", "names, approvals, claims"),
    ("gemini", 850, ROW2, BOX_W, "backend", "LLM", "Gemini 3.1 Flash-Lite", "words only, via REST", "cached · cost log · daily cap"),
    ("guard", 1090, ROW2, 190, "guard", "GUARD", "Answer guard", "figures, IDs, names, yes/no", "fails: fact lines, blocked"),
]
body = []
body.append(zone(20, ROW1 - 36, 1280, BOX_H + 52, "GRADED PATH · NO MODEL · PYTHON STANDARD LIBRARY"))
body.append(zone(290, ROW2 - 36, 1010, BOX_H + 52, "EXPLANATION PATH · CHAT ONLY · TEMPLATE DRAFTS, SIMULATION ONLY", right=True))
body.append(path(f"M250,{r1} H306", ACCENT, "arrow-accent", width=1.6))
body.append(path(f"M520,{r1} H576", ACCENT, "arrow-accent", width=1.6))
body.append(path(f"M790,{r1} H846", ACCENT, "arrow-accent", width=1.6))
body.append(path(f"M1060,{r1} H1086", ACCENT, "arrow-accent", width=1.6))
body.append(label(280, r1 - 12, "EVENT"))
# the View feeds the tools
body.append(path(f"M640,{yb} V{292 - 8} Q640,292 632,292 H{415 + 8} Q415,292 415,{292 + 8} V{ROW2 - 4}"))
body.append(label(528, 278, "ROWS AT T"))
body.append(path(f"M520,{r2} H576"))
body.append(path(f"M790,{r2} H846"))
body.append(path(f"M1060,{r2} H1086"))
# the reply leaves the guard
body.append(path(f"M1185,{yb2} V{yb2 + 40}", MUTED, "arrow", dash="4,3", width=1))
body.append(label(1185, yb2 + 54, "REPLY, OR FACT LINES"))
for n in nodes:
    body.append(node(*n))
body += legend(
    570,
    [("focal", "graded output"), ("backend", "code"), ("input", "events in"), ("guard", "check")],
    [(ACCENT, "arrow-accent", None, "graded path"), (MUTED, "arrow", None, "call"), (MUTED, "arrow", "4,3", "reply")],
)
page(
    "architecture",
    "Renewal agent: code computes the graded answers, the model only explains",
    "Architecture · WorkElate Renewal",
    "The folder is read through a byte-offset index into an as-of View and a rule engine writes the graded file with no model. "
    "For chat, read-only tools over the View feed fact lines to Gemini 3.1 Flash-Lite, and an answer guard checks the text. "
    "Live events go to an overlay folder, never the input.",
    body,
)

# ---------------------------------------------------------------- hosting: two Vercel projects, public and keyed routes
H = 560
ROW2 = 340
r2 = ROW2 + BOX_H // 2
yb2 = ROW2 + BOX_H
nodes = [
    ("person", 40, ROW1, BOX_W, "input", "USER", "One person", "browser", "system theme, toggle"),
    ("gate", 310, ROW1, BOX_W, "guard", "GATE", "Password gate", "proxy.ts · 12 h cookie", "every other route redirects"),
    ("routes", 580, ROW1, BOX_W, "backend", "SERVER", "Next.js routes", "server-side calls only", "holds API address and key"),
    ("public", 310, ROW2, BOX_W, "backend", "PUBLIC", "Open routes", "/health /questions /tasks", "/answer · no model call"),
    ("keyed", 580, ROW2, BOX_W, "focal", "KEYED", "Keyed routes", "/chat /record", "need X-Renewal-Key"),
    ("gemini2", 850, ROW2, BOX_W, "backend", "LLM", "Gemini 3.1 Flash-Lite", "only behind /chat", "$0.50 a day per instance"),
    ("event", 1090, ROW2, 190, "off", "OFF", "/event", "403 when hosted", "live updates stay local"),
]
body = []
body.append(zone(20, ROW1 - 36, 790, BOX_H + 52, "VERCEL PROJECT 2 · web/ · NEXT.JS 16, SHADCN/UI, ASSISTANT-UI"))
body.append(zone(290, ROW2 - 36, 1010, BOX_H + 52, "VERCEL PROJECT 1 · api/index.py · RATE LIMIT 60 A MINUTE · 64 KB BODY", right=True))
body.append(path(f"M250,{r1} H306", LINK, "arrow-link"))
body.append(path(f"M520,{r1} H576", LINK, "arrow-link"))
body.append(label(280, r1 - 12, "LOGIN"))
body.append(path(f"M740,{yb} V{ROW2 - 4}", ACCENT, "arrow-accent", width=1.6))
body.append(label(740, 270, "WITH THE KEY"))
body.append(path(f"M600,{yb} V254 Q600,262 592,262 H423 Q415,262 415,270 V{ROW2 - 4}"))
body.append(label(510, 262, "NO KEY"))
body.append(path(f"M790,{r2} H846"))
for n in nodes:
    body.append(node(*n))
body += legend(
    520,
    [("focal", "needs the key"), ("backend", "code"), ("guard", "gate"), ("off", "off"), ("input", "person")],
    [(LINK, "arrow-link", None, "browser to view"), (ACCENT, "arrow-accent", None, "view to API with key"), (MUTED, "arrow", None, "call")],
)
page(
    "hosting",
    "Hosting: a private view on Vercel calls the Python API on Vercel",
    "Hosting · WorkElate Renewal",
    "A password gate protects the Next.js view, whose server calls the Python API. "
    "The API has open routes, keyed routes that need X-Renewal-Key, and the event route is off when hosted.",
    body,
)
