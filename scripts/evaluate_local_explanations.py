"""Measure local-only explanation ordering on synthetic scenarios.

Requires an already running local Ollama server and an already installed model.
Never pulls models or sends market, database, credential or user data.
"""
import argparse
import json
from pathlib import Path
import statistics
import sys
import time
from urllib.request import ProxyHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scheduledTask.explanations import Explanation, explain

# Expected first fact is a predefined task label, independent of model output.
SCENARIOS = {
    "fresh": (("status", "market_time"), "status"),
    "stale": (("status", "market_time", "age"), "age"),
    "failed_retained": (("status", "snapshot", "latest_failure"), "latest_failure"),
    "provider_failure": (("status", "provider_code"), "provider_code"),
    "rejected": (("status", "validation_code"), "validation_code"),
    "late": (("status", "snapshot", "late_run"), "late_run"),
    "unknown_calendar": (("status", "calendar_unknown"), "calendar_unknown"),
    "unknown_source": (("status", "provenance_unknown"), "provenance_unknown"),
    "empty": ((), None),
    "no_snapshot": (("status",), "status"),
    "partial": (("status", "missing_symbols"), "missing_symbols"),
    "coverage": (("status", "coverage_code"), "coverage_code"),
    "time_regression": (("status", "market_time", "regression"), "regression"),
    "rolled_window": (("status", "window"), "window"),
    "multi_symbol": (("status", "symbol_a", "symbol_b"), "status"),
    "database_failure": (("status", "rollback"), "rollback"),
    "running": (("status", "started"), "status"),
    "synthetic": (("status", "demo"), "demo"),
    "revised": (("status", "revision"), "revision"),
    "duplicate": (("status", "snapshot"), "snapshot"),
}


def request(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request("http://127.0.0.1:11435" + path, data=data,
                  headers={"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=180) as response:
        return json.load(response)


# A deterministic alternative prioritizes actionable failure evidence.
PRIORITY = ("latest_failure", "provider_code", "validation_code", "late_run",
            "missing_symbols", "coverage_code", "regression", "rollback",
            "calendar_unknown", "provenance_unknown", "age", "demo", "revision",
            "snapshot", "window", "status")


def prioritize(facts):
    rank = {key: index for index, key in enumerate(PRIORITY)}
    return tuple(sorted(facts, key=lambda key: rank.get(key, len(rank))))


def evaluate(model):
    installed = {item["name"] for item in request("/api/tags")["models"]}
    if model not in installed:
        raise ValueError("Model is not installed on the local server")
    results = []
    for name, (facts, expected) in SCENARIOS.items():
        started = time.perf_counter()
        accepted = False
        def adapter(_):
            nonlocal accepted
            schema = {"type": "object", "properties": {"fact_ids": {
                "type": "array", "items": {"type": "string", "enum": list(facts)},
                "minItems": len(facts), "maxItems": len(facts),
            }}, "required": ["fact_ids"]}
            response = request("/api/generate", {
                "model": model, "stream": False, "think": False, "format": schema,
                "options": {"temperature": 0, "num_predict": 100, "num_ctx": 2048},
                "prompt": "For the synthetic scenario " + name +
                    ", order all fact IDs with the most useful diagnostic first. "
                    "Return JSON only. IDs: " + json.dumps(facts),
            })
            ids = tuple(json.loads(response["response"])["fact_ids"])
            if len(ids) != len(facts) or set(ids) != set(facts):
                raise ValueError("Invalid evidence")
            accepted = True
            return Explanation("status", ids)
        # An empty fact set has no ordering task and uses the deterministic fallback.
        ordered = explain(dict.fromkeys(facts), "status", adapter if facts else None)
        elapsed = time.perf_counter() - started
        results.append({"scenario": name, "expected_first": expected,
                        "baseline_correct": (facts[0] if facts else None) == expected,
                        "model_correct": (ordered[0] if ordered else None) == expected,
                        "deterministic_correct": (prioritize(facts)[0] if facts else None) == expected,
                        "model_order": list(ordered),
                        "valid": accepted if facts else True,
                        "seconds": round(elapsed, 3)})
        print("Completed " + name, file=sys.stderr, flush=True)
    return {"model": model, "scenarios": results,
            "baseline_correct": sum(r["baseline_correct"] for r in results),
            "model_correct": sum(r["model_correct"] for r in results),
            "deterministic_correct": sum(r["deterministic_correct"] for r in results),
            "valid": sum(r["valid"] for r in results),
            "median_seconds": statistics.median(r["seconds"] for r in results),
            "note": "Ordering accuracy is a proxy. Human task time was not measured."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Exact locally installed model name")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.model), indent=2))


if __name__ == "__main__":
    main()
