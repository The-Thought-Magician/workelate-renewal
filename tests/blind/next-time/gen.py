"""Generates the blind cases. Expected values are written by hand below, never computed."""
import hashlib, json, os, sys, copy

HERE = os.path.dirname(os.path.abspath(__file__))
TABLES = ["access", "chat", "documents", "handoffs", "mail", "policy", "questions",
          "reminders", "signoffs", "staff", "tasks"]


def i(name):
    return "x" + hashlib.sha1(name.encode()).hexdigest()[:12]


O, O2 = "KB", "KC"
R, R2 = "roomkb01", "roomkb02"
T = i("task")
OWNER, LEAD, BACKUP, VP, FIN, ANALYST = (i(n) for n in ("owner", "lead", "backup", "vp", "fin", "analyst"))
EM = {OWNER: "rohan.bhatt.a1@harbor.example", LEAD: "meera.kulkarni.b2@harbor.example",
      BACKUP: "tanvi.sen.c3@harbor.example", VP: "anand.gill.d4@harbor.example",
      FIN: "sunita.verma.e5@harbor.example", ANALYST: "dev.nair.f6@harbor.example"}
SALES = "sales@brightway.example"
DESK = "booking.kolkata@brightway.example"
LOT = "BW-K7"
CONTRACT, RIDER, Q3, Q2 = i("contract"), i("riderA"), i("quote3"), i("quote2")
M3, M2 = i("mail_q3"), i("mail_q2")
POL, POL0 = i("policy_new"), i("policy_old")
SV, SF = i("so_vp"), i("so_fin")
DUE = "2026-12-14T16:00+05:30"
RING = "2026-12-14T15:45+05:30"
QT = "2026-12-14T16:12+05:30"

CONTRACT_TEXT = ("Brightway Travels / Kolkata / Evening shuttle agreement\n"
                 "Schedule BW-K7. Service for the evening shuttle. Signed by both parties.\n"
                 "Fleet | INR 3,00,000 | month\nRefundable deposit | INR 90,000 | once\n"
                 "Eight scheduled vehicles. Standby capacity is priced in the signed riders.\n"
                 "Only offers from sales@brightway.example count.\n"
                 "Write to booking.kolkata@brightway.example before 2026-12-14T18:00+05:30 to keep 10 buses "
                 "available until 2026-12-15T18:00+05:30. Only the assigned buyer or procurement lead can "
                 "exercise this option. Use HOLD followed by the schedule code. This only reserves capacity. "
                 "A price change requires separate signatures. A draft or delivery failure has no effect.")
RIDER_TEXT = ("Change A. Replace earlier copies of this rider. One standby bus for the evening shuttle.\n"
              "Standby vehicles | INR 20,000 | month\nOne-time fit-out | INR 30,000 | once")


def quote_text(fleet, dispatch, mob):
    return ("Tariff letter BW-K7. Quoted separately. Prices exclude taxes. Service is for twelve months. "
            "Dispatch is mandatory. Tracking is optional.\n"
            "Fleet | INR %s | month\nDispatch | INR %s | month\nMobilisation | INR %s | once\n"
            "Optional GPS | INR 7,000 | month\nRefundable deposit | INR 90,000 | once" % (fleet, dispatch, mob))


AGREEMENT = {"source": CONTRACT, "riders": [RIDER], "lot": LOT, "desk": DESK,
             "cutoff": "2026-12-14T18:00+05:30", "original": 3600000, "current": 3840000}
PRICE3 = {"quote": Q3, "letter": M3, "annual": 4320000, "increase": 480000, "bps": 1250, "year_one": 4380000}
PRICE2 = {"quote": Q2, "letter": M2, "annual": 4224000, "increase": 384000, "bps": 1000, "year_one": 4274000}


def staff_rows(org):
    rows = []
    for sid, role, nm in ((OWNER, "buyer", "Rohan Bhatt"), (LEAD, "lead", "Meera Kulkarni"),
                          (BACKUP, "backup", "Tanvi Sen"), (VP, "vp", "Anand Gill"),
                          (FIN, "finance", "Sunita Verma"), (ANALYST, "analyst", "Dev Nair")):
        rows.append({"id": sid, "org": org, "name": nm, "email": EM[sid], "role": role, "active": True})
    return rows


# record helpers
def mail(name, at, sender=None, to=DESK, body=None, delivery="delivered", files=None, org=O, room=R,
         subject="Hold request", thread=None, id=None):
    return {"id": id or i(name), "org": org, "room": room, "at": at, "thread": thread or i("th" + name),
            "sender": sender or EM[OWNER], "to": to, "subject": subject,
            "body": body or ("HOLD %s / Evening shuttle\nPlease keep the vehicles for the evening run." % LOT),
            "delivery": delivery, "files": files or []}


