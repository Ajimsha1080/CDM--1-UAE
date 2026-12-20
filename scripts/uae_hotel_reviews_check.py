"""Does CDM's network tell an unhappy customer from a happy one, on real Arabic reviews of UAE hotels?

HARD (Elnagar et al., 2018, University of Sharjah) holds reviews customers wrote on Booking.com in 2016, in formal
Arabic and in dialects. Those of hotels whose name gives a place in the UAE are used as a small team's cases: a customer
who gave 1 or 2 stars needs a follow-up, one who gave 4 or 5 does not (the data holds no 3). The network learns from 100
or 200 reviews and is tested on reviews of other hotels, and on reviews from any country with clear Gulf words.

The label is the customer's own rating, not a decision a team made. Booking.com's word for the rating, which opens many
reviews, is taken out. The data names no licence: it is for testing only and is not part of this repository.

    python scripts/uae_hotel_reviews_check.py --download --out docs/UAE_HOTEL_REVIEWS_CHECK.md
"""

import argparse
import csv
import hashlib
import io
import os
import platform
import random
import re
import sys
import time
import urllib.request
import zipfile
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Tuple

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, REPO)
sys.path.insert(1, os.path.join(REPO, "scripts"))

import numpy as np  # noqa: E402

from arabic_learning_check import commit, load_encoder, log, pct, short  # noqa: E402
from cdm.language import fold_text, words  # noqa: E402
from cdm.learning.general_scorer import (  # noqa: E402
    DIALECT_READER_SUFFIX, HASHED_ENCODER, dialect_reader, hashed_words, train,
)
from uae_court_cases_check import as_cases, measure  # noqa: E402

URL = "https://raw.githubusercontent.com/elnagara/HARD-Arabic-Dataset/master/data/balanced-reviews.zip"
UAE = re.compile("دبي|ابوظبي|ابو ظبي|الشارقه|عجمان|الفجيره|راس الخيمه|ام القيوين|العين|مول الامارات")
GULF = {"وايد", "مب", "هب"}  # words of Emirati and its neighbours, in no other dialect and not formal Arabic
ACTIONS = ["follow_up", "no_follow_up"]
SIZES = (100, 200)
DRAWS, TEST = 5, 300


def load(path: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], int]:
    """(reviews of UAE hotels, reviews with clear Gulf words, openings taken out)."""
    with zipfile.ZipFile(path) as z:
        table = csv.reader(io.StringIO(z.read("balanced-reviews.txt").decode("utf-16")), delimiter="\t", quoting=csv.QUOTE_NONE)
        head = next(table)
        at = {name: head.index(name) for name in ("Hotel name", "rating", "review")}
        raw = [(r[at["Hotel name"]], int(r[at["rating"]]), r[at["review"]]) for r in table if len(r) == len(head)]
    # The site's word for a score ('ضعيف. ', 'جيد جداً. ') opens hundreds of reviews; a customer's own title does not
    openings = Counter(fold_text(text.split(". ", 1)[0]) for _, _, text in raw)
    uae, gulf, seen, cut = [], [], set(), 0
    for hotel, rating, text in raw:
        first, _, rest = text.partition(". ")
        if openings[fold_text(first)] >= 100:
            text, cut = rest, cut + 1
        key = fold_text(text)
        if len(words(text)) < 4 or key in seen:
            continue
        seen.add(key)
        row = {"hotel": hotel, "text": text.strip(), "label": ACTIONS[0] if rating <= 2 else ACTIONS[1]}
        if GULF & set(words(text)):
            gulf.append(row)  # kept for the test only
        elif UAE.search(fold_text(hotel)):
            uae.append(row)
    return uae, gulf, cut


