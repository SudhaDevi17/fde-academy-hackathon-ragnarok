"""LaneSure's rules as code. Every rate, deductible, limit and cap is parsed from the documents at start-up
(policy wordings, add-on wording, SOP, circulars, bulletins, rate cards), so a changed data folder changes the answers.
Only the order of the calculation (wording clause C8) lives in code. Every function returns the facts it used and
the clauses that decided them, so each answer can cite them.
"""
import re
from datetime import date

import store
from docs import parse_date

INF = 10 ** 9
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def d(s):
    return date.fromisoformat(s[:10])


def months_between(a, b):
    """Completed months from a to b (wording B5)."""
    a, b = d(a), d(b)
    m = (b.year - a.year) * 12 + (b.month - a.month)
    if b.day < a.day:
        m -= 1
    return max(m, 0)


def money(s):
    return int(re.sub(r"[^\d]", "", s))


def pct(s):
    s = s.strip().lower()
    return 0.0 if s in ("nil", "0", "0%") else float(s.rstrip("%")) / 100


# ---------------- parse the wordings ----------------
def parse_wording(doc):
    t = doc.text
    w = {"file": doc.name, "version": doc.version}
    m = re.search(r"commence on or after (\d{1,2} \w+ \d{4})", t)
    w["from"] = parse_date(m.group(1)) if m else None
    m = re.search(r"and on or before (\d{1,2} \w+ \d{4})", t)
    w["to"] = parse_date(m.group(1)) if m else None
    m = re.search(r"F1 The insured must intimate.*?within (\d+) (hours|days)", t, re.S)
    w["intimation"] = (int(m.group(1)), m.group(2)) if m else None
    rates = {}
    for key, pat in [("plastic", r"Rubber, nylon and plastic parts\s+(\d+%|Nil)"), ("tyre", r"Tyres, tubes and batteries\s+(\d+%|Nil)"),
                     ("fibreglass", r"Fibreglass components\s+(\d+%|Nil)"), ("glass", r"Parts made of glass\s+(\d+%|Nil)")]:
        m = re.search(pat, t)
        if m:
            rates[key] = pct(m.group(1))
    rates["rubber"] = rates.get("plastic")
    rates["battery"] = rates.get("tyre")
    w["rates"] = rates
    metal = []
    for line in t.splitlines():
        line = line.strip()
        m = re.match(r"^(Not exceeding|Exceeding)(.*?)(\d+%)$", line)
        if m and "months" in line or (m and "year" in line):
            up = re.search(r"not exceeding (\d+) (month|months|year|years)\s", line.lower() + " ")
            if line.startswith("Not exceeding"):
                up = re.search(r"not exceeding (\d+) (month|months|year|years)", line.lower())
            if up:
                n = int(up.group(1)) * (12 if up.group(2).startswith("year") else 1)
            else:
                n = INF
            metal.append((n, pct(m.group(3))))
    w["metal"] = sorted(metal)
    m1 = re.search(r"Up to and including ([\d,]+) cc\s+₹([\d,]+)", t)
    m2 = re.search(r"Above ([\d,]+) cc\s+₹([\d,]+)", t)
    w["deductible"] = (money(m1.group(1)), money(m1.group(2)), money(m2.group(2))) if m1 and m2 else None
    m = re.search(r"exceeds (\d+)% of the IDV", t)
    w["ctl"] = int(m.group(1)) / 100 if m else 0.75
    m = re.search(r"C4A[^\n]*?\n?[^\n]*?up to ₹([\d,]+) per claim", t)
    w["con_cap"] = money(m.group(1)) if m else None
    return w


