"""Does the world model learn from real outcomes? Real New York City water inspections, and the same in Emirati.

    python scripts/world_model_real_outcomes_check.py --out docs/WORLD_MODEL_REAL_OUTCOMES_CHECK.md
    python scripts/world_model_real_outcomes_check.py --encoder --out ...   # the message read by meaning too (slower)

The data are public 311 service requests to New York City's Department of Environmental Protection (NYC Open Data),
January to June 2025, downloaded once into real_data_cache/nyc_311_water/. Kept: requests the department inspected
with a stated result, either it found and fixed the problem or it did not find one (duplicates, phone answers and
the rest are left out). Each request's kind (leak, no water, hydrant running ...) becomes a yes/no fact; its borough,
whether it came at night and whether at the weekend become records. The outcomes are real: fixed or not, and the
hours from the request to its closing.

Part 1 learns from these facts. Part 2 reads them from everyday Emirati messages instead:
research/datasets/ai_made_nyc_water_emirati.jsonl holds, for 1,000 of the requests, a message Claude Haiku wrote from
the request's kind alone (never its result) and the facts CDM's LLM reading (claude-haiku-5-5) found in it. This
script calls no LLM; it reads that file. Each part learns from older requests and is scored on the newest, which it
never saw, against the average of the requests it learned from (the median, for hours).
"""
import argparse
import datetime as dt
import json
import os
import platform
import statistics as st
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Sequence

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from cdm.workflows.packs import load_pack  # noqa: E402
from cdm.world_model.workflow_model import WorkflowWorldModel  # noqa: E402

SOURCE = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
SOURCE_PAGE = "https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2010-to-Present/erm2-nwe9"
QUERY = {
    "$select": "unique_key,complaint_type,descriptor,resolution_description,created_date,closed_date,borough",
    "$where": "agency='DEP' AND complaint_type in('Water System','Water Maintenance') "
              "AND created_date between '2025-01-01T00:00:00' and '2025-06-30T23:59:59' AND closed_date IS NOT NULL",
    "$order": "created_date,unique_key",
    "$limit": "8000",
}
CACHE = os.path.join(ROOT, "real_data_cache", "nyc_311_water", "water.json")
EMIRATI = os.path.join(ROOT, "research", "datasets", "ai_made_nyc_water_emirati.jsonl")

KINDS = {  # fact -> words in the request's descriptor
    "leak": ("Leak (Use",), "main_break": ("Main Break",), "dirty_water": ("Dirty Water",),
    "hydrant_leaking": ("Hydrant Leaking",), "hydrant_running": ("Hydrant Running (",),
    "hydrant_running_full": ("Hydrant Running Full",),
    "hydrant_broken": ("Hydrant Defective", "Knocked Over", "Valve Box"), "no_water": ("No Water",),
    "low_pressure": ("LOW WATER",), "basement": ("Basement",),
}
QUESTIONS = {  # as CDM asked them of the Emirati messages
    "leak": "هل يبلّغ المتعامل عن تسريب مياه من أنبوب أو توصيلة، لا من حنفية حريق؟",
    "main_break": "هل يذكر المتعامل ما يبدو كسراً أو انفجاراً في خط المياه الرئيسي في الشارع؟",
    "dirty_water": "هل يذكر المتعامل أن المياه متغيرة اللون أو عكرة أو لها رائحة؟",
    "hydrant_leaking": "هل يذكر المتعامل أن حنفية حريق تسرّب الماء أو تنقّط؟",
    "hydrant_running": "هل يذكر المتعامل أن حنفية حريق مفتوحة ويجري منها الماء، دون أن يصفه بأنه يتدفق بقوة؟",
    "hydrant_running_full": "هل يذكر المتعامل أن حنفية حريق مفتوحة بالكامل والماء يتدفق منها بقوة؟",
    "hydrant_broken": "هل يذكر المتعامل أن حنفية حريق مكسورة أو معطلة أو مفقودة، أو أن غطاء صمامها مفقود؟",
    "no_water": "هل يذكر المتعامل أن المياه مقطوعة تماماً؟",
    "low_pressure": "هل يذكر المتعامل أن ضغط المياه ضعيف؟",
    "basement": "هل يذكر المتعامل تجمّع مياه كثيرة في القبو أو الطابق السفلي؟",
}
BOROUGHS = ["MANHATTAN", "BROOKLYN", "QUEENS", "BRONX", "STATEN ISLAND"]
FIXED = ("shut the running", "repaired or replaced", "resolved the leak", "made a repair", "installed caps",
         "a defect was f")
