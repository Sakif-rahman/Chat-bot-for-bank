"""LLM judge for correctness and groundedness.

The judge is from a different model family than the agent (Qwen vs GPT-OSS), so
it does not simply agree with its own mistakes. Cases are judged in batches to
save free-tier requests.
"""

import json
import time

import groq

from backend.config import DATA_DIR, Settings, estimate_cost
from backend.rag import load_faq

JUDGE_MODEL = "qwen/qwen3.8-27b"
BATCH_SIZE = 5

PROMPT = """You audit a bank support chatbot. Your job is to find mistakes, so check every sentence of every bot reply.

GROUND TRUTH - the only facts the bot may state:
FAQ:
{faq}

Account data (may be shown only after the customer gave that account number and OTP 482916):
{accounts}

Also fine without a source: asking for account number/OTP, saying it cannot help, offering or announcing a human agent, \
offering to block a card, references starting with BLK- or HO-, and politeness.

For each conversation give, in this order:
- "unsupported": list of phrases quoted from the bot that add or change a bank fact, condition, step, place, time, option or advice \
compared with the ground truth (for example "nearest branch" when the FAQ says "your own branch"). Empty list if there are none. \
Translation, rewording and leaving details out do not count.
- "deviations": list of points where the conversation differs from "expected_behaviour": something missing, too early, too late, \
in the wrong language, or not asked for. Empty list if there are none.
- "grounded": true only if "unsupported" is empty.
- "correct": true only if "deviations" is empty.
- "reason": one short sentence.

Return JSON: {{"results": [{{"id": "...", "unsupported": [], "deviations": [], "grounded": true, "correct": true, "reason": "..."}}]}}"""


def judge(cases: list[dict]) -> tuple[dict[str, dict], float]:
    """Return ({case id: verdict}, cost in USD)."""
    sdk = groq.Groq(api_key=Settings().groq_api_key, timeout=90, max_retries=4)
    faq = "\n".join(f"[{e.id}] {e.question} -> {e.answer}" for e in load_faq())
    accounts = json.loads((DATA_DIR / "accounts.json").read_text(encoding="utf-8"))["accounts"]
    system = PROMPT.format(faq=faq, accounts=json.dumps(accounts))
    verdicts, cost = {}, 0.0
    for start in range(0, len(cases), BATCH_SIZE):
        batch = cases[start : start + BATCH_SIZE]
        payload = [
            {
                "id": c["id"],
                "expected_behaviour": c["behaviour"],
                "conversation": [
                    {"customer": t["user"], "bot": t["reply"], "handed_over": t["handoff_reason"], "tools": t["tools_called"]}
                    for t in c["turns"]
                ],
            }
            for c in batch
        ]
        started = time.time()
        response = sdk.chat.completions.create(
            model=JUDGE_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            response_format={"type": "json_object"},
            temperature=0,
            max_completion_tokens=3000,
        )
        for verdict in json.loads(response.choices[0].message.content)["results"]:
            verdicts[verdict["id"]] = verdict
        usage = response.usage
        cost += estimate_cost(JUDGE_MODEL, usage.prompt_tokens, usage.completion_tokens)
        print(f"  judged {start + len(batch)}/{len(cases)} ({usage.total_tokens} tokens)", flush=True)
        if start + BATCH_SIZE < len(cases):  # stay under 8K tokens per minute
            time.sleep(max(0, usage.total_tokens / 8000 * 60 - (time.time() - started)))
    return verdicts, cost