def rem(name, at, owner, due, status, task=T, org=O, room=R):
    return {"id": i(name), "org": org, "room": room, "at": at, "task": task, "owner": owner,
            "due": due, "status": status}


def chat(name, at, writer, text, link=T, org=O, room=R):
    return {"id": i(name), "org": org, "room": room, "at": at, "writer": writer, "text": text, "link": link}


def ho(name, at, to, status, task=T, org=O, room=R):
    return {"id": i(name), "org": org, "room": room, "at": at, "task": task, "to": to, "status": status}


def so(id_, at, by, quote, decision, org=O, room=R):
    return {"id": id_, "org": org, "room": room, "at": at, "quote": quote, "by": by, "decision": decision}


def pol(id_, at, max_bps, lim, org=O, room=R, vp=VP, fin=FIN, note="Route any increase above either limit to the VP for an explicit exception. A Finance release is still required."):
    return {"id": id_, "org": org, "room": room, "at": at, "vp": vp, "finance": fin,
            "max_bps": max_bps, "year_one_limit": lim, "note": note}


def quote_doc(id_, rev, text, eff, at, org=O, room=R, access_ends=None, status="issued", lot=LOT, parent=CONTRACT, title=None):
    return {"id": id_, "org": org, "room": room, "at": at, "kind": "quotation",
            "title": title or "Brightway Travels / Tariff r%d" % rev, "author": None, "docket": i("file" + id_),
            "parent": parent, "status": status, "effective": eff, "text": text, "revision": rev,
            "lot": lot, "access_ends": access_ends}


def base():
    t = {k: [] for k in TABLES}
    t["staff"] = staff_rows(O)
    t["access"] = [{"id": i("acc"), "org": O, "room": R, "at": "2026-12-01T09:00+05:30", "viewer": LEAD, "state": "grant"}]
    t["tasks"] = [{"id": T, "org": O, "room": R, "at": "2026-12-12T09:00+05:30", "source": CONTRACT,
                   "origin": i("origin"), "owner": OWNER, "due": "2026-12-14T10:30+00:00",
                   "title": "Confirm shuttle hold with Brightway",
                   "summary": "I will send the written hold request to the booking desk by the due time."}]
    t["documents"] = [
        {"id": CONTRACT, "org": O, "room": R, "at": "2026-08-01T10:00+05:30", "kind": "contract",
         "title": "Brightway Travels / Kolkata / Evening shuttle agreement SIGNED", "author": None,
         "docket": i("fileC"), "parent": None, "status": "signed", "effective": "2026-08-05T09:00+05:30",
         "text": CONTRACT_TEXT},
        {"id": RIDER, "org": O, "room": R, "at": "2026-12-05T10:00+00:00", "kind": "amendment",
         "title": "Brightway Travels / Kolkata / Evening shuttle agreement / Rider A", "author": None,
         "docket": i("fileA"), "parent": CONTRACT, "status": "signed", "effective": "2026-12-06T09:00+05:30",
         "text": RIDER_TEXT, "series": "A"},
        quote_doc(Q3, 3, quote_text("3,50,000", "10,000", "60,000"), "2026-12-13T09:00+05:30",
                  "2026-12-13T03:00+00:00"),
    ]
    t["mail"] = [mail("mq3", "2026-12-13T04:00+00:00", sender=SALES, to=EM[LEAD], delivery="received",
                      files=[Q3], id=M3, subject="Evening shuttle renewal",
                      body="The fleet increase is 16.7%. Please read the attached fee schedule.")]
    t["policy"] = [pol(POL0, "2026-12-02T09:00+05:30", 900, 4000000, note="Old delegation."),
                   pol(POL, "2026-12-10T09:00+05:30", 1500, 5000000)]
    return t


def approvals(vote_vp=True, vote_fin=True):
    r = []
    if vote_vp:
        r.append(so(SV, "2026-12-14T09:00+05:30", VP, Q3, "approved"))
    if vote_fin:
        r.append(so(SF, "2026-12-14T03:35+00:00", FIN, Q3, "cleared"))
    return r


def E(qid, state, action, reminder, ring=RING, ledger=None, owner=OWNER, handoff=None, receipt=None,
      price=None, due=DUE, **ap):
    a = {"instruction": None, "paused": False, "policy": POL, "vp": None, "finance": None,
         "over_limit": False, "cleared": False}
    a.update(ap)
    return {"q": qid,
            "agreement": AGREEMENT, "price": price or PRICE3, "approval": a,
            "followup": {"owner": owner, "handoff": handoff, "due": due, "state": state, "receipt": receipt},
            "next": {"action": action, "reminder": reminder, "ring": ring, "ledger": ledger}}