NOT_FOUND = ("could not find", "temporary conditio", "not a city issue", "inside conditio")
MAX_HOURS = 24 * 120  # a request closed more than 120 days later is left out
ACTION = "field_inspection"


def download() -> List[Dict[str, Any]]:
    if not os.path.exists(CACHE):
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        url = SOURCE + "?" + urllib.parse.urlencode(QUERY)
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cdm-check"}), timeout=180) as r:
            data = r.read()
        with open(CACHE, "wb") as f:
            f.write(data)
    with open(CACHE, encoding="utf-8") as f:
        return json.load(f)


def pack(questions: Dict[str, str]):
    spec = {
        "name": "nyc_water", "title": "NYC water requests", "description": "Real 311 water requests, for this check.",
        "questions": questions,
        "records": {**{b.lower().replace(" ", "_"): {"type": "boolean", "description": b} for b in BOROUGHS},
                    "night": {"type": "boolean", "description": "reported between 19:00 and 07:00"},
                    "weekend": {"type": "boolean", "description": "reported on a Saturday or Sunday"}},
        "policy": {}, "actions": [ACTION],
        "rules": [{"when": {"fact": "leak", "is": "yes"}, "action": ACTION, "reason": "inspect"}],
        "default_action": ACTION, "default_reason": "inspect",
        "goal": {"description": "fix the problem", "weights": {"resolved": 1.0, "hours_to_resolve": -0.01}},
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False)
    try:
        return load_pack(f.name)
    finally:
        os.remove(f.name)


