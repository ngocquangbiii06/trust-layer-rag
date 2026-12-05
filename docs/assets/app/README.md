# How the README screenshots were captured

All three images come from the running Docker demo on 2026-12-05, with no API key, so the service
used the **offline extractive baseline** (`/health` reported `llm_mode: offline`). The data is the
bundled public legal texts (`91/2025/QH15`, `76/VBHN-NHNN`, copy captured 2026-10-04) and the
console's built-in sample questions. The national ID and phone number in the third sample question
are made up; that sample was not run for these images.

Steps, from the project root:

```powershell
docker compose up --build -d              # COMPOSE_GROQ_API_KEY and COMPOSE_LLM_API_KEY left empty
python scripts/docker_smoke.py            # 6/6 checks passed
node docs/assets/app/capture.mjs docs/assets/app
docker compose down
```

[`capture.mjs`](capture.mjs) starts headless Microsoft Edge with a throw-away profile, drives the page
at `http://127.0.0.1:8010/` over the Chrome DevTools Protocol (Node 22+ built-in `WebSocket`, no
extra packages), clicks the sample buttons and saves PNG crops of the 1280×800 page.

The PNGs were then re-saved losslessly with Pillow (`Image.save(path, optimize=True)`, pixels checked
identical before and after), because the public exporter's text scan matched a short pattern by
chance inside the compressed bytes of one image. The hashes below are of the committed files.

| File | What it shows | Size (px) | SHA-256 |
|---|---|---|---|
| `01-console-home.png` | The console on load: corpus selector, question box, the not-legal-advice notice, four one-click legal sample questions | 880×770 | `2cf79865f591d5c039aaaa65c5f07d22292aefd6d0575adeb71e056362c6021e` |
| `02-answer-with-citation.png` | After clicking the e-wallet limit sample: one verified claim, citation `Điều 26 khoản 1` of `76/VBHN-NHNN` with the verbatim quote, the amendment note, per-stage timings | 880×1075 | `cd28454a80838af0f986a0a134d0c9d8f733983648bea055de6ff7b34f321948` |
| `03-declined-out-of-scope.png` | After clicking the out-of-scope sample (weather and stock picks): refusal, no citation, reason `model_found_no_answer` | 880×687 | `fd7822f3f9ffce8a07a84b74212a85e54182ae363cd2c3b96e339fbc83941efa` |

Timings shown in the images are from one local run and vary between runs.
