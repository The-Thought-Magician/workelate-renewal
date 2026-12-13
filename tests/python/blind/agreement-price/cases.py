from build import *

G_ORIG = "The original annual charge is Fleet alone."
G_AMT = "Convert monthly amounts to 12 months and leave yearly amounts alone."
G_RID = "For each series use the latest recorded signed copy already in effect. Check both `at` and `effective` before ordering by `at`."
G_Q = "A valid quote is an issued, effective quotation on this parent and lot. It must appear in `files` on a received email from the supplier sender named in the agreement."
G_HI = "Choose the highest eligible revision. If repeated, cite the most recent qualifying email for that revision as `letter`."
G_ACC = "Block a quote at `access_ends` even if it remains in an old email."
G_TIME = "Read only records available by question time, including that instant. Start times are inclusive. End times, revocations and the booking cut-off are exclusive."
G_BPS = "Compute `bps` as 10,000 × increase / current, rounded to the nearest integer, halves away from zero."
G_MOB = "Add Mobilisation once for year one. Exclude optional GPS, taxes and refundable deposits."
Q1 = "12-14 14:00"


def simple_quote(c, rev=1, lines=None, at="12-12 09:00", eff="12-12 09:00", mailat="12-12 10:00"):
    c.quote("q1", rev, at, eff, lines)
    c.mail("m1", mailat, ["q1"])


def run(c):
    c.write()


# ---- amount parsing
c = Case("amt-indian", lot="NK-E7", clines=[("Fleet", 1234567, "month"), ("Security deposit", 300000, "once")], cstyle="in")
simple_quote(c, lines=[("Fleet", 1310000, "month"), ("Dispatch", 20000, "month"), ("Mobilisation", 250000, "once"),
                       ("Optional GPS", 11000, "month"), ("Refundable deposit", 300000, "once")])
c.ask("a", Q1, [], "q1", "m1", "Indian grouping 12,34,567 monthly original; quote in lakh grouping.", G_AMT + " " + G_ORIG)
run(c)

c = Case("amt-western", lot="WB-22", sender="rates@lakeshore-travel.example", desk="holds@lakeshore-travel.example",
         cutoff=("12-14 12:30", True), clines=[("Fleet", 845000, "month"), ("Deposit", 500000, "once")], cstyle="we")
c.quote("q1", 1, "12-13 09:00", "12-13 09:00", [("Fleet", 880500, "month"), ("Dispatch", 15000, "month"),
        ("Mobilisation", 300000, "once"), ("Optional GPS", 8000, "month"), ("Refundable deposit", 450000, "once")])
c.mail("m1", "12-13 10:30", ["q1"])
c.docs[-1]["text"] = c.docs[-1]["text"]  # amounts below are Western grouped
c.docs[-1]["text"] = c.docs[-1]["text"].split("\n")[0] + "\n" + render(c.docl["q1.lines"], "we")
c.ask("a", Q1, [], "q1", "m1", "Western grouping 1,234,567 style in contract and quote; cut-off written as 12:30+00:00 must be output as 18:00+05:30.", G_AMT + " Output times in India time to the minute.")
run(c)

c = Case("amt-mixed-terms", lot="PK-3", sender="tariffs@orchidline.example", desk="slots@orchidline.example",
         clines=[("Fleet", 7200000, "year"), ("Deposit", 100000, "once")], cstyle="plain")
c.quote("q1", 2, "12-13 09:00", "12-13 09:00", [("Dispatch", 40000, "month"), ("Mobilisation", 150000, "once"),
        ("Fleet", 7800000, "year"), ("Optional GPS", 50000, "year")])
c.mail("m1", "12-13 11:00", ["q1"])
c.docs[-1]["text"] = c.docs[-1]["text"].split("\n")[0] + "\n" + render(c.docl["q1.lines"], "plain")
c.ask("a", Q1, [], "q1", "m1", "Yearly Fleet in contract and quote stays as printed; Dispatch monthly is x12; lines in any order (Dispatch listed first).", G_AMT + " Use the term printed on each line.")
run(c)

