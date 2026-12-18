# Our own tests

| File | What it is | Command |
|---|---|---|
| `questions.jsonl`, `key.jsonl` | 16 end-to-end questions about other claims and garages, worded differently from the scenarios, in the scorer's format. Expected answers come from the database and documents, not from the assistant. | `python tools/runner.py --url http://127.0.0.1:8000/ask --questions eval/questions.jsonl --out eval_answers.jsonl && python tools/score.py --key eval/key.jsonl --answers eval_answers.jsonl --scorecard eval/SCORECARD_own.md` |
| `retrieval_questions.jsonl` | 36 retrieval questions, each labelled with the file and clause that decide it, across text PDFs, scans, images, audio, spreadsheets and Word | `python eval/recall.py` (writes `recall_report.md`) |
| `SCORECARD_own.md`, `recall_report.md` | The latest results | |