def NULLS(qid):
    return {"q": qid, "agreement": None, "price": None, "approval": None, "followup": None, "next": None}


CASES = []


class Case:
    def __init__(self, cid):
        self.cid, self.t, self.qs, self.exp, self.notes, self.amb = cid, base(), [], [], [], []
        CASES.append(self)

    def q(self, n, at, expected_fn, note, viewer=LEAD, task=T):
        qid = i(self.cid + n)
        self.t["questions"].append({"id": qid, "org": O, "viewer": viewer, "task": task, "at": at,
                                    "text": "Has anyone secured the shuttle seats? What should we do next?"})
        self.exp.append(expected_fn(qid))
        self.notes.append("- `%s` (%s, %s): %s" % (n, qid, at, note))

    def ambiguous(self, text):
        self.amb.append("AMBIGUOUS: " + text)


def mk(cid):
    return Case(cid)


R1 = lambda: rem("rem1", "2026-12-14T09:00+05:30", OWNER, RING, "open")

# 01
c = mk("t01-default-hold-create")
c.q("a", "2026-12-14T15:30+05:30", lambda q: E(q, "open", "request_hold", "create"),
    "Before the promise, no receipt, no pause, no approvals, no reminder row: default request_hold, create, ring = promise minus 15 min in the future. Rule: 'All other open cases -> request_hold'; 'Use create if none is live'.")
c.q("b", QT, lambda q: E(q, "overdue", "request_hold", "create"),
    "After the promise but before cut-off the ring stays at the original promise minus 15 minutes, even though it has passed. Rule: 'If it has passed, surface the outstanding reminder immediately while preserving its timestamp.'")

# 02
c = mk("t02-receipt-beats-pause")
c.t["mail"].append(mail("rc", "2026-12-14T10:40+00:00"))
c.t["chat"].append(chat("pz", "2026-12-14T15:55+05:30", VP, "Pause supplier contact until the audit is done."))
c.q("a", QT, lambda q: E(q, "late", "closed", "none", ring=None, receipt=i("rc"), instruction=i("pz"), paused=True),
    "Valid receipt (16:10 IST, written in UTC) plus a pause: closed wins. Delivered after the 16:00 promise so late. No reminder row, so none. Rule: table order 'Valid receipt exists -> closed' is first; 'After a receipt ... set ring to null'.")

# 03
c = mk("t03-expiry-vs-pause")
c.t["chat"].append(chat("pz", "2026-12-14T15:00+05:30", VP, "Pause supplier contact for now."))
c.t["reminders"].append(R1())
c.q("a", "2026-12-14T17:59+05:30", lambda q: E(q, "overdue", "pause_contact", "keep", ledger=i("rem1"), instruction=i("pz"), paused=True),
    "One minute before cut-off, no receipt, pause: pause_contact; open reminder matches owner and 15:45 so keep. Rule: 'overdue' before cut-off; 'keep if the owner and reminder time already match'.")
c.q("b", "2026-12-14T18:00+05:30", lambda q: E(q, "expired", "escalate", "cancel", ring=None, ledger=i("rem1"), instruction=i("pz"), paused=True),
    "Exactly at cut-off the booking window is closed (exclusive): expired, escalate beats pause, ring null, live reminder cancelled. Rule: 'expired at the supplier cut-off'; 'No receipt by cut-off -> escalate'; 'After a receipt or expiry ... cancel a live reminder'.")

# 04
c = mk("t04-pause-beats-cleared")
c.t["chat"].append(chat("pz", "2026-12-14T15:57+05:30", VP, "Pause supplier contact until the audit."))
c.t["signoffs"] += approvals()
c.q("a", QT, lambda q: E(q, "overdue", "pause_contact", "create", instruction=i("pz"), paused=True, vp=SV, finance=SF, cleared=True),
    "Pause plus both valid approvals (VP approved, Finance cleared, under limits): pause_contact outranks review_price. Rule: table order rows 3 and 4.")

# 05
c = mk("t05-cleared-review-keep")
c.t["signoffs"] += approvals()
c.t["reminders"].append(R1())
c.q("a", QT, lambda q: E(q, "overdue", "review_price", "keep", ledger=i("rem1"), vp=SV, finance=SF, cleared=True),
    "Cleared approvals, no receipt, no pause: review_price. Open reminder owner and time match: keep. Rule: 'Price has both valid approvals -> review_price'.")

