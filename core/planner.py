from __future__ import annotations

from dataclasses import dataclass, field

ROUTES: dict[str, set[str]] = {
    "reverse": {"pe", "elf", "binary", "malware", "sample", "reverse", "unpack", "shellcode"},
    "forensics": {"forensic", "disk", "image", "memory", "dump", "timeline", "pcap", "capture"},
    "audit": {"audit", "source", "code review", "vulnerab", "sast", "review"},
    "deps": {"dependency", "supply", "sbom", "cve", "license"},
    "docs": {"document", "pdf", "docx", "ooxml", "report"},
    "infra": {"network", "dns", "port", "service", "infra", "diagnos"},
    "develop": {"build", "implement", "write a", "create an app", "feature", "refactor"},
}


@dataclass
class StepSpec:
    agent: str
    tool: str
    args: dict = field(default_factory=dict)
    deps: list[int] = field(default_factory=list)


TEMPLATES: dict[str, list[StepSpec]] = {
    "reverse": [
        StepSpec("reverse", "hash", deps=[]),
        StepSpec("reverse", "filetype", deps=[0]),
        StepSpec("reverse", "strings", deps=[1]),
        StepSpec("reverse", "entropy", deps=[1]),
        StepSpec("reverse", "binwalk", deps=[1]),
        StepSpec("reverse", "yara", deps=[1]),
        StepSpec("auditor", "review_findings", deps=[2, 3, 4, 5]),
        StepSpec("docs", "write_report", deps=[6]),
    ],
    "forensics": [
        StepSpec("forensics", "hash", deps=[]),
        StepSpec("forensics", "filetype", deps=[0]),
        StepSpec("forensics", "exif", deps=[1]),
        StepSpec("forensics", "timeline", deps=[1]),
        StepSpec("forensics", "pcap_summary", deps=[1]),
        StepSpec("auditor", "review_findings", deps=[2, 3, 4]),
        StepSpec("docs", "write_report", deps=[5]),
    ],
    "audit": [
        StepSpec("auditor", "filetype", deps=[]),
        StepSpec("auditor", "source_scan", deps=[0]),
        StepSpec("deps", "dep_audit", deps=[0]),
        StepSpec("reviewer", "critique", deps=[1, 2]),
        StepSpec("docs", "write_report", deps=[3]),
    ],
    "deps": [
        StepSpec("deps", "dep_audit", deps=[]),
        StepSpec("reviewer", "critique", deps=[0]),
        StepSpec("docs", "write_report", deps=[1]),
    ],
    "docs": [
        StepSpec("forensics", "hash", deps=[]),
        StepSpec("forensics", "doc_analyze", deps=[0]),
        StepSpec("auditor", "review_findings", deps=[1]),
        StepSpec("docs", "write_report", deps=[2]),
    ],
    "infra": [
        StepSpec("infra", "filetype", deps=[]),
        StepSpec("infra", "pcap_summary", deps=[0]),
        StepSpec("auditor", "review_findings", deps=[1]),
        StepSpec("docs", "write_report", deps=[2]),
    ],
    "develop": [
        StepSpec("developer", "filetype", deps=[]),
        StepSpec("developer", "source_scan", deps=[0]),
        StepSpec("testgen", "filetype", deps=[0]),
        StepSpec("reviewer", "critique", deps=[1, 2]),
        StepSpec("docs", "write_report", deps=[3]),
    ],
}


def classify(requirement: str, kind: str) -> str:
    if kind in TEMPLATES:
        return kind
    low = requirement.lower()
    best, score = "forensics", 0
    for route, kws in ROUTES.items():
        s = sum(1 for k in kws if k in low)
        if s > score:
            best, score = route, s
    return best


def decompose(requirement: str, kind: str, target: str) -> tuple[str, list[StepSpec]]:
    route = classify(requirement, kind)
    steps = TEMPLATES[route]
    for s in steps:
        s.args.setdefault("target", target)
        s.args.setdefault("requirement", requirement)
    return route, steps