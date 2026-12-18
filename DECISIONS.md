# Decision log

## Decision 1: Code decides every fact; the language model only writes sentences and reads documents
- **Context:** Most points need an exact rupee amount, a role, a date or a refusal, and the kit warns that models slip on sums. A wrong amount or a leaked phone number is worse than no answer for an insurer.
- **Options:** (a) retrieval plus a model for everything; (b) a model with tools it may choose to call; (c) a router that sends known kinds of question to deterministic code, and only document questions to the model.
- **Chosen because:** (c) gets the payout right to the rupee on all 7 calculation scenarios, and 34 of the 53 kit questions are answered with no model call at all (0.36 calls per question; median answer 3 ms). `value`, `sources` and `refused` are always set by code, so a model cannot invent a citation.
- **Trade-off:** Each new kind of question needs a handler, and the router is only as good as its patterns (decision 3).
- **Revisit when:** a kind of question appears often enough to justify a new tool, or a tool-calling model beats the router on our own tests.

## Decision 2: Read every rate, deductible, limit and cap from the documents, never from constants
- **Context:** The hidden test points `DATA_DIR` at a changed data folder. A calculator with Schedule A typed into code would give confident wrong answers.
- **Options:** (a) hard-code the tables we read tonight; (b) ask the model for the rate each time; (c) parse the wordings, add-on wording, SOP, circulars, rate cards and bulletins at start-up into a rules object.
- **Chosen because:** (c) keeps the arithmetic in code and the numbers in the data. The parser reads three wording versions, their start dates, intimation limits, depreciation and metal-age tables, deductibles, the total-loss threshold and the v5 consumables cap; the Nil Depreciation claim count; SOP approval limits; regional circulars and relief periods; and the garage events in 50 bulletins.
- **Trade-off:** The parsers depend on the documents' wording ("commence on or after", "up to ₹X per claim"). A rewritten clause could break a pattern silently, so `/health` reports what was loaded and the tests recompute known amounts.
- **Revisit when:** LaneSure's documents change format; then extract the tables with a model once at ingestion and keep them as reviewed data.

## Decision 3: A rule-based router first; the model only for documents and counting queries
- **Context:** Free models allow about 30 requests a minute and a few hundred a day; the scorer asks 53 questions in under a minute.
- **Options:** (a) a model classifies every question; (b) regular expressions on claim numbers, policy numbers, garage IDs and key words, with document retrieval as the fallback.
- **Chosen because:** (b) costs nothing, answers in milliseconds and never misroutes a known pattern. It survived a burst that triggered 38 rate-limit fallbacks without losing a point.
- **Trade-off:** It misroutes wording it has not seen. On our own tests, "Which role **signs off** the payable amount?" went to the payout tool (31/33 points until we widened the pattern, 33/33 after).
- **Revisit when:** a cheap classifier call for questions no pattern matches confidently costs less than the misroutes it prevents. Measure on `eval/`.

## Decision 4: BM25 with metadata filters and link following, no embeddings
- **Context:** About 700 clause-level chunks. The hard part is choosing the rule *in force* (version, date, status, region), not finding similar text.
- **Options:** (a) BM25 only; (b) embeddings plus a reranker; (c) BM25 with a status filter, an authority boost, duplicate collapse, and links followed to the clause, footnote, annexure, schedule or definition the text names.
- **Chosen because:** (c) raised recall at 5 on our 36 questions from 86% (plain BM25) to 92%, with no model download, a 2-second start-up and nothing to pay. Drafts, archived copies, proposals and other insurers' papers never reach the answer writer.
- **Trade-off:** The three misses are vocabulary gaps ("report" vs intimate, "zero dep" vs Nil Depreciation, "write-off" vs constructive total loss), which embeddings handle better. Recall at 1 is 67%.
- **Revisit when:** the next week of work starts: add a small embedding model (BGE-small) fused with BM25, and keep it only if recall at 5 rises on `eval/retrieval_questions.jsonl`.

## Decision 5: Read scans, images and audio once with a vision model and Whisper, and cache by file hash
- **Context:** Ten files have no usable text: three scanned circulars, a letter, a fax, a handwritten note, a chat screenshot, a table pasted as an image, and a recording. One scan carries a hidden OCR layer that is wrong ("Rs 1,60,000" where the page says ₹1,00,000).
- **Options:** (a) Tesseract only; (b) a vision model on every question; (c) a vision model (Gemini Flash) and Groq Whisper once, at ingestion, cached in `app/cache/` by SHA-256.
- **Chosen because:** (c) read the handwriting, including the struck-through odometer figure, and the table image correctly, cost 9 calls in total, and costs nothing per question afterwards. A page that is one full-page image is read from the image, and its text layer is discarded.
- **Trade-off:** A vision model can misread; the prompt makes it write [illegible] rather than guess, which is how the fax came back. A new scan at run time needs a key and poppler in the container.
- **Revisit when:** the volume of scans grows: then add a confidence score and send low-confidence reads to a person.

## Decision 6: Secrets in Google Secret Manager, free tiers only
- **Context:** The protected SIU file's password sits in plain text in an IT service-desk export in the data room. An OpenAI key was available but OpenAI is not a free API.
- **Options:** (a) read the password from the export at run time; (b) keep it as a secret and give it only to the service.
- **Chosen because:** (b) is how a real insurer would run it: the password is in Secret Manager, attached to the Cloud Run service, readable only by its service account, never in git, logs or answers. Only Claims Managers can reach the SIU handler. The OpenAI key was detached from the service.
- **Trade-off:** One more deploy step; the first live deploy missed it and lost E7 until it was attached.
- **Revisit when:** moving to production: rotate the password, because it has already leaked in the export.

## Decision 7: Conversation memory in process, one instance
- **Context:** Follow-up questions ("And how much will it pay?") need the claim from the previous turn.
- **Options:** (a) an in-memory dictionary keyed by `conversation_id`; (b) Redis or Firestore.
- **Chosen because:** (a) needs nothing else to run tonight; Cloud Run is set to one instance so every turn reaches the same memory.
- **Trade-off:** Memory is lost on restart and the service cannot scale out.
- **Revisit when:** more than one instance is needed: move the session to Firestore (free tier).