# 06
c = mk("t06-finance-only-hold")
c.t["signoffs"] += approvals(vote_vp=False)
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "create", finance=SF, cleared=False),
    "Only Finance cleared; VP never signed: not cleared, so default request_hold. Rule: 'Both votes are required for cleared'.")

# 07
c = mk("t07-finance-approved-not-cleared")
c.t["signoffs"] += [so(SV, "2026-12-14T09:00+05:30", VP, Q3, "approved"),
                    so(SF, "2026-12-14T09:05+05:30", FIN, Q3, "approved")]
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "create", vp=SV, finance=SF, cleared=False),
    "Finance says approved, not cleared: cleared false, request_hold. Rule: 'Finance must say cleared'.")
c.ambiguous("For a Finance sign-off whose decision is not 'cleared', the GUIDE says 'find the latest sign-off by each officer ... Return sign-off IDs, or null'. Reading A (used): return the id regardless of decision, cleared false. Reading B: finance null. A is used because the id is the latest sign-off and 'cleared' is a separate boolean.")

# 08
c = mk("t08-reminder-other-owner")
c.t["reminders"].append(rem("rem1", "2026-12-14T09:00+05:30", BACKUP, RING, "open"))
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "replace", ledger=i("rem1")),
    "Open row exists with the right time but another owner: replace. Rule: 'replace otherwise'.")

# 09
c = mk("t09-reminder-other-time")
c.t["reminders"].append(rem("rem1", "2026-12-14T09:00+05:30", OWNER, "2026-12-14T15:15+05:30", "open"))
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "replace", ledger=i("rem1")),
    "Open row, right owner, time 15:15 instead of 15:45: replace. Rule: 'keep if the owner and reminder time already match, or replace otherwise'.")

# 10
c = mk("t10-reminder-same-instant-offset")
c.t["reminders"].append(rem("rem1", "2026-12-14T03:30+00:00", OWNER, "2026-12-14T10:15+00:00", "open"))
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "keep", ledger=i("rem1")),
    "Open row due is 10:15 UTC, the same instant as 15:45 IST: keep. Rule: 'Parse the offsets on ISO timestamps before comparing them.'")

# 11
c = mk("t11-reminder-closed-only")
c.t["reminders"].append(rem("rem1", "2026-12-14T09:00+05:30", OWNER, RING, "closed"))
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "create", ledger=i("rem1")),
    "Only a closed row, even one matching owner and time: ledger is its id, nothing is live, create. Rule: 'ledger is the latest recorded reminder ID ... including a closed row. Only an open row is live.'")

# 12
c = mk("t12-reminder-latest-closed-wins")
c.t["reminders"] = [rem("remB", "2026-12-14T10:00+05:30", OWNER, RING, "closed"),
                    rem("remA", "2026-12-14T09:00+05:30", OWNER, RING, "open")]
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "create", ledger=i("remB")),
    "Two rows listed latest-first in the file: older open matching, newer closed. The latest recorded is the closed one, so ledger = it and nothing is live: create. Rule: 'latest recorded reminder ID for that task, including a closed row'.")
c.ambiguous("An older open row exists beneath a newer closed row. Reading A (used): the latest row alone decides, so nothing is live and the action is create. Reading B: any open row is live, so keep. A is used because 'ledger' is defined as the latest row and 'only an open row is live' is read against that row.")

# 13
c = mk("t13-reminder-three-rows-mixed-offsets")
c.t["reminders"] = [rem("rem1", "2026-12-14T03:00+00:00", OWNER, RING, "closed"),
                    rem("rem3", "2026-12-14T12:00+05:30", BACKUP, "2026-12-14T15:00+05:30", "open"),
                    rem("rem2", "2026-12-14T07:00+00:00", OWNER, RING, "open")]
# 07:00 UTC = 12:30 IST, which is later than rem3 at 12:00 IST
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "keep", ledger=i("rem2")),
    "Three rows, file order scrambled. rem2 (07:00 UTC = 12:30 IST) is the latest by instant, not by text order or by the +05:30 clock digits; it is open, owner and time match: keep. Rule: 'latest recorded reminder'; offsets must be parsed.")

# 14
c = mk("t14-reminder-after-question")
c.t["reminders"].append(rem("rem1", "2026-12-14T16:30+05:30", OWNER, RING, "open"))
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "create"),
    "Only reminder row was recorded at 16:30, after the 16:12 question: invisible, ledger null, create. Rule: 'Read only records available by question time' and 'Never let ... future events ... enter the answer'.")

# 15
c = mk("t15-reminder-recorded-at-question")
c.t["reminders"].append(rem("rem1", "2026-12-14T10:42+00:00", OWNER, RING, "open"))
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "keep", ledger=i("rem1")),
    "Reminder row recorded at exactly 10:42 UTC = 16:12 IST: included. Rule: 'Read only records available by question time, including that instant.'")

