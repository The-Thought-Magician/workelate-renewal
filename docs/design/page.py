"""Build docs/design/index.html. Run: python3 docs/design/page.py docs/design/index.html"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path.home() / ".claude-aesopic/skills/diagram-design/scripts"))

from design_page import Alt, Edge, Lane, Msg, Node, architecture, build, sequence  # noqa: E402

ANSWER_LANES = [
    Lane("Read", [Node("data", "Data folder", "event logs"),
                  Node("index", "Byte-offset index", "one room|at a time", 1),
                  Node("view", "As-of view", "recorded by then|in force then|asker has access", 2),
                  Node("dedupe", "Dedupe", "by organisation|and ID", 3)]),
    Lane("Answer", [Node("rules", "Rules", "no model"),
                    Node("groups", "Answer groups", "computed in code", 1),
                    Node("file", "Answer file", "one line each", 2, focal=True),
                    Node("check", "Checker", "20 of 20|both sizes", 3)]),
    Lane("Live", [Node("event", "Live event", "one new record"),
                  Node("seen", "Seen before?", "", 1, decision=True),
                  Node("overlay", "Overlay folder", "input kept as is", 2),
                  Node("room", "Recompute", "touched room", 3)]),
]
ANSWER_EDGES = [
    Edge("data", "index", "files"), Edge("index", "view", "a room"),
    Edge("view", "dedupe", "rows"), Edge("dedupe", "rules", "clean rows", accent=True),
    Edge("rules", "groups", "facts"), Edge("groups", "file", "answers", accent=True),
    Edge("file", "check", "file"),
    Edge("event", "seen", "record"), Edge("seen", "overlay", "no"),
    Edge("seen", "event", "yes", dashed=True),
    Edge("overlay", "room", "record"), Edge("room", "rules", "answers", dashed=True),
]

HOST_LANES = [
    Lane("Browser", [Node("person", "One person", "password sign-in"),
                     Node("gate", "Password gate", "12 hour session", 1, decision=True)]),
    Lane("View project", [Node("calls", "Server calls", "holds the key|calls the API", 1, focal=True)]),
    Lane("API project", [Node("open", "Open routes", "health, questions|tasks, answer", 0),
                         Node("keyed", "Keyed routes", "chat, record|timeline", 1),
                         Node("cap", "Under cap?", "USD 0.50 a day", 2, decision=True),
                         Node("llm", "Model call", "Gemini 3.1|Flash-Lite", 3)]),
    Lane("Fallback", [Node("ev", "Live events", "always refused|when hosted", 0),
                      Node("plain", "Plain facts", "no model call", 2)]),
]
HOST_EDGES = [
    Edge("person", "gate", "login"), Edge("gate", "calls", "signed in"),
    Edge("calls", "open", "no key"), Edge("calls", "keyed", "with key", accent=True),
    Edge("keyed", "cap", "chat"), Edge("cap", "llm", "yes"),
    Edge("cap", "plain", "no", dashed=True),
]

ACTORS = ["Asker", "Code", "Model", "Guard"]
ITEMS = [
    Msg("Asker", "Code", "Question"),
    Msg("Code", "Code", "Compute the answer|no model"),
    Msg("Code", "Code", "Write labelled|fact lines"),
    Msg("Code", "Model", "Fact lines in one call|cached, daily cap", accent=True),
    Msg("Model", "Code", "Reply in words", back=True),
    Msg("Code", "Guard", "Check figures, record IDs|names, yes or no facts"),
    Alt("every fact matches", [Msg("Guard", "Asker", "Send the reply", accent=True)],
        "a fact fails", [Msg("Guard", "Asker", "Send the plain facts")]),
]

CHANGES = [
    ["Graded answers", "A model could write them", "Code computes every answer, no model"],
    ["Reading data", "Scan every table per question", "Read one organisation and room at a time"],
    ["Live update", "Edit the input files", "Add to an overlay, recompute one room"],
    ["Repeat events", "Could apply twice", "Same organisation and ID counts once"],
    ["Model role", "Could state facts itself", "Only words computed facts"],
    ["Model output", "Shown as written", "Guard checks it, else plain facts"],
    ["Drafts", "Could be sent", "Templates and simulations, never sent"],
    ["Hosting", "One open service", "Password view calls the API with the key"],
    ["Agent mode", "Model writes the answer", "Model calls one answer tool, code writes it"],
]
RESULTS = (["People", "Approach", "Seconds", "Peak MiB", "After one update", "Checker"], [
    ["1,000", "Full scan", "0.07", "15.8", "0.07 s, full re-run", "20/20"],
    ["1,000", "Indexed", "0.05", "13.1", "0.04 s cold, 0.0013 s warm", "20/20"],
    ["10,000", "Full scan", "4.22", "45.1", "4.30 s, full re-run", "20/20"],
    ["10,000", "Indexed", "0.27", "16.4", "0.11 s cold, 0.0010 s warm", "20/20"],
    ["1,000", "Gemini alone", "200", "remote", "USD 0.10 a run", "0.40/20"],
    ["1,000", "Agent mode, Gemini", "268", "remote", "USD 0.04 a run", "20/20"],
])

if __name__ == "__main__":
    build(Path(sys.argv[1]), "Renewal agent design",
          "Code computes every graded answer from an as-of view, and a model only words the facts.",
          [("Answer path", architecture("answer", "Answer path", ANSWER_LANES, ANSWER_EDGES)),
           ("Explanation path", sequence("explain", "Explanation path", ACTORS, ITEMS)),
           ("Hosting", architecture("hosting", "Hosting", HOST_LANES, HOST_EDGES))],
          CHANGES, RESULTS)
    out = Path(sys.argv[1])
    html = out.read_text()
    for old, new in (("<h2>What changes from development</h2>", "<h2>Design choices</h2>"),
                     (">Change</th>", ">Choice</th>"),
                     (">Development</th>", ">Simpler option</th>"),
                     (">Now</th>", ">What I built</th>"),
                     ):
        html = html.replace(old, new)
    out.write_text(html)
