"""Generates the blind cases. Which documents win is chosen by hand per question;
the helper below only does the arithmetic (Fractions, halves away from zero)."""
import hashlib, json, os, math
from datetime import datetime, timedelta
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
ORG = "KR"
TABLES = ["access", "chat", "documents", "handoffs", "mail", "policy", "questions",
          "reminders", "signoffs", "staff", "tasks"]


def nid(*parts):
    return "x" + hashlib.sha1("/".join(parts).encode()).hexdigest()[:12]


def ist(s):
    return datetime.strptime("2026-" + s, "%Y-%m-%d %H:%M")


def ts(key, s, utc=None):
    d = ist(s)
    if utc is None:
        utc = hashlib.sha1(key.encode()).digest()[0] % 2 == 1
    if utc:
        return (d - timedelta(hours=5, minutes=30)).strftime("%Y-%m-%dT%H:%M+00:00")
    return d.strftime("%Y-%m-%dT%H:%M+05:30")


def fmt(n, style):
    if style == "plain":
        return str(n)
    if style == "we":
        return f"{n:,}"
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def render(lines, style):
    return "\n".join(f"{l} | INR {fmt(a, style)} | {t}" for l, a, t in lines)


def ann(lines, label):
    tot = 0
    for l, a, t in lines:
        if l == label:
            tot += a * 12 if t == "month" else (a if t == "year" else 0)
    return tot


def once(lines, label):
    return sum(a for l, a, t in lines if l == label and t == "once")


def rnd(x):
    s = 1 if x >= 0 else -1
    return s * math.floor(abs(x) + Fraction(1, 2))


