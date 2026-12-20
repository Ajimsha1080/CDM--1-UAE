"""How does CDM's network do on real UAE cases with real decisions, in official Arabic?

The Ministry of Justice publishes the Federal Supreme Court's judgments, with the parties' names already removed. The
civil volumes of 2020 to 2023 are cut into cases, and each workflow network (cdm/learning/general_scorer.py) learns two
decisions made by the court, not by this project:
- **department**: which kind of appeal the case is (commercial, civil, administrative, personal status),
- **decision**: whether the appeal was accepted (the judgment overturned) or rejected.

The network reads only the facts and the appellant's argument: the text stops where the court starts its own reasoning,
and the words that name the department are taken out. These are court appeals, not customer requests, and formal Arabic
only: this shows how the network learns from real official cases, not how it would do on a business's own.

The volumes belong to their publisher and are not part of this repository. --download fetches them:

    python scripts/uae_court_cases_check.py --download --out docs/UAE_COURT_CASES_CHECK.md
"""

import argparse
import hashlib
import os
import platform
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, REPO)
sys.path.insert(1, os.path.join(REPO, "scripts"))

import numpy as np  # noqa: E402

from arabic_learning_check import commit, load_encoder, log, pct, short  # noqa: E402
from cdm.learning.general_scorer import (  # noqa: E402
    DIALECT_READER_SUFFIX, HASHED_ENCODER, dialect_reader, hashed_words, train,
)
from cdm.retrieval.document_extractor import DocumentExtractor  # noqa: E402

PAGE = "https://www.moj.gov.ae/ar/about-moj/union-supreme-court/e-services/court-technical-office-publications.aspx"
ASSET = "https://www.moj.gov.ae/assets/{}/المحكمة-الاتحادية-العليا-السنة-{}-مدني-{}.aspx"
VOLUMES = {2020: ("2b536480", "638759912923570829"), 2021: ("43047f11", "638759917891872629"),
           2022: ("ec57c5e2", "638759924751250037"), 2023: ("a4a39053", "638759928106093908")}
DEPARTMENTS = {"تجاري": "commercial", "مدني": "civil", "إداري": "administrative", "أحوال شخصية": "personal_status"}
NAMES_DEPARTMENT = re.compile(r"(?:ال)?(?:تجاري|مدني|[إا]داري)(?:ة|ه)?\b|(?:ال)?[أا]حوال (?:ال)?شخصية")
# Where the court stops telling the case and starts to answer it
REASONING = re.compile(r"وحيث إن (?:هذا |هذه )?(?:النعي|المناعي)|النعي (?:بهذا|في مجمله|سديد|غير|في محله)|"
                       r"وحيث إنه (?:عن|من)|و?لما كان")
ACCEPTED = re.compile(r"نقضه|نقض الحكم|(?:يوجب|توجب|يستوجب|متعين[اًا]*) النقض|النقض والإحالة")
REJECTED = re.compile(r"رفض الطعن|برفض الطعن|متعين[اًا]* ?(?:ال)?رفض|رفضه|يوجب الرفض|عدم قبول الطعن")
FOLDS = 5
REPEATS = 3


def volume_path(data_dir: str, year: int) -> str:
    return os.path.join(data_dir, f"fsc_civil_{year}", "doc.pdf")


def read_volume(path: str) -> str:
    """The volume's text, read as an uploaded PDF is."""
    with open(path, "rb") as fh:
        return DocumentExtractor.extract_from_bytes(fh.read(), "doc.pdf")[0]