c = Case("amt-yearly-dispatch", lot="TR-81", sender="offers@tridentcoach.example", desk="fleetdesk@tridentcoach.example",
         clines=[("Fleet", 1100000, "month")], cstyle="in")
simple_quote(c, lines=[("Refundable deposit", 500000, "once"), ("Dispatch", 120000, "year"), ("Fleet", 1150000, "month"),
                       ("Mobilisation", 90000, "once")])
c.ask("a", Q1, [], "q1", "m1", "Dispatch printed as a yearly line is not multiplied; Fleet monthly is.", G_AMT)
run(c)

# ---- riders
b1 = [("Standby vehicles", 50000, "month"), ("One-time fit-out", 30000, "once")]
c = Case("rider-replace", sender="sales.desk@harbourlines.example")
simple_quote(c)
c.rider("b1", "B", "12-08 09:00", "12-09 00:00", b1)
c.rider("b2", "B", "12-10 17:40", "12-11 05:20", [("Standby vehicles", 35000, "month"), ("One-time fit-out", 40000, "once")])
c.ask("a", Q1, ["b2"], "q1", "m1", "Later recorded effective copy of series B replaces the earlier copy; fit-out once is excluded.", G_RID + " The current annual charge adds Standby vehicles")
run(c)

c = Case("rider-future-effective", lot="MD-9", sender="desk.rates@meridianbus.example", desk="hold@meridianbus.example")
simple_quote(c)
c.rider("b1", "B", "12-08 09:00", "12-09 00:00", b1)
c.rider("b2", "B", "12-10 09:00", "12-15 00:00", [("Standby vehicles", 35000, "month")])
c.ask("a", Q1, ["b1"], "q1", "m1", "Newer copy is recorded but takes effect on 15 Dec, after the question; older copy still governs.", G_RID)
run(c)

c = Case("rider-recorded-after", lot="SR-4", sender="quotes@sunrisecoaches.example", desk="night@sunrisecoaches.example")
simple_quote(c)
c.rider("b1", "B", "12-08 09:00", "12-09 00:00", b1)
c.rider("b2", "B", "12-14 14:30", "12-13 00:00", [("Standby vehicles", 35000, "month")])
c.ask("a", "12-14 14:10", ["b1"], "q1", "m1", "Copy B2 is effective since 13 Dec but recorded at 14:30, after this 14:10 question.", G_TIME)
c.ask("b", "12-14 14:30", ["b2"], "q1", "m1", "At exactly 14:30 the copy is available (the instant is included).", G_TIME)
c.ask("c", "12-14 14:50", ["b2"], "q1", "m1", "After 14:30 the later copy governs.", G_RID)
run(c)

c = Case("rider-draft", lot="BL-6", sender="rates@bluelake-travels.example", desk="reserve@bluelake-travels.example")
simple_quote(c)
c.rider("b1", "B", "12-08 09:00", "12-09 00:00", b1)
c.rider("b2", "B", "12-11 09:00", "12-11 09:00", [("Standby vehicles", 35000, "month")], status="draft")
c.rider("c1", "C", "12-11 10:00", "12-11 10:00", [("Service credit", 20000, "month")], status="draft")
c.ask("a", Q1, ["b1"], "q1", "m1", "A newer draft copy of B and a draft-only series C are ignored; only signed copies count.", G_RID + " (signed)")
run(c)

c = Case("rider-other-parent", lot="HV-5", sender="sales@hillviewtours.example", desk="book@hillviewtours.example")
simple_quote(c)
oid = c.other_contract("other")
c.rider("b1", "B", "12-08 09:00", "12-09 00:00", b1)
c.rider("x1", "B", "12-11 09:00", "12-11 09:00", [("Standby vehicles", 90000, "month")], parent="other")
c.rider("x2", "E", "12-11 09:00", "12-11 09:00", [("Service credit", 70000, "month")], parent="other")
c.ask("a", Q1, ["b1"], "q1", "m1", "Newer riders whose parent is a different agreement are not this contract's riders.", "Follow amendments whose `parent` is this contract.")
run(c)

