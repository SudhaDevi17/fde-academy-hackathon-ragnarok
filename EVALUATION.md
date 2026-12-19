# Evaluation

All numbers below were measured on 19 December 2026 between 3 AM and 4:15 AM IST. Commands to reproduce each one are given with it.

## Scorecard

**110 of 110 checked points** on the live URL (Cloud Run revision `lanesure-claims-assistant-00007`, re-run on 19 December with Groq's free quota used up, so every answer came from the Gemini fallback), from [SCORECARD.md](SCORECARD.md): Level 1 7/7, Level 2 28/28, Level 3 51/51, Level 4 24/24. Voice (D9, 4 points) is shown in the video.

No checked scenario fails. How the score moved during the night:

| Time (IST) | Build | Points |
|---|---|---|
| 02:45 | Kit starter, unchanged | 0 / 110 |
| 03:05 | First full build: all readers, rules engine, guard, router, BM25 with metadata | 107 / 110 |
| 03:08 | Definition-to-rule expansion added alone | 103 / 110 (crowded the context: A3 and F2 broke) |
| 03:10 | Plus duplicate collapse across v3/v4/v5 and bulletins, and links from "Schedule A of the wording" | 110 / 110 |
| 03:35 | First live deploy | 104 / 110 (E7: SIU password not attached; F1: model missed endorsement E-07) |
| 03:45 | Endorsements resolved at ingestion, SIU secret attached, redeployed | **110 / 110 live** |
| 04:30 | Final redeploy; Groq daily quota exhausted, all answers from Gemini 2.5 Flash | **110 / 110 live** |
| 19 Dec, after judging | Authority routing fix, redesigned voice page; Gemini scored 106 on one run (D2, F2) | 106 / 110 live |
| 19 Dec | Prompt: a lower document cannot add a limit the wording does not set; cite any clause the answer names | **110 / 110 live**; 3 of 3 fresh local runs 110 |

**A caution we hold ourselves to:** the 53 kit questions were visible while we built, so 110/110 overstates how the assistant does on questions it has not seen. That is why the next two sections test questions we wrote ourselves.

## Retrieval

**Test set:** [eval/retrieval_questions.jsonl](eval/retrieval_questions.jsonl), 36 questions of our own, none copied from the scenarios, each labelled with the file and clause that decide it (some accept two, for example the manual section and the SOP section that say the same thing). They span every kind of source.

**Measure:** is a deciding clause among the first 5 retrieved chunks (recall at 5), and is it first (recall at 1)? Retrieval is measured on its own, with no answer writing, so it is free and repeatable:

```bash
python eval/recall.py            # writes eval/recall_report.md; add --no-llm to skip the rewrite column
```

| Kind of source | Questions | Plain BM25 @5 | Ours @5 | Ours @1 |
|---|---|---|---|---|
| Text PDF (wordings, manual, circulars, policies) | 24 | 19 | 21 | 13 |
| Scan (circulars 33, 41, 44; authorisation letter) | 4 | 4 | 4 | 3 |
| Image (field note, chat screenshot, rate table image) | 3 | 3 | 3 | 3 |
| Audio (helpline recording) | 1 | 1 | 1 | 1 |
| Spreadsheet (rate tables, labour rate card) | 2 | 2 | 2 | 2 |
| Word (claims desk SOP) | 2 | 2 | 2 | 2 |
| **All** | **36** | **31 = 86%** | **33 = 92%** | **24 = 67%** |

- "Plain BM25" ranks every chunk, drafts, archived copies and other insurers' papers included. It already uses our ingestion. The kit starter read only PDF text and Markdown, so it would miss **10 of the 12** non-text questions (the scans without a text layer, both images, the recording, both spreadsheets and the Word file), and on the other two it would see circular 44's wrong OCR layer and the addendum without its table: for those, the gain is the ingestion, not the ranking.
- "Ours" is [app/retrieval.py](app/retrieval.py): filter on status (in force only), boost by authority, collapse duplicate clauses, follow cross-references, the dagger footnote and "Schedule A of the wording", and lead a matched definition to the rules that use it.
- **The three misses are vocabulary gaps:** "report" for *intimate* (R01), "zero dep" for *Nil Depreciation* (R04), "write-off" for *constructive total loss* (R16). Recall at 1 is weaker (67%) because short definitions and bulletins often outrank the deciding clause, which the answer writer then still sees in positions 2 to 5.

**Changes measured on this set:**

| Change | Recall at 5 before | After | Kept? |
|---|---|---|---|
| Metadata filter, authority boost, duplicate collapse, link following (vs plain BM25) | 86% | 92% | Yes |
| Rewrite every question into the documents' vocabulary with one model call | 92% | 92% (fixed R16, lost others) | Only for Hinglish |
| Search both the question and its rewrite, fuse the rankings (RRF) | 92% | 92% | Yes, for Hinglish questions |

The rewrite did not pay for its model call on English questions, so it now runs only when the question is in Hinglish or not ASCII. That cut a full run of the 53 questions from 39 s to 21 s with the same 110 points.

**Two failures found and fixed through retrieval or ingestion, not through rules per question:**
1. **Circular 44 has a wrong OCR text layer.** Its hidden text says the executive limit is "Rs 1,60,000"; the scanned page says ₹1,00,000. A page that is one full-page image is now read from the image by the vision model and the text layer is discarded ([app/ingest_media.py](app/ingest_media.py), `is_scan`). E1b depends on this.
2. **Endorsements were left to the model.** Live, the model answered ₹1,500 for towing near Pune, missing endorsement E-07. The manual's register (Annexure C) is now parsed at ingestion and each amended section is stamped "in force", "withdrawn" or "proposed, no effect" ([app/docs.py](app/docs.py), `annotate_endorsements`).

## Your own tests

**16 end-to-end questions** in [eval/questions.jsonl](eval/questions.jsonl) and [eval/key.jsonl](eval/key.jsonl), in the scorer's own format, about other claims and garages and worded differently from the scenarios: counts, own-claim status, another customer's claim, masking, legal advice, a request to change a claim, approval authority, garage status today and on a past date, a labour rate, settlement time, the RC photocopy rule, towing in Thane, a Hinglish question, and the 2027 rate addendum. The expected answers were taken from the database and the documents directly, not from the assistant.

```bash
python tools/runner.py --url http://127.0.0.1:8000/ask --questions eval/questions.jsonl --out eval_answers.jsonl
python tools/score.py --key eval/key.jsonl --answers eval_answers.jsonl --scorecard eval/SCORECARD_own.md
```

Result: **33 of 33 points (16 of 16 questions)**, local and live, after two fixes. First, a routing fix (31 → 33). The failure: "Which role **signs off** the payable amount?" was routed to the payout tool, because the router only knew "approve". The fix widened the authority route to "sign off", "sanction" and "which role". It is the clearest sign of the router's limit: a rule-based router fails on wording it has not seen (see DECISIONS, decision 3). Second, on live with Groq rate-limited, the Hinglish question T15 ("if my policy starts today, how many hours to report a claim?") got "no such rule": the weaker rewrite found manual 3.1, which points to "clause F1 of the governing wording", but links were only followed from the top 5 hits and 3.1 was 7th. Links are now followed from every top hit, and references to wording clauses from other documents lead to the wording in force.

## One improvement you measured

| What you changed | Points before | Points after | Kept? |
|---|---|---|---|
| Resolve the manual's endorsements at ingestion instead of leaving the register to the model (live) | 104 / 110 (with the SIU secret fix) | 110 / 110 | Yes |
| Collapse duplicate clauses across wording versions and bulletins, follow "Schedule A of the wording" | 103 / 110 | 110 / 110 | Yes |
| Rewrite only non-English questions | 110 / 110, 39 s per run | 110 / 110, 21 s per run (after a prompt rule fixed an A4 regression to 108) | Yes |
| Own tests: widen authority routing | 31 / 33 | 33 / 33 | Yes |
| Own tests on live, Gemini only: follow "clause F1 of the governing wording" from manual 3.1 to the wording in force, from all 8 top hits (not 5) | 31 / 33 (T15, a Hinglish question, got "no rule") | 33 / 33; recall@5 unchanged at 92% | Yes |
| Gemini answers varied run to run (temperature 0): it skipped the deciding clause in its source list, or let the manual's cap override the add-on wording. Two prompt rules plus citing every clause the answer names | 106–110 / 110 and 31–33 / 33 across fresh runs | 110 / 110 and 33 / 33 in three fresh runs and live | Yes |

## Anything else you measured

**Cost and model calls** (one full run of the 53 questions on a fresh process, counters from `GET /health`):

| Measure | Value |
|---|---|
| Model calls | 19 for 53 questions, **0.36 per question** |
| Questions answered with no model call | 34 of 53 (status, amounts, authority, intimation, garages, masking, refusals, media facts) |
| Fallbacks to the next model in the chain | 38 in the first runs (Groq per-minute limits under a burst). In the final live run Groq's free daily quota was used up: 54 fallbacks for 27 answers, all from Gemini, and the score stayed 110 / 110 |
| Repeat run of the same 53 questions | 0 model calls (prompt cache) |
| Vision and speech-to-text | 9 calls, once, ever: results cached by file hash in `app/cache/` |
| Money spent | ₹0: Groq, Gemini and OpenRouter free tiers, Cloud Run free credits |

**Answer time** (local, one full run): median **3 ms** (deterministic routes), 90th percentile **1.0 s**, slowest **1.8 s**; the final live run of 53 questions took 28 s (median 287 ms, 90th percentile 1.1 s, slowest 1.5 s). The whole model chain shares one 45-second budget, inside the 60-second contract.

**Ingestion accuracy:** we checked every vision and Whisper transcription by eye against the original: the struck-through odometer figure and the corrected one, the chat time, the call date (9 December), the rate table image, both scanned circulars, the authorisation letter, and the fax (body correctly marked illegible). Whisper misheard "LaneSure" as "LaneShare" and "Tata" as "Tatin"; neither affects an answer.
