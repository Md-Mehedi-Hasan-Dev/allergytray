"""Plain-language, reproducible explanations: what was checked, what failed, and what to do next."""
from __future__ import annotations

from typing import List, Optional

from verification_service.schemas.verification import Finding, MandatoryCheck, StageResult

_ADVICE = {
    "UNSAFE": "Do not serve this meal to this patient. Choose an alternative or have a physician review the conflict.",
    "WARNING": "Not approved. Resolve the listed issues (or obtain documented clinical review) before serving.",
    "SAFE": "All mandatory checks passed for this exact recipe version and this patient profile. This is decision support, not a clinical "
            "approval, and is only valid while the inputs are unchanged.",
    "FAILED": "The check could not be completed. A failed check is never safe. Retry, then escalate if it persists.",
}


def headline(classification: str, findings: List[Finding], checks: List[MandatoryCheck]) -> str:
    if classification == "SAFE":
        return f"SAFE - all {len(checks)} mandatory checks passed."
    if classification == "FAILED":
        return "FAILED - verification could not complete; treated as not safe."
    crit = [f for f in findings if f.severity == "critical"]
    warn = [f for f in findings if f.severity == "warning"]
    if classification == "UNSAFE" and crit:
        extra = f" (+{len(crit) - 1} more critical)" if len(crit) > 1 else ""
        return f"UNSAFE - {crit[0].explanation}{extra}"
    first = warn[0].explanation if warn else "mandatory checks did not all pass"
    return f"WARNING - not approved: {len(warn)} issue(s) need review. First: {first}"


def generate_explanation(*, classification: str, findings: List[Finding], stage_results: List[StageResult], checks_performed: List[str],
                         additional_information_required: List[str], mandatory_checks: Optional[List[MandatoryCheck]] = None) -> str:
    mandatory_checks = mandatory_checks or []
    lines = [f"Classification: {classification}", headline(classification, findings, mandatory_checks), "", _ADVICE.get(classification, ""), ""]
    if mandatory_checks:
        lines.append("Mandatory checks (SAFE requires all to pass):")
        for c in mandatory_checks:
            lines.append(f"  [{'pass' if c.passed else 'FAIL'}] {c.label}" + (f" - {c.detail}" if c.detail and not c.passed else ""))
        lines.append("")
    lines.append("Stages run:")
    lines += [f"  - {s.stage}: {s.status}" for s in stage_results]
    lines.append("")
    if findings:
        lines.append("Findings (most serious first):")
        lines += [f"  - [{f.severity.upper()}] {f.conflict_category} ({f.rule_id or 'n/a'}): {f.explanation}" for f in findings]
    else:
        lines.append("Findings: none")
    todo = list(dict.fromkeys(additional_information_required))
    if todo:
        lines += ["", "What is needed next:"] + [f"  - {t}" for t in todo]
    return "\n".join(lines)