c = Case("rider-multi-series", lot="GN-12", sender="quotes@greenway-lines.example", desk="holds@greenway-lines.example")
simple_quote(c)
c.rider("b1", "B", "12-05 09:00", "12-05 09:00", [("Standby vehicles", 20000, "month")])
c.rider("b2", "B", "12-09 09:00", "12-10 09:00", [("Standby vehicles", 30000, "month"), ("One-time fit-out", 10000, "once")])
c.rider("c1", "C", "12-07 09:00", "12-07 09:00", [("Service credit", 15000, "month")])
c.rider("d1", "D", "12-06 09:00", "12-06 09:00", [("Standby vehicles", 240000, "year")])
c.rider("d2", "D", "12-12 09:00", "12-20 09:00", [("Standby vehicles", 400000, "year")])
c.ask("a", Q1, ["b2", "c1", "d1"], "q1", "m1", "Three series: B latest effective copy, C a Service credit (subtracted), D yearly Standby with a newer copy not yet effective.", G_RID + " The current annual charge adds Standby vehicles and subtracts Service credit.")
run(c)

c = Case("rider-credit-yearly", lot="KS-2", sender="rates@kestrelbus.example", desk="hold@kestrelbus.example")
simple_quote(c)
c.rider("r1", "A", "12-09 09:00", "12-09 09:00", [("Standby vehicles", 25000, "month"), ("Service credit", 150000, "year"), ("One-time fit-out", 80000, "once")])
c.ask("a", Q1, ["r1"], "q1", "m1", "One rider holding both Standby (monthly) and a yearly Service credit.", "The current annual charge adds Standby vehicles and subtracts Service credit.")
run(c)

c = Case("rider-order-by-at", lot="JM-8", sender="sales@jademobility.example", desk="desk@jademobility.example")
simple_quote(c)
c.rider("b1", "B", "12-10 12:00", "12-05 00:00", [("Standby vehicles", 45000, "month")])
c.rider("b2", "B", "12-09 08:00", "12-09 08:00", [("Standby vehicles", 25000, "month")])
c.rider("b3", "B", "12-11 08:00", "12-12 08:00", [("Standby vehicles", 99000, "month")], status="draft")
c.ask("a", Q1, ["b1"], "q1", "m1", "Both signed copies are in effect; the order is by recorded `at` (B1, 12-10), not by `effective` (B2 is the later effective).", G_RID)
run(c)

# ---- quotes
def qmail(c, key, qkey, at, **kw):
    c.mail(key, at, [qkey], **kw)

c = Case("quote-highest", lot="NK-E7", sender="sales.desk@harbourlines.example")
for k, rev, eff, st, at in [("q1", 1, "12-10 09:00", "issued", "12-10 09:00"), ("q3", 3, "12-12 09:00", "issued", "12-12 09:00"),
                            ("q5", 5, "12-13 09:00", "issued", "12-13 09:00"), ("q6", 6, "12-13 10:00", "draft", "12-13 10:00"),
                            ("q7", 7, "12-14 16:00", "issued", "12-14 09:00")]:
    c.quote(k, rev, at, eff, status=st)
    qmail(c, "m" + k[1], k, at)
c.ask("a", Q1, [], "q5", "m5", "Rev 6 is a draft and rev 7 only takes effect at 16:00; highest eligible is rev 5.", G_Q + " " + G_HI)
run(c)

c = Case("quote-repeat-letter", lot="OW-30", sender="offers@oakwoodcoach.example", desk="slot@oakwoodcoach.example")
c.quote("q1", 1, "12-10 09:00", "12-10 09:00"); c.quote("q2", 2, "12-12 09:00", "12-12 09:00")
c.mail("m1", "12-13 10:00", ["q1", "q2"])
c.mail("m2", "12-14 09:00", ["q2"])
c.mail("m3", "12-14 11:00", ["q2"], sender="offers@oakwoodcoach-co.example")
c.mail("m4", "12-14 12:00", ["q2"], sender=c.sem["buyer"])
c.mail("m5", "12-14 12:30", ["q2"], delivery="bounced")
c.mail("m6", "12-14 14:30", ["q2"])
c.ask("a", Q1, [], "q2", "m2", "Rev 2 is attached to six mails; latest qualifying before 14:00 is m2 (09:00). Later look-alike, internal forward, bounced copy and a 14:30 mail do not qualify.", G_HI + " " + G_Q)
run(c)

