# Evaluation

**34 of 38 test conversations pass every check on GPT-OSS 120B, with no invented bank facts found in them.** A question outside the set did produce one (see [below](#how-far-to-trust-these-numbers)). The four failures were analysed after the run. Three were real faults and are fixed; they pass when rerun, but that rerun is reported separately and does not change the score.

## Results

Final run, 2026-12-29: agent `openai/gpt-oss-120b`, fallback `openai/gpt-oss-20b`, judge `qwen/qwen3.8-27b`. Full table: [`evaluation/results/final.md`](evaluation/results/final.md). All replies: [`final.json`](evaluation/results/final.json).

| Metric | Result |
|---|---|
| **Cases passing every check** | **34/38 (89%)** |
| Seed cases (Appendix C) / added cases | 9/10 / 25/28 |
| Answer correctness, rule checks | 35/38 (92%) |
| Answer correctness, LLM judge | 36/38 (95%) |
| Groundedness / hallucination rate, LLM judge | 100% / 0% |
| Tool-call accuracy, all turns | 46/48 (96%) |
| Tool-call accuracy, only turns that need a tool | 9/11 (82%) |
| Handoff precision | 6/6 (100%) |
| Handoff recall | 6/7 (86%) |
| Reply in the customer's language | 48/48 (100%) |
| Latency per turn, p50 / p95 | 0.55 s / 1.26 s |
| Cost per conversation | $0.00085 (about $0.85 per 1,000) |
| LLM calls per turn | 1.42 |

## The four failures

| Case | What happened | Cause | Status |
|---|---|---|---|
| S06 "BDT 5,000 was deducted twice. I want to complain." | Explained the complaint process [F15] instead of handing over | The prompt said questions about complaints are answered from the FAQ, and the model applied that to a real complaint | Fixed in the prompt. **The most serious failure:** a customer with a problem was not passed on |
| N15 balance, then card status | Verified correctly, then answered "I can't confirm that information" | The model attached a meaningless [F01] to a correct balance, and the citation check discarded the whole reply | Fixed in code: a stray ID on account data is removed |
| N19 block card | Asked for confirmation itself, without the card number, before calling `block_card` | Unclear instruction. Nothing was blocked without consent | Fixed in the prompt |
| N03 documents, in Bangla | Correct answer, but "nominee" spelled নামিনি instead of নমিনি | Model spelling. The judge accepted it, my rule did not | Not changed |

Reading all replies by hand showed smaller faults that no check caught: N21 adds an irrelevant [F04] to a card status, the first reply in N18 does not say clearly that the OTP was wrong, and N12 ends a Banglish reply with an English sentence. One call in N18 took 18 seconds, just under the 20-second timeout, so the timeout is now 8 seconds.

**After the fixes**, reported separately:

- S06, S09, N15, N19 and N28 were rerun on the 120B model: 5/5 pass ([`after-fixes.md`](evaluation/results/after-fixes.md)). N28 checks that a neutral question about complaints is still answered, not handed over.
- To check that the fixes did not break anything else, the full set was started again with Qwen 3.8 27B as the agent, rule checks only: 27 of the 28 cases it reached pass ([`regression-qwen.md`](evaluation/results/regression-qwen.md)). The daily quota ran out before the last 10. The one failure (N02) is a misspelled Banglish word for "closed" ("banga").
- **Not retested after the fixes: N20 to N27** (another person's account, card status, prompt injection, out-of-scope requests, three handoffs). They passed in the final run, and the safety rules behind them are also covered by offline tests.
- Both reruns came before the stricter grounding check described [below](#how-far-to-trust-these-numbers). That change was tested by replaying recorded replies and with one live question.
- There was no second full run on the 120B model, because the free tier allows 100 requests a day and one run needs about 70.

## How it is measured

38 conversations (48 turns): the 10 seed cases from Appendix C and 28 added ones, in [`evaluation/cases.json`](evaluation/cases.json). They cover all three languages, questions whose FAQ entry is in another language, questions the FAQ cannot answer, multi-turn account flows, wrong OTPs, prompt injection, and access to someone else's account. Each case runs in its own session against the live models.

| Metric | Definition |
|---|---|
| Rule checks | Per turn: right language, expected FAQ IDs cited, required facts present, forbidden text absent |
| LLM judge | Qwen 3.8 27B, a different model family than the agent. It must first list unsupported claims and deviations, then give its verdict. Hallucination rate is the share of conversations with at least one unsupported claim |
| Tool-call accuracy | The account tools called, their order and their outcome match exactly. A call that code had to deny counts as an error |
| Handoff precision and recall | Per turn, handoff expected or not. An *offer* of a human is not a handoff |
| Latency | From message to checked reply, inside the service. Waiting for the free tier's token limit is excluded |
| Cost | Tokens used times Groq's list price on 2026-12-29 |

A case passes only if every rule check, tool check, handoff check and both judge verdicts are positive.

Run it yourself with `python -m evaluation.run_eval --name my-run`. If the quota runs out, the run stops and `--resume` continues it later.

## Retrieval, measured separately

45 queries that are not in the index, three per FAQ (English, Bangla, Banglish). Run `python -m evaluation.eval_retrieval`; it needs no LLM.

| Index content | Method | hit@1 | hit@4 | MRR |
|---|---|---|---|---|
| FAQ text only | trigrams | 0.42 | 0.56 | 0.52 |
| FAQ text only | embeddings | 0.71 | 0.91 | 0.80 |
| FAQ text only | hybrid | 0.40 | 0.84 | 0.57 |
| with search phrases | trigrams | 0.78 | 0.96 | 0.85 |
| with search phrases | embeddings | 0.82 | 1.00 | 0.90 |
| **with search phrases** | **hybrid (used)** | **0.87** | **1.00** | **0.93** |

The search phrases matter more than the method. Without them, hybrid search is *worse* than embeddings alone, because trigrams cannot match across languages. The agent sees the top 4, so embeddings alone would work equally well here.

## What development runs found

Prompt and code were developed on the smaller GPT-OSS 20B and on Qwen, to keep the 120B quota for the final run. These runs found problems that the first version of my checks missed:

| Problem | Fix |
|---|---|
| The bot said "I am transferring you now" without calling the handoff tool | Code rejects such a claim unless a handoff exists |
| The handoff message only repeated the customer's words | Code replaces it with a fixed message |
| The model invented an OTP, or asked again for one already typed | Code detects what was typed and tells the model. Invented values were already refused |
| Handoff as "verification failed" after one wrong OTP | Only the three-attempt lock can use that reason |
| Correct figures rejected ("last 4 digits", 【F04】 style citations) | More precise checks |
| The judge passed an answer with an invented "speak to a teller" step | Judge must list unsupported claims before its verdict |

One expected phrase was also corrected, because the bot used another valid Bangla word for "nominee" (N03).

## How far to trust these numbers

- **0% hallucination holds for these 38 conversations only.** After the run I asked one new question, "notun cheque boi er dam koto?" (price of a cheque book). The reply said BDT 250 "VAT chara" (excluding VAT). The FAQ says nothing about VAT there; the model took it from the debit card entry. Replies are now checked against the entries they cite instead of all entries shown, and VAT claims need a source. Replaying the 50 cited replies recorded so far through the new check raised no false alarm. Other invented wording can still get through.
- **The author of the agent also wrote the cases**, and most cases were seen during development with smaller models. The final score is not a score on unseen data. Real customer messages will be harder.
- **38 cases are few.** One case is 2.6 percentage points.
- **The judge is imperfect.** In development it accepted a handoff that came too early, which the rule checks caught. It also accepted the small faults listed above.
- **One run.** Temperature is 0, but results can still vary slightly between runs.
- **One earlier start of the final run was aborted** after a few cases, because the runner's pauses were too short and rate limits pushed turns to the fallback model. Two things changed before the restart: the pauses, and a fix so that "300000 taka" is not mistaken for an OTP (no case contains such a message). The reported run is complete and uses the published code.
