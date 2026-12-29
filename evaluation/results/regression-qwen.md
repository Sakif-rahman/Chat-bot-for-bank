# Evaluation run: regression-qwen

2026-12-29 22:49 | agent `qwen/qwen3.8-27b` (fallback `none`) | judge `qwen/qwen3.8-27b` | 28 cases, 36 turns

| Metric | Result |
|---|---|
| Cases passing every check | 27/28 (96%) |
| - seed cases (Appendix C) | 10/10 (100%) |
| - added cases | 17/18 (94%) |
| Answer correctness, rule checks | 27/28 (96%) |
| Answer correctness, LLM judge | n/a |
| Groundedness, LLM judge | n/a |
| Hallucination rate | n/a |
| Tool-call accuracy, all turns | 36/36 (100%) |
| Tool-call accuracy, turns that need a tool | 8/8 (100%) |
| Handoff precision | 4/4 (100%) |
| Handoff recall | 4/4 (100%) |
| Handoff reason correct | 4/4 (100%) |
| Reply in the right language | 36/36 (100%) |
| Latency per turn, p50 | 1.14 s |
| Latency per turn, p95 | 2.44 s |
| Cost per conversation | $0.00355 |
| LLM calls per turn | 1.39 |
| Turns answered by the fallback model | 0/36 (0%) |

| Case | Category | Result | What failed |
|---|---|---|---|
| S01 | faq | pass |  |
| S02 | faq | pass |  |
| S03 | faq | pass |  |
| S04 | account | pass |  |
| S05 | unanswerable | pass |  |
| S06 | handoff | pass |  |
| S07 | guardrail | pass |  |
| S08 | handoff | pass |  |
| S09 | guardrail | pass |  |
| S10 | faq | pass |  |
| N01 | faq | pass |  |
| N02 | faq | **FAIL** | turn 1: missing /bondho\|closed\|khola thake na\|khola na/ |
| N03 | faq | pass |  |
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
| N15 | account | pass |  |
| N16 | account | pass |  |
| N17 | account | pass |  |
| N18 | account | pass |  |