def even(rows: List[Dict[str, Any]], n: int, rng: random.Random) -> List[Dict[str, Any]]:
    """n reviews, half of each kind."""
    out = [r for a in ACTIONS for r in rng.sample([r for r in rows if r["label"] == a], n // 2)]
    rng.shuffle(out)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", default=os.path.join(REPO, "real_data_cache", "hard_reviews"))
    parser.add_argument("--download", action="store_true", help="fetch the data if it is missing")
    parser.add_argument("--no-encoder", action="store_true", help="hashed words only, no text encoder")
    parser.add_argument("--out", help="write the Markdown report here (default: print it)")
    args = parser.parse_args()
    path = os.path.join(args.data_dir, "balanced-reviews.zip")
    if not os.path.exists(path):
        if not args.download:
            sys.exit(f"{path} is missing; pass --download to fetch it.")
        os.makedirs(args.data_dir, exist_ok=True)
        urllib.request.urlretrieve(URL, path)

    started = time.time()
    uae, gulf, cut = load(path)
    hotels = sorted({r["hotel"] for r in uae})
    log(f"{len(uae)} reviews of {len(hotels)} UAE hotels, {len(gulf)} with Gulf words; {cut} openings taken out")
    readers: Dict[str, Any] = {HASHED_ENCODER: hashed_words}
    name, embed = load_encoder(args)
    if embed is not None:
        readers[name] = embed
        readers[name + DIALECT_READER_SUFFIX] = dialect_reader(embed)

    scores: Dict[Tuple[str, int, str], List[float]] = {}
    for seed in range(DRAWS):
        rng = random.Random(seed)
        held = set(rng.sample(hotels, len(hotels) // 3))
        pool = even([r for r in uae if r["hotel"] not in held], max(SIZES), rng)
        tests = {"UAE hotels": even([r for r in uae if r["hotel"] in held], TEST, rng), "Gulf words": gulf}
        for size in SIZES:
            for reader, encode in readers.items():
                scorer, _ = train(as_cases(pool[:size], "label", ACTIONS), encode, reader, seed=seed)
                for test, rows in tests.items():
                    chosen = []
                    for r in rows:
                        s = scorer.score(r["text"], {"facts": {}}, {}, ACTIONS)
                        chosen.append(max(s, key=s.get))
                    scores.setdefault((test, size, reader), []).append(measure(chosen, [r["label"] for r in rows])[1])
        log(f"  draw {seed + 1} of {DRAWS} done")

    with open(path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()[:16]
    unhappy = sum(r["label"] == ACTIONS[0] for r in gulf)
    lines = [
        "# Real Arabic reviews of UAE hotels: does the network spot the unhappy customer?", "",
        "> Generated by `python scripts/uae_hotel_reviews_check.py` from a live run. **The messages are real**: customers wrote",
        "> them on Booking.com in 2016. The label is the customer's own rating, not a decision a team made: this shows how the",
        "> network reads real customers, not how it would do on a business's own decisions.", "",
        f"- Date: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %z')}; commit {commit()}; {platform.platform()}; "
        f"Python {platform.python_version()}. Run time: {time.time() - started:.0f} s. No LLM is used.",
        "- Data: [HARD](https://github.com/elnagara/HARD-Arabic-Dataset) (Elnagar et al., 2018), balanced reviews, SHA-256 "
        f"`{digest}...`. No licence is stated: used for testing only.",
        f"- {len(uae):,} reviews of {len(hotels)} hotels whose name gives a place in the UAE, and {len(gulf)} reviews from any country "
        f"with clear Gulf words ({', '.join(sorted(GULF))}; {unhappy} unhappy), which the network never learns from. The customers' "
        "nationality is not known, so these are not proven to be Emirati.",
        f"- {DRAWS} random draws. Each learns from 100 or 200 reviews, half unhappy, and is tested on {TEST} reviews of UAE hotels it "
        "never saw, half unhappy, and on all the reviews with Gulf words.", "",
        "Share right, averaged over unhappy and happy customers, so guessing scores 50%; in brackets the lowest and highest draw.", "",
        "| Tested on | Learned from | " + " | ".join(short(r) for r in readers) + " |", "|---|---:|" + "---:|" * len(readers),
    ]
    for test in ("UAE hotels", "Gulf words"):
        for size in SIZES:
            cells = [f"{pct(float(np.mean(v)))} ({pct(min(v))}-{pct(max(v))})" for v in (scores[(test, size, r)] for r in readers)]
            lines.append(f"| {test} | {size} | " + " | ".join(cells) + " |")
    text = "\n".join(lines) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        log(f"Wrote {args.out}")
    else:
        sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
