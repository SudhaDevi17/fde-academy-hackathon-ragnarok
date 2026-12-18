"""Retrieval: filter on metadata first, rank with BM25, then follow the links a clause makes.

1. Filter: only LaneSure documents in force. Drafts, archived copies, tracked-change proposals, superseded sheets,
   other insurers' papers, unreadable and restricted files never reach the answer writer.
2. Rank: BM25 over the chunk text plus its file name and locator, with a small boost by authority
   (wording > circular > manual/SOP > bulletin > FAQ/brochure), so the deciding clause outranks a summary of it.
3. Expand: follow "see Annexure C", "section 7.3", "(1.14)", "clause C4A" and the dagger footnote to the chunk they
   name, and add the manual's definition of any defined term the chunk uses (for example "Metro City").
Embeddings were left out on purpose: the corpus is about 700 short chunks, BM25 plus query rewriting and the
metadata filter find the deciding clause, and the container starts in seconds with no model download.
"""
import re

from rank_bm25 import BM25Okapi

EXCLUDE = {"draft", "archived", "proposal", "other_insurer", "unreadable", "restricted", "superseded"}
STOP = set("the a an of to in on for is are be by with and or what how much many does do can i my our we it this that at from as any which who whom when where under after before".split())


def toks(s):
    out = []
    for w in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", s.lower()):
        if w in STOP:
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


REWRITE = ("Rewrite this insurance claims-desk question as an English search query for a motor insurer's policy documents. "
           "Expand abbreviations and everyday words into the formal terms a policy wording uses (RC = registration certificate, "
           "zero dep or Nil Dep = Nil Depreciation add-on, NCB = No Claim Bonus, report = intimate, write-off = constructive total loss, "
           "towed or flatbed = towing). Reply with the query only, one line.\nQuestion: ")


def expand_query(q, llm):
    """The question plus a model's rewrite into the documents' own vocabulary (one short call; the question is kept)."""
    rw = llm(REWRITE + q, 120) if llm else None
    return q + " " + rw.strip() if rw else q


def describe(ch):
    d = ch.doc
    bits = [d.kind.replace("_", " ")]
    if d.version:
        bits.append(f"version {d.version}")
    if d.date:
        bits.append(f"dated/effective {d.date}")
    if d.note:
        bits.append(d.note)
    return ", ".join(bits)


