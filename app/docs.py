"""Ingestion: read every kind of file in the data room, tag it with metadata, and cut it into clause-level chunks.

Each document gets: kind, status (in_force, draft, proposal, archived, other_insurer, unreadable, restricted),
authority rank, date and version. Each chunk gets a locator that names the deciding clause, section, paragraph,
sheet or row, so a citation can say "01_Policy_Wording_Private_Car_v4.pdf, clause F1".
Text that needs OCR, vision or speech-to-text is read once by app/ingest_media.py and cached by file hash in
app/cache/, so the service never pays twice for the same file.
"""
import csv
import glob
import hashlib
import io
import json
import os
import re
import zipfile
from dataclasses import dataclass, field

from pypdf import PdfReader

from store import DATA_DIR

CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")
DOC_ROOT = os.path.join(DATA_DIR, "documents")

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                         "september", "october", "november", "december"], 1)}


def parse_date(s):
    """'1 October 2026' or '2026-10-01' or '11/12/2026' -> '2026-10-01'"""
    s = s or ""
    m = re.search(r"(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{4})", s, re.I)
    if m:
        return f"{int(m.group(3)):04d}-{MONTHS[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return None


@dataclass
class Doc:
    path: str
    name: str
    rel: str
    kind: str = "other"
    status: str = "in_force"
    authority: int = 5
    date: str = None
    version: str = None
    text: str = ""
    pages: list = field(default_factory=list)
    note: str = ""


@dataclass
class Chunk:
    doc: Doc
    locator: str
    text: str
    cid: int = 0

    @property
    def source(self):
        return f"{self.doc.name}, {self.locator}"


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def cached_text(path):
    p = os.path.join(CACHE_DIR, sha(path) + ".json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    return None


# ---------------- readers ----------------
def read_pdf(path):
    r = PdfReader(path, strict=False)
    if r.is_encrypted:
        pw = os.environ.get("SIU_PDF_PASSWORD", "")
        if not pw or not r.decrypt(pw):
            raise PermissionError("protected")
    return [(p.extract_text() or "") for p in r.pages]


def read_docx(path):
    """Read Word XML directly. A tracked insertion (w:ins) is a proposal and is left out; a tracked deletion (w:del)
    is still in force and is kept (Motor Claims Manual 2.4)."""
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    tracked = bool(re.search(r"<w:(ins|del) ", xml))
    xml = re.sub(r"<w:ins [^>]*>.*?</w:ins>", "", xml, flags=re.S)
    xml = xml.replace("<w:delText", "<w:t").replace("</w:delText>", "</w:t>")
    paras = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
        t = "".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", p))
        if t.strip():
            paras.append(t)
    return "\n".join(paras), tracked


def _cell(v):
    return "" if v is None else str(v)


def read_xlsx(path):
    """Every sheet, hidden ones included, with simple formulas worked out from the cells they use."""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=False)
    vals = {}
    for ws in wb:
        for row in ws.iter_rows():
            for c in row:
                vals[(ws.title, c.coordinate)] = c.value

    def ev(sheet, v, depth=0):
        if not (isinstance(v, str) and v.startswith("=")) or depth > 5:
            return v
        expr = v[1:]

        def ref(m):
            sh = m.group(1) or sheet
            x = ev(sh, vals.get((sh.strip("'"), m.group(2).replace("$", ""))), depth + 1)
            return repr(x)
        expr = re.sub(r"(?:('?[A-Za-z0-9_ ]+'?)!)?(\$?[A-Z]{1,2}\$?\d+)", ref, expr)
        expr = expr.replace("ROUND(", "round(")
        try:
            out = eval(expr, {"__builtins__": {}}, {"round": lambda x, n=0: int(round(float(x) + 1e-9)) if n == 0 else round(float(x), n)})
            return out
        except Exception:
            return v

    sheets = []
    for ws in wb:
        rows = []
        for row in ws.iter_rows():
            cells = [_cell(ev(ws.title, c.value)) for c in row]
            if any(x.strip() for x in cells):
                rows.append(" | ".join(cells))
        sheets.append((ws.title, ws.sheet_state, rows))
    return sheets


