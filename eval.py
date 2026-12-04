"""Evaluate a (mock) model endpoint against a JSONL test file.

Usage: python eval.py test.jsonl [--scorer exact|contains|f1] [--output report.json]
"""

import argparse
import json
import re
import sys
import time
from collections import Counter

F1_THRESHOLD = 0.8
RETRIES = 2


# --- mock endpoint ---
def call_model(prompt):
    if "leave" in prompt.lower():
        return "14 days annual leave"
    if "travel" in prompt.lower():
        return "Direct manager"
    return "Unknown"


# --- scoring ---
def normalise(text):
    return " ".join(text.lower().split())


def tokens(text):
    return re.findall(r"\w+", text.lower())


def token_f1(pred, expected):
    p, e = tokens(pred), tokens(expected)
    common = sum((Counter(p) & Counter(e)).values())
    if not common:
        return float(p == e)
    return 2 * common / (len(p) + len(e))


def contains(pred, expected):
    """The expected words appear in the answer, in order and as whole words."""
    p, e = tokens(pred), tokens(expected)
    if not e:
        return not p
    return any(p[i:i + len(e)] == e for i in range(len(p) - len(e) + 1))


SCORERS = {
    "exact": lambda pred, expected: normalise(pred) == normalise(expected),
    "contains": contains,
    "f1": lambda pred, expected: token_f1(pred, expected) >= F1_THRESHOLD,
}


# --- input ---
def load_cases(path):
    """Return (valid cases, problems). A bad line does not stop the run."""
    cases, problems, seen = [], [], set()
    # utf-8-sig also accepts files saved with a byte order mark
    with open(path, encoding="utf-8-sig") as f:
        for number, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("not a JSON object")
                bad = [k for k in ("id", "input", "expected") if not isinstance(row.get(k), str)]
                if bad:
                    raise ValueError("missing or not a string: " + ", ".join(bad))
                if row["id"] in seen:
                    raise ValueError(f"duplicate id '{row['id']}'")
            except ValueError as e:
                problems.append({"line": number, "reason": str(e)})
                continue
            seen.add(row["id"])
            cases.append(row)
    return cases, problems


# --- endpoint call ---
def ask(model, prompt, retries=RETRIES, wait=0.5):
    for attempt in range(retries + 1):
        try:
            answer = model(prompt)
            if not isinstance(answer, str):
                raise TypeError(f"endpoint returned {type(answer).__name__}, not text")
            return answer
        except Exception:
            if attempt == retries:
                raise
            time.sleep(wait * 2 ** attempt)


# --- anomalies ---
def find_anomalies(cases, answers):
    found = []
    expected_by_input = {}
    for case in cases:
        if not case["input"].strip():
            found.append(f"{case['id']}: empty input")
        if not case["expected"].strip():
            found.append(f"{case['id']}: empty expected answer")
        expected_by_input.setdefault(normalise(case["input"]), {})[case["id"]] = normalise(case["expected"])
    for group in expected_by_input.values():
        if len(set(group.values())) > 1:
            found.append(f"{', '.join(group)}: same input with different expected answers")
    found += [f"{i}: empty response" for i, a in answers.items() if not a.strip()]
    return found


# --- main ---
def evaluate(path, model=call_model, scorer="exact", wait=0.5):
    cases, problems = load_cases(path)
    passed, failures, answers = 0, [], {}

    for case in cases:
        base = {"id": case["id"], "input": case["input"], "expected": case["expected"]}
        try:
            pred = ask(model, case["input"], wait=wait)
        except Exception as e:
            failures.append({**base, "reason": f"endpoint error: {type(e).__name__}: {e}"})
            continue
        answers[case["id"]] = pred
        if SCORERS[scorer](pred, case["expected"]):
            passed += 1
            continue
        if contains(pred, case["expected"]) and case["expected"].strip():
            reason = "answer has the expected text plus more"
        else:
            reason = f"answer differs (token F1 {token_f1(pred, case['expected']):.2f})"
        failures.append({**base, "prediction": pred, "reason": reason})

    total = len(cases)
    return {
        "scorer": scorer,
        "total": total,
        "passed": passed,
        # Endpoint errors count as not passed; malformed lines are listed separately
        "pass_rate": round(passed / total, 3) if total else None,
        "endpoint_errors": total - len(answers),
        "failures": failures,
        "malformed_lines": problems,
        "anomalies": find_anomalies(cases, answers),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Evaluate a mock model endpoint.")
    parser.add_argument("file", help="JSONL test file")
    parser.add_argument("--scorer", choices=SCORERS, default="exact")
    parser.add_argument("--output", help="also write the report to this file")
    args = parser.parse_args(argv)

    try:
        report = evaluate(args.file, scorer=args.scorer)
    except (OSError, UnicodeDecodeError) as e:
        print(f"Cannot read {args.file}: {e}", file=sys.stderr)
        return 2

    text = json.dumps(report, indent=2)
    print(text)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    if not report["total"]:
        print("No valid test cases", file=sys.stderr)
        return 2
    # Failed tests are reported, not treated as a failure of the tool
    return 0


if __name__ == "__main__":
    sys.exit(main())