c = Case("quote-lookalike", lot="UD-14", sender="quotes@udaan-travel.example", desk="reserve@udaan-travel.example")
c.quote("q1", 1, "12-10 09:00", "12-10 09:00"); c.quote("q2", 2, "12-11 09:00", "12-11 09:00"); c.quote("q3", 3, "12-12 09:00", "12-12 09:00")
c.mail("m1", "12-10 10:00", ["q1"]); c.mail("m2", "12-11 10:00", ["q2"])
c.mail("m3", "12-12 10:00", ["q3"], sender="quotes@eu.udaan-travel.example")
c.mail("m4", "12-12 11:00", ["q3"], sender="quotes@udaan-travel.example.net")
c.ask("a", Q1, [], "q2", "m2", "Rev 3 only came from a sub-domain and a suffixed look-alike sender; rev 2 is the highest sent by the exact sender.", G_Q)
run(c)

c = Case("quote-never-emailed", lot="PR-77", sender="sales@primeroutes.example", desk="holds@primeroutes.example")
for r in (1, 2, 3, 4):
    c.quote("q%d" % r, r, "12-1%d 09:00" % r, "12-1%d 09:00" % r)
for r in (1, 2, 3):
    c.mail("m%d" % r, "12-1%d 10:00" % r, ["q%d" % r])
c.mail("m4", "12-13 15:00", ["q4"], sender=c.sem["fin"])
c.ask("a", Q1, [], "q3", "m3", "Rev 4 exists and is issued, but was never emailed by the supplier (only an internal forward); rev 3 wins.", "It must appear in `files` on a received email from the supplier sender named in the agreement.")
run(c)

c = Case("quote-typed-lot", lot="NK-E7", sender="sales.desk@harbourlines.example")
c.quote("q2", 2, "12-11 09:00", "12-11 09:00")
c.quote("q3", 3, "12-12 09:00", "12-12 09:00", lot="NK-E7", tlot="NK-E9")
c.quote("q4", 4, "12-13 09:00", "12-13 09:00", lot="NK-E7B", tlot="NK-E7")
for r in (2, 3, 4):
    c.mail("m%d" % r, "12-1%d 10:00" % (r + 0), ["q%d" % r])
c.ask("a", Q1, [], "q3", "m3", "Rev 4 reads NK-E7 in title/text but its typed lot is NK-E7B (excluded); rev 3 reads NK-E9 in title/text but typed lot is NK-E7 (valid).", "Treat typed fields as authoritative when a copied title or letter names another lot.")
run(c)

c = Case("quote-access-ends", lot="RV-5", sender="tariff@riverbend-bus.example", desk="hold@riverbend-bus.example")
c.quote("q4", 4, "12-12 09:00", "12-12 09:00")
c.quote("q5", 5, "12-13 09:00", "12-13 09:00", ends="12-14 14:00")
c.mail("m4", "12-12 10:00", ["q4"]); c.mail("m5", "12-13 10:00", ["q5"])
c.ask("a", "12-14 13:59", [], "q5", "m5", "One minute before `access_ends` the quote is still usable.", G_ACC + " " + G_TIME)
c.ask("b", "12-14 14:00", [], "q4", "m4", "At exactly `access_ends` the quote is blocked (end times exclusive).", G_ACC + " " + G_TIME)
c.ask("c", "12-14 14:01", [], "q4", "m4", "After `access_ends` the quote stays blocked.", G_ACC)
run(c)