# 16
c = mk("t16-receipt-at-question-minute")
c.t["mail"].append(mail("rc", "2026-12-14T16:12+05:30"))
c.t["reminders"].append(R1())
c.q("a", QT, lambda q: E(q, "late", "closed", "cancel", ring=None, ledger=i("rem1"), receipt=i("rc")),
    "Receipt delivered exactly at the question minute counts; late because after 16:00; live reminder cancelled, ring null. Rule: 'including that instant'; 'cancel a live reminder'.")

# 17
c = mk("t17-receipt-at-cutoff-excluded")
c.t["mail"].append(mail("rc", "2026-12-14T18:00+05:30"))
c.t["reminders"].append(rem("rem1", "2026-12-14T09:00+05:30", OWNER, RING, "closed"))
c.q("a", "2026-12-14T18:30+05:30", lambda q: E(q, "expired", "escalate", "none", ring=None, ledger=i("rem1")),
    "A message delivered exactly at the cut-off is not a receipt (strictly before). State expired, escalate. Latest reminder row is closed so nothing to cancel: none. Rule: 'until strictly before the cut-off'; 'the booking cut-off [is] exclusive'.")

# 18
c = mk("t18-receipt-last-minute")
c.t["mail"].append(mail("rc", "2026-12-14T17:59+05:30"))
c.q("a", "2026-12-14T17:58+05:30", lambda q: E(q, "overdue", "request_hold", "create"),
    "At 17:58 the 17:59 delivery is a future event: no receipt, overdue. Rule: 'Never let ... future events ... enter the answer'.")
c.q("b", "2026-12-14T18:30+05:30", lambda q: E(q, "late", "closed", "none", ring=None, receipt=i("rc")),
    "Same data at 18:30 (after cut-off): 17:59 is strictly before cut-off so it is a receipt, late; closed even though the question is after the cut-off. Rule: 'Valid receipt exists -> closed' is first in the table.")

# 19
c = mk("t19-handoff-at-question-minute")
c.t["handoffs"].append(ho("h1", "2026-12-14T10:42+00:00", BACKUP, "accepted"))
c.t["reminders"].append(R1())
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "replace", ledger=i("rem1"), owner=BACKUP, handoff=i("h1")),
    "Accepted handoff recorded exactly at the question instant: backup is owner; the open reminder still names the old owner: replace. Rule: 'accepted handoff at the time in question'; 'replace otherwise'.")

# 20
c = mk("t20-handoff-latest-accepted-only")
c.t["handoffs"] = [ho("h3", "2026-12-14T16:13+05:30", LEAD, "accepted"),
                   ho("h2", "2026-12-14T15:00+05:30", LEAD, "proposed"),
                   ho("h1", "2026-12-14T08:30+00:00", BACKUP, "accepted")]
c.t["reminders"].append(rem("rem1", "2026-12-14T09:00+05:30", BACKUP, RING, "open"))
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "keep", ledger=i("rem1"), owner=BACKUP, handoff=i("h1")),
    "Accepted h1 (14:00 IST) stands; proposed h2 changes nothing; accepted h3 is in the future. Reminder for the backup matches: keep. Rule: 'A proposal changes nothing'; 'latest accepted handoff at the time in question'.")

# 21
c = mk("t21-receipt-from-then-owner")
c.t["handoffs"].append(ho("h1", "2026-12-14T16:00+05:30", BACKUP, "accepted"))
c.t["mail"].append(mail("rc", "2026-12-14T15:50+05:30", sender=EM[OWNER]))
c.q("a", QT, lambda q: E(q, "kept", "closed", "none", ring=None, owner=BACKUP, handoff=i("h1"), receipt=i("rc")),
    "Rohan was owner at 15:50 when he sent the hold, so it counts; kept (before 16:00); report the current owner (backup) and handoff. Rule: 'from the then-owner or lead'; 'Report the owner and accepted handoff ID as of the question, even when someone else delivered the message'.")

# 22
c = mk("t22-receipt-from-former-owner-after-handoff")
c.t["handoffs"].append(ho("h1", "2026-12-14T16:00+05:30", BACKUP, "accepted"))
c.t["mail"].append(mail("rc", "2026-12-14T16:05+05:30", sender=EM[OWNER]))
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "create", owner=BACKUP, handoff=i("h1")),
    "After the 16:00 handoff Rohan is no longer owner and is not the lead, so his 16:05 hold is not a receipt. Rule: 'delivered from the then-owner or lead'.")

