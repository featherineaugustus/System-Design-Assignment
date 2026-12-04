# System Design Assignment

| File | Contents |
|---|---|
| `PartA.docx` | Design of an on-premises RAG system |
| `eval.py`, `test_eval.py`, `test.jsonl`, `PartB.ipynb` | Part B: lightweight LLM evaluation harness |
| `PartC.docx` | Diagnosing irrelevant answers |

# Part B: Lightweight LLM Evaluation Harness

## What this does
A CLI tool that runs each case in a JSONL file against a mock model endpoint, scores the answer and prints a JSON report.

## How to run
Python 3.8 or later. No packages to install.

```bash
python eval.py test.jsonl
python eval.py test.jsonl --scorer contains --output report.json
python -m unittest -v
```

The exit code is 0 when the run completes, even if tests fail, and 2 if the file cannot be read or has no valid cases.

## Input format
One JSON object per line. `id`, `input` and `expected` must all be strings, and each `id` unique.

```json
{"id": "q1", "input": "What is the leave policy?", "expected": "14 days annual leave"}
```

## Scoring

| Scorer | Passes when | Strength | Weakness |
|---|---|---|---|
| `exact` (default) | Text matches, ignoring case and extra spaces | Predictable, no false passes from extra text | Rejects correct answers worded differently |
| `contains` | The expected words appear in order, as whole words | Allows fuller answers | Also passes "not 14 days" |
| `f1` | Word overlap (token F1) is at least 0.8 | Tolerates punctuation and small wording changes | A high overlap can still have the wrong number or a "not" |

`exact` is the default because a false pass is worse than a false failure that someone can review. None of these judge meaning.

On `test.jsonl`: `exact` passes 4/10, `contains` 5/10, `f1` 4/10. The sample includes cases that are meant to fail.

## Report
- `pass_rate`: passed / valid cases. Endpoint errors count as not passed.
- `failures`: each with a reason
- `malformed_lines`: line number and reason; the rest of the file still runs
- `anomalies`: empty inputs, expected answers or responses, and the same input with different expected answers

## Errors
- A failing endpoint call is tried 3 times, with a short, growing wait, then reported as a failure.
- There is **no timeout**. A real HTTP client should set one.

## Mock endpoint
- input contains "leave": "14 days annual leave"
- otherwise, contains "travel": "Direct manager"
- otherwise: "Unknown"

To test another model, pass a function that takes a prompt and returns text: `evaluate(path, model=my_function)`.

## Why a CLI
It is quick to run and test, has no dependencies, and the `evaluate` function can later be wrapped in a service.

## What I would add with more time
- semantic or judged scoring
- a real API endpoint, with timeouts
- concurrent calls and latency measurement
- a pass-rate threshold for use in CI
- logging and CSV output