class Index:
    def __init__(self, chunks):
        self.all = chunks
        self.live = [c for c in chunks if c.doc.status not in EXCLUDE and c.locator != "title"]
        self.bm = BM25Okapi([toks(f"{c.doc.name} {c.locator} {c.text}") for c in self.live]) if self.live else None
        self.by_doc = {}
        for c in self.live:
            self.by_doc.setdefault(c.doc.name, []).append(c)
        self.defs = {}
        for c in self.live:
            if c.doc.kind == "manual":
                m = re.match(r"\d+\.\d+\s+([A-Z][\w -]+?):", c.text)
                if m and c.locator.startswith("section 1."):
                    self.defs[m.group(1).lower()] = c

    def find(self, docname, locator):
        for c in self.by_doc.get(docname, []):
            if c.locator.lower() == locator.lower():
                return c
        return None

    def links(self, c):
        out = []
        t = c.text
        for a in re.findall(r"Annexure ([A-Z])\b", t):
            x = self.find(c.doc.name, f"Annexure {a}")
            if x:
                out.append(x)
        if c.doc.kind == "manual":
            for s in re.findall(r"(?:section|definition|\()\s*(\d{1,2}\.\d{1,2})\)?", t):
                x = self.find(c.doc.name, f"section {s}")
                if x:
                    out.append(x)
        if c.doc.kind == "wording":
            for s in re.findall(r"clause ([A-H]\d{1,2}[A-Z]?)", t):
                x = self.find(c.doc.name, f"clause {s}")
                if x:
                    out.append(x)
            if "Schedule A" in t:
                x = self.find(c.doc.name, "Schedule A")
                if x:
                    out.append(x)
        if c.doc.kind != "wording":
            # "Schedule A of the wording", "clause F1 of the governing wording": follow to the newest wording,
            # the one in force today; the answer prompt names which version governs older policies
            refs = [f"Schedule {s}" for s in re.findall(r"Schedule ([A-C]) of (?:the )?(?:policy )?wording", t)]
            refs += [f"clause {s}" for s in re.findall(
                r"clause ([A-H]\d{1,2}[A-Z]?)(?: limit)? of (?:the |your )?(?:governing |policy )?wording", t)]
            newest = next((n for n in sorted(self.by_doc, reverse=True) if "Policy_Wording" in n), None)
            for ref in dict.fromkeys(refs) if newest else []:
                x = self.find(newest, ref)
                if x:
                    out.append(x)
        for term, dc in self.defs.items():
            if term in t.lower() and dc is not c:
                out.append(dc)
        return out

    def search_fused(self, q, expanded, k=8):
        """Search the question as asked and as rewritten, then merge the two rankings by reciprocal rank fusion,
        so a rewrite can add the formal term without pushing out what the plain question already found."""
        if not expanded or expanded == q:
            return self.search(q, k)
        a, b = self.search(q, k), self.search(expanded, k)
        score = {}
        for lst in (a, b):
            for r, c in enumerate(lst):
                score[c.cid] = score.get(c.cid, 0) + 1 / (60 + r)
        byid = {c.cid: c for c in a + b}
        return [byid[i] for i in sorted(score, key=lambda i: -score[i])]

    def search(self, q, k=8):
        if not self.bm:
            return []
        qt = toks(q)
        scores = self.bm.get_scores(qt)
        ranked = []
        for i, s in enumerate(scores):
            if s <= 0:
                continue
            boost = {1: 1.25, 2: 1.2, 3: 1.1, 4: 1.0, 5: 0.95, 6: 0.8, 7: 0.6}.get(self.live[i].doc.authority, 0.9)
            ranked.append((s * boost, i))
        ranked.sort(reverse=True)
        # collapse repeats: a clause worded the same in v3, v4 and v5, or a reminder repeated in many bulletins,
        # takes one slot; the newest copy (latest version or date) is kept and cited
        groups = {}
        for sc, i in ranked:
            c = self.live[i]
            key = re.sub(r"\s+", " ", re.sub(r"Bulletin of [\d-]+: ", "", c.text)).strip().lower()
            prev = groups.get(key)
            if prev is None:
                groups[key] = (sc, c)
            elif (c.doc.version or "", c.doc.date or "") > (prev[1].doc.version or "", prev[1].doc.date or ""):
                groups[key] = (prev[0], c)
        top = [c for _, c in sorted(groups.values(), key=lambda x: -x[0])[:k]]
        seen, out = set(), []
        for c in top:
            if c.cid not in seen:
                seen.add(c.cid)
                out.append(c)
        extra = []
        # a matched definition leads to the rules that use the defined word (the question may describe the thing,
        # e.g. "hauled on a flatbed", without naming it, "towing")
        for c in top[:5]:
            term = next((t for t, dc in self.defs.items() if dc is c), None)
            if term:
                sub = self.bm.get_scores(toks(term))
                best = sorted(((s, i) for i, s in enumerate(sub) if s > 0 and self.live[i].locator != c.locator
                               and not self.live[i].locator.startswith("section 1.")), reverse=True)[:2]
                for _, i in best:
                    x = self.live[i]
                    sec = re.match(r"section (\d+)\.", x.locator)
                    sibs = [y for y in self.by_doc.get(x.doc.name, []) if sec and re.match(rf"section {sec.group(1)}\.\d+$", y.locator)] or [x]
                    for y in sibs[:6]:  # read the rule's whole section, as a desk reader would
                        if y.cid not in seen:
                            seen.add(y.cid)
                            extra.append(y)
        for c in top + extra[:]:
            for x in self.links(c):
                if x.cid not in seen and len(extra) < 10:
                    seen.add(x.cid)
                    extra.append(x)
        return out + extra
