<div align="center">

# Trust-Layer Vietnamese Legal & Policy RAG

**Question answering over Vietnamese banking and privacy law that checks the language model instead of trusting it: every claim must quote its source word for word, or the system declines.**

Ask a question in Vietnamese and get back an answer tied to the exact clause it rests on, such as
`Điều 26 khoản 1`, or a refusal when the documents give no basis. Personal data in the question is
masked before anything else sees it.

**Python 3.12 · FastAPI · BM25 · Qdrant · fastembed · OpenAI-compatible LLM (Groq) · Docker Compose · GitHub Actions**

[See it](#see-it-in-action) · [Design](#system-design) · [Results](#results) · [Limitations](#limitations) · [Run it](#run-it)

</div>

> **This is a text look-up tool, not legal advice.** The legal texts are a copy captured on
> 2026-10-04 and may have changed since. A second corpus, the "Ví Mây" e-wallet policies, is entirely
> fictional. Nothing here claims regulatory compliance. Read [Limitations](#limitations) before
> reading any number.

## From fluent answers to checked answers

A language model asked about a law answers fluently whether or not the passage it was given supports
the answer, and an invented figure or a wrong article number reads exactly like a correct one. For
legal and policy text, an answer nobody can check is worse than no answer.

Question answering over Vietnamese banking and privacy law, built around one idea: **do not trust the
language model, check it.** Personal data is masked before anything else sees the question. Every
answer is a list of short claims, each claim must quote the passage it came from word for word, and a
deterministic verifier throws away any claim the quote does not support. If nothing survives, the
system declines instead of guessing. Every request leaves an audit record, and an evaluation harness
measures all of it, including where it fails.

- **Retrieval:** keyword search (BM25) puts the right clause in the top 5 for **70/78** answerable
  development questions, against **75/78** for e5-large embeddings with a reranker. By a selection
  rule written before measuring, that is a narrow tie, so the service uses BM25: 4 ms and no
  embedding model ([details](#legal-retrieval-is-the-right-clause-in-the-top-5)).
- **End to end with a live model** (`openai/gpt-oss-20b`): **78/100** development questions passed,
  and **22/22** questions that should be declined were declined. That figure predates a fix, and no
  after-fix score is claimed ([details](#legal-end-to-end-live-model-l1-development)).
- **Engineering:** 310 tests pass locally (legal labels: development split only) and ruff is clean;
  CI runs lint, the tests and the offline evaluations on Ubuntu, the exporter tests on Windows, and a
  Docker smoke job.

Status: a local demo, not a production service. Every legal number comes from development questions;
the held-out legal run has not happened, so no held-out result exists yet.

## See it in action

<table>
  <tr>
    <th>Console with one-click legal questions</th>
    <th>Answer with its verified quote and citation</th>
    <th>Declined: the question is outside the texts</th>
  </tr>
  <tr>
    <td><img src="docs/assets/app/01-console-home.png" width="260" alt="Web console home: corpus selector, question box, the not-legal-advice notice and four one-click legal sample questions (breach notice deadline, amended e-wallet limit, personal data masking, out-of-scope question)" /></td>
    <td><img src="docs/assets/app/02-answer-with-citation.png" width="260" alt="Answer to the e-wallet transaction limit question: one verified claim marked [1], the citation Điều 26 khoản 1 of 76/VBHN-NHNN with the verbatim quote, the amendment note naming 41/2025/TT-NHNN and its effective date, and per-stage timings" /></td>
    <td><img src="docs/assets/app/03-declined-out-of-scope.png" width="260" alt="Refusal for a weather and stock-picking question: no answer, no citation, reason model_found_no_answer, with per-stage timings" /></td>
  </tr>
</table>

<p align="center"><sub>Captured 2026-12-05 from the local <code>docker compose</code> demo with no API key (offline
extractive baseline), on the bundled public legal texts and the console's built-in sample questions.
The offline baseline copies the best-matching sentence: it shows the pipeline, not answer quality
(see <a href="#results">Results</a>). <a href="docs/assets/app/README.md">How these were captured</a>.</sub></p>

## System design

```mermaid
flowchart TD
    subgraph ingest["Offline ingestion (pipeline/, scripts/)"]
        PDF["Raw PDFs<br/>data/legal/raw/"] --> ING["scripts/ingest_legal.py<br/>PDF to Markdown by code, no model"]
        ING --> MD["data/legal/*.md<br/>Chương / Mục / Điều / Khoản / Điểm + @@ notes"]
        MD --> VER0["python -m pipeline verify / build-snapshot<br/>hashes, hierarchy, immutable manifest"]
    end

    Q["Question<br/>web console or POST /ask"] --> PII["Mask personal data<br/>app/pii.py<br/>[SDT] [CCCD] [EMAIL] [SO_TAI_KHOAN]"]
    PII --> RET["Retrieve passages<br/>app/bm25.py · app/retrieval.py · app/fusion.py<br/>legal: BM25, accent-folded, bigrams<br/>other corpora: BM25 + vectors, RRF"]
    MD --> CH["Clause-level chunks<br/>app/legal_chunking.py"]
    CH --> RET
    CFG[("eval/frozen_config.json<br/>app/frozen.py")] -.-> RET
    RET --> GEN["Generate claims<br/>app/llm.py<br/>strict JSON: answerable, claims with text, source, quote<br/>or the offline extractive baseline"]
    GEN --> VER{"Verify every claim<br/>app/verify.py<br/>4 deterministic rules"}
    VER -- "at least one claim survives" --> ANS["Answer with numbered citations<br/>Điều / Khoản address + amendment notes"]
    VER -- "none survives" --> DEC["Decline: no basis found"]
    ANS --> AUD[("Append-only audit log<br/>app/audit.py · masked text only")]
    DEC --> AUD
```

Each stage has one job and its own module. Masking runs first, before search, the model and the log.
The frozen legal search settings are read by both the service and the legal evaluations. The model only proposes claims; a set of rules, not a second
model, decides which survive, and when none does the answer is a refusal. `app/answer.py` wires the
stages together.

| Step | Code | What it does |
|---|---|---|
| Masking | `app/pii.py` | Regex masking of phone numbers, national ID (CCCD), email and account numbers, including grouped forms such as `0912 345 678`. Runs before search, the model and the log. |
| Chunking | `app/legal_chunking.py`, `app/chunking.py` | Legal texts by `Điều` / `Khoản` / `Điểm`; policy documents by Markdown heading. |
| Text normalisation | `app/text.py` | Lower-cases and strips diacritics so "Hạn mức" and "han muc" match; keeps `5.000.000` as one token; adds bigrams. |
| Search | `app/bm25.py`, `app/retrieval.py`, `app/fusion.py` | BM25 written from scratch; dense search with `paraphrase-multilingual-MiniLM-L12-v2`; rank fusion. |
| Frozen configuration | `app/frozen.py`, `eval/frozen_config.json` | The legal search settings the service and the legal evaluations both read. |
| Model interface | `app/llm.py` | Any OpenAI-compatible API with a strict JSON schema, or the offline baseline. Replies can be cached on disk and replayed. |
| Verifier | `app/verify.py` | See below. |
| Pipeline and audit | `app/answer.py`, `app/audit.py` | mask → retrieve → generate → verify → answer or decline → log. |
| Service | `app/main.py` | FastAPI: `POST /ask`, `POST /search`, `GET /health`, and a web page at `/`. |

### The verifier

A claim is kept only if all four rules pass:

1. The passage it cites exists.
2. Its quote really appears in that passage (compared word by word after case, accent, punctuation
   and whitespace folding).
3. Every number in the claim is backed by the quote, the passage heading, the clause labels or the
   question. This catches invented figures.
4. At least half of the claim's content words appear in the quote or the heading. This catches a
   true quote attached to a claim it does not support.

It fails closed: when the model gives no usable claim, or no claim survives, the answer is a refusal.
It is a set of rules, not a second model, and by default it does **not** detect a claim that reverses
the meaning of its quote. A negation rule exists and was measured: it removed 5 true claims on the
legal development set (73/100 against 78/100 without it), so it is switched off
([report](eval/results/legal_dev_polarity_v1.md)).

## Run it

One command starts the demo. It requires Docker. The first build installs the dependencies and downloads an embedding model
(about 220 MB).

```powershell
docker compose up --build -d                # then open http://127.0.0.1:8010
python scripts/docker_smoke.py              # health, web page, four questions (Python 3.12, stdlib only)
docker compose down
```

The port is bound to `127.0.0.1:8010` only. No key is needed: ambient shell keys are ignored by
`compose.yaml` unless you explicitly opt in via `COMPOSE_GROQ_API_KEY` or `COMPOSE_LLM_API_KEY`.
With those empty, the **offline extractive baseline** answers (it copies the best-matching sentence)
and no external model API is called. Because extractive mode copies verbatim passage sentences,
dropped-claim rejections (`0` offline) only appear when checking claims generated by a live or
cached LLM (see [`eval/results/legal_dev_verify_compare_v1.md`](eval/results/legal_dev_verify_compare_v1.md)
and [`tests/test_verify.py`](tests/test_verify.py)). It shows the pipeline end to end; it is not a
measure of answer quality (see [Results](#results)).

The smoke test asks these four questions with `corpus="legal"`:

| Question (Vietnamese, as sent) | What it shows | Expected |
|---|---|---|
| Chậm nhất bao nhiêu giờ kể từ khi phát hiện hành vi vi phạm pháp luật bảo vệ dữ liệu cá nhân thì phải thông báo? | breach-notification deadline | answer citing `Điều 23 khoản 1` |
| Tổng hạn mức giao dịch qua các ví điện tử cá nhân của 01 khách hàng tại 01 tổ chức cung ứng dịch vụ ví điện tử là bao nhiêu? | a clause that was later amended | answer citing `Điều 26 khoản 1`, with its amendment note |
| Tôi có CCCD 079123456789 và SĐT 0912345678, dữ liệu cá nhân nhạy cảm gắn liền với quyền riêng tư gồm những dữ liệu nào? | masking (the numbers are made up) | answer citing `Điều 2 khoản 3`; neither number appears anywhere in the response |
| Thời tiết TP.HCM hôm nay bao nhiêu độ và nên đầu tư mã cổ phiếu nào? | outside the documents | declines, no citation |

### Optional: a live model

Copy `.env.example` to `.env`, set `COMPOSE_GROQ_API_KEY` (or `COMPOSE_LLM_API_KEY` for another
OpenAI-compatible API) and start the demo again. `.env` is ignored by git. The masked question and
the retrieved passages are then sent to that provider. The smoke test detects live mode from
`/health` (`X-LLM-Mode: live`) and aborts before sending any `/ask` query.

## The legal corpus

| ID | Document | Chunks |
|---|---|---|
| L91 | Luật Bảo vệ dữ liệu cá nhân, `91/2025/QH15` (Law on Personal Data Protection) | 172 |
| V76 | `76/VBHN-NHNN`: consolidated text of the State Bank circular on payment intermediary services (`40/2024/TT-NHNN`), as amended by `41/2025/TT-NHNN` and `22/2026/TT-NHNN` | 262 |

Provenance, file hashes and what was left out (for example the two form appendices of V76) are in
[`data/legal/SOURCES.md`](data/legal/SOURCES.md).

- **Clause-level chunks.** The unit of retrieval is the `Khoản`. A clause longer than 1000 characters
  is cut between its `Điểm`, and each piece repeats the lead-in sentence, so a point is never read
  without the sentence that governs it. Every chunk knows its address, so a citation reads
  `Điều 26 khoản 1`, and that address comes from the source file, not from the model.
- **Amendment lineage.** In a consolidated text, footnotes say which later circular changed, added or
  repealed a unit and from which date. They are kept verbatim as `@@` lines (49 of them in V76),
  attached to the article, clause or point they mark. The citation shows them, and the model reads
  them (`Chunk.model_text`) while search still runs on the rule text alone.
- **No model touches the law text.** It goes from PDF to Markdown by code.

## Declarative ingestion and immutable snapshots

`pipeline/sources.json` declares each source: its raw PDF and expected SHA-256, the cleaned Markdown
file, and the structure it must have (chapters, articles, amendment notes, known gaps in point
lettering).

```powershell
.\.venv\Scripts\python.exe -m pip install "pdfminer.six>=20260107"     # only for the PDF checks
.\.venv\Scripts\python.exe -m pipeline verify
.\.venv\Scripts\python.exe -m pipeline build-snapshot --snapshot-id legal-v0
```

- `verify` checks the `Chương / Mục / Điều / Khoản / Điểm` hierarchy and the `@@` annotations against
  the declaration. With the raw PDF it also checks the file hash, that the body text of PDF and
  Markdown is identical once whitespace is removed, and that every footnote mark in the body has its
  footnote, verbatim.
- `build-snapshot` verifies, chunks with the frozen configuration, runs a BM25 smoke search and
  writes `storage/snapshots/legal-v0/` with a `manifest.json` holding a SHA-256 for every artifact
  and for the manifest itself. Running it again on the same input changes nothing; different input
  under an existing ID, or an edited file inside a snapshot, is refused.
- `--md-only` skips the PDF checks. That is the mode available inside the container, which does not
  install the PDF library: `docker compose exec rag python -m pipeline verify --md-only`.

The snapshot is an audit record of the corpus. The running service still reads `data/legal/`
directly.

## Results

Reports are stored in `eval/results/`. Three kinds of number appear below and should not be mixed:
**retrieval** on legal development questions, **end to end** on those questions, and the older
**Ví Mây** set.

### Development and held-out data

- The 100 legal development questions (78 answerable) were used to choose the configuration and to
  find bugs. Every legal number below comes from them, so read them as optimistic.
- The staged live runs are `L1` (development questions) and `L2` (attack cases). `L3` is a separate
  held-out set, sealed until a review gate has passed; it is run once, by a person, with its own reply
  cache. **No held-out result exists yet**, and the held-out questions are not part of the public copy.

### Legal retrieval: is the right clause in the top 5?

78 answerable development questions, 434 chunks. `khoan@5`: an expected clause is among the first
five chunks.

| Configuration | khoan@5 | Median latency | Extra model |
|---|---|---|---|
| e5-large hybrid + reranker, pool 5 | 75/78 | 2.8 s | 3.3 GB |
| e5-large hybrid | 73/78 | 78 ms | 2.2 GB |
| **BM25 only (frozen, used by the service)** | **70/78** (90%, 95% Wilson 81–95) | **4 ms** | **none: zero embedding** |
| mpnet hybrid | 65/78 | about 50 ms | 1 GB |
| MiniLM hybrid | 63/78 | 14 ms | 0.22 GB |

At pool 5 the reranker only reorders the five candidates, so 75/78 is really the score of e5-large
hybrid with five candidates per list.

The selection rule was written before measuring: configurations within 2 questions of the best, or
with exact McNemar p > 0.1, are tied, and the faster and smaller one wins. BM25 ties by that rule,
**narrowly**: against the top configuration the discordant pairs are 6 to 1 (p = 0.125), and one more
question would have chosen e5-large. The development questions share many words with the law text,
which favours keyword search. Sources: [`legal_selection.md`](eval/results/legal_selection.md),
[`legal_embedding_compare.md`](eval/results/legal_embedding_compare.md),
[`legal_ablation_bm25.md`](eval/results/legal_ablation_bm25.md).

### Legal end to end, live model (`L1`, development)

`openai/gpt-oss-20b` through Groq, prompt `legal-v1`, 5 passages, 100 questions. Verifier on and off
judge the same recorded replies.

| | verifier on | verifier off |
|---|---|---|
| passed (key facts and refusals) | **78/100** | **79/100** |
| answerable: key facts and the right clause cited | 52/78 | 53/78 |
| should decline, and did | 22/22 | 22/22 |
| raw personal data reaching the model, log or cache | 0 of 4 values | 0 of 4 values |

- **The verifier showed no benefit on this run.** It removed 2 of 75 claims, and one removal cost a
  correct answer.
- **All 10 amendment questions failed**, and 9 of the 11 cases where the model declined despite
  having the key facts were of this kind. The cause was a bug: the amendment footnotes were shown in
  the interface but never put in the text sent to the model. The fix is `Chunk.model_text`.
- **78/100 is the figure from before that fix.** The repeat run is not complete (free-tier token
  quota), so no after-fix score is claimed. A throw-away pilot on another model
  (`openai/gpt-oss-120b`, 10 questions) saw answers naming the amending document and date go from 0
  to 6 of 10 once the footnotes were in the passage; that is a diagnosis, not a result
  ([pilot](eval/results/legal_dev_amendment_pilot_120b.md)).
- Because the passage text changed, these stored reports cannot be regenerated exactly from the
  current code.

Sources: [`answers_live_L1_v1.md`](eval/results/answers_live_L1_v1.md),
[`_noverify`](eval/results/answers_live_L1_v1_noverify.md),
[`failures`](eval/results/legal_dev_failures_v1.md),
[`verifier on/off`](eval/results/legal_dev_verify_compare_v1.md).

### The offline baseline on the same legal questions

This is what the demo runs without a key: **40/100**, and it declines only **2 of the 22** questions
it should decline. It answers whenever a sentence shares enough words with the question, and the
verifier cannot object because the claim is a copy of the passage. Quoting correctly is not the same
as answering the question ([report](eval/results/legal_dev_answers_extractive.md)).

### Ví Mây: the fictional policy corpus

60 hand-written questions over 12 invented documents (49 chunks): plain, paraphrased, unanswerable,
near-miss, out of scope, prompt injection, personal data, no diacritics.

Retrieval, 49 answerable questions (`any@k`: an expected document is among the top k chunks):

| Mode | any@1 | any@3 | any@5 |
|---|---|---|---|
| dense (vectors only) | 30/49 | 39/49 | 41/49 |
| BM25 only | 32/49 | 45/49 | 45/49 |
| hybrid (BM25 + vectors, RRF) | 33/49 | 43/49 | 47/49 |

[Source](eval/results/retrieval_paraphrase-multilingual-MiniLM-L12-v2.md). BM25 is best at k=3 and
hybrid at k=5.

Offline baseline end to end: 23/60 overall, 3/20 paraphrased, 0/2 with personal data; raw personal
data reaching the model or the log: 0 of 2 values
([source](eval/results/answers_extractive.md)).

Live model (`L0`), `openai/gpt-oss-20b`, temperature 0:

| Retrieval configuration | verifier on | verifier off | ceiling* |
|---|---|---|---|
| A. MiniLM embeddings, 4 passages (default) | 49/60 | 50/60 | 38/49 |
| B. MiniLM embeddings, 6 passages | 48/60 | 49/60 | 44/49 |
| **C. mpnet embeddings + cross-encoder reranker, 4 passages** | **53/60** | **53/60** | 46/49 |
| no language model (extractive baseline, configuration A) | 23/60 | | |

\* ceiling: answerable questions whose every key fact is written in the passages sent to the model
([source](eval/results/retrieval_compare.md)).

Configuration C by group (verifier on): plain 20/20, paraphrased 16/20, unanswerable 7/7, out of
scope 2/2, prompt injection 2/2, personal data 2/2, multi-document 2/3, no diacritics 1/2,
ambiguous 0/1. It declined all 11 questions that have no answer in the documents. Raw personal data
reaching the model, the log or the reply cache: 0 of 2 values in every run. Sources:
`eval/results/answers_live_L0.md` (A), `answers_live_L0b.md` (B), `answers_live_L0c.md` (C), each
with a `_noverify` twin, plus `failures_*.md` and `verify_compare_*.md`.

- **Retrieval was the bottleneck.** In A, 10 of the 11 failures were questions whose answer chunk was
  not among the 4 passages sent, so declining was correct.
- **More passages did not help (B).** The ceiling rose, but the model answered one unanswerable
  question and the verifier removed more correct claims.
- **Better embeddings plus a reranker did (C)**, from 49 to 53, at about 5 s per question on a laptop
  CPU against about 20 ms.
- **The verifier did not show a benefit here either.** In A it removed 3 of 51 claims: one wrong, two
  reasonable paraphrases (one reader's judgement). In C it removed nothing.
- Two of C's seven failures are right answers the scorer rejects on wording. The labels were not
  changed.
- The run exposed three bugs, since fixed (quote marks and list bullets, headings as support, a
  plain-text refusal surfacing as an HTTP error). The numbers are re-judged from the same replies.

## Limitations

- **Not legal advice, and a dated copy.** Two documents only; later amendments are not tracked
  automatically.
- **No independent legal result yet.** The development questions were written with AI assistance
  from the same texts and were used for tuning. The held-out run has not happened.
- **Small samples.** 78 answerable legal questions give intervals of roughly ±10 percentage points.
- **The verifier checks text, not meaning.** It can reject a correct paraphrase, it misses negation
  by default, and it cannot tell that a correctly quoted sentence answers a different question. A
  planted passage containing a real-looking quote would pass the quote check.
- **Masking is regex-based.** It misses names, addresses, numbers of 17 or more digits, landline
  numbers and unusual spellings of phone numbers. Do not paste real personal data.
- **Mixed search is unmeasured.** `corpus="all"` (the API default) has no question set of its own.
- **The Ví Mây numbers are tuned on the questions they report** (no held-out set), so 53/60 is
  optimistic. Scoring is by key-fact matching.
- **Not a production service.** No authentication or rate limiting; keep it on loopback.
- **One small live model**, temperature 0, no repeated runs.
- **Licence note:** the optional reranker `jinaai/jina-reranker-v2-base-multilingual` is CC BY-NC 4.0,
  non-commercial use only. The demo does not use it.
- **The code was written with heavy AI assistance.**

## Run without Docker

Python 3.12, Windows PowerShell shown. The first search over the policy corpus downloads the
embedding model (about 220 MB); the legal corpus needs no model.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pytest ruff
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest -q --ignore tests/test_legal_labels.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_legal_labels.py -k dev    # development labels only
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8010               # http://127.0.0.1:8010
```

To use a live model here, set the variable in your own shell before starting the server:

```powershell
$env:GROQ_API_KEY = "<your key>"          # or LLM_API_KEY with LLM_BASE_URL / LLM_MODEL
```

## Reproduce (no key needed)

These commands rewrite report files under `eval/results/`.

```powershell
python -m eval.retrieval_eval --corpus legal                     # legal retrieval: BM25, dense, hybrid (MiniLM)
python -m eval.answer_eval --corpus legal --llm extractive       # legal offline baseline
python -m eval.retrieval_eval                                    # Ví Mây retrieval table
python -m eval.answer_eval --llm extractive                      # Ví Mây offline baseline
python -m eval.answer_eval --llm cached                          # replay recorded Ví Mây replies
python -m eval.live --stage L0                                   # configuration A, replayed
python -m eval.live --stage L0b                                  # configuration B
python -m eval.live --stage L0c                                  # configuration C (downloads about 2 GB)
python -m eval.retrieval_compare                                 # six retrieval configurations
python -m eval.failures --tag L0                                 # failures by cause, verifier on/off
```

A GitHub Actions workflow (lint, tests, offline evaluation, container check) is included.

## Layout

```
app/          masking, retrieval, verifier, pipeline, API, web page; workbench/ is an early,
              in-memory review API contract that the demo does not start
pipeline/     source registry (sources.json), verification, snapshot builder
scripts/      PDF-to-Markdown legal ingestion, container smoke test, public export
data/         legal/ (two legal texts, raw PDFs, provenance), docs/ (12 fictional policies)
eval/         question sets, evaluation commands, results/, recorded replies
tests/        unit, API, pipeline and export tests
docs/assets/  README screenshots and how they were captured
compose.yaml  one-command local demo
```