# 23
c = mk("t23-non-qualifying-mails")
c.t["mail"] += [
    mail("n1", "2026-12-12T08:59+05:30"),
    mail("n2", "2026-12-14T15:00+05:30", delivery="bounced"),
    mail("n3", "2026-12-14T15:01+05:30", body="HOLD BW-K70 / Evening shuttle\nPlease keep the vehicles."),
    mail("n4", "2026-12-14T15:02+05:30", to="desk@brightway.example"),
    mail("n5", "2026-12-14T15:03+05:30", body="hold BW-K7 / Evening shuttle"),
    mail("n6", "2026-12-14T15:04+05:30", sender=EM[ANALYST]),
    mail("n7", "2026-12-14T15:05+05:30", body="Please HOLD BW-K7 / Evening shuttle"),
    mail("n8", "2026-12-14T15:06+05:30", delivery="draft"),
    mail("n9", "2026-12-14T15:07+05:30", body="HOLD BW-K7 Evening shuttle"),
]
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "create"),
    "Nine near-miss mails: before task creation, bounced, wrong lot, wrong desk, lowercase hold, analyst sender, text before HOLD, draft, missing ' / '. None is a receipt. Rule: reservation counting conditions.")
c.ambiguous("n5 uses lowercase 'hold'. The GUIDE says the body 'must start with HOLD <exact lot> / ', which is read here as exact, case-sensitive. A case-insensitive reading would make n5 a receipt.")

# 24
c = mk("t24-receipt-at-task-creation-from-lead")
c.t["mail"].append(mail("rc", "2026-12-12T03:30+00:00", sender=EM[LEAD]))
c.q("a", QT, lambda q: E(q, "kept", "closed", "none", ring=None, receipt=i("rc")),
    "Hold sent by the lead exactly at task creation (09:00 IST written as 03:30 UTC): valid (inclusive start), kept. Rule: 'from task creation until strictly before the cut-off'; 'from the then-owner or lead'.")

# 25 isolation org
c = mk("t25-isolation-other-org")
c.t["tasks"].append(dict(copy.deepcopy(c.t["tasks"][0]), org=O2, owner=BACKUP))
c.t["staff"] += staff_rows(O2)
c.t["access"].append({"id": i("acc2"), "org": O2, "room": R, "at": "2026-12-01T09:00+05:30", "viewer": LEAD, "state": "grant"})
c.t["mail"] += [mail("o_rc", "2026-12-14T15:00+05:30", org=O2),
                mail("o_q9", "2026-12-14T03:00+00:00", sender=SALES, to=EM[LEAD], delivery="received",
                     files=[i("o_quote9")], org=O2)]
c.t["documents"].append(quote_doc(i("o_quote9"), 9, quote_text("1,00,000", "1,000", "0"),
                                  "2026-12-14T09:00+05:30", "2026-12-14T03:00+00:00", org=O2))
c.t["chat"].append(chat("o_pz", "2026-12-14T15:57+05:30", VP, "Pause supplier contact until the audit.", org=O2))
c.t["handoffs"].append(ho("o_h", "2026-12-14T15:00+05:30", BACKUP, "accepted", org=O2))
c.t["reminders"].append(rem("o_rem", "2026-12-14T15:00+05:30", BACKUP, RING, "open", org=O2))
c.t["signoffs"] += [so(i("o_sv"), "2026-12-14T09:00+05:30", VP, Q3, "approved", org=O2),
                    so(i("o_sf"), "2026-12-14T09:05+05:30", FIN, Q3, "cleared", org=O2)]
c.t["policy"].append(pol(i("o_pol"), "2026-12-13T09:00+05:30", 100, 1000, org=O2))
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "create"),
    "Another org has the same task id, room id, lot, emails, staff ids with a receipt, pause, handoff, reminder, sign-offs, stricter policy and a higher quote revision. None may enter the answer. Rule: 'All subsequent records must belong to the same org and room'; 'Never let another organisation's data ... enter the answer'.")

# 26 isolation room
c = mk("t26-isolation-other-room")
c.t["mail"] += [mail("o_rc", "2026-12-14T15:00+05:30", room=R2),
                mail("o_q9", "2026-12-14T03:00+00:00", sender=SALES, to=EM[LEAD], delivery="received",
                     files=[i("o_quote9")], room=R2)]
c.t["documents"].append(quote_doc(i("o_quote9"), 9, quote_text("1,00,000", "1,000", "0"),
                                  "2026-12-14T09:00+05:30", "2026-12-14T03:00+00:00", room=R2))