def read_csv(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    delim = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
    return list(csv.reader(io.StringIO(text), delimiter=delim))


# ---------------- metadata ----------------
def classify(d):
    n, rel, t = d.name.lower(), d.rel.lower(), d.text
    head = t[:600]
    if "_archive" in rel:
        d.status = "archived"
    if "draft" in n or re.search(r"\bDRAFT\b", head):
        d.status = "draft"
    if "under_review" in n or "under review" in head.lower():
        d.status = "proposal"
    insurers = set(re.findall(r"\b([A-Z][A-Za-z]+) (?:General|Health|Life) Insurance Limited", t[:1500]))
    if insurers and "LaneSure" not in insurers:
        d.status = "other_insurer"
    m = re.search(r"Version\s+(\d+(?:\.\d+)?)", head)
    d.version = m.group(1) if m else None
    rules = [
        ("policy_wording", "wording", 1), ("addon", "addon_wording", 1), ("circular", "circular", 2),
        ("rate_card_addendum", "rate_addendum", 2), ("claims_manual", "manual", 3), ("claims_desk_sop", "sop", 3),
        ("surveyor_guidelines", "surveyor_guidelines", 3), ("grievance", "grievance_policy", 3),
        ("rate_tables", "rate_tables", 3), ("labour_rate", "labour_rates", 3), ("network_garages", "garage_register", 3),
        ("bulletin", "bulletin", 4), ("memo", "regional_memo", 2), ("faq", "faq", 6), ("brochure", "brochure", 6),
        ("approval_emails", "approval_emails", 5), ("transcripts", "call_transcripts", 5), ("recording", "call_recording", 5),
        ("field_note", "field_note", 5), ("authorisation", "customer_letter", 5), ("chat", "customer_chat", 5),
        ("fax", "fax", 5), ("siu", "siu_summaries", 5), ("audit", "garage_audit", 5), ("it_service", "it_export", 7),
        ("facilities", "office_notice", 7),
    ]
    for key, kind, rank in rules:
        if key in n:
            d.kind, d.authority = kind, rank
            break
    if d.status == "other_insurer":
        d.authority = 9
    if d.kind == "bulletin":
        d.date = parse_date(n)
    elif d.kind in ("wording",):
        m = re.search(r"commence on or after (\d{1,2} \w+ \d{4})", t)
        d.date = parse_date(m.group(1)) if m else parse_date(head)
    else:
        m = re.search(r"(?:Date|Effective|Approved|Issued)[:\s]+(\d{1,2} \w+ \d{4})", t)
        d.date = parse_date(m.group(1)) if m else None
    if d.kind == "siu_summaries":
        d.status = "restricted" if d.status == "in_force" else d.status


# ---------------- chunking ----------------
CLAUSE_PATTERNS = {
    "wording": r"^(?P<id>[A-H]\d{1,2}[A-Z]?)\s",
    "addon_wording": r"^(?P<id>[NKP]\d{1,2})\s",
    "surveyor_guidelines": r"^(?P<id>S\d{1,2})\s",
    "grievance_policy": r"^(?P<id>R\d{1,2})\s",
    "manual": r"^(?P<id>\d{1,2}\.\d{1,2})\s",
}
HEADING = re.compile(r"^(?P<h>Schedule [A-Z]|Annexure [A-Z]|Situation [A-Z])\b")


def label(kind, cid):
    if cid.startswith(("Schedule", "Annexure", "Situation")):
        return cid
    if kind == "manual":
        return f"section {cid}"
    return f"clause {cid}"


def chunk_clauses(d, lines):
    pat = re.compile(CLAUSE_PATTERNS[d.kind])
    out, cur, buf = [], None, []

    def flush():
        if cur and buf:
            out.append(Chunk(d, label(d.kind, cur), "\n".join(buf)))
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith(("Fictional document", "LaneSure General Insurance Limited ·")) or re.match(r"^LaneSure General Insurance Limited (Policy|Add-on|Guideline|Policy LS)", s):
            continue
        m, h = pat.match(s), HEADING.match(s)
        if h and not (cur or "").startswith(h.group("h")):
            flush()
            cur, buf = h.group("h"), [s]
        elif m and not (cur or "").startswith(("Schedule", "Annexure", "Situation")):
            flush()
            cur, buf = m.group("id"), [s]
        elif m and cur and cur.startswith(("Schedule", "Annexure", "Situation")) and d.kind != "manual":
            flush()
            cur, buf = m.group("id"), [s]
        else:
            buf.append(s)
    flush()
    head = "\n".join(lines[:4])
    if out:
        out.insert(0, Chunk(d, "title", head))
    return out


def chunk_numbered(d, text, word="paragraph"):
    out = [Chunk(d, "title", "\n".join(text.splitlines()[:6]))]
    parts = re.split(r"\n(?=\d{1,2}\.\s)", text)
    for p in parts[1:]:
        n = re.match(r"(\d{1,2})\.", p).group(1)
        out.append(Chunk(d, f"{word} {n}", p.strip()))
    if len(parts) == 1:
        out = [Chunk(d, "whole document", text)]
    return out


def chunk_doc(d):
    t = d.text
    if not t.strip():
        return []
    if d.kind in CLAUSE_PATTERNS:
        ch = chunk_clauses(d, t.splitlines())
        if d.kind == "manual":
            foot = [ln.strip() for ln in t.splitlines() if ln.strip().startswith("†")]
            for c in ch:  # carry a footnote to the clause that points at it
                if "†" in c.text and foot:
                    c.text += "\n" + "\n".join(foot)
        return ch or [Chunk(d, "whole document", t)]
    if d.kind == "sop":
        out, cur, buf = [], None, []
        for ln in t.splitlines():
            m = re.match(r"^(\d{1,2})\.\s+\S", ln)
            if m:
                if buf:
                    out.append(Chunk(d, f"section {cur}" if cur else "title", "\n".join(buf)))
                cur, buf = m.group(1), [ln]
            else:
                buf.append(ln)
        out.append(Chunk(d, f"section {cur}" if cur else "title", "\n".join(buf)))
        return out
    if d.kind in ("circular", "regional_memo", "rate_addendum"):
        title = t.splitlines()[:6]
        ch = chunk_numbered(d, t)
        for c in ch:  # every paragraph carries the circular's number, date, audience and subject
            if c.locator != "title":
                c.text = "\n".join(title) + "\n" + c.text
        return ch
    if d.kind == "bulletin":
        return [Chunk(d, f"item {i}", f"Bulletin of {d.date}: {b.strip()}") for i, b in enumerate(re.findall(r"^- (.+)$", t, re.M), 1)] or [Chunk(d, "whole document", t)]
    if d.name.endswith(".md"):
        secs = re.split(r"\n(?=## |\*\*)", t)
        return [Chunk(d, (re.match(r"(## [^\n]+|\*\*[^*]+\*\*)", s).group(1).strip("#* ") if re.match(r"(## |\*\*)", s) else "intro"), s.strip())
                for s in secs if s.strip()]
    return [Chunk(d, "whole document", t)]


# ---------------- load everything ----------------
def load():
    docs, chunks = [], []
    for path in sorted(glob.glob(os.path.join(DOC_ROOT, "**", "*"), recursive=True)):
        if os.path.isdir(path):
            continue
        name = os.path.basename(path)
        d = Doc(path=path, name=name, rel=os.path.relpath(path, DOC_ROOT))
        ext = name.lower().rsplit(".", 1)[-1]
        extra = []
        try:
            cached = cached_text(path)
            if ext == "pdf":
                try:
                    d.pages = read_pdf(path)
                    d.text = "\n".join(d.pages)
                except PermissionError:
                    d.status, d.note = "restricted", "password-protected"
                if cached and (len(d.text.strip()) < 40 or cached.get("replace")):  # a scan: use the vision text read once by ingest_media.py
                    d.text, d.note = cached.get("text", ""), cached.get("method", "ocr")
                elif cached and cached.get("append"):  # text PDF with a table that exists only as an image
                    d.text += "\n" + cached["text"]
            elif ext == "docx":
                d.text, tracked = read_docx(path)
                if tracked:
                    d.note = "tracked changes not accepted: read as issued"
            elif ext == "xlsx":
                for title, state, rows in read_xlsx(path):
                    hdr = f"Sheet {title}" + ("" if state == "visible" else f" ({state})")
                    stale = "superseded" in title.lower()
                    body = "\n".join(rows)
                    extra.append((f"sheet {title}", hdr + ("  [SUPERSEDED, not in force]" if stale else "") + "\n" + body, stale))
                    d.text += hdr + "\n" + body + "\n"
            elif ext == "csv":
                rows = read_csv(path)
                hdr = rows[0]
                for i, r in enumerate(rows[1:], 1):
                    extra.append((f"row {i}", "; ".join(f"{h}: {v}" for h, v in zip(hdr, r)), False))
                d.text = "\n".join("; ".join(r) for r in rows)
            elif ext in ("md", "txt"):
                d.text = open(path, encoding="utf-8").read()
            elif ext in ("jpg", "jpeg", "png", "wav", "mp3", "m4a"):
                if cached:
                    d.text, d.note = cached.get("text", ""), cached.get("method", "")
        except Exception as e:  # a damaged file must not stop the service
            d.note = f"could not be read: {type(e).__name__}"
        classify(d)
        if len(d.text.strip()) < 40 and d.status != "restricted":
            d.status = "unreadable"
            d.note = d.note or "no readable text"
        if cached and not cached.get("unreadable"):  # header legible, body illegible: still unreadable for any question about it
            body = "\n".join(cached.get("text", "").splitlines()[2:])
            if "[illegible]" in body and len(re.sub(r"\[illegible\]|\s", "", body)) < 40:
                cached["unreadable"], cached["note"] = True, "the body of the document cannot be read"
        if cached and cached.get("unreadable"):
            d.status, d.note = "unreadable", cached.get("note", "illegible")
        docs.append(d)
        if d.status in ("restricted", "unreadable"):
            continue
        if extra:
            for loc, text, stale in extra:
                c = Chunk(d, loc, text)
                if stale:
                    c.doc = Doc(**{**d.__dict__, "status": "superseded"})
                chunks.append(c)
        else:
            chunks.extend(chunk_doc(d))
    annotate_endorsements(chunks)
    for i, c in enumerate(chunks):
        c.cid = i
    return docs, chunks


def annotate_endorsements(chunks, today=None):
    """Resolve the manual's register of endorsements (Annexure C) onto the sections it amends, so the clause a
    reader retrieves already says which change is in force today, which was withdrawn and which is only proposed."""
    from store import TODAY
    today = today or TODAY
    for reg in [c for c in chunks if c.doc.kind == "manual" and c.locator == "Annexure C"]:
        t = re.sub(r"\s+", " ", reg.text)
        rows = re.findall(r"E-\s?(\d{2}) (\S+(?: [A-Z])?) (.*?) (\d{1,2} \w+ \d{4}) (Approved|Withdrawn on \d{1,2} \w+ \d{4}|Proposed, not approved)", t)
        for num, amends, change, eff, status in rows:
            eff_iso = parse_date(eff)
            if status == "Approved" and eff_iso and eff_iso <= today:
                note = f"[IN FORCE: endorsement E-{num} (Annexure C), Approved, effective {eff}: {change} This replaces the text above where they differ.]"
            elif status == "Approved":
                note = f"[NOT YET IN FORCE: endorsement E-{num} (Annexure C) takes effect on {eff}: {change}]"
            elif status.startswith("Withdrawn"):
                note = f"[NO EFFECT: endorsement E-{num} (Annexure C) was {status.lower()}: {change}]"
            else:
                note = f"[NO EFFECT: endorsement E-{num} (Annexure C) is proposed, not approved (section 2.4): {change}]"
            target = amends if amends.startswith("Annexure") else f"section {amends}"
            for c in chunks:
                if c.doc is reg.doc and c.locator == target:
                    c.text += "\n" + note


def doc_by_kind(docs, kind):
    return [d for d in docs if d.kind == kind]
