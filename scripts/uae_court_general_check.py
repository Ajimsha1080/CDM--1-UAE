"""General cases on official UAE Arabic with an LLM: does a workflow send real court cases to the right department?

The cases are the Federal Supreme Court appeals of scripts/uae_court_cases_check.py (fetch them there with --download).
A workflow with four questions and simple rules is loaded through the API, each case is sent as a message, the LLM reads
the facts with quotes, and the rules propose a department. It is right when it is the department the court used. CDM sees
only the facts and the appellant's argument, without the words that name the department. The questions and rules were
written before the first run and not changed after it. Needs an LLM (its key in the environment); the texts are public.

    CDM_LLM_PROVIDER=anthropic CDM_LLM_MODEL=claude-haiku-5-5 python scripts/uae_court_general_check.py \\
        --out docs/UAE_COURT_GENERAL_CASES_CHECK.md
"""

import argparse
import logging
import os
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [REPO, os.path.join(REPO, "scripts")]

MAX_TEXT = 8192  # the API's limit for one case
WORKFLOW = {
    "name": "court_department",
    "title": "Department of a court appeal",
    "description": "Proposes the department of an appeal from its facts; a person decides.",
    "questions": {
        "family_matter": "Is the dispute about marriage, divorce, maintenance, child custody, guardianship or inheritance?",
        "government_decision": "Is the dispute with a government body about its decision, a public job, or a public service or licence?",
        "business_dealing": "Is the dispute about a business dealing: a bank, a loan, a company, a cheque, insurance, trade, or a contract between businesses?",
        "harm_or_property": "Is the dispute about compensation for harm or injury, or about property, rent or a private contract?",
    },
    "actions": ["personal_status", "administrative", "commercial", "civil"],
    "rules": [
        {"when": {"fact": "family_matter", "is": "yes"}, "action": "personal_status", "reason": "A family matter."},
        {"when": {"fact": "government_decision", "is": "yes"}, "action": "administrative", "reason": "A dispute with a government body."},
        {"when": {"fact": "business_dealing", "is": "yes"}, "action": "commercial", "reason": "A business dealing."},
        {"when": {"fact": "harm_or_property", "is": "yes"}, "action": "civil", "reason": "Harm, property or a private contract."},
    ],
    "default_action": "human_review",
    "default_reason": "The facts do not show which department it is.",
}


class _Failures(logging.Handler):
    """Counts the LLM calls that gave no answer: such a case is read without facts, which is not CDM's reading."""

    count = 0

    def emit(self, record):
        self.count += "LLM layer unavailable" in record.getMessage()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--data-dir", default=os.path.join(REPO, "real_data_cache", "uae_court"))
    parser.add_argument("--cases", type=int, default=100)
    parser.add_argument("--out", help="write the Markdown report here (default: print it)")
    args = parser.parse_args()
    os.environ.update(CDM_DATA_DIR=tempfile.mkdtemp(prefix="cdm_court_"), CDM_ENV="development", CDM_LLM_COGNITION="1")

    import numpy as np
    import uae_court_cases_check as court
    from fastapi.testclient import TestClient

    import api.main as main_module

    for name in list(logging.root.manager.loggerDict) + [None]:
        logging.getLogger(name).setLevel(logging.WARNING)
    failures = _Failures()
    logging.getLogger("cdm").addHandler(failures)
    left_out: Counter = Counter()
    rows = [r for year in court.VOLUMES
            for r in court.cut(year, court.read_volume(court.volume_path(args.data_dir, year)), left_out)]
    short = [r for r in rows if len(r["text"]) <= MAX_TEXT]
    sample = [short[i] for i in sorted(np.random.default_rng(0).permutation(len(short))[:args.cases])]
    print(f"{len(rows)} cases, {len(short)} within the limit, {len(sample)} asked", flush=True)

    with TestClient(main_module.app) as client:
        if main_module.runtime_cognitive_engine.llm_cognition is None:
            sys.exit("No LLM is configured, so nothing would read the cases.")
        key, _ = main_module.KEY_MANAGER.generate_key(tenant_id="court_check", tier="developer", role="approver", rate_limit_rpm=600)
        headers = {"Authorization": "Bearer " + key}
        client.put("/v1/workflows/court_department", headers=headers, json=WORKFLOW).raise_for_status()

        def ask(row):
            for _ in range(20):
                reply = client.post("/v1/workflows/court_department/cases", headers=headers, json={"text": row["text"]})
                if reply.status_code != 429:  # the key's own limit of requests per minute
                    break
                time.sleep(5)
            reply.raise_for_status()
            case = reply.json()
            return {**row, "proposed": case["proposed_action"], "status": case["status"],
                    "facts": {k: v["answer"] for k, v in case["assessment"]["facts"].items()}}

        with ThreadPoolExecutor(4) as pool:
            done = list(pool.map(ask, sample))

    if failures.count:
        print(f"{failures.count} LLM calls failed, so this is not a measurement: no report written.", file=sys.stderr)
        return 1
    names = WORKFLOW["actions"]
    proposed = [r for r in done if r["proposed"] in names]
    right = sum(r["proposed"] == r["department"] for r in done)
    common, n_common = Counter(r["department"] for r in done).most_common(1)[0]
    out = ["# General cases on official UAE Arabic, read by an LLM", "",
           "Written by `scripts/uae_court_general_check.py`; do not edit by hand.", "",
           f"{len(done)} real Federal Supreme Court appeals, picked at random from {len(short)} ({len(rows) - len(short)} more are "
           f"over the {MAX_TEXT:,}-character limit for one case). LLM: `{os.environ.get('CDM_LLM_MODEL', 'the default')}`. "
           "Formal Arabic only, and court appeals, not customer requests.", "",
           f"- **Right department: {right} of {len(done)}.** Always proposing the most common one ({common}): {n_common} of {len(done)}.",
           f"- A department was proposed for {len(proposed)}, right in {sum(r['proposed'] == r['department'] for r in proposed)}; "
           f"the other {len(done) - len(proposed)} were left to a person.",
           f"- Waiting for a person's decision: {sum(r['status'] == 'pending' for r in done)} of {len(done)}.",
           f"- Cases where the LLM answered at least one question with a quote from the text: "
           f"{sum(any(a != 'unknown' for a in r['facts'].values()) for r in done)} of {len(done)}.", "",
           "| The court's department | cases | " + " | ".join(names) + " | left to a person |", "|---|---:|" + "---:|" * (len(names) + 1)]
    for name in names:
        part = Counter(r["proposed"] for r in done if r["department"] == name)
        out.append(f"| {name} | {sum(part.values())} | " + " | ".join(str(part[a]) for a in names)
                   + f" | {sum(c for a, c in part.items() if a not in names)} |")
    text = "\n".join(out) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"Wrote {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
