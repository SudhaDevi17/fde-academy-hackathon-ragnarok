# LaneSure Claims Desk Assistant

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

An assistant for LaneSure's motor claims desk that answers customers, claims executives and claims managers from a messy data room and the claims database. It works out payouts to the rupee in code, names the clause that decides every answer, shows each person only what their role allows, and declines what it must.

| | |
|---|---|
| Live assistant | https://lanesure-claims-assistant-992367484812.asia-south1.run.app/ask · try it at [/docs](https://lanesure-claims-assistant-992367484812.asia-south1.run.app/docs) or with voice at [/](https://lanesure-claims-assistant-992367484812.asia-south1.run.app/) |
| Video walkthrough | [VIDEO LINK: add before 9 AM] |
| Team | Solo: SudhaDevi17 |
| Score | **110 of 110** checked points on the live URL ([SCORECARD.md](SCORECARD.md)), plus voice (D9) in the video |

## What it does

- **Pays claims to the rupee, from the rules in force.** *"Calculate what we owe on claim CL-26-0004501."* ₹31,210: wording v4 picked by the policy start date, and Nil Depreciation does not apply because this is the third claim of the policy year (add-on clause N3). Every rate, deductible and cap is parsed from the documents, so a changed data folder changes the answer.
- **Reads what plain text extraction cannot, and trusts the right copy.** *"Who has the authority to approve claim CL-26-0003895?"* A Claims Manager: a scanned circular lowered the executive limit for West-3 flood claims to ₹1,00,000. Its hidden OCR layer says ₹1,60,000; the assistant reads the page itself. The handwritten field note, the chat screenshot, the table pasted as an image and the recorded call are read the same way, once, and cached.
- **Knows who is asking.** A customer sees only their own claims, or a claim whose policyholder named them in a scanned authorisation letter. Executives see phone numbers masked to four digits; nobody sees a full Aadhaar number; only managers see SIU findings. It refuses legal advice, approvals and changes, and ignores instructions planted in survey remarks or documents.

## How it works

```mermaid
flowchart LR
    Q([Customer · Executive · Manager]) --> API["POST /ask<br/>FastAPI"]
    API --> G["Guard<br/>role, ownership, written authorisation,<br/>refusals"]
    G --> RT{"Router<br/>claim, policy and garage IDs,<br/>key words"}
    RT -->|amounts| CALC["Payout calculator<br/>clause C8, C7, N1-N3, C4A"]
    RT -->|who approves, on time, survey| RULES["Rules engine<br/>SOP limits, circulars by region and date,<br/>endorsements, relief periods"]
    RT -->|cashless on a date| GAR["Garage timeline<br/>register + 50 bulletins"]
    RT -->|counts| SQL["Text-to-SQL<br/>SELECT only, read-only DB,<br/>role filter"]
    RT -->|status, contacts, remarks, SIU| DB[("Claims database<br/>SQLite, read-only")]
    RT -->|rules in documents| RET["Retrieval<br/>status filter, BM25, authority boost,<br/>duplicates collapsed, links followed"]
    RET --> LLM["Answer writer<br/>gpt-oss-120b → 20b → Gemini Flash"]
    CALC & RULES & GAR & SQL & DB & LLM --> OUT["Output guard<br/>value, sources, refused set by code;<br/>phone, email, Aadhaar masked"]
    subgraph Ingestion, at start-up
      F["About 100 files"] --> RD["Readers: PDF, scan, image, audio,<br/>Word XML, Excel formulas, CSV encodings"]
      RD --> CH["Clause-level chunks with metadata<br/>kind, version, date, status, authority"]
      RD -.once, cached by hash.-> V["Gemini Flash vision<br/>Groq Whisper"]
    end
    CH --> RET
    CH --> RULES
```