def inspections(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Requests inspected with a stated result and a known kind, oldest first."""
    out = []
    for x in rows:
        result = x.get("resolution_description") or ""
        fixed, not_found = any(s in result for s in FIXED), any(s in result for s in NOT_FOUND)
        if not (fixed or not_found):
            continue
        created, closed = dt.datetime.fromisoformat(x["created_date"]), dt.datetime.fromisoformat(x["closed_date"])
        hours = (closed - created).total_seconds() / 3600
        facts = {k: "yes" if any(w in x["descriptor"] for w in words) else "no" for k, words in KINDS.items()}
        if not 0 <= hours <= MAX_HOURS or "yes" not in facts.values():
            continue
        records = {b.lower().replace(" ", "_"): x.get("borough") == b for b in BOROUGHS}
        records.update(night=created.hour >= 19 or created.hour < 7, weekend=created.weekday() >= 5)
        out.append({"key": x["unique_key"], "descriptor": x["descriptor"], "facts": facts, "records": records,
                    "at": created.timestamp(), "outcome": {"resolved": fixed, "hours_to_resolve": round(hours, 2)}})
    return out


def as_case(r: Dict[str, Any], facts: Dict[str, str], text: str) -> Any:
    return SimpleNamespace(
        case_id=r["key"], text=text, status="decided", human_action=ACTION, proposed_action=ACTION, decided_at=r["at"],
        details={"records": r["records"], "actions": [ACTION]}, reviewed_facts=None,
        assessment={"facts": {k: {"answer": v} for k, v in facts.items()}}, outcome=r["outcome"],
        training_allowed=True, workflow="nyc_water",
    )


def score(p, train: Sequence[Any], test: Sequence[Any], embed: Optional[Callable], encoder: Optional[str]) -> Dict[str, Any]:
    model = WorkflowWorldModel(p, train, embed=embed, encoder=encoder)
    report = model.report()["outcomes"]
    average = sum(c.outcome["resolved"] for c in train) / len(train)
    median = st.median(c.outcome["hours_to_resolve"] for c in train)
    model_sq = avg_sq = model_abs = med_abs = 0.0
    for c in test:
        facts = {k: v["answer"] for k, v in c.assessment["facts"].items()}
        seen = model.imagine(facts, c.details["records"], c.text if embed else None)["actions"][ACTION]
        y = float(c.outcome["resolved"])
        model_sq += (seen["resolved"]["probability"] - y) ** 2
        avg_sq += (average - y) ** 2
        h = c.outcome["hours_to_resolve"]
        model_abs += abs(seen["hours_to_resolve"]["hours"] - h)
        med_abs += abs(median - h)

    def used(name: str) -> str:
        r = report[name]
        return f"this case ({r.get('case_model')})" if r.get("used") == "this_case" else "the average"

    return {"train": len(train), "test": len(test), "resolved_used": used("resolved"),
            "resolved_gain": 1 - model_sq / avg_sq, "brier": model_sq / len(test), "brier_average": avg_sq / len(test),
            "hours_used": used("hours_to_resolve"), "hours_gain": 1 - model_abs / med_abs,
            "hours_off": model_abs / len(test), "hours_off_median": med_abs / len(test)}


def load_encoder() -> Callable[[str], List[float]]:
    from sentence_transformers import SentenceTransformer

    m = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
                            revision="e8f8c211226b894fcb81acc59f3b34ba3efd5f42", device="cpu")
    cache: Dict[str, List[float]] = {}

    def embed(text: str) -> List[float]:
        if text not in cache:
            cache[text] = [float(x) for x in m.encode(text, normalize_embeddings=True)]
        return cache[text]

    return embed


def commit() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        return f"`{sha}`" + (" (with uncommitted changes)" if dirty else "") if sha else "unknown"
    except OSError:
        return "unknown"


def pct(x: float) -> str:
    return f"{x:+.0%}" if abs(x) >= 0.005 else "0%"


def row(label: str, r: Dict[str, Any]) -> str:
    return (f"| {label} | {r['train']} | {r['test']} | {r['resolved_used']} | {r['brier']:.3f} | {r['brier_average']:.3f} | "
            f"**{pct(r['resolved_gain'])}** | {r['hours_used']} | {r['hours_off']:.0f} | {r['hours_off_median']:.0f} | "
            f"{pct(r['hours_gain'])} |")


HEAD = ("| Facts from | learned from | scored on | fixed? used | its error | average's error | better by | hours: used | "
        "its error (h) | median's error (h) | better by |\n|---|---:|---:|---|---:|---:|---:|---|---:|---:|---:|")


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--out")
    a.add_argument("--encoder", action="store_true", help="part 2 also reads the message by meaning (MiniLM)")
    args = a.parse_args()
    started = time.time()
    raw = download()
    rows = inspections(raw)
    by_key = {r["key"]: r for r in rows}
    log = lambda *x: print(*x, file=sys.stderr, flush=True)  # noqa: E731
    log(f"{len(raw)} requests, {len(rows)} inspections with a result")

    english = pack({k: f"Does the request report this: {k.replace('_', ' ')}?" for k in KINDS})
    cases = [as_case(r, r["facts"], r["descriptor"]) for r in rows]
    test = cases[-1000:]
    part1 = [score(english, cases[-1000 - n:-1000], test, None, None) for n in (100, 300, 1000, 2500)]
    log("part 1 done")

    with open(EMIRATI, encoding="utf-8") as f:
        saved = [json.loads(line) for line in f]
    paired = [(by_key[s["unique_key"]], s) for s in saved if s["unique_key"] in by_key]
    paired.sort(key=lambda p: p[0]["at"])
    found = sum(p[1]["facts_read_by_cdm"].get(k) == "yes" for p in paired for k, v in p[0]["facts"].items() if v == "yes")
    extra = sum(sum(v == "yes" for k, v in p[1]["facts_read_by_cdm"].items() if p[0]["facts"][k] != "yes") > 0 for p in paired)
    arabic = pack(QUESTIONS)
    embed = load_encoder() if args.encoder else None
    part2 = []
    for label, pick in (("the request (true)", lambda p: p[0]["facts"]), ("Emirati, read by CDM", lambda p: p[1]["facts_read_by_cdm"])):
        cs = [as_case(p[0], pick(p), p[1]["message"]) for p in paired]
        split = len(cs) - 400
        for n in (100, 300, 600):
            part2.append((label, score(arabic, cs[split - n:split], cs[split:], embed, "minilm" if embed else None)))
    log("part 2 done")

    fixed_share = sum(r["outcome"]["resolved"] for r in rows) / len(rows)
    median_hours = st.median(r["outcome"]["hours_to_resolve"] for r in rows)
    lines = [
        "# The world model on real outcomes: New York City water inspections, and the same in Emirati",
        "",
        "> Generated by `python scripts/world_model_real_outcomes_check.py` from a live run. **The requests and their "
        "outcomes are real** (New York City, in English). **The Emirati messages in part 2 are AI-made**: Claude Haiku "
        "wrote each from the request's kind alone, never its outcome, and they are tidier than real customers write. "
        "No UAE outcomes are in this check.",
        "",
        f"- Date: {dt.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %z')}; commit {commit()}; "
        f"{platform.platform()}; Python {platform.python_version()}. No LLM is called; part 2 reads the facts CDM's LLM "
        f"reading (claude-haiku-5-5) found, saved in `research/datasets/ai_made_nyc_water_emirati.jsonl`.",
        f"- Data: [NYC 311 service requests]({SOURCE_PAGE}) to the Department of Environmental Protection, water "
        f"system and water maintenance, January 2025 onward, the first {len(raw)} closed requests: {len(rows)} were "
        f"inspected with a stated result. {fixed_share:.0%} were found and fixed; half closed within {median_hours:.0f} hours.",
        f"- Text encoder in part 2: {'paraphrase-multilingual-MiniLM-L12-v2 (the message read by meaning too)' if embed else 'none (facts and records only)'}.",
        "- **better by**: how much lower the world model's error is than the error of always giving the average of the "
        "requests it learned from (for hours, their median). The world model uses its own model for a case only when "
        "that model beat the average on held-out cases in 99% of resamples; otherwise it gives the average, and the "
        "gain is 0%.",
        "",
        "## Part 1: facts from the request itself",
        "",
        "Scored on the newest 1,000 inspections; it learned from the ones just before them.",
        "",
        HEAD,
        *[row("the request", r) for r in part1],
        "",
        "## Part 2: facts read from everyday Emirati messages",
        "",
        f"{len(paired)} of the inspections, each written as an everyday Emirati message. CDM's reading found the "
        f"reported problem in {found} of {len(paired)} messages and said yes to another kind as well in {extra}. "
        "Scored on the newest 400; it learned from the ones just before them. The same requests with their true facts "
        "are shown for comparison.",
        "",
        HEAD,
        *[row(label, r) for label, r in part2],
        "",
        "## What it shows, and what it does not",
        "",
        "- It shows whether the world model finds a real pattern in real outcomes, and keeps the average when there is "
        "none. Whether a request ends in a repair depends on its kind, which the facts carry; how many hours it takes "
        "varies far more than anything in the facts explains.",
        "- It shows how much of that survives when the facts are read from Emirati messages instead of known.",
        "- It does not show how a UAE water and electricity company's own cases turn out, nor how real Emirati "
        "customers write. Those need the company's past cases with their outcomes.",
        "",
        f"Run time: {time.time() - started:.0f} s.",
        "",
    ]
    text = "\n".join(lines)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        log(f"wrote {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
