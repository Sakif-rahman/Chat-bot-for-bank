# From this prototype to 50 banks

**Starting point.** One LangGraph agent, one FAQ, one in-memory session store, one LLM provider. What carries over unchanged is the split of responsibilities: *the model proposes, code decides*. Verification, account scoping, confirmation, the three-attempt lock and the reply check are plain code, so they can be audited and hold for any model a bank chooses.

```
channel adapters (web, WhatsApp, voice)
   -> gateway (tenant from credential, rate limit)
      -> agent workers (stateless, same LangGraph graph) -> model router -> regional or on-prem LLM
            |-> session store (Redis)   |-> retrieval (per-tenant index)   |-> tool gateway -> bank core API
            '-> masked events -> monitoring, evaluation, billing
```

## 1. Multi-tenant isolation

- **Identity.** The tenant comes from the channel credential (WhatsApp number, web-widget key), never from the message or the model. It is attached to the request context, and every store access requires it.
- **Data.** One database schema and one encryption key per bank. PostgreSQL row-level security is a second barrier: a forgotten filter returns nothing instead of another bank's rows. Session keys are prefixed by tenant and expire after 15 minutes without activity, which also expires verification.
- **Knowledge.** One index per bank, not one shared index with a filter. FAQs are small, so this is cheap, and a bug cannot retrieve another bank's rate. Changes are versioned and approved by the bank; a new version goes live only after that bank's evaluation set passes.
- **Configuration.** Name, languages, enabled tools, model chain, handoff queue and limits are versioned data per tenant. The code is shared. There are no per-bank forks, because 50 forks cannot be maintained.
- **Core banking.** The agent calls a tool gateway that holds each bank's credentials and repeats the verification and scope checks. OTPs are checked by the bank's own service and should be captured by the channel, so that the LLM never sees them. In the prototype it does.
- **Noisy neighbours.** Rate limits and token budgets per tenant.

## 2. On-premises and Bangladesh-hosted deployment

- **Same containers, three profiles.** Shared cloud, dedicated in a Bangladeshi data centre, and fully on-premises. Only configuration differs. Which data may leave the country is decided with each bank's compliance team against current Bangladesh Bank rules before a profile is chosen.
- **Models.** The prototype uses GPT-OSS 120B and 20B, which have open weights. The same models can run on vLLM inside the bank, so prompts and evaluation results carry over. The 20B model fits on one 24 GB GPU; the 120B needs about 80 GB. A small bank can start with the 20B model alone if it passes its evaluation set.
- **Already local.** Embeddings run on CPU inside the process (120 MB ONNX), so retrieval needs no external service.
- **Operations.** Signed offline releases, rollback to the previous version, and logs that stay in the bank. Only aggregated, masked metrics leave it, and only if the bank agrees.

## 3. Voice with a reply under 1.5 seconds

Budget from the end of the customer's speech to the first audio, p95:

| Step | Budget |
|---|---|
| Detect end of speech | 250 ms |
| Final transcript (streaming speech-to-text, started while speaking) | 200 ms |
| Retrieval (embedding runs on the partial transcript) | 30 ms |
| LLM until the first full sentence (small model, short prompt) | 550 ms |
| Check that sentence | 10 ms |
| Text-to-speech, first audio | 250 ms |
| Network and telephony | 150 ms |
| **Total** | **1,440 ms** |

- These are targets to verify, not measurements. The margin is thin, so models must run in the region.
- **Check per sentence.** The prototype reviews the full reply before showing it. Voice streams, so the same number and citation check runs on each sentence before it is spoken. Citations go to the log, not to the ear.
- **Tool calls** do not fit in the budget. A short pre-recorded phrase ("one moment, I am checking") plays while they run. Frequent FAQ answers are served from pre-approved audio.
- **Input.** OTP and account number are typed on the keypad, which avoids recognition errors and keeps them away from the LLM.
- **Biggest risk: Bangla and mixed-language speech recognition**, including dialects. I would measure word error rate on real call recordings first, and hand over when recognition confidence is low twice in a row.

## 4. Cost, monitoring and quality

**Cost.** Most turns already need one LLM call, because retrieval happens before the model is asked. Next steps, in order: cache the fixed prompt prefix, send simple FAQ turns to the small model, and cache answers to frequent account-independent questions per tenant and FAQ version. Every call is logged with tokens and cost, giving a monthly budget per bank with an alert at 80% and the small model above 100%.

**Monitoring.** Per tenant and language: p50/p95 latency, fallback rate, rejected-draft rate, handoff rate by reason, denied tool calls, failed verifications, cost per conversation. Two of them page someone: a jump in the fallback rate (provider problem) and a jump in denied account calls (attack or broken prompt).

**Quality.**
- *Before release:* each bank has an evaluation set like `evaluation/cases.json`, extended from its own real questions. A prompt, model or FAQ change ships only if safety cases pass at 100% and other metrics do not drop. Changes go to 5% of traffic first.
- *In production:* an LLM judge scores a masked sample daily, and people review about 100 conversations per bank each month, more in Bangla and Banglish. The human scores also measure whether the judge can be trusted.
- *Feedback loop:* "not in the FAQ" questions are grouped weekly and sent to the bank as suggested FAQ entries. Conversations corrected by human agents become new test cases.

## 5. Order of work

1. Persistent sessions, tenant context, tool gateway, OTP outside the LLM. First pilot bank, web chat only.
2. Per-tenant evaluation gate and dashboards, then WhatsApp and banks 2 to 5.
3. On-premises profile with one regulated bank.
4. Voice pilot, starting with FAQ-only calls.