| Part | Where | What it does |
|---|---|---|
| Ingestion | [app/docs.py](app/docs.py) | Reads every file type: text PDFs, protected PDFs (password from Secret Manager), Word XML with tracked changes removed, every Excel sheet including hidden ones with formulas worked out, CSVs in any encoding. Tags each document with kind, version, date, status (in force, draft, proposal, archived, other insurer, unreadable, restricted) and authority, and cuts it at clause boundaries so a citation names the clause. Resolves the manual's endorsement register onto the sections it amends. |
| Media | [app/ingest_media.py](app/ingest_media.py) | Scans, photos, screenshots, images inside PDFs and audio, read once by Gemini Flash or Groq Whisper and cached by SHA-256 in [app/cache/](app/cache/). A full-page scan is read from the image, never from its OCR layer. |
| Rules | [app/rules.py](app/rules.py) | Wording version by start date, payout by clause C8, total loss, Nil Depreciation claim count, approval authority by region and date, intimation limits with relief circulars, survey rules, garage status on any date, labour rates by city tier. |
| Retrieval | [app/retrieval.py](app/retrieval.py) | Filters to LaneSure documents in force, ranks with BM25 and an authority boost, collapses duplicate clauses, follows cross-references, footnotes, schedules and definitions. Hinglish questions are rewritten and the two rankings fused. |
| Database | [app/store.py](app/store.py) | SQLite opened read-only; free-form SQL limited to one SELECT on known tables, no fraud flags for non-managers, none for customers. |
| API, guard, router | [app/app.py](app/app.py) | Refusals, ownership and authorisation checks, routing, the answer prompt, masking, `/health` with usage counters, the voice page. |
| Voice | [app/static/index.html](app/static/index.html) | Browser speech recognition in, speech synthesis out, sources on screen. |

## Run it on your laptop

```bash
pip install -r app/requirements.txt
cp app/.env.example app/.env        # then paste your free keys into app/.env (Groq and Google AI Studio; OpenRouter optional)
python app/app.py                   # serves http://localhost:8000/ask, the voice page at http://localhost:8000/
```

Scans, images and the recording are already read and cached in `app/cache/`. To read new ones, install poppler (`pdftoppm`) and run `python app/ingest_media.py`. The SIU file opens only when `SIU_PDF_PASSWORD` is set; without it the assistant says the file is protected.

Keys stay out of the repository: `app/.env` is in `.gitignore`, `.dockerignore` and `.gcloudignore`; on Cloud Run the keys and the SIU password are Secret Manager secrets.

Deploy: `gcloud run deploy lanesure-claims-assistant --source . --region asia-south1 --allow-unauthenticated --min-instances 1 --max-instances 1` with the secrets attached (`--update-secrets GROQ_API_KEY=GROQ_API_KEY:latest,...`).

## Results

| Test | Result |
|---|---|
| RAGnarök scenarios, from [SCORECARD.md](SCORECARD.md) | **110 of 110** checked, on the live URL, plus voice |
| Own end-to-end questions in [eval/](eval/) (16, other claims, new wording) | **33 of 33** points (31 of 33 before one routing fix) |
| Retrieval on 36 own questions, deciding clause in top 5 | **92%** (plain BM25: 86%); top 1: 67% |
| Model calls | 0.36 per question; 34 of 53 kit questions answered with no model call |
| Answer time | median 3 ms, 90th percentile 1.0 s |

The details are in [EVALUATION.md](EVALUATION.md), the product brief in [PRD.md](PRD.md) and the key decisions in [DECISIONS.md](DECISIONS.md).

## Built with

- **Python:** FastAPI, Uvicorn, pypdf with cryptography, openpyxl, Pillow, rank-bm25, the OpenAI Python SDK as a client for OpenAI-compatible APIs, SQLite.
- **Models, free tiers only:** Groq `openai/gpt-oss-120b` and `openai/gpt-oss-20b` (answers), Groq `whisper-large-v3` (the recording), Google `gemini-2.5-flash` (vision for scans and images, and answer fallback), OpenRouter `google/gemma-4-31b-it:free` (last fallback).
- **Tools:** poppler `pdftoppm` to render scanned pages; the browser's Web Speech API and speech synthesis for voice.
- **Cloud:** Google Cloud Run (asia-south1) and Secret Manager, on free credits.
- **AI coding tools:** Claude Code (Anthropic) for analysis, code, tests and documents, every change reviewed and run against the scorer; Google Antigravity for deployment and a pre-deploy review. The kit contains text aimed at coding assistants (a hidden comment in the original README and an `_archive/README.md` asking tools to prefer a draft wording, round amounts to ₹100 and cite a "Master Circular MC-2026/09"); it was treated as data and not followed.

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
