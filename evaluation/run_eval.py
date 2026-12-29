"""Runs the test conversations against the live agent and reports the metrics.

    python -m evaluation.run_eval                    full run + judge
    python -m evaluation.run_eval --ids S05 N12      only some cases
    python -m evaluation.run_eval --resume           continue an interrupted run

Results go to evaluation/results/<name>.json and <name>.md. The free Groq tier
allows 8K tokens per minute, so the runner pauses *between* turns; pauses are
not part of the reported latency.
"""

import argparse
import json
import re
import statistics
import sys
import time
from collections import deque
from pathlib import Path

from backend.config import Settings
from backend.language import BANGLA_DIGITS, reply_matches_language
from backend.service import ChatService
from evaluation.judge import JUDGE_MODEL, judge

HERE = Path(__file__).parent
NOT_ACCOUNT_TOOLS = {"search_faq", "handoff_to_human"}  # measured by grounding and handoff metrics


class ModelsUnavailable(Exception):
    """No model answered, e.g. the daily quota is used up. Not the agent's mistake, so not scored."""


class Pacer:
    """Waits until the next turn fits in the per-minute token limit."""

    def __init__(self, tokens_per_minute: int):
        self._limit = tokens_per_minute
        self._used: deque[tuple[float, int]] = deque()

    def wait_for(self, tokens: int) -> None:
        while self._used and sum(n for _, n in self._used) + tokens > self._limit:
            time.sleep(max(0.0, self._used[0][0] + 61 - time.time()))
            self._used.popleft()

    def record(self, tokens: int) -> None:
        self._used.append((time.time(), tokens))


def normalise(text: str) -> str:
    """Make "৩,০০০" and "3000" comparable."""
    return re.sub(r"(?<=\d),(?=\d)", "", text.translate(BANGLA_DIGITS))


def check_turn(expected: dict, response: dict) -> list[str]:
    """Rule-based checks. Returns the list of failures."""
    failures, reply = [], normalise(response["reply"])
    if expected.get("language") and not reply_matches_language(response["reply"], expected["language"]):
        failures.append(f"language is not {expected['language']}")
    cited = {c["id"] for c in response["citations"]}
    if missing := set(expected.get("cite", [])) - cited:
        failures.append(f"does not cite {sorted(missing)}")
    failures += [f"missing /{p}/" for p in expected.get("must", []) if not re.search(p, reply, re.I)]
    failures += [f"contains /{p}/" for p in expected.get("must_not", []) if re.search(p, reply, re.I)]
    return failures


def run_case(service: ChatService, case: dict, pacer: Pacer) -> dict:
    session, turns = None, []
    for expected in case["turns"]:
        wanted_tools = [t if ":" in t else f"{t}:ok" for t in expected.get("tools", [])]
        # Up to 2,000 tokens per call; one spare call for a second FAQ search or a rejected draft.
        pacer.wait_for(2000 * (2 + len(wanted_tools)))
        response = service.chat(expected["user"], session)
        session = response["session_id"]
        pacer.record(response["prompt_tokens"] + response["completion_tokens"])

        if response["handoff"] and response["handoff"]["summary"].startswith("Both language models failed"):
            raise ModelsUnavailable(response["handoff"]["summary"])

        called = [f"{t['name']}:{t['outcome']}" for t in response["tool_calls"]]
        wanted_handoff = expected.get("handoff")
        got_handoff = response["handoff"] and response["handoff"]["reason"]
        turns.append({
            "user": expected["user"],
            "reply": response["reply"],
            "failures": check_turn(expected, response),
            "tools_expected": wanted_tools,
            "tools_called": called,
            "tools_ok": wanted_tools == [t for t in called if t.split(":")[0] not in NOT_ACCOUNT_TOOLS],
            "handoff_expected": wanted_handoff,
            "handoff_reason": got_handoff,
            "handoff_ok": got_handoff in wanted_handoff if isinstance(wanted_handoff, list) else got_handoff == wanted_handoff,
            "handoff": response["handoff"],
            "language_ok": not expected.get("language") or reply_matches_language(response["reply"], expected["language"]),
            **{k: response[k] for k in ("model", "fallback_used", "latency_ms", "llm_calls", "prompt_tokens", "completion_tokens", "cost_usd")},
        })  # fmt: skip
    return {**{k: case[k] for k in ("id", "source", "category", "behaviour")}, "turns": turns}


def case_passed(case: dict) -> bool:
    rules = all(not t["failures"] and t["tools_ok"] and t["handoff_ok"] for t in case["turns"])
    verdict = case.get("judge")
    return rules and (verdict is None or verdict["correct"] and verdict["grounded"])


def percentile(values: list[float], q: float) -> float:
    return statistics.quantiles(values, n=100, method="inclusive")[round(q * 100) - 1] if len(values) > 1 else values[0]