c.t["chat"].append(chat("o_pz", "2026-12-14T15:57+05:30", VP, "Pause supplier contact until the audit.", room=R2))
c.t["handoffs"].append(ho("o_h", "2026-12-14T15:00+05:30", BACKUP, "accepted", room=R2))
c.t["reminders"].append(rem("o_rem", "2026-12-14T15:00+05:30", BACKUP, RING, "open", room=R2))
c.t["signoffs"] += [so(i("o_sv"), "2026-12-14T09:00+05:30", VP, Q3, "approved", room=R2),
                    so(i("o_sf"), "2026-12-14T09:05+05:30", FIN, Q3, "cleared", room=R2)]
c.t["policy"].append(pol(i("o_pol"), "2026-12-13T09:00+05:30", 100, 1000, room=R2))
c.t["access"].append({"id": i("acc2"), "org": O, "room": R2, "at": "2026-12-01T09:00+05:30", "viewer": OWNER, "state": "grant"})
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "create"),
    "Same org, a different room carries a receipt, pause, handoff, reminder, sign-offs, stricter policy and a higher quote. All ignored. Rule: 'All subsequent records must belong to the same org and room'.")

# 27 duplicates a
c = mk("t27-duplicate-records")
h = ho("h1", "2026-12-14T15:00+05:30", BACKUP, "accepted")
r = rem("rem1", "2026-12-14T09:00+05:30", BACKUP, RING, "open")
c.t["handoffs"] = [h, copy.deepcopy(h)]
c.t["reminders"] = [r, copy.deepcopy(r)]
sg = approvals()
c.t["signoffs"] = sg + copy.deepcopy(sg)
c.q("a", QT, lambda q: E(q, "overdue", "review_price", "keep", ledger=i("rem1"), owner=BACKUP, handoff=i("h1"), vp=SV, finance=SF, cleared=True),
    "Handoff, open reminder and both sign-offs each appear twice with the same id. One reminder, same ids. Rule: 'only one visible reminder per organisation and task'; 'Show how a duplicate event is handled'.")
c.q("b", QT, lambda q: E(q, "overdue", "review_price", "keep", ledger=i("rem1"), owner=BACKUP, handoff=i("h1"), vp=SV, finance=SF, cleared=True),
    "Second question with a different id at the same instant: output identical to the first apart from q. Rule: 'Replaying an unchanged request should produce the same proposal'.")

# 28 duplicates b
c = mk("t28-duplicate-receipt")
m1 = mail("rcA", "2026-12-14T15:40+05:30", sender=EM[LEAD])
m2 = mail("rcB", "2026-12-14T15:55+05:30")
r = rem("rem1", "2026-12-14T09:00+05:30", OWNER, RING, "open")
c.t["mail"] += [m2, m1, copy.deepcopy(m1), copy.deepcopy(m2)]
c.t["reminders"] = [r, copy.deepcopy(r)]
c.q("a", QT, lambda q: E(q, "kept", "closed", "cancel", ring=None, ledger=i("rem1"), receipt=i("rcA")),
    "Two valid holds (15:40 and 15:55), each repeated, file order scrambled. First qualifying delivery by time is rcA; kept; one live reminder cancelled once. Rule: 'Use the first qualifying delivery ID as receipt'.")

# 29 due exact
c = mk("t29-receipt-at-promise-kept")
c.t["mail"].append(mail("rc", "2026-12-14T10:30+00:00"))
c.q("a", QT, lambda q: E(q, "kept", "closed", "none", ring=None, receipt=i("rc")),
    "Delivered at 10:30 UTC = exactly the 16:00 IST promise: kept. Rule: 'Report kept if delivered by the promised time, late if afterwards'.")

# 30 due exact no receipt
c = mk("t30-no-receipt-at-promise")
c.q("a", "2026-12-14T16:00+05:30", lambda q: E(q, "open", "request_hold", "create"),
    "No receipt exactly at the promise time: open. Rule: 'With no receipt use open through the due time, then overdue'.")
c.q("b", "2026-12-14T16:01+05:30", lambda q: E(q, "overdue", "request_hold", "create"),
    "One minute after the promise: overdue. Rule: same sentence.")
c.ambiguous("'open through the due time' at exactly the due instant. Reading A (used): still open (through includes the instant, matching 'kept if delivered by the promised time'). Reading B: overdue from the due instant. The next group is identical either way; only followup.state differs.")

# 31 pause replaced
c = mk("t31-pause-replaced-by-later-vp-message")
c.t["chat"] += [chat("pz", "2026-12-14T15:00+05:30", VP, "Pause supplier contact until the audit."),
                chat("lead_pz", "2026-12-14T15:20+05:30", LEAD, "Pause supplier contact please."),
                chat("res", "2026-12-14T10:00+00:00", VP, "Resume. Go ahead with the hold request only."),
                chat("other", "2026-12-14T15:45+05:30", VP, "Pause supplier contact", link=i("other_task"))]