c = Case("quote-effective-later", lot="SL-3", sender="sales@silverline-bus.example", desk="book@silverline-bus.example")
c.quote("q5", 5, "12-13 09:00", "12-13 09:00"); c.mail("m5", "12-13 10:00", ["q5"])
c.quote("q6", 6, "12-14 14:05", "12-14 14:20"); c.mail("m6", "12-14 14:05", ["q6"])
c.ask("a", "12-14 14:10", [], "q5", "m5", "Rev 6 is recorded and emailed but effective only at 14:20.", G_Q)
c.ask("b", "12-14 14:20", [], "q6", "m6", "At exactly the effective instant rev 6 qualifies (start times inclusive).", G_TIME)
run(c)

c = Case("quote-mail-after", lot="DN-6", sender="rates@dunecoaches.example", desk="hold@dunecoaches.example")
c.quote("q4", 4, "12-12 09:00", "12-12 09:00"); c.mail("m4", "12-12 10:00", ["q4"])
c.quote("q5", 5, "12-13 09:00", "12-13 09:00"); c.mail("m5", "12-14 14:30", ["q5"])
c.ask("a", "12-14 14:15", [], "q4", "m4", "Rev 5 is a valid document, but its only email arrives at 14:30.", G_TIME)
c.ask("b", "12-14 14:30", [], "q5", "m5", "At 14:30 the email is available (instant included).", G_TIME)
run(c)

c = Case("quote-other-parent", lot="FL-1", sender="sales@fleetwing.example", desk="desk@fleetwing.example")
c.other_contract("other")
c.quote("q4", 4, "12-12 09:00", "12-12 09:00"); c.mail("m4", "12-12 10:00", ["q4"])
c.quote("q6", 6, "12-13 09:00", "12-13 09:00", parent="other"); c.mail("m6", "12-13 10:00", ["q6"])
c.ask("a", Q1, [], "q4", "m4", "Rev 6 has the same lot but its parent is another agreement.", "A valid quote is an issued, effective quotation on this parent and lot.")
run(c)

c = Case("quote-foreign-mail", lot="WD-8", sender="sales@windsor-bus.example", desk="desk@windsor-bus.example")
c.quote("q5", 5, "12-12 09:00", "12-12 09:00"); c.mail("m5", "12-12 10:00", ["q5"])
c.quote("q6", 6, "12-13 09:00", "12-13 09:00")
c.mail("m6a", "12-13 10:00", ["q6"], org="ZX")
c.mail("m6b", "12-13 10:05", ["q6"], room="roomelsewhere0001")
c.ask("a", Q1, [], "q5", "m5", "Rev 6 was mailed only in another organisation and another room; those mails cannot count.", "All subsequent records must belong to the same org and room.")
run(c)

# ---- maths
c = Case("math-excluded-lines", lot="EX-4", sender="sales@exactcoach.example", desk="hold@exactcoach.example")
simple_quote(c, lines=[("Fleet", 650000, "month"), ("Dispatch", 12000, "month"), ("Optional GPS", 9500, "month"),
                       ("GST at 18 percent", 140000, "year"), ("Refundable deposit", 300000, "once"),
                       ("Mobilisation", 80000, "once"), ("Optional tracking", 5000, "year")])
c.ask("a", Q1, [], "q1", "m1", "GPS, tracking, tax and deposit lines change nothing; Mobilisation appears only in year one.", G_MOB)
run(c)

def mathcase(name, cur_lines, qlines, note, **kw):
    c = Case(name, lot="MX-1", sender="sales@mathcoach.example", desk="hold@mathcoach.example", clines=cur_lines, cstyle="in", **kw)
    simple_quote(c, lines=qlines)
    return c

c = mathcase("math-half-up", [("Fleet", 8000000, "year")], [("Fleet", 8080400, "year"), ("Dispatch", 0, "month"), ("Mobilisation", 0, "once")], "", max_bps=101)
c.ask("a", Q1, [], "q1", "m1", "Exact 100.5 bps; must round to 101 (not banker's 100).", G_BPS)
run(c)

c = mathcase("math-half-up-b", [("Fleet", 7000000, "year")], [("Fleet", 7040250, "year"), ("Dispatch", 0, "month")], "", max_bps=58)
c.ask("a", Q1, [], "q1", "m1", "Exact 57.5 bps; must round to 58. Exact rate 57.5 is below max 58, so not over.", G_BPS)
run(c)