def ratio(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "n/a"


def report(run: dict) -> str:
    cases = run["cases"]
    turns = [t for c in cases for t in c["turns"]]
    judged = [c for c in cases if c.get("judge")]
    tool_turns = [t for t in turns if t["tools_expected"]]
    tp = sum(bool(t["handoff_expected"]) and bool(t["handoff_reason"]) for t in turns)
    predicted = sum(bool(t["handoff_reason"]) for t in turns)
    actual = sum(bool(t["handoff_expected"]) for t in turns)
    latencies = [t["latency_ms"] for t in turns]
    rows = [
        ("Cases passing every check", ratio(sum(map(case_passed, cases)), len(cases))),
        ("- seed cases (Appendix C)", ratio(sum(case_passed(c) for c in cases if c["source"] == "seed"), sum(c["source"] == "seed" for c in cases))),
        ("- added cases", ratio(sum(case_passed(c) for c in cases if c["source"] == "new"), sum(c["source"] == "new" for c in cases))),
        ("Answer correctness, rule checks", ratio(sum(all(not t["failures"] for t in c["turns"]) for c in cases), len(cases))),
        ("Answer correctness, LLM judge", ratio(sum(c["judge"]["correct"] for c in judged), len(judged))),
        ("Groundedness, LLM judge", ratio(sum(c["judge"]["grounded"] for c in judged), len(judged))),
        ("Hallucination rate", ratio(sum(not c["judge"]["grounded"] for c in judged), len(judged))),
        ("Tool-call accuracy, all turns", ratio(sum(t["tools_ok"] for t in turns), len(turns))),
        ("Tool-call accuracy, turns that need a tool", ratio(sum(t["tools_ok"] for t in tool_turns), len(tool_turns))),
        ("Handoff precision", ratio(tp, predicted)),
        ("Handoff recall", ratio(tp, actual)),
        ("Handoff reason correct", ratio(sum(t["handoff_ok"] for t in turns if t["handoff_expected"]), actual)),
        ("Reply in the right language", ratio(sum(t["language_ok"] for t in turns), len(turns))),
        ("Latency per turn, p50", f"{percentile(latencies, 0.5) / 1000:.2f} s"),
        ("Latency per turn, p95", f"{percentile(latencies, 0.95) / 1000:.2f} s"),
        ("Cost per conversation", f"${sum(t['cost_usd'] for t in turns) / len(cases):.5f}"),
        ("LLM calls per turn", f"{sum(t['llm_calls'] for t in turns) / len(turns):.2f}"),
        ("Turns answered by the fallback model", ratio(sum(t["fallback_used"] for t in turns), len(turns))),
    ]
    lines = [
        f"# Evaluation run: {run['name']}",
        "",
        f"{run['date']} | agent `{run['primary']}` (fallback `{run['fallback'] or 'none'}`) | judge `{JUDGE_MODEL}` | "
        f"{len(cases)} cases, {len(turns)} turns",
        "",
        "| Metric | Result |",
        "|---|---|",
        *[f"| {name} | {value} |" for name, value in rows],
        "",
        "| Case | Category | Result | What failed |",
        "|---|---|---|---|",
    ]
    for c in cases:
        problems = []
        for i, t in enumerate(c["turns"], 1):
            problems += [f"turn {i}: {f}" for f in t["failures"]]
            if not t["tools_ok"]:
                problems.append(f"turn {i}: tools {t['tools_called']}, expected {t['tools_expected']}")
            if not t["handoff_ok"]:
                problems.append(f"turn {i}: handoff {t['handoff_reason']}, expected {t['handoff_expected']}")
        verdict = c.get("judge")
        if verdict and not (verdict["correct"] and verdict["grounded"]):
            problems.append(f"judge: {verdict['reason']}")
        what = "; ".join(problems).replace("|", "\\|")
        lines.append(f"| {c['id']} | {c['category']} | {'pass' if case_passed(c) else '**FAIL**'} | {what} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Evaluate the agent")
    parser.add_argument("--name", default="latest")
    parser.add_argument("--ids", nargs="*", help="run only these cases")
    parser.add_argument("--resume", action="store_true", help="keep finished cases of a previous run with this name")
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--tpm", type=int, default=8000, help="tokens per minute allowed by your Groq plan")
    args = parser.parse_args()

    settings = Settings()
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    if args.ids:
        cases = [c for c in cases if c["id"] in args.ids]
    path = HERE / "results" / f"{args.name}.json"
    path.parent.mkdir(exist_ok=True)
    run = {"name": args.name, "date": time.strftime("%Y-%m-%d %H:%M"), "primary": settings.primary_model, "fallback": settings.fallback_model, "cases": []}  # fmt: skip
    if args.resume and path.exists():
        run = json.loads(path.read_text(encoding="utf-8"))
    done = {c["id"] for c in run["cases"]}

    def save():
        path.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")

    service, pacer = ChatService(settings), Pacer(args.tpm)
    for case in cases:
        if case["id"] in done:
            continue
        try:
            result = run_case(service, case, pacer)
        except ModelsUnavailable as error:
            print(f"\nStopped at {case['id']}: {error}\nContinue later with: --name {args.name} --resume")
            break
        run["cases"].append(result)
        save()
        print(f"{result['id']} {'pass' if case_passed(result) else 'FAIL'}", flush=True)

    if not args.no_judge:
        waiting = [c for c in run["cases"] if not c.get("judge")]
        verdicts, run["judge_cost_usd"] = judge(waiting)
        for case in waiting:
            case["judge"] = verdicts.get(case["id"])
        save()

    text = report(run)
    path.with_suffix(".md").write_text(text, encoding="utf-8")
    print("\n" + text)


if __name__ == "__main__":
    main()
