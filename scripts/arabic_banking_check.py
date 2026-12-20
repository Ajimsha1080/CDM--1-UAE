"""How well a workflow's neural network reads Arabic messages this project did not write: the ArBanking77 corpus.

ArBanking77 (Jarrar et al., 2023; SinaLab, Birzeit University; CC BY-SA 4.0) holds banking questions put into formal
Arabic (MSA) and dialects by people, each labelled with one of 77 question types. It has no Emirati: Saudi is the
nearest dialect it has. The questions are translations of English ones and the labels are question types, not
decisions a team made, so this measures reading, not how CDM would do for a real team.

The rules were fixed before any result was seen. Each draw picks 8 of the 77 types at random (the same seed picks the
same ones), takes 20 training messages of each (160 cases, the size of a small pilot) and 20 test messages of each in
each variety. The type plays the part of the decision. Training messages come from the corpus's training questions
and test messages from its test questions; a test message also found in the training messages is dropped. The cases
have no facts and no records, so only the message tells them apart. No LLM is used.

The data is not part of this repository. --download fetches it at a pinned version:

    python scripts/arabic_banking_check.py --download --out docs/ARABIC_BANKING_CHECK.md
"""

import argparse
import csv
import hashlib
import os
import platform
import random
import sys
import time
import urllib.request
from datetime import datetime
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Sequence, Tuple

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, REPO)
sys.path.insert(1, os.path.join(REPO, "scripts"))

import numpy as np  # noqa: E402

from arabic_learning_check import commit, load_encoder, log, pct, short  # noqa: E402
from cdm.language import emirati_to_formal, fold_text  # noqa: E402
from cdm.learning.general_scorer import (  # noqa: E402
    DIALECT_READER_SUFFIX, HASHED_ENCODER, dialect_reader, hashed_words, train,
)

VERSION = "2e3a5639e254bc28828ed0af6d3059d64d3b97fc"
URL = "https://raw.githubusercontent.com/SinaLab/ArBanking77/{}/data/{}"
CORPUS, INTENTS = "Banking77_full_corpus.csv", "Banking77_intents.csv"
TESTS = {"formal (MSA)": "Banking77_Arabized_MSA_test.csv", "Saudi": "Banking77_Arabized_Saudi_test.csv",
         "Palestinian": "Banking77_Arabized_PAL_test.csv"}
TRAINED_ON = {"formal": ("MSA1",), "formal + Palestinian": ("MSA1", "PAL1")}
TYPES, TRAIN_PER_TYPE, TEST_PER_TYPE = 8, 20, 20

Row = Tuple[str, str]  # (message, question type)


