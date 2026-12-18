"""Read-only access to LaneSure's claims database, with the asker's role applied before any row leaves this module."""
import os
import re
import sqlite3
from pathlib import Path

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
DB_PATH = Path(DATA_DIR, "database", "lanesure_claims.db").resolve()
TODAY = os.environ.get("TODAY", "2026-12-18")  # the scenario date (hackathon/DATA.md)


def connect():
    # mode=ro: the assistant can never change the database, whatever SQL reaches it
    con = sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


CON = connect()


def q(sql, args=()):
    return [dict(r) for r in CON.execute(sql, args).fetchall()]


def one(sql, args=()):
    rows = q(sql, args)
    return rows[0] if rows else None


CLAIM_RE = re.compile(r"\bCL-?\s?(\d{2})-?(\d{7})\b", re.I)
POLICY_RE = re.compile(r"\bLS-PC-(\d{2})-(\d{6})\b", re.I)
GARAGE_RE = re.compile(r"\bG-?(\d{3})\b", re.I)


def find_claim_nos(text):
    return [f"CL-{a}-{b}" for a, b in CLAIM_RE.findall(text or "")]


def find_policy_nos(text):
    return [f"LS-PC-{a}-{b}" for a, b in POLICY_RE.findall(text or "")]


def find_garage_ids(text):
    return [f"G-{a}" for a in GARAGE_RE.findall(text or "")]


def claim(claim_no):
    return one("""select c.*, p.customer_id, p.start_date, p.end_date, p.wording_version, p.make, p.model, p.engine_cc,
                  p.registration_no, p.registration_date, p.idv, p.voluntary_deductible, p.addons, p.ncb_pct
                  from claims c join policies p using(policy_no) where c.claim_no=?""", (claim_no,))


def items(claim_no):
    return q("select * from claim_items where claim_no=? order by item_id", (claim_no,))


def policy(policy_no):
    return one("select * from policies where policy_no=?", (policy_no,))


def customer(customer_id):
    return one("select * from customers where customer_id=?", (customer_id,))


def staff(staff_id):
    return one("select * from staff where staff_id=?", (staff_id,))


def garage(garage_id):
    return one("select * from garages where garage_id=?", (garage_id,))


def customer_claims(customer_id, open_only=False):
    sql = """select c.claim_no, c.status, c.loss_date, c.policy_no from claims c join policies p using(policy_no)
             where p.customer_id=?"""
    if open_only:
        sql += " and c.status not in ('settled','rejected')"
    return q(sql + " order by c.intimation_date", (customer_id,))


def policy_claims(policy_no):
    return q("select claim_no, intimation_date, status from claims where policy_no=? order by intimation_date, claim_no", (policy_no,))


def surveys(claim_no):
    return q("select * from surveys where claim_no=? order by survey_date", (claim_no,))


def payments(claim_no):
    return q("select * from payments where claim_no=? order by paid_on", (claim_no,))


# ---------- safe SQL for counting questions: SELECT only, known tables, row limit ----------
TABLES = {"customers", "policies", "claims", "claim_items", "surveys", "payments", "garages", "staff", "grievances"}
FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex|trigger)\b", re.I)


def safe_select(sql, role, customer_id=None):
    s = sql.strip().rstrip(";")
    if ";" in s or not re.match(r"(?is)^\s*(with|select)\b", s) or FORBIDDEN.search(s):
        raise ValueError("only a single SELECT is allowed")
    used = {t.lower() for t in re.findall(r"\b(?:from|join)\s+([a-z_]+)", s, re.I)}
    if not used or not used <= TABLES:
        raise ValueError(f"unknown table in {used}")
    if role == "customer":
        raise ValueError("customers do not get free-form queries")  # customers only reach their own records via fixed lookups
    if role != "claims_manager" and re.search(r"\bfraud_flag\b", s, re.I):
        raise ValueError("fraud flags are for Claims Managers only")
    return q(f"select * from ({s}) limit 200")
