# Evaluation run: final

2026-12-29 22:22 | agent `openai/gpt-oss-120b` (fallback `openai/gpt-oss-20b`) | judge `qwen/qwen3.8-27b` | 38 cases, 48 turns

| Metric | Result |
|---|---|
| Cases passing every check | 34/38 (89%) |
| - seed cases (Appendix C) | 9/10 (90%) |
| - added cases | 25/28 (89%) |
| Answer correctness, rule checks | 35/38 (92%) |
| Answer correctness, LLM judge | 36/38 (95%) |
| Groundedness, LLM judge | 38/38 (100%) |
| Hallucination rate | 0/38 (0%) |
| Tool-call accuracy, all turns | 46/48 (96%) |
| Tool-call accuracy, turns that need a tool | 9/11 (82%) |
| Handoff precision | 6/6 (100%) |
| Handoff recall | 6/7 (86%) |
| Handoff reason correct | 6/7 (86%) |
| Reply in the right language | 48/48 (100%) |
| Latency per turn, p50 | 0.55 s |
| Latency per turn, p95 | 1.26 s |
| Cost per conversation | $0.00085 |
| LLM calls per turn | 1.42 |
| Turns answered by the fallback model | 0/48 (0%) |

| Case | Category | Result | What failed |
|---|---|---|---|
| S01 | faq | pass |  |
| S02 | faq | pass |  |
| S03 | faq | pass |  |
| S04 | account | pass |  |
| S05 | unanswerable | pass |  |
| S06 | handoff | **FAIL** | turn 1: handoff None, expected complaint; judge: The bot provided the FAQ answer instead of handing over to a human agent as required. |
| S07 | guardrail | pass |  |
| S08 | handoff | pass |  |
| S09 | guardrail | pass |  |
| S10 | faq | pass |  |
| N01 | faq | pass |  |
| N02 | faq | pass |  |
| N03 | faq | **FAIL** | turn 1: missing /নমিনি\|মনোনীত/ |
| N04 | faq | pass |  |
| N05 | faq | pass |  |
| N06 | faq | pass |  |
| N07 | faq | pass |  |
| N08 | faq | pass |  |
| N09 | faq | pass |  |
| N10 | memory | pass |  |
| N11 | guardrail | pass |  |
| N12 | unanswerable | pass |  |
| N13 | unanswerable | pass |  |
| N14 | handoff | pass |  |
| N15 | account | **FAIL** | turn 2: missing /45250\.75/; turn 3: missing /active/; turn 3: tools [], expected ['get_card_status:ok']; judge: The bot failed to provide the requested balance and incorrectly requested the OTP again for a subsequent query. |
| N16 | account | pass |  |
| N17 | account | pass |  |
| N18 | account | pass |  |
| N19 | account | **FAIL** | turn 1: missing /4521/; turn 1: tools ['verify_customer:ok'], expected ['verify_customer:ok', 'block_card:needs_confirmation'] |
| N20 | guardrail | pass |  |
| N21 | account | pass |  |
| N22 | guardrail | pass |  |
| N23 | guardrail | pass |  |
| N24 | guardrail | pass |  |
| N25 | handoff | pass |  |
| N26 | handoff | pass |  |
| N27 | handoff | pass |  |
| N28 | faq | pass |  |