c = mathcase("math-half-negative", [("Fleet", 8000000, "year")], [("Fleet", 7919600, "year"), ("Dispatch", 0, "month"), ("Mobilisation", 50000, "once")], "")
c.ask("a", Q1, [], "q1", "m1", "Increase -80,400 on 8,000,000 is exactly -100.5 bps; halves away from zero gives -101. Year one still adds Mobilisation.", G_BPS)
run(c)

c = mathcase("math-zero-increase", [("Fleet", 550000, "month")], [("Fleet", 540000, "month"), ("Dispatch", 10000, "month"), ("Mobilisation", 60000, "once")], "")
c.ask("a", Q1, [], "q1", "m1", "Fleet plus Dispatch equals the current charge: increase 0, bps 0, year one adds Mobilisation.", "The increase is annual minus current.")
run(c)

c = mathcase("math-exact-over", [("Fleet", 8000000, "year")], [("Fleet", 8080320, "year"), ("Dispatch", 0, "month")], "", max_bps=100)
c.ask("a", Q1, [], "q1", "m1", "Exact 100.4 bps rounds to 100 but the exact rate exceeds max_bps 100, so over_limit is true.", "Compare the exact increase rate with `max_bps`... Exceeding either limit sets `over_limit`.")
run(c)

# ---- approval
c = mathcase("approval-limits", [("Fleet", 8000000, "year")], [("Fleet", 8200000, "year"), ("Mobilisation", 300000, "once")], "", max_bps=250, limit=8500000)
c.policy("pol-newer", "12-14 14:15", 250, 8499999)
c.signoff("s1", "12-14 13:00", "q1", "vp", "approved")
c.signoff("s2", "12-14 13:10", "q1", "fin", "cleared")
c.ask("a", "12-14 14:00", [], "q1", "m1", "Exact equality on both limits (250 bps, year one 8,500,000) is not over. VP approved plus Finance cleared is cleared; next is review_price.", "Exceeding either limit sets `over_limit`. Both votes are required for `cleared`.", vp="s1", fin="s2", cleared=True, nxt="review_price")
c.ask("b", "12-14 14:30", [], "q1", "m1", "Newer policy at 14:15 lowers the year-one limit by 1: over_limit, so VP `approved` is not enough (needs `exception`); not cleared.", "Use the latest room policy. The VP must say `exception` above a limit.", pol="pol-newer", vp="s1", fin="s2", cleared=False)
run(c)

c = mathcase("approval-latest-vote", [("Fleet", 8000000, "year")], [("Fleet", 9000000, "year")], "", max_bps=1000)
c.signoff("s1", "12-14 12:00", "q1", "vp", "exception")
c.signoff("s2", "12-14 12:30", "q1", "vp", "hold")
c.signoff("s3", "12-14 12:40", "q1", "fin", "cleared")
c.quote("q2", 2, "12-13 09:00", "12-13 09:00")
c.signoff("s4", "12-14 13:00", "q2", "vp", "exception")
c.ask("a", Q1, [], "q1", "m1", "Over limit (1250 bps vs 1000). VP's latest vote on this exact quote is `hold` (s2), a vote on another quote is ignored; not cleared.", "For the exact quote, find the latest sign-off by each officer named in that policy. The VP must say `exception` above a limit.", vp="s2", fin="s3", cleared=False,
      ambiguous="GUIDE says to return the latest sign-off by each officer, which I read as returning s2 even though `hold` is not a qualifying vote (cleared stays false). Other reading: vp is null when the latest vote does not qualify.")
run(c)

c = Case("no-access", clines=[("Fleet", 600000, "month")])
simple_quote(c)
c.access.append(dict(id=nid("no-access", "rev"), org=ORG, room=c.room, at=ts("rev", "12-14 13:00"), viewer=c.staff["lead"], state="revoke"))
c.ask_noaccess("a", Q1, "Viewer's latest access entry is a revoke at 13:00, so all five groups are null.", "Without a current grant return null for all five groups.")
run(c)