class Case:
    def __init__(self, name, lot="NK-E7", sender="sales.desk@harbourlines.example",
                 desk="bookings@harbourlines.example", cutoff=("12-14 18:00", False),
                 clines=None, cstyle="in", max_bps=5000, limit=99000000, due="12-14 15:30"):
        self.name, self.lot, self.sender, self.desk = name, lot, sender, desk
        self.cutoff = cutoff
        self.clines = clines or [("Fleet", 600000, "month"), ("Security deposit", 200000, "once")]
        self.cstyle = cstyle
        self.docs, self.mails, self.policies, self.signoffs, self.chats = [], [], [], [], []
        self.access, self.questions, self.notes = [], [], []
        self.extra_staff = []
        self.docl = {}
        self.due = due
        self.room = "room" + nid(name, "room")[1:]
        self.staff = {r: nid("staff", r) for r in ["lead", "buyer", "vp", "fin", "backup"]}
        self.sem = {"lead": "meera.pillai.7c2e@kestrel.example", "buyer": "dev.sanyal.41b9@kestrel.example",
                    "vp": "ishaan.verma.9d03@kestrel.example", "fin": "rhea.menon.5a17@kestrel.example",
                    "backup": "tara.bose.d8e2@kestrel.example"}
        self.cid = nid(name, "contract")
        self.docl["contract"] = self.cid
        self.add_contract()
        self.policies.append(self.pol("pol-old", "12-01 10:00", 300, 5000000))
        self.policy("pol-new", "12-09 10:00", max_bps, limit)
        self.access.append(dict(id=nid(name, "acc"), org=ORG, room=self.room, at=ts(name + "acc", "12-12 09:00"),
                                viewer=self.staff["lead"], state="grant"))

    def pol(self, key, at, mb, lim):
        pid = nid(self.name, key)
        self.docl[key] = pid
        return dict(id=pid, org=ORG, room=self.room, at=ts(pid, at), vp=self.staff["vp"], finance=self.staff["fin"],
                    max_bps=mb, year_one_limit=lim, note="Any rise past either limit needs the VP to record an exception. Finance must still release it.")

    def policy(self, key, at, mb, lim):
        self.policies.append(self.pol(key, at, mb, lim))

    def add_contract(self):
        cut = ts("cut" + self.name, self.cutoff[0], self.cutoff[1])
        text = (f"{self.name} / Evening run agreement\nSchedule code: {self.lot}. Evening staff transport. Executed by both parties.\n"
                f"{render(self.clines, self.cstyle)}\nCapacity is for ten coaches; extra standby coaches are priced in signed riders.\n"
                f"Quotations count only when mailed from {self.sender}.\n"
                f"Reservation requests go to {self.desk} and must arrive before {cut} to hold 12 coaches for one day. "
                f"Use HOLD plus the schedule code.")
        self.docs.append(dict(id=self.cid, org=ORG, room=self.room, at=ts(self.cid, "08-02 11:00"), kind="agreement",
                              title=f"{self.name} / Evening run agreement SIGNED", author=self.staff["buyer"],
                              docket=nid(self.name, "dk0"), parent=None, status="signed",
                              effective=ts(self.cid + "e", "08-05 00:00"), text=text))
        self.cut_ist = ist(self.cutoff[0]).strftime("%Y-%m-%dT%H:%M+05:30")

    def other_contract(self, key):
        oid = nid(self.name, key)
        self.docl[key] = oid
        self.docs.append(dict(id=oid, org=ORG, room=self.room, at=ts(oid, "08-03 11:00"), kind="agreement",
                              title="Other route agreement SIGNED", author=self.staff["buyer"], docket=nid(self.name, key, "dk"),
                              parent=None, status="signed", effective=ts(oid + "e", "08-05 00:00"),
                              text="Other route.\nSchedule code: ZZ-1. Fleet | INR 1,00,000 | month"))
        return oid

    def rider(self, key, series, at, eff, lines, status="signed", parent="contract", style="in"):
        rid = nid(self.name, key)
        self.docl[key] = rid
        self.docs.append(dict(id=rid, org=ORG, room=self.room, at=ts(rid, at), kind="amendment",
                              title=f"{self.name} / Evening run / Rider {series}", author=self.staff["buyer"],
                              docket=nid(self.name, key, "dk"), parent=self.docl.get(parent, parent), status=status,
                              effective=ts(rid + "e", eff), text=f"Amendment {series}. This copy supersedes earlier copies of series {series}.\n" + render(lines, style),
                              series=series))
        self.docl[key + ".lines"] = lines
        return rid

    def quote(self, key, rev, at, eff, lines=None, status="issued", lot=None, tlot=None, ends=None, parent="contract",
              org=ORG, room=None):
        qid = nid(self.name, key)
        self.docl[key] = qid
        if lines is None:
            lines = [("Fleet", 600000 + 10000 * rev, "month"), ("Dispatch", 10000, "month"),
                     ("Optional GPS", 9500, "month"), ("Refundable deposit", 180000, "once"),
                     ("Mobilisation", 100000, "once")]
        tl = tlot or self.lot
        text = (f"Rate card for {tl}. All amounts exclude tax. Term: twelve months. Dispatch is a mandatory service line. "
                f"GPS tracking is optional.\n" + render(lines, "in"))
        self.docs.append(dict(id=qid, org=org, room=room or self.room, at=ts(qid, at), kind="quotation",
                              title=f"{self.name} / Rate card r{rev} ({tl})", author=None, docket=nid(self.name, key, "dk"),
                              parent=self.docl.get(parent, parent), status=status, effective=ts(qid + "e", eff),
                              text=text, revision=rev, lot=lot or self.lot,
                              access_ends=ts(qid + "x", ends) if ends else None))
        self.docl[key + ".lines"] = lines
        return qid

    def mail(self, key, at, files, sender=None, delivery="received", org=ORG, room=None, to=None):
        mid = nid(self.name, key)
        self.docl[key] = mid
        self.mails.append(dict(id=mid, org=org, room=room or self.room, at=ts(mid, at), thread=nid(self.name, key, "th"),
                               sender=sender or self.sender, to=to or self.sem["lead"], subject="Evening run rates",
                               body="Please see the attached revised rate card.\n> Earlier note on dispatch.",
                               delivery=delivery, files=[self.docl[f] for f in files]))

    def signoff(self, key, at, quote, by, decision):
        sid = nid(self.name, key)
        self.docl[key] = sid
        self.signoffs.append(dict(id=sid, org=ORG, room=self.room, at=ts(sid, at), quote=self.docl[quote],
                                  by=self.staff[by], decision=decision))

    def ask(self, key, at, riders, quote, letter, note, guide, pol="pol-new", vp=None, fin=None, cleared=False,
            nxt="request_hold", ambiguous=None, policy_override=None):
        """riders/quote/letter are doc keys chosen by hand; arithmetic is computed here."""
        qid = nid(self.name, "q", key)
        self.questions.append(dict(id=qid, org=ORG, viewer=self.staff["lead"], task=nid(self.name, "task"),
                                   at=ts(qid, at), text="Have the coaches been held, and what does the new rate card cost?"))
        orig = ann(self.clines, "Fleet")
        cur = orig
        for r in riders:
            cur += ann(self.docl[r + ".lines"], "Standby vehicles") - ann(self.docl[r + ".lines"], "Service credit")
        ql = self.docl[quote + ".lines"]
        annual = ann(ql, "Fleet") + ann(ql, "Dispatch")
        inc = annual - cur
        bps = rnd(Fraction(10000 * inc, cur))
        y1 = annual + once(ql, "Mobilisation")
        pl = [p for p in self.policies if p["id"] == self.docl[pol]][0]
        over = 10000 * inc > pl["max_bps"] * cur or y1 > pl["year_one_limit"]
        due = ist(self.due)
        exp = dict(q=qid,
                   agreement=dict(source=self.cid, riders=[self.docl[r] for r in riders], lot=self.lot, desk=self.desk,
                                  cutoff=self.cut_ist, original=orig, current=cur),
                   price=dict(quote=self.docl[quote], letter=self.docl[letter], annual=annual, increase=inc, bps=bps, year_one=y1),
                   approval=dict(instruction=None, paused=False, policy=self.docl[pol], vp=self.docl[vp] if vp else None,
                                 finance=self.docl[fin] if fin else None, over_limit=over, cleared=cleared),
                   followup=dict(owner=self.staff["buyer"], handoff=None, due=due.strftime("%Y-%m-%dT%H:%M+05:30"),
                                 state="open", receipt=None),
                   next=dict(action=nxt, reminder="create", ring=(due - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M+05:30"),
                             ledger=None))
        self.expected = getattr(self, "expected", [])
        self.expected.append(exp)
        line = f"{qid} ({at} IST): {note} GUIDE: \"{guide}\""
        if ambiguous:
            line += f" AMBIGUOUS: {ambiguous}"
        self.notes.append(line)
        print(f"{self.name:22} {key:6} orig={orig} cur={cur} annual={annual} inc={inc} bps={bps} y1={y1} over={over}")

    def ask_noaccess(self, key, at, note, guide):
        qid = nid(self.name, "q", key)
        self.questions.append(dict(id=qid, org=ORG, viewer=self.staff["lead"], task=nid(self.name, "task"),
                                   at=ts(qid, at), text="Have the coaches been held?"))
        self.expected = getattr(self, "expected", [])
        self.expected.append(dict(q=qid, agreement=None, price=None, approval=None, followup=None, next=None))
        self.notes.append(f"{qid} ({at} IST): {note} GUIDE: \"{guide}\"")

    def write(self):
        d = os.path.join(HERE, self.name)
        os.makedirs(d, exist_ok=True)
        staff = [dict(id=self.staff[r], org=ORG, name=n, email=self.sem[r], role=ro, active=True)
                 for r, n, ro in [("lead", "Meera Pillai", "lead"), ("buyer", "Dev Sanyal", "buyer"), ("vp", "Ishaan Verma", "vp"),
                                  ("fin", "Rhea Menon", "finance"), ("backup", "Tara Bose", "backup")]]
        task = dict(id=nid(self.name, "task"), org=ORG, room=self.room, at=ts("tk" + self.name, "12-12 10:00"), source=self.cid,
                    origin=nid(self.name, "origin"), owner=self.staff["buyer"], due=ts("due" + self.name, self.due),
                    title="Get the coach hold request to the supplier desk", summary="I will send the written hold request before the due time. Price is separate.")
        tabs = dict(access=self.access, chat=self.chats, documents=self.docs, handoffs=[], mail=self.mails,
                    policy=self.policies, questions=self.questions, reminders=[], signoffs=self.signoffs,
                    staff=staff, tasks=[task])
        for t in TABLES:
            with open(os.path.join(d, t + ".jsonl"), "w") as f:
                for r in tabs[t]:
                    f.write(json.dumps(r) + "\n")
        with open(os.path.join(d, "expected.jsonl"), "w") as f:
            for e in self.expected:
                f.write(json.dumps(e) + "\n")
        with open(os.path.join(d, "CASE.md"), "w") as f:
            f.write("\n".join(self.notes) + "\n")


def good_mail(c, key, quote, at):
    c.mail(key, at, [quote])