def cut(year: int, text: str, left_out: Counter) -> List[Dict[str, Any]]:
    """The volume's cases: what the court was told, its department and its decision (None when not clear)."""
    lines = [" ".join(x.split()) for x in text.split("\n")]
    lines = [x for x in lines if x and not re.fullmatch(r"[ـ\s]+", x) and not x.startswith(("الفهرس", "فهرس الفهرس"))
             and not re.fullmatch(r"(?:\d+ )?المحكمة الاتحادية العليا ?\d{4}(?: ?\d+)?", x)]
    starts = [i for i, x in enumerate(lines) if x.startswith("جلسة") and any("برئاسة" in y for y in lines[i + 1:i + 3])]
    cases = []
    for a, b in zip(starts, starts[1:] + [len(lines)]):
        index = next((i for i in range(a, b) if re.search(r"\.{15,}", lines[i])), b)  # the volume's index, after its last case
        block = lines[a:index]
        title = next((x for x in block[:8] if x.startswith("الطع")), "")
        department = next((name for word, name in DEPARTMENTS.items() if word in title), None)
        opening = next((i for i, x in enumerate(block) if x.startswith("المحكمة") and len(x) < 12), None)
        if department is None or opening is None:
            left_out["no department or no judgment text"] += 1
            continue
        body = " ".join(block[opening + 1:])
        reasoning = REASONING.search(body)
        if not reasoning or reasoning.start() < 300:
            left_out["facts not separable from the court's reasoning"] += 1
            continue
        ending = body[-900:]
        accepted, rejected = bool(ACCEPTED.search(ending)), bool(REJECTED.search(ending))
        cases.append({"year": year, "department": department,
                      "text": " ".join(NAMES_DEPARTMENT.sub(" ", body[:reasoning.start()]).split()),
                      "decision": None if accepted == rejected else "accept_appeal" if accepted else "reject_appeal"})
    return cases


def as_cases(rows: Sequence[Dict[str, Any]], target: str, actions: List[str]) -> List[Any]:
    return [SimpleNamespace(text=r["text"], status="decided", human_action=r[target], proposed_action=None,
                            decided_at=float(i + 1), details={"actions": actions, "records": {}},
                            assessment={"facts": {}}, reviewed_facts=None, outcome=None) for i, r in enumerate(rows)]


def folds(rows: List[Dict[str, Any]], target: str, seed: int) -> List[List[int]]:
    """Random parts with each decision spread evenly over them."""
    order = np.random.default_rng(seed).permutation(len(rows))
    parts: List[List[int]] = [[] for _ in range(FOLDS)]
    for n, i in enumerate(sorted(order, key=lambda i: rows[i][target])):
        parts[n % FOLDS].append(int(i))
    return parts


def picked(train_rows: List[Dict[str, Any]], test_rows: List[Dict[str, Any]], target: str, actions: List[str],
           reader: str, encode: Callable[[str], List[float]], seed: int) -> List[str]:
    order = np.random.default_rng(seed).permutation(len(train_rows))
    scorer, _ = train(as_cases([train_rows[i] for i in order], target, actions), encode, reader, seed=seed)
    out = []
    for r in test_rows:
        scores = scorer.score(r["text"], {"facts": {}}, {}, actions)
        out.append(max(scores, key=scores.get))
    return out


def measure(chosen: List[str], truth: List[str]) -> Tuple[float, float]:
    """(share right, share right averaged over the decisions, so a rare one counts as much as a common one)."""
    per = [np.mean([c == t for c, t in zip(chosen, truth) if t == action]) for action in sorted(set(truth))]
    return float(np.mean([c == t for c, t in zip(chosen, truth)])), float(np.mean(per))


