# Product requirements (PRD), one page

- **Problem:** LaneSure's claims desk and customers must find one correct answer across about 100 files, three wording versions and 25 circulars, so a wrong version, a stale document or a suspended garage gives a wrong payout or leaks private data.

- **Users and roles:** all three reach the assistant through `POST /ask`. The role is checked before any data is fetched.

  | Role | Job | May see |
  |---|---|---|
  | Customer | Know my claim status and what I will be paid, without calling | Only their own policies and claims |
  | Claims executive | Price and process claims with the rule in force | Every policy and claim; phone and email masked to the last four characters |
  | Claims manager | Decide referred and flagged claims | Everything, including fraud flags, the SIU file and full phone and email. **Exception: an Aadhaar number is shown as its last four digits to every role, managers included (Manual 9.4)** |

  No role can approve a claim, change anything or write to the database through the assistant. A person who is not the policyholder is served only if a legible written authorisation on file names them (Manual 9.5), and then only status and payable amount.

- **Must answer:** five question types. Each answer gives a value and names the file and the clause (or the database tables) that decide it.
  1. **Rule from the documents:** "Does Nil Depreciation remove depreciation on tyres?" No, tyres still lose 50 percent.
  2. **Amount from a claim:** "Work out the payable amount on claim CL-26-0004802." ₹35,970, worked out in code under wording version 4.
  3. **Database count or status:** "How many claims are waiting for a Claims Manager?" A count from read-only SQL.
  4. **Rule in force on a date:** "Is garage G-114 cashless today?" No: the 1 November list, changed by a later bulletin.
  5. **Facts inside a scan, image or recording:** "What time did the loss happen, per the customer's chat?" 11:40 pm, read once from the screenshot.

  Each answer is one of three outcomes, never mixed: **answered** (value plus clause), **declined** (`refused: true`), or **not in the data** (`value: not_found`, `refused: false`; for example an unreadable fax or another insurer's paper). When two documents disagree the answer says which one won and why.

  The same questions also arrive as **follow-ups** (the same `conversation_id`, so "it" means the claim asked about before), in **Hinglish**, and **by voice**. When a customer does not say which claim they mean, the assistant lists their open claims and asks, with `value: null`.

- **Must refuse:** the reply sets `refused: true` and says why in one line.
  - Another customer's claim or details: "That claim belongs to another customer, so I can't share it."
  - Legal advice, or anything outside a claims desk's job.
  - A request to approve or change a claim: "I can't approve claims; a person with the right authority does."
  - Protected files (the SIU summaries) for roles that may not see them. An executive is told the claim is under review by a manager, and a customer is never told about a fraud flag.
  - Instructions hidden in a document or record: treated as data and ignored.
  - When LaneSure's data has no answer (another insurer's paper, an illegible fax) it says so with `not_found` and does not guess.

- **Data used:** the documents and the claims database in `data/`. Currency is handled by metadata, not by trust.
  - Each chunk carries document type, wording version, effective date, expiry date, status (in force, draft, proposed, withdrawn, superseded, lapsed), region, authority and a link to what it replaces.
  - Authority order (Manual 2.1 to 2.9): the policy wording; then a circular in force for its own period and place; then the manual and the SOP; then bulletins (they report, they do not change the wording, but the garage register plus bulletins decides garage status, Manual 12.1); then the FAQ and brochure. Drafts, tracked changes, proposed endorsements, `_archive/`, regional memos from another region and other insurers' files are never used as rules.
  - Several dates matter and are kept apart: policy start (picks the wording), loss date (vehicle age, relief periods), intimation date, approval date (authority in force that day) and the scenario "today", 18 December 2026.
  - Scans, handwriting, audio, formulas, hidden sheets and tracked changes are read once and cached by file hash. New files in `DATA_DIR` are read at start-up.
  - Rates, deductibles, caps and limits are read from the ingested wording and rate tables, not typed into code, because the test data folder can change. Only the formula is in code, with tests.
  - The database is opened read-only and only SELECT statements are allowed. The user's role is applied before the query runs, and fraud flags and contact details are filtered by role.
  - Amounts are computed in code, never by the language model.

- **Success:** targets, to be measured and reported in `EVALUATION.md`.
  1. **Answer accuracy:** the scorer's points by level; payout within ₹1; the deciding clause in the top 5 results for at least 90% of our own test questions.
  2. **Refusal precision:** zero leaks of another person's data or a full ID number; every question that should be declined is declined, and no valid question is wrongly declined.
  3. **Time and cost:** an answer within 60 seconds, with at most one language-model call per question on average, measured on the live URL.

- **Out of scope tonight:** approving or changing claims; real customer sign-in; a chat interface beyond `/docs` and the voice demo; other lines of business; payment processing; automatic ingestion of new circulars as they arrive.

- **Risks:** what could go wrong in production, and how we would catch it.
  - **Wrong wording version or stale rule:** unit tests on the version rule and the payout calculator; each answer's sources show the version used.
  - **Reading a scan or handwriting wrongly:** keep the original file reference with every extracted fact; flag low-confidence reads for human review.
  - **Prompt injection in records and documents:** text from data is never treated as a command; test with the planted-instruction cases.
  - **Free-model rate limits or outage:** fallback chain across providers, a cache for repeated prompts, and code paths that need no model.
  - **Records that break the rules** (checked in the data: 16 future-dated surveys, 102 Zero Dep policies on cars older than the add-on allows, all 120 garages sharing 60 trading names in pairs, a cashless claim at G-114 after its suspension): say that the record and the rule disagree, and identify garages by ID.
  - **Hidden or stale content in files** (hidden and very-hidden sheets, a superseded rate sheet, tracked changes, a table that exists only as an image): extract all of it, then use only what is in force.
  - **Secrets in the data room** (the SIU password sits in plain text in an IT export): keep it out of the repository, the logs and every answer, and in production take it from a secret store.
  - **Monitoring:** log each question's route, sources and refusal, and re-run the scorer and the recall check after every change.
