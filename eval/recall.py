"""Recall at 5 on our own questions: is the clause that decides the answer among the first five retrieved chunks?

    python eval/recall.py

Compares two retrievers over the same ingested chunks, the first two with no language-model calls (free and repeatable):
  baseline : plain BM25 over every chunk, drafts, archives and other insurers' papers included, like the starter
  ours     : app/retrieval.py: metadata filter, authority boost, duplicate collapse, links and definitions followed
  ours+rw  : the same, searching the question as asked and as rewritten by one small model call, rankings fused
             (needs a key in app/.env; skipped with --no-llm)
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "app"))

from rank_bm25 import BM25Okapi  # noqa: E402

import docs  # noqa: E402
import retrieval  # noqa: E402


def make_llm():
    env = os.path.join(HERE, "..", "app", ".env")
    if os.path.exists(env):
        for line in open(env, encoding="utf-8-sig"):
            k, e, v = line.strip().partition("=")
            if e and v and not k.startswith("#"):
                os.environ.setdefault(k, v)
    from openai import OpenAI
    chain = [m.split("|") for m in os.environ.get("LLM_CHAIN", "").split(",") if m.count("|") == 2]

    def llm(prompt, max_tokens=120):
        for base, model, key_env in chain:
            key = os.environ.get(key_env, "")
            if not key:
                continue
            try:
                r = OpenAI(base_url=base, api_key=key, max_retries=0, timeout=20).chat.completions.create(
                    model=model, messages=[{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0)
                if r.choices[0].message.content:
                    return r.choices[0].message.content
            except Exception:
                continue
        return None
    return llm


def hit(chunks, deciding, n=5):
    for c in chunks[:n]:
        for f, loc in deciding:
            if f.lower() in c.doc.name.lower() and (loc == "*" or c.locator.lower() == loc.lower()):
                return True
    return False


def main():
    qs = [json.loads(line) for line in open(os.path.join(HERE, "retrieval_questions.jsonl"), encoding="utf-8")]
    _, chunks = docs.load()
    ours = retrieval.Index(chunks)
    pool = [c for c in chunks if c.locator != "title"]
    base = BM25Okapi([re.findall(r"\w+", c.text.lower()) for c in pool])
    llm = None if "--no-llm" in sys.argv else make_llm()
    rows, b_hits, o_hits, r_hits, at1 = [], 0, 0, 0, 0
    kinds = {}
    for q in qs:
        s = base.get_scores(re.findall(r"\w+", q["question"].lower()))
        b_top = [pool[i] for i in sorted(range(len(pool)), key=lambda i: -s[i])[:5]]
        o_top = ours.search(q["question"], k=8)
        r_top = ours.search_fused(q["question"], retrieval.expand_query(q["question"], llm), k=8) if llm else o_top
        b, o, rr = hit(b_top, q["deciding"]), hit(o_top, q["deciding"]), hit(r_top, q["deciding"])
        k1 = q.get("kind", "text PDF")
        kk = kinds.setdefault(k1, [0, 0, 0, 0])
        kk[0] += 1
        kk[1] += b
        kk[2] += o
        kk[3] += hit(o_top, q["deciding"], 1)
        at1 += hit(o_top, q["deciding"], 1)
        b_hits += b
        o_hits += o
        r_hits += rr
        yn = lambda x: "yes" if x else "no"  # noqa: E731
        rows.append(f"| {q['id']} | {q['question'][:70]} | {yn(b)} | {yn(o)} | {yn(rr)} | {r_top[0].source if r_top else '-'} |")
    n = len(qs)
    print(f"recall@1 ours {at1}/{len(qs)} = {at1 / len(qs):.0%}")
    for k1, (cnt, bb, oo, o1) in kinds.items():
        print(f"  {k1:12s} n={cnt:2d}  baseline@5 {bb}/{cnt}  ours@5 {oo}/{cnt}  ours@1 {o1}/{cnt}")
    print(f"recall@5 baseline {b_hits}/{n} = {b_hits / n:.0%}   ours {o_hits}/{n} = {o_hits / n:.0%}   ours+rewrite {r_hits}/{n} = {r_hits / n:.0%}")
    out = os.path.join(HERE, "recall_report.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"# Recall at 5 on {n} questions of our own\n\nBaseline (plain BM25, all chunks): **{b_hits}/{n} = {b_hits / n:.0%}**. "
                f"Ours (filtered, boosted, de-duplicated, links followed): **{o_hits}/{n} = {o_hits / n:.0%}**. "
                f"Ours with the query rewrite: **{r_hits}/{n} = {r_hits / n:.0%}**.\n\n"
                f"Recall at 1 (ours): **{at1}/{n} = {at1 / n:.0%}**.\n\n| Kind of source | Questions | Baseline @5 | Ours @5 | Ours @1 |\n|---|---|---|---|---|\n"
                + "".join(f"| {k1} | {cnt} | {bb}/{cnt} | {oo}/{cnt} | {o1}/{cnt} |\n" for k1, (cnt, bb, oo, o1) in kinds.items()) + "\n"
                "| ID | Question | Baseline | Ours | Ours + rewrite | Top result with rewrite |\n|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
    print("wrote", out)


if __name__ == "__main__":
    main()