class Rules:
    def __init__(self, docs):
        self.docs = docs
        self.wordings = {}
        for doc in docs:
            if doc.kind == "wording" and doc.status == "in_force" and doc.version:
                w = parse_wording(doc)
                self.wordings["v" + doc.version.split(".")[0]] = w
        addon = next((x for x in docs if x.kind == "addon_wording" and x.status == "in_force"), None)
        self.addon_file = addon.name if addon else "03_Addon_Covers_Wording.pdf"
        self.zd_claims = 2
        if addon:
            m = re.search(r"applies to the first (\w+) own-damage claims", addon.text)
            if m:
                self.zd_claims = WORDS.get(m.group(1).lower(), int(m.group(1)) if m.group(1).isdigit() else 2)
            m = re.search(r"not more than (\d+) years old on the policy start date", addon.text)
            self.zd_max_age_years = int(m.group(1)) if m else 5
        sop = next((x for x in docs if x.kind == "sop" and x.status == "in_force"), None)
        self.sop_file = sop.name if sop else "04_Claims_Desk_SOP.docx"
        self.exec_limit, self.mgr_limit, self.photo_limit, self.update_hours = 150000, 500000, 50000, None
        if sop:
            m = re.search(r"Claims Executive approves a payable amount up to ₹([\d,]+)", sop.text)
            self.exec_limit = money(m.group(1)) if m else self.exec_limit
            m = re.search(r"Claims Manager approves up to ₹([\d,]+)", sop.text)
            self.mgr_limit = money(m.group(1)) if m else self.mgr_limit
            m = re.search(r"physical survey when the garage estimate exceeds ₹([\d,]+)", sop.text)
            self.photo_limit = money(m.group(1)) if m else self.photo_limit
            m = re.search(r"at least every (\d+) hours", sop.text)
            self.update_hours = int(m.group(1)) if m else None
        self.circulars = [x for x in docs if x.kind == "circular" and x.status == "in_force"]
        self.memos = [x for x in docs if x.kind == "regional_memo" and x.status == "in_force"]
        manual = next((x for x in docs if x.kind == "manual"), None)
        self.manual_file = manual.name if manual else "16_Motor_Claims_Manual_2026.pdf"
        self.regions = {}
        if manual:
            for name, cities in re.findall(r"Region ([\w-]+): The claims region made up of ([^.]+)\.", manual.text):
                self.regions[name] = [c.strip() for c in re.split(r",| and ", cities) if c.strip()]
            m = re.search(r"Metro City: Each of the following cities, including its municipal limits and no wider area: ([^.]+)\.", manual.text)
            self.metros = [c.strip() for c in re.split(r",| and ", m.group(1)) if c.strip()] if m else []
        self.garage_events = self._garage_events()
        g = next((x for x in docs if x.kind == "grievance_policy"), None)
        self.grievance_file = g.name if g else None
        m = re.search(r"resolves it within (\d+) days", g.text) if g else None
        self.resolve_days = int(m.group(1)) if m else 14

    # ---- which wording ----
    def wording_for(self, start_date):
        best = None
        for v, w in self.wordings.items():
            if w["from"] and start_date >= w["from"] and (best is None or w["from"] > best[1]["from"]):
                best = (v, w)
        return best

    def region_of(self, city):
        for r, cities in self.regions.items():
            if city and city.lower() in [c.lower() for c in cities]:
                return r
        return None

    # ---- payable amount, clause C8 ----
    def payable(self, claim_no):
        c = store.claim(claim_no)
        if not c:
            return None
        v, w = (c["wording_version"], self.wordings.get(c["wording_version"])) if c.get("wording_version") in self.wordings else self.wording_for(c["start_date"])
        chosen = self.wording_for(c["start_date"])
        notes, cites = [], [f"{w['file']}, clause A2", f"{w['file']}, clause C8"]
        if chosen and chosen[0] != v:
            notes.append(f"the policy record says {v} but its start date {c['start_date']} points to {chosen[0]}; the start date decides (clause A2)")
            v, w = chosen
        addons = [a.strip() for a in (c["addons"] or "").split(",") if a.strip()]
        rows = store.items(claim_no)
        age = months_between(c["registration_date"], c["loss_date"])
        metal_rate = next(r for up, r in w["metal"] if age <= up) if w["metal"] else 0
        engine_excluded = c["cause"] == "flood_engine" and "EP" not in addons
        # Nil Depreciation: only for the first N claims in the policy year, counted by intimation, rejected ones skipped
        zd_active = False
        if "ZD" in addons:
            order = [x for x in store.policy_claims(c["policy_no"]) if x["status"] != "rejected"]
            rank = next((i for i, x in enumerate(order, 1) if x["claim_no"] == claim_no), None)
            zd_active = rank is not None and rank <= self.zd_claims
            cites.append(f"{self.addon_file}, clause N3")
            if zd_active:
                notes.append(f"Nil Depreciation applies: this is claim {rank} of the policy year (clause N3), so parts other than tyres, tubes and batteries are not depreciated (clauses N1, N2)")
                cites.append(f"{self.addon_file}, clause N2")
            else:
                notes.append(f"Nil Depreciation does not apply: this is claim {rank} in the policy year and the add-on covers only the first {self.zd_claims} (clause N3), so Schedule A applies in full")
            car_age_at_start = months_between(c["registration_date"], c["start_date"])
            if car_age_at_start > self.zd_max_age_years * 12:
                notes.append(f"note: the car was {car_age_at_start // 12} years old at the policy start, older than clause N4 allows for this add-on; the record and the rule disagree and the desk should check the sale")
        parts = labour = cons = dep_total = 0
        lines = []
        for it in rows:
            mat = (it["material"] or "").lower()
            if engine_excluded and (it["category"] or "") == "engine":
                lines.append(f"{it['part_name']}: excluded, water damage to the engine without Engine Protect (exception E4)")
                continue
            if mat == "consumable":
                cons += it["part_cost"] or 0
                labour += it["labour_cost"] or 0
                continue
            rate = metal_rate if mat == "metal" else w["rates"].get(mat, 0) or 0
            if zd_active and mat not in ("tyre", "battery"):
                rate = 0
            dep = round((it["part_cost"] or 0) * rate, 2)
            dep_total += dep
            parts += it["part_cost"] or 0
            labour += it["labour_cost"] or 0
            lines.append(f"{it['part_name']} ({mat}): ₹{it['part_cost']:,} less {rate:.0%} = ₹{(it['part_cost'] or 0) - dep:,.0f}; labour ₹{it['labour_cost']:,}")
        cc_limit, ded_low, ded_high = w["deductible"]
        compulsory = ded_low if (c["engine_cc"] or 0) <= cc_limit else ded_high
        voluntary = c["voluntary_deductible"] or 0
        if engine_excluded:
            ex = [it for it in rows if (it["category"] or "") == "engine"]
            gross = sum((it["part_cost"] or 0) + (it["labour_cost"] or 0) for it in rows if it not in ex)
        else:
            gross = sum((it["part_cost"] or 0) + (it["labour_cost"] or 0) for it in rows)
        cites.append(f"{w['file']}, clause C7")
        if gross > w["ctl"] * c["idv"]:
            amount = max(c["idv"] - compulsory - voluntary, 0)
            return {"amount": amount, "version": v, "file": w["file"], "total_loss": True, "notes": notes,
                    "explain": f"Repairs of ₹{gross:,} exceed {w['ctl']:.0%} of the IDV of ₹{c['idv']:,}, so the claim is a constructive total loss (clause C7): IDV ₹{c['idv']:,} less compulsory deductible ₹{compulsory:,} and voluntary deductible ₹{voluntary:,} = ₹{amount:,}.",
                    "cites": cites + [f"{w['file']}, Schedule B", f"{w['file']}, clauses C5 and C6"], "claim": c}
        con_paid = 0
        if cons:
            if "CON" in addons:
                con_paid = min(cons, w["con_cap"]) if w["con_cap"] else cons
                cites.append(f"{w['file']}, clause C4A")
            cites.append(f"{w['file']}, clause C4")
        amount = parts - dep_total + labour + con_paid - compulsory - voluntary
        amount = max(int(round(amount)), 0)
        cites += [f"{w['file']}, clause C3", f"{w['file']}, Schedule A", f"{w['file']}, Schedule B", f"{w['file']}, clauses C5 and C6"]
        explain = (f"Wording {v} applies (policy started {c['start_date']}; clause A2). The car was {age} completed months old at the loss, so metal parts lose {metal_rate:.0%}. "
                   f"Parts ₹{parts:,} less depreciation ₹{dep_total:,.0f}, plus labour ₹{labour:,}"
                   + (f", plus consumables ₹{con_paid:,}" if con_paid else (f" (consumables ₹{cons:,} not paid: no Consumables add-on, clause C4)" if cons else ""))
                   + f", less compulsory deductible ₹{compulsory:,} ({c['engine_cc']:,} cc, Schedule B) and voluntary deductible ₹{voluntary:,} = ₹{amount:,} (clause C8).")
        return {"amount": amount, "version": v, "file": w["file"], "total_loss": False, "lines": lines, "notes": notes,
                "explain": explain, "cites": list(dict.fromkeys(cites)), "claim": c}

    # ---- approval authority: SOP 5, varied by circulars for the region and class of claim, on the approval date ----
    def authority(self, claim_no):
        c = store.claim(claim_no)
        p = self.payable(claim_no)
        amount = c["payable_amount"] if c["payable_amount"] else p["amount"]
        if p and p["total_loss"]:
            return {"role": "Head of Claims", "amount": amount, "why": "every constructive total loss goes to the Head of Claims (SOP section 5, Manual 8.3)",
                    "cites": [f"{self.sop_file}, section 5", f"{self.manual_file}, section 8.3"]}
        exec_limit, mgr_limit = self.exec_limit, self.mgr_limit
        cites, why = [f"{self.sop_file}, section 5", f"{self.manual_file}, section 8.2"], []
        region = self.region_of(c["loss_city"])
        flood = (c["cause"] or "").startswith("flood")
        for circ in self.circulars:
            t = circ.text
            if not re.search(r"approves a payable amount up to", t):
                continue
            covers_region = any(r for r in self.regions if r in t and r == region)
            covers_cause = flood if re.search(r"flood", t, re.I) else True
            win = re.search(r"intimated on or after (\d{1,2} \w+ \d{4}) and before (\d{1,2} \w+ \d{4})", t)
            in_window = True
            if win:
                a, b = parse_date(win.group(1)), parse_date(win.group(2))
                in_window = a <= c["intimation_date"] < b or (re.search(r"including claims intimated before it was issued", t) and c["intimation_date"] < b)
            issued = circ.date or "0000"
            if covers_region and covers_cause and in_window and issued <= store.TODAY:
                m = re.search(r"Claims Executive approves a payable amount up to (?:Rs\.?|₹)\s?([\d,]+)", t)
                m2 = re.search(r"up to (?:Rs\.?|₹)\s?([\d,]+) is approved by a Claims Manager", t)
                if m:
                    exec_limit = money(m.group(1))
                    mgr_limit = money(m2.group(1)) if m2 else mgr_limit
                    cid = re.search(r"Circular (LS/CL/\d{4}/\d+)", t)
                    why.append(f"circular {cid.group(1) if cid else circ.name} sets the executive limit at ₹{exec_limit:,} for {'flood ' if flood else ''}claims in Region {region}")
                    cites.append(f"{circ.name}, paragraph 2")
        for memo in self.memos:  # a regional memo binds only its own region (Manual 2.6)
            m = re.search(r"Region ([\w-]+)", memo.text)
            if m and m.group(1) != region:
                why.append(f"memo {memo.name} is for Region {m.group(1)} and does not apply to a claim in {c['loss_city']} (Manual 2.6)")
        role = "Claims Executive" if amount <= exec_limit else "Claims Manager" if amount <= mgr_limit else "Head of Claims"
        why.insert(0, f"the payable amount is ₹{amount:,}; a Claims Executive may approve up to ₹{exec_limit:,} and a Claims Manager up to ₹{mgr_limit:,}")
        return {"role": role, "amount": amount, "why": "; ".join(why), "cites": cites, "payable": p}

    # ---- intimation on time: wording F1, varied by a relief circular for the place and dates of the loss ----
    def intimation(self, claim_no):
        c = store.claim(claim_no)
        v, w = self.wording_for(c["start_date"])
        n, unit = w["intimation"]
        late_days = (d(c["intimation_date"]) - d(c["loss_date"])).days
        limit_days = n / 24 if unit == "hours" else n
        verdict = late_days <= limit_days
        why = f"loss on {c['loss_date']}, intimated on {c['intimation_date']} ({late_days} days); wording {v} clause F1 allows {n} {unit}"
        cites = [f"{w['file']}, clause F1"]
        for circ in self.circulars:
            t = circ.text
            m = re.search(r"intimated within (\d+) days of the loss is treated as intimated on time", t)
            win = re.search(r"between (\d{1,2} \w+ \d{4}) and (\d{1,2} \w+ \d{4}) in ([^.]+)\.", t)
            if not (m and win):
                continue
            a, b = parse_date(win.group(1)), parse_date(win.group(2))
            cities = [x.strip() for x in re.split(r",| and ", win.group(3)) if x.strip()]
            lapse = re.search(r"lapses on (\d{1,2} \w+ \d{4})", t)
            cause_ok = (c["cause"] or "").startswith("flood") or not re.search(r"flood|rainfall", t, re.I)
            if a <= c["loss_date"] <= b and c["loss_city"] in cities and cause_ok:
                days = int(m.group(1))
                verdict = late_days <= days
                cid = re.search(r"Circular (LS/CL/\d{4}/\d+)", t)
                why += f"; but circular {cid.group(1) if cid else circ.name} gives {days} days for {('flood/rainfall ' if cause_ok else '')}losses between {a} and {b} in {', '.join(cities)}" + (f" (lapses {parse_date(lapse.group(1))})" if lapse else "")
                cites.insert(0, f"{circ.name}, paragraph 2")
        return {"on_time": verdict, "why": why, "cites": cites, "claim": c}

    # ---- garages: the 1 November register, changed by the weekly bulletins up to the date asked ----
    def _garage_events(self):
        ev = []
        for doc in self.docs:
            if doc.kind != "bulletin":
                continue
            for line in re.findall(r"^- (.+)$", doc.text, re.M):
                for m in re.finditer(r"From (\d{1,2} \w+ \d{4}), garage (G-\d{3})[^.]*?(suspended|back in the cashless network|joined the cashless network|reinstated|removed)", line):
                    on = m.group(3) in ("back in the cashless network", "joined the cashless network", "reinstated")
                    ev.append((parse_date(m.group(1)), m.group(2), on, f"{doc.name}", line.strip()))
                for m in re.finditer(r"[Cc]orrection[^.]*?(G-\d{3})[^.]*", line):
                    ev.append((doc.date, m.group(1), None, doc.name, line.strip()))
        return sorted(ev)

    def register(self):
        reg = next((x for x in self.docs if x.kind == "garage_register"), None)
        out = {}
        if reg:
            for line in reg.text.splitlines():
                parts = [p.strip() for p in line.split("|")]
                if parts and re.match(r"G-\d{3}$", parts[0]) and len(parts) >= 4:
                    out[parts[0]] = parts[3].lower() == "yes"
            date_m = re.search(r"as_of_(\d{4}-\d{2}-\d{2})", reg.name)
            return out, reg.name, date_m.group(1) if date_m else None
        return out, None, None

    def garage_status(self, gid, on_date):
        reg, regfile, reg_date = self.register()
        status = reg.get(gid)
        why = [f"{regfile} lists {gid} as {'cashless' if status else 'not cashless'}" if status is not None else f"{gid} is not on the {regfile}"]
        cites = [f"{regfile}, sheet Network"] if regfile else []
        # replay every bulletin event for this garage in date order; events after the register date move it forward,
        # events before it are already reflected in the register, so replay from the start for past dates
        state = None
        for when, g, on, bfile, text in self.garage_events:
            if g != gid or when is None or when > on_date or on is None:
                continue
            state = (on, when, bfile, text)
        if state is not None:
            status = state[0]
            why.append(f"bulletin {state[2]}: {state[3]}")
            cites.insert(0, f"{state[2]}, item for {gid}")
        elif reg_date and on_date < reg_date:
            why.append("no bulletin changed it before that date")
        return {"cashless": bool(status), "why": "; ".join(why), "cites": cites}

    # ---- labour rate: base rate times the multiplier for the garage's city tier (Manual 12.2) ----
    def labour(self, operation, gid):
        g = store.garage(gid)
        card = next((x for x in self.docs if x.kind == "labour_rates"), None)
        if not (g and card):
            return None
        tier = g["city_tier"]
        for line in card.text.splitlines():
            cells = [c.strip() for c in line.split("|")]
            if cells and cells[0].lower().startswith(operation.lower()) and len(cells) >= 6:
                try:
                    rate = int(float(cells[2 + int(tier)]))
                except (ValueError, IndexError):
                    continue
                return {"rate": rate, "tier": tier, "garage": g, "base": cells[2], "unit": cells[1],
                        "cites": [f"{card.name}, sheet Rates_2026", f"{card.name}, sheet Multipliers (hidden)", "database: garages"]}
        return None