def run(rows: List[Dict[str, Any]], target: str, readers: Dict[str, Any]) -> Dict[str, Any]:
    actions = sorted({r[target] for r in rows})
    out: Dict[str, Any] = {"n": len(rows), "counts": Counter(r[target] for r in rows), "readers": {}}
    older, newest = [r for r in rows if r["year"] < 2023], [r for r in rows if r["year"] == 2023]
    common = Counter(r[target] for r in older).most_common(1)[0][0]
    new_truth = [r[target] for r in newest]
    out["newest"] = (len(older), len(newest), measure([common] * len(newest), new_truth))
    for reader, encode in readers.items():
        scores = []
        for seed in range(REPEATS):
            chosen: List[Optional[str]] = [None] * len(rows)
            for part in folds(rows, target, seed):
                held = set(part)
                got = picked([r for i, r in enumerate(rows) if i not in held], [rows[i] for i in part], target, actions,
                             reader, encode, seed)
                for i, c in zip(part, got):
                    chosen[i] = c
            scores.append(measure(chosen, [r[target] for r in rows]))
        later = [measure(picked(older, newest, target, actions, reader, encode, s), new_truth) for s in range(REPEATS)]
        out["readers"][reader] = (np.mean(scores, axis=0), np.mean(later, axis=0))
        log(f"  {target}, {short(reader)}: done")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", default=os.path.join(REPO, "real_data_cache", "uae_court"))
    parser.add_argument("--download", action="store_true", help="fetch the volumes that are missing")
    parser.add_argument("--no-encoder", action="store_true", help="hashed words only, no text encoder")
    parser.add_argument("--out", help="write the Markdown report here (default: print it)")
    args = parser.parse_args()

    for year, (folder, number) in VOLUMES.items():
        path = volume_path(args.data_dir, year)
        if not os.path.exists(path):
            if not args.download:
                sys.exit(f"{path} is missing; pass --download to fetch it.")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            urllib.request.urlretrieve(urllib.parse.quote(ASSET.format(folder, year, number), safe=":/"), path)

    started = time.time()
    paths = {year: volume_path(args.data_dir, year) for year in VOLUMES}
    with ProcessPoolExecutor(max_workers=2) as pool:
        texts = dict(zip(paths, pool.map(read_volume, paths.values())))
    left_out: Counter = Counter()
    rows = [c for year, text in texts.items() for c in cut(year, text, left_out)]
    decided = [r for r in rows if r["decision"]]
    log(f"{len(rows)} cases, {len(decided)} with a clear decision; left out: {dict(left_out)}")

    readers: Dict[str, Any] = {HASHED_ENCODER: hashed_words}
    name, embed = load_encoder(args)
    if embed is not None:
        readers[name] = embed
        readers[name + DIALECT_READER_SUFFIX] = dialect_reader(embed)
    results = {"department": run(rows, "department", readers), "decision": run(decided, "decision", readers)}

    lines = [
        "# Real UAE court cases: does the network learn the decisions?", "",
        "> Generated by `python scripts/uae_court_cases_check.py` from a live run. **The cases and the decisions are real**: ",
        "> appeals the UAE Federal Supreme Court decided, published by the Ministry of Justice with the parties' names removed.",
        "> They are court appeals in formal Arabic, not customer requests, and hold no Emirati.", "",
        f"- Date: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %z')}; commit {commit()}; {platform.platform()}; "
        f"Python {platform.python_version()}. Run time: {time.time() - started:.0f} s. No LLM is used.",
        f"- Source: [court publications]({PAGE}), civil volumes "
        + ", ".join(f"{y} (SHA-256 `{hashlib.sha256(open(p, 'rb').read()).hexdigest()[:12]}...`)" for y, p in paths.items()) + ".",
        f"- Cases: {len(rows)} (" + ", ".join(f"{y}: {sum(r['year'] == y for r in rows)}" for y in VOLUMES) + "). Left out: "
        + "; ".join(f"{n} with {why}" for why, n in left_out.items())
        + f". The decision is read from the judgment's last lines; {len(rows) - len(decided)} cases where it is not clear are "
        "used for the department only.",
        "- The network sees the facts and the appellant's argument only, without the words that name the department.", "",
        "**right**: share of cases where the network picks what the court decided. **balanced**: the same, averaged over the "
        "possible decisions, so a rare one counts as much as a common one; always picking one decision scores "
        "1 / their number. **mixed years**: each case is tested by a network that did not see it "
        f"({FOLDS} parts, {REPEATS} times). **newest year**: trained on 2020 to 2022, tested on 2023.", "",
    ]
    for target, r in results.items():
        counts, n = r["counts"], r["n"]
        n_old, n_new, (new_right, new_balanced) = r["newest"]
        lines += [f"## The {target}: {n} cases", "", ", ".join(f"{a.replace('_', ' ')} {c}" for a, c in counts.most_common()) + ".", "",
                  f"| Reader | mixed years: right | balanced | newest year ({n_new} cases): right | balanced |",
                  "|---|---:|---:|---:|---:|",
                  f"| always the most common | {pct(counts.most_common(1)[0][1] / n)} | {pct(1 / len(counts))} | {pct(new_right)} | {pct(new_balanced)} |"]
        for reader, (mixed, later) in r["readers"].items():
            lines.append(f"| {short(reader)} | " + " | ".join(pct(float(x)) for x in (*mixed, *later)) + " |")
        lines.append("")
    text = "\n".join(lines)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        log(f"Wrote {args.out}")
    else:
        sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
