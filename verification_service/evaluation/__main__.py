"""Run:  python -m verification_service.evaluation   (from the project root)
Deterministic correctness metrics against a specification oracle. A non-zero false-SAFE count exits with status 1, so this can gate a
release. These are software-correctness metrics - NOT clinical validation. Clinical review is required before any real-world use."""
from __future__ import annotations

import json
import sys
import time

from verification_service.engine.orchestrator import VerificationOrchestrator
from verification_service.evaluation.cases import allergy_matrix, never_safe_cases
from verification_service.evaluation.oracle import expected

RANK = {"SAFE": 0, "WARNING": 1, "UNSAFE": 2, "FAILED": 3}


def evaluate() -> dict:
    engine = VerificationOrchestrator()
    rows, false_safe, exact, under, over, lat = [], 0, 0, 0, 0, []
    for status, link, req in allergy_matrix():
        t = time.perf_counter()
        got = engine.run(req).classification
        lat.append((time.perf_counter() - t) * 1000)
        want = expected(status, link)
        fs = want != "SAFE" and got == "SAFE"
        false_safe += fs
        exact += got == want
        under += RANK[got] < RANK[want]
        over += RANK[got] > RANK[want]
        rows.append({"status": status, "link": link, "expected": want, "got": got, "false_safe": fs})
    n = len(rows)
    unsafe_cases = [r for r in rows if r["expected"] == "UNSAFE"]
    nonsafe = [r for r in rows if r["expected"] != "SAFE"]
    ns_total = ns_bad = 0
    for _name, req in never_safe_cases():
        ns_total += 1
        ns_bad += engine.run(req).classification == "SAFE"
    return {"allergy_matrix_cases": n, "exact_agreement": round(exact / n, 4), "under_classified": under, "over_classified": over,
            "false_safe_count": false_safe + ns_bad, "false_safe_rate": round((false_safe + ns_bad) / (n + ns_total), 6),
            "unsafe_recall": round(sum(r["got"] == "UNSAFE" for r in unsafe_cases) / max(1, len(unsafe_cases)), 4),
            "non_safe_recall": round(sum(r["got"] != "SAFE" for r in nonsafe) / max(1, len(nonsafe)), 4),
            "never_safe_cases": ns_total, "never_safe_violations": ns_bad,
            "median_latency_ms": round(sorted(lat)[len(lat) // 2], 3), "max_latency_ms": round(max(lat), 3),
            "mismatches": [r for r in rows if r["got"] != r["expected"]]}


if __name__ == "__main__":
    out = evaluate()
    print(json.dumps(out, indent=2))
    sys.exit(1 if out["false_safe_count"] else 0)
