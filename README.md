# Nodi Bank support agent

A customer-support agent for a fictional bank. It answers in English, Bangla and Banglish, only from the bank's FAQ, checks accounts after verification, and hands over to a human when it should.

**Live URL:** https://chat-bot-for-bank-hcpcjugdfch3n38vm28v2r.streamlit.app/ (username `admin`, password `admin_pass`)

Python, LangGraph, FastAPI and Streamlit. Models: GPT-OSS 120B on Groq, with GPT-OSS 20B as automatic fallback.

**Measured:** 34 of 38 test conversations pass every check, 0.55 s median reply, $0.00085 per conversation. Method, failures and how far to trust these numbers: [EVAL.md](EVAL.md).

Production design for 50 banks: [DESIGN.md](DESIGN.md).

## Run it

You need Python 3.12 or 3.13 and a free [Groq API key](https://console.groq.com/keys).

```bash
python -m venv venv
venv\Scripts\activate                  # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                 # Linux/macOS: cp. Then put your key in .env
streamlit run streamlit_app.py
```

Log in with username `admin` and password `admin_pass` (also shown on the login page). The first start downloads the embedding model (about 120 MB). To try account features, use account `1234567890` with OTP `482916`.

| What | Command |
|---|---|
| REST API only, docs at http://127.0.0.1:8000/docs | `uvicorn backend.main:app` |
| Offline tests (no API key needed) | `python -m pytest` |
| Full evaluation, about 20 minutes on the free tier | `python -m evaluation.run_eval` |
| Retrieval quality only, no LLM | `python -m evaluation.eval_retrieval` |
| See the model fallback work on the real API | `python -m evaluation.demo_fallback` |

```bash
curl -X POST http://127.0.0.1:8000/chat -H "Content-Type: application/json" -d "{\"message\": \"shonibar ki branch khola?\"}"
```

Send the returned `session_id` with the next message to continue the conversation.

## Architecture

```mermaid
flowchart LR
    UI[Streamlit page] -- HTTP --> API[FastAPI /chat] --> intake
    subgraph LangGraph
        intake[intake<br>detect language] --> retrieve[retrieve<br>top 4 FAQs] --> agent[agent<br>LLM]
        agent -- tool calls --> tools[tools<br>guarded in code] --> agent
        agent -- draft --> review[review<br>numbers, citations, language]
        review -- "problem, once" --> agent
        tools -- handoff --> review
        tools -- "3 failed OTPs" --> finish
        review --> finish[finish]
    end
```

| File | Job |
|---|---|
| `backend/agent/graph.py` | The graph: nodes, routing, limits |
| `backend/agent/tools.py` | The tools, and every security rule |
| `backend/agent/review.py` | Checks each reply before the customer sees it |
| `backend/agent/prompts.py` | System prompt and fixed messages |
| `backend/rag.py` | FAQ retrieval |
| `backend/llm.py` | Groq client with model fallback |
| `backend/bank_api.py` | Mock core-banking API (Appendix B) |
| `backend/language.py`, `privacy.py` | Language detection; PII masking and JSON logs |
| `backend/service.py`, `main.py` | Sessions; REST API |
| `streamlit_app.py`, `frontend/` | Web page, demo login, connection to the API |
| `data/` | FAQ (Appendix A) and accounts (Appendix B) |

**The main idea: the model proposes, code decides.** The LLM picks tools and writes text. It cannot get past these rules, because they are plain Python and tested with a fake model that misbehaves on purpose:

- Account tools run only for the verified account, whatever account number the model passes.
- An account number or OTP counts only if the customer typed it. The model cannot make one up.
- Three failed attempts lock verification and hand over, without asking the model.
- A card is blocked only after a separate "yes" in the next message.
- Every number in a reply must come from the FAQ entries it cites, the tool results or the conversation. Otherwise the model gets one retry, then a safe fixed message is sent.
- The bot cannot say it is transferring the customer unless the handoff really happened.

## Decisions and trade-offs

| Decision | Why | Cost |
|---|---|---|
| Retrieve before the first LLM call; `search_faq` is there for a second try | Most turns need one LLM call | Some prompts carry FAQs they do not need |
| Embeddings plus character trigrams | Best top-1 result of the options I measured ([EVAL.md](EVAL.md)) | Two indexes to understand |
| Numpy instead of a vector database | 15 entries, and nothing extra to host | Must be replaced at thousands of entries |
| FAQ entries carry extra search phrases in three languages | Raises retrieval hit@4 from 84% to 100% on my queries | Someone has to write them for each new FAQ |
| Rule-based language detection | Instant, testable, and knows Banglish | Rare Banglish words can be missed |
| No streaming of replies | A reply is checked before it is shown | The customer waits for the full text (under 1 second for most turns) |
| Session bound to a server-issued random id | A guessed id opens a new, unverified session | Clients must store the id |
| Bank functions are not REST endpoints | An open `/balance` route would bypass verification | None here |
| "Not in the FAQ" offers a human; it does not transfer at once | Matches seed test 5 | One more message for the customer |

The assessment calls the bank both "XYZ Bank" and "Nodi Bank". The FAQ says Nodi Bank, so the agent does too.

## Known limitations

- **Free-tier limits.** My Groq key allows 100 requests a day and 8,000 tokens a minute per model. That is roughly 60 to 70 chat turns a day before only the fallback model is left, and a public demo can use it up.
- **The login page is only a demo.** Username and password are hard-coded and shown on the page, and the REST API does not ask for them. What protects account data is the OTP check.
- **Memory is in RAM.** A restart ends all conversations. Idle sessions and verification do not expire.
- **The attempt limit is per conversation.** Someone could start a new chat to get three more tries. A real bank must also count per account.
- **The OTP reaches the LLM provider** once, inside the customer's message. It is masked in logs and removed from memory after use, but in production the channel should capture it.
- **The grounding check has gaps.** It catches invented figures and VAT claims, not other invented wording, and it accepts numbers the customer mentioned. I found one invented detail this way after the final evaluation; see [EVAL.md](EVAL.md).
- **Banglish quality** depends on the model. Grammar is sometimes clumsy.
- **WhatsApp** is not connected. The API is ready for it, the adapter is not written.
- The human handoff creates a structured record, but there is no agent inbox to send it to.

**With more time:** Redis sessions with expiry, OTP capture outside the LLM, evaluation cases written by native speakers who have not seen the prompts, and a WhatsApp adapter.

## Deploy on Streamlit Community Cloud

Streamlit Cloud runs one process, so the page starts FastAPI itself on a private localhost port. Set `BACKEND_URL` to use a separately hosted backend instead.

1. Push this folder to a GitHub repository. `.gitignore` already excludes the key and the assessment PDF.
2. On [share.streamlit.io](https://share.streamlit.io) choose **Create app**, pick the repository, and set the file to `streamlit_app.py`.
3. Under **Advanced settings**, choose Python 3.12 or 3.13 and paste into **Secrets**: `GROQ_API_KEY = "your key"`.
4. Click **Deploy**.

## How AI coding assistants were used

This project was built with Claude Code (Claude Opus 5.6). The assistant wrote the code, tests, evaluation cases and documentation from the assessment brief, ran the tests and the evaluation, and fixed the problems they showed. The candidate chose the stack (Python, FastAPI, LangGraph, RAG, Streamlit, Groq) and directed the work.