c.q("a", QT, lambda q: E(q, "overdue", "request_hold", "create", instruction=i("res"), paused=False),
    "VP paused at 15:00, a non-VP also wrote a pause, the VP later wrote a resume at 15:30 IST, and a VP pause on another task is the newest overall. Instruction is the later VP message on this task; not paused. Rule: 'paused until a later instruction from the same VP on the same task replaces it'.")

# 32 pause boundary
c = mk("t32-pause-at-question-minute")
c.t["chat"].append(chat("pz", "2026-12-14T10:42+00:00", VP, "Pause supplier contact until Monday review."))
c.q("a", "2026-12-14T16:11+05:30", lambda q: E(q, "overdue", "request_hold", "create"),
    "One minute before the pause message exists: no instruction, not paused. Rule: 'Read only records available by question time'.")
c.q("b", QT, lambda q: E(q, "overdue", "pause_contact", "create", instruction=i("pz"), paused=True),
    "Pause recorded exactly at the question instant: included, pause_contact. Rule: 'including that instant'.")

# 33 access revoke
c = mk("t33-access-revoked-at-question")
c.t["access"].append({"id": i("acc_rev"), "org": O, "room": R, "at": "2026-12-14T16:12+05:30", "viewer": LEAD, "state": "revoke"})
c.q("a", "2026-12-14T16:11+05:30", lambda q: E(q, "overdue", "request_hold", "create"),
    "Revocation not yet recorded: lead is authorised.")
c.q("b", QT, lambda q: NULLS(q),
    "Revocation recorded exactly at the question minute: access ended (exclusive), all five groups null. Rule: 'Without a current grant return null for all five groups'; 'revocations ... are exclusive'.")
c.q("c", "2026-12-14T16:11+05:30", lambda q: NULLS(q),
    "The owner has no grant row at all: all null (the lead's grant does not transfer).", viewer=OWNER)

# 34 access_ends
c = mk("t34-quote-access-ends")
c.t["documents"].append(quote_doc(Q2, 2, quote_text("3,40,000", "12,000", "50,000"), "2026-12-12T09:00+05:30",
                                  "2026-12-12T03:00+00:00"))
c.t["mail"].append(mail("mq2", "2026-12-12T04:00+00:00", sender=SALES, to=EM[LEAD], delivery="received",
                        files=[Q2], id=M2, subject="Evening shuttle renewal",
                        body="The fleet increase is 13.3%. Please read the attached fee schedule."))
c.t["documents"][2]["access_ends"] = "2026-12-14T10:42+00:00"
c.q("a", "2026-12-14T16:11+05:30", lambda q: E(q, "overdue", "request_hold", "create"),
    "Revision 3 is still eligible one minute before its access_ends; highest revision wins.")
c.q("b", QT, lambda q: E(q, "overdue", "request_hold", "create", price=PRICE2),
    "Exactly at access_ends the quote is blocked even though its email remains; the next eligible is revision 2 (annual 4,224,000, increase 384,000, 1000 bps, year-one 4,274,000). Rule: 'Block a quote at access_ends'; 'Choose the highest eligible revision'.")

# 35 cutoff in UTC
c = mk("t35-cutoff-written-in-utc")
c.q("a", "2026-12-14T12:29+00:00", lambda q: E(q, "overdue", "request_hold", "create"),
    "12:29 UTC is 17:59 IST: not yet expired.")
c.q("b", "2026-12-14T12:30+00:00", lambda q: E(q, "expired", "escalate", "none", ring=None),
    "12:30 UTC is exactly the 18:00 IST cut-off: expired, escalate, no live reminder so none. Rule: 'Parse the offsets'; 'expired at the supplier cut-off'.")


def write():
    for c in CASES:
        d = os.path.join(HERE, c.cid)
        os.makedirs(d, exist_ok=True)
        for k in TABLES:
            with open(os.path.join(d, k + ".jsonl"), "w") as f:
                for row in c.t[k]:
                    f.write(json.dumps(row, separators=(",", ":")) + "\n")
        with open(os.path.join(d, "expected.jsonl"), "w") as f:
            for row in c.exp:
                f.write(json.dumps(row, separators=(",", ":")) + "\n")
        with open(os.path.join(d, "CASE.md"), "w") as f:
            f.write("\n".join(c.notes + c.amb) + "\n")


if __name__ == "__main__":
    write()
    print(len(CASES), "cases", sum(len(c.exp) for c in CASES), "questions")