def read(data_dir: str, name: str) -> List[Dict[str, str]]:
    with open(os.path.join(data_dir, name), encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def load(data_dir: str) -> Tuple[Dict[str, Dict[str, List[str]]], Dict[str, Dict[str, List[str]]]]:
    """Training messages and test messages, each as variety -> question type -> messages."""
    english = {r["label_ar"].strip(): r["label_en"].strip() for r in read(data_dir, INTENTS)}
    training: Dict[str, Dict[str, List[str]]] = {v: {} for v in ("MSA1", "PAL1")}
    for r in read(data_dir, CORPUS):
        for variety, by_type in training.items():
            text = (r[f"Question_{variety}"] or "").strip()
            if text and (r[f"QuestionID_{variety}"] or "").startswith("Tr"):
                by_type.setdefault(r["Intent_en"].strip(), []).append(text)
    tests: Dict[str, Dict[str, List[str]]] = {}
    for variety, name in TESTS.items():
        tests[variety] = {}
        for r in read(data_dir, name):
            label = english.get(r["label"].strip())
            if label and r["text"].strip():
                tests[variety].setdefault(label, []).append(r["text"].strip())
    return training, tests


def draw(training: Any, tests: Any, seed: int, train_n: int, test_n: int) -> Tuple[List[str], Any, Any]:
    """8 random types, with training messages for each way of training and test messages for each variety."""
    rng = random.Random(seed)
    usable = sorted(t for t in training["MSA1"]
                    if all(len(v.get(t, [])) >= train_n for v in training.values())
                    and all(len(v.get(t, [])) >= test_n for v in tests.values()))
    types = sorted(rng.sample(usable, TYPES))
    trained: Dict[str, List[Row]] = {}
    for name, varieties in TRAINED_ON.items():
        each = train_n // len(varieties)  # the same number of cases, however many varieties they come from
        trained[name] = [(m, t) for t in types for v in varieties for m in rng.sample(training[v][t], each)]
        rng.shuffle(trained[name])
    seen = {fold_text(m) for rows in trained.values() for m, _ in rows}
    tested = {v: [(m, t) for t in types
                  for m in [x for x in rng.sample(by_type[t], len(by_type[t])) if fold_text(x) not in seen][:test_n]]
              for v, by_type in tests.items()}
    return types, trained, tested


def action(question_type: str) -> str:
    return "_".join(question_type.lower().replace("?", "").split())


def as_cases(rows: Sequence[Row], actions: List[str]) -> List[Any]:
    return [SimpleNamespace(text=m, status="decided", human_action=action(t), proposed_action=None,
                            decided_at=float(i + 1), details={"actions": actions, "records": {}},
                            assessment={"facts": {}}, reviewed_facts=None, outcome=None)
            for i, (m, t) in enumerate(rows)]


def run(training: Any, tests: Any, readers: Dict[str, Callable[[str], List[float]]], draws: int, train_n: int,
        test_n: int) -> Dict[Tuple[str, str, str], List[List[bool]]]:
    """(trained on, tested on, reader) -> for each draw, whether each test message was read right."""
    right: Dict[Tuple[str, str, str], List[List[bool]]] = {}
    for seed in range(draws):
        types, trained, tested = draw(training, tests, seed, train_n, test_n)
        actions = [action(t) for t in types]
        for how, rows in trained.items():
            for reader, encode in readers.items():
                scorer, _ = train(as_cases(rows, actions), encode, reader, seed=seed)
                for variety, messages in tested.items():
                    hits = []
                    for m, t in messages:
                        scores = scorer.score(m, {"facts": {}}, {}, actions)
                        hits.append(max(scores, key=scores.get) == action(t))
                    right.setdefault((how, variety, reader), []).append(hits)
        log(f"  draw {seed + 1} of {draws} done")
    return right


def difference(a: List[List[bool]], b: List[List[bool]]) -> Tuple[float, float, float]:
    """b minus a on the same messages, with a 95% range from resampling the messages (fixed seed)."""
    gain = np.array([float(y) - float(x) for da, db in zip(a, b) for x, y in zip(da, db)])
    picks = np.random.default_rng(0).integers(0, len(gain), size=(2000, len(gain)))
    low, high = np.percentile(gain[picks].mean(axis=1), [2.5, 97.5])
    return float(gain.mean()), float(low), float(high)


def report(right: Any, readers: Sequence[str], changed: Dict[str, float], args: argparse.Namespace,
           seconds: float) -> str:
    def mean(hits: List[List[bool]]) -> float:
        return sum(sum(h) for h in hits) / sum(len(h) for h in hits)

    plain = next((r for r in readers if r != HASHED_ENCODER and not r.endswith(DIALECT_READER_SUFFIX)), None)
    dialect = next((r for r in readers if r.endswith(DIALECT_READER_SUFFIX)), None)
    digest = hashlib.sha256(open(os.path.join(args.data_dir, CORPUS), "rb").read()).hexdigest()[:16]
    lines = [
        "# Neural network on ArBanking77: Arabic this project did not write", "",
        "> Generated by `python scripts/arabic_banking_check.py` from a live run. The messages are banking questions people",
        "> translated from English into Arabic, and the labels are question types, not decisions a team made: this measures",
        "> reading, not how CDM would do for a real team. **There is no Emirati in this data**; Saudi is the nearest dialect.", "",
        f"- Date: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %z')}; commit {commit()}; {platform.platform()}; "
        f"Python {platform.python_version()}. Run time: {seconds:.0f} s.",
        f"- Data: [ArBanking77](https://github.com/SinaLab/ArBanking77) (Jarrar et al., 2023, CC BY-SA 4.0), version "
        f"`{VERSION[:8]}`, corpus SHA-256 `{digest}...`.",
        f"- Text encoder: {plain or 'none'}.",
        f"- {args.draws} random draws of {TYPES} of the 77 question types; in each, {args.train_per_type} training messages per type "
        f"({args.train_per_type * TYPES} cases) and up to {args.test_per_type} test messages per type in each variety. Choosing at "
        f"random is right {1 / TYPES:.1%} of the time.", "",
        "## How often the network picks the right question type", "",
        "Mean over the draws (lowest-highest draw).", "",
        "| Trained on | Tested on | " + " | ".join(short(r) for r in readers) + " | messages |",
        "|---|---|" + "---:|" * (len(readers) + 1),
    ]
    pairs = [(how, variety) for how in TRAINED_ON for variety in TESTS]
    for how, variety in pairs:
        cells = []
        for r in readers:
            hits = right[(how, variety, r)]
            each = [sum(h) / len(h) for h in hits]
            cells.append(f"{pct(mean(hits))} ({pct(min(each))}-{pct(max(each))})")
        n = sum(len(h) for h in right[(how, variety, readers[0])])
        lines.append(f"| {how} | {variety} | " + " | ".join(cells) + f" | {n} |")
    if plain and dialect:
        lines += ["", "## What the dialect reader adds to the encoder alone", "",
                  "The dialect reader puts the Emirati and Gulf words it knows in formal Arabic and adds the message's own words. "
                  "The range is 95%, from resampling the test messages; a range that includes 0 shows no clear difference. "
                  "**messages changed**: share of the variety's test messages with a word the reader replaces.", "",
                  "| Trained on | Tested on | difference in points | 95% range | messages changed |", "|---|---|---:|---:|---:|"]
        for how, variety in pairs:
            d, low, high = difference(right[(how, variety, plain)], right[(how, variety, dialect)])
            lines.append(f"| {how} | {variety} | {d * 100:+.1f} | {low * 100:+.1f} to {high * 100:+.1f} | {pct(changed[variety])} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", default=os.path.join(REPO, "real_data_cache", "arbanking77"))
    parser.add_argument("--download", action="store_true", help="fetch the pinned data files that are missing")
    parser.add_argument("--no-encoder", action="store_true", help="hashed words only, no text encoder")
    parser.add_argument("--draws", type=int, default=5)
    parser.add_argument("--train-per-type", type=int, default=TRAIN_PER_TYPE)
    parser.add_argument("--test-per-type", type=int, default=TEST_PER_TYPE)
    parser.add_argument("--out", help="write the Markdown report here (default: print it)")
    args = parser.parse_args()

    for name in (CORPUS, INTENTS, *TESTS.values()):
        path = os.path.join(args.data_dir, name)
        if not os.path.exists(path):
            if not args.download:
                sys.exit(f"{path} is missing; pass --download to fetch it.")
            os.makedirs(args.data_dir, exist_ok=True)
            urllib.request.urlretrieve(URL.format(VERSION, name), path)

    started = time.time()
    training, tests = load(args.data_dir)
    changed = {v: float(np.mean([emirati_to_formal(m) != m for ms in by_type.values() for m in ms]))
               for v, by_type in tests.items()}
    readers: Dict[str, Callable[[str], List[float]]] = {HASHED_ENCODER: hashed_words}
    name, embed = load_encoder(args)
    if embed is not None:
        readers[name] = embed
        readers[name + DIALECT_READER_SUFFIX] = dialect_reader(embed)
    right = run(training, tests, readers, args.draws, args.train_per_type, args.test_per_type)
    text = report(right, list(readers), changed, args, time.time() - started)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        log(f"Wrote {args.out}")
    else:
        sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
