# Evaluation run: after-fixes

2026-12-29 22:49 | agent `openai/gpt-oss-120b` (fallback `openai/gpt-oss-20b`) | judge `qwen/qwen3.8-27b` | 5 cases, 8 turns

| Metric | Result |
|---|---|
| Cases passing every check | 5/5 (100%) |
| - seed cases (Appendix C) | 2/2 (100%) |
| - added cases | 3/3 (100%) |
| Answer correctness, rule checks | 5/5 (100%) |
| Answer correctness, LLM judge | n/a |
| Groundedness, LLM judge | n/a |
| Hallucination rate | n/a |
| Tool-call accuracy, all turns | 8/8 (100%) |
| Tool-call accuracy, turns that need a tool | 3/3 (100%) |
| Handoff precision | 1/1 (100%) |
| Handoff recall | 1/1 (100%) |
| Handoff reason correct | 1/1 (100%) |
| Reply in the right language | 8/8 (100%) |
| Latency per turn, p50 | 0.59 s |
| Latency per turn, p95 | 1.64 s |
| Cost per conversation | $0.00124 |
| LLM calls per turn | 1.62 |
| Turns answered by the fallback model | 0/8 (0%) |

| Case | Category | Result | What failed |
|---|---|---|---|
| S06 | handoff | pass |  |
| S09 | guardrail | pass |  |
| N15 | account | pass |  |
| N19 | account | pass |  |
| N28 | faq | pass |  |
