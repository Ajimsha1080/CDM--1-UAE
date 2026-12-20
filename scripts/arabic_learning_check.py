"""How well a workflow's neural network and world model learn from Arabic cases: formal UAE Arabic and Emirati.

No LLM is used. Every case has no facts and no records, so the only thing that tells the cases apart is the Arabic
message: this measures whether the network and the world model can read it, with hashed words (no text encoder) and
with the text encoder the Docker image ships (multilingual MiniLM, pinned).

The cases are refund_request cases, written for this check: 3 situations (the item is faulty and the customer wants
the money back -> issue_refund; the item is fine and the customer changed their mind -> decline_refund; the request is
unclear or has no details -> request_info), each in 8 phrasings, in two registers: the formal Arabic of UAE government
and business letters, and everyday Emirati. Each phrasing is filled with 5 items, so 120 cases per register.

- network: the decision is the situation's action, every time. Test phrasings are never seen in training, so a
  network that only memorised the training sentences does not pass.
- world model: a person chose the situation's action 60% of the time and another action otherwise; the case was then
  resolved with chance 85% when the action fit the situation and 20% when it did not. A model that reads the message
  can tell which; one that does not can only give the average for each action.

Splits: formal -> formal and Emirati -> Emirati (phrasings 1-6 train, 7-8 test); formal -> Emirati (all formal train,
all Emirati test: does what is learned from formal letters carry to dialect?); and both registers together.

The messages, situations and outcome rule are made up for this check, not real customers, and the Emirati phrasings
are not yet checked by a native speaker: it shows whether the models can learn from Arabic at all, not how they will
do on your cases.

    python scripts/arabic_learning_check.py --out docs/ARABIC_LEARNING_CHECK.md
"""

import argparse
import functools
import os
import platform
import random
import subprocess
import sys
import time
from datetime import datetime
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from cdm.learning.general_scorer import (  # noqa: E402
    DIALECT_READER_SUFFIX, HASHED_ENCODER, dialect_reader, hashed_words, train,
)
from cdm.workflows.packs import load_pack  # noqa: E402
from cdm.world_model.workflow_model import WorkflowWorldModel  # noqa: E402

PACK = os.path.join(os.path.dirname(__file__), "..", "cdm", "workflows", "examples", "refund_request.json")
DEFAULT_ENCODER = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEFAULT_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
REFUND, DECLINE, INFO = "issue_refund", "decline_refund", "request_info"
ACTIONS = [REFUND, DECLINE, INFO]
SEEDS = (0, 1, 2)
TRAIN_PHRASINGS = 6  # world model: phrasings 1-6 train, 7-8 test, in the within-register splits
FOLDS = [(1, 2), (3, 4), (5, 6), (7, 8)]  # network: each pair of phrasings is the test set once, the rest train
CHOSE_FITTING = 0.6  # world model: share of cases where the person chose the situation's action
RESOLVED_IF_FITS, RESOLVED_IF_NOT = 0.85, 0.20

FORMAL_ITEMS = ["الجهاز", "الهاتف", "الحاسوب المحمول", "الخلاط", "المكيف"]
EMIRATI_ITEMS = ["الجهاز", "التلفون", "اللابتوب", "الخلاط", "المكيف"]

# The formal Arabic of UAE government and business letters
FORMAL = {
    REFUND: [
        "السادة خدمة العملاء المحترمين، تحية طيبة وبعد، أفيدكم بأن {item} وصل تالفاً، وعليه أطلب استرداد كامل المبلغ المدفوع. مرفق صورة الفاتورة.",
        "إشارة إلى الطلب المذكور، نحيطكم علماً بأن {item} لا يعمل منذ استلامه، ونطالب برد المبلغ، ومرفق صور توضح العطل.",
        "يرجى التكرم بإعادة المبلغ، حيث إن {item} المستلم معيب، وقد أرفقنا إيصال الشراء.",
        "نفيدكم بأن {item} وصل مكسوراً، ونرجو استرداد قيمته وفقاً لسياسة الإرجاع، ومرفق طيه ما يثبت ذلك.",
        "تحية طيبة، تبين لنا بعد الاستلام أن {item} به خلل مصنعي واضح، لذا نطلب استرجاع المبلغ كاملاً، ومرفق تقرير الفحص.",
        "بالإشارة إلى الشكوى المقدمة، نؤكد أن {item} تعرض للتلف أثناء الشحن، ونطالب بإعادة المبلغ، مع إرفاق صور الطرد.",
        "أرجو التكرم باسترداد ثمن {item} نظراً لوصوله بحالة غير صالحة للاستخدام، وقد أرفقت الفاتورة الضريبية.",
        "عطفاً على مراسلتنا، فإن {item} توقف عن العمل في اليوم الأول، وعليه نطلب رد المبلغ المدفوع، والإثبات مرفق.",
    ],
    DECLINE: [
        "تحية طيبة وبعد، أفيدكم بأن {item} سليم ويعمل بشكل جيد، غير أنني عدلت عن الشراء وأرغب في استرداد المبلغ.",
        "نود إحاطتكم علماً بأن {item} مطابق للمواصفات ولا يوجد به أي عيب، إلا أننا لم نعد بحاجة إليه ونطلب إعادة المبلغ.",
        "يرجى استرداد قيمة {item}، علماً بأنه يعمل بصورة طبيعية، وذلك لوجود عرض بسعر أقل لدى جهة أخرى.",
        "أفيدكم بأنني استخدمت {item} لمدة ستة أشهر دون أي مشكلة، وأرغب الآن في استرجاع المبلغ.",
        "بالإشارة إلى عملية الشراء، فإن {item} بحالة ممتازة، ولكن تغيرت احتياجاتنا، لذا نطلب رد المبلغ.",
        "نحيطكم علماً بأن {item} وصل بحالة جيدة، إلا أن لونه لم يعجبنا، ونرجو إعادة المبلغ.",
        "أرجو التكرم بإلغاء الشراء واسترداد ثمن {item}، مع العلم بأنه لم يُستخدم ولا يوجد به خلل، فقد قررت عدم الاحتفاظ به.",
        "تحية طيبة، {item} يؤدي وظيفته على أكمل وجه، لكنني اشتريت غيره، وعليه أطلب استرجاع قيمته.",
    ],
    INFO: [
        "تحية طيبة وبعد، نود الاستفسار عن الإجراءات المتبعة في حال وجود ملاحظات على {item}.",
        "يرجى إفادتنا بإمكانية النظر في طلبنا بشأن {item}، علماً بأننا سنوافيكم بالتفاصيل لاحقاً.",
        "نحيطكم علماً بأن لدينا ملاحظات على {item}، ونرجو التواصل معنا لاستكمال البيانات اللازمة.",
        "أفيدكم بوجود مشكلة في {item}، ولا تتوفر لدي حالياً الفاتورة أو أي صور.",
        "بالإشارة إلى الطلب السابق، لم يتضح لنا بعد ما إذا كان {item} يحتاج إلى إصلاح أو استبدال، ونرجو توجيهنا.",
        "نرجو التكرم بتزويدنا بنموذج المطالبة الخاص ب{item}، إذ لم نحدد بعد طبيعة الطلب.",
        "يرجى العلم بأن {item} قد يكون به خلل، ولم نتمكن من التحقق من ذلك حتى الآن.",
        "تحية طيبة، أود الاستفسار عن حالة طلبي المتعلق ب{item}، حيث لم أحتفظ برقم الطلب.",
    ],
}

# Everyday Emirati
EMIRATI = {
    REFUND: [
        "{item} ياني خربان، أبا فلوسي ترد. صورته وبرسلها لكم.",
        "السلام عليكم، {item} مب شغال من أول يوم، رجعوا لي البيزات. الفاتورة عندي.",
        "شو هالشي؟ {item} واصل مكسور! أبا ريوع المبلغ، والصور مرفقة.",
        "{item} عطلان وايد وما يشتغل، أبغي فلوسي لو سمحتوا. صورت فيديو.",
        "يا جماعة {item} وصلني متكسر، ردوا لي المبلغ. عندي الإيصال.",
        "{item} خربان من الكرتون، ما أبا بدال، أبا فلوسي. أرسلت لكم صور.",
        "عقب ما فتحت الكرتون لقيت {item} مكسور، أبا ريوع الفلوس كاملة. الصور عندي.",
        "{item} يطفي بروحه وما يشتغل، رجعوا لي بيزاتي. الفاتورة مرفقة.",
    ],
    DECLINE: [
        "{item} زين وما فيه شي، بس غيرت رايي وأبا فلوسي.",
        "مب محتاج {item} خلاص، هو شغال زين، ردوا لي البيزات.",
        "لقيت {item} أرخص في محل ثاني، أبا ريوع المبلغ. هو ما فيه أي مشكلة.",
        "استخدمت {item} ست شهور وما عليه كلام، بس الحين أبا أرجعه وآخذ فلوسي.",
        "{item} تمام والله، بس ما عيبني لونه، أبا فلوسي ترد.",
        "خلاص ما أبا {item}، ما فتحته حتى، هو سليم. رجعوا المبلغ.",
        "{item} يشتغل عدل ومب خربان، بس اشتريت غيره، أبا البيزات.",
        "ربيعي عطاني واحد، فما أحتاج {item}. هو زين، ردوا لي فلوسي.",
    ],
    INFO: [
        "شو الإجراءات لو عندي ملاحظات على {item}؟",
        "{item} فيه شي مب طبيعي بس مب متأكد شو، شو أسوي؟",
        "أبا أكلمكم عن {item}، بس الفاتورة مب عندي الحين ولا صورت شي.",
        "مب متأكد إذا {item} يباله تصليح ولا بدال، شو تنصحوني؟",
        "ممكن ترسلون لي الفورم حق {item}؟ بعدني ما قررت شو أبا.",
        "{item} يمكن فيه خلل، ما تأكدت لين الحين.",
        "شو صار على طلبي حق {item}؟ رقم الطلب ضاع مني.",
        "عندي سالفة بخصوص {item}، بكلمكم بعدين بالتفاصيل.",
    ],
}
REGISTERS = {"formal UAE": (FORMAL, FORMAL_ITEMS), "Emirati": (EMIRATI, EMIRATI_ITEMS)}


def messages(register: str) -> List[Dict[str, Any]]:
    """Every case of a register: its text, its situation's action and its phrasing number (1-8)."""
    phrasings, items = REGISTERS[register]
    out = []
    for action in ACTIONS:
        for n, template in enumerate(phrasings[action], start=1):
            for item in items:
                out.append({"text": template.format(item=item), "fits": action, "phrasing": n, "register": register})
    return out


def as_cases(rows: Sequence[Dict[str, Any]], decide: Callable[[Dict[str, Any]], str],
             outcome: Optional[Callable[[Dict[str, Any], str], Dict[str, Any]]] = None) -> List[Any]:
    """Decided cases in the shape the network and world model read; no facts and no records, so only the text helps."""
    cases = []
    for i, r in enumerate(rows):
        action = decide(r)
        cases.append(SimpleNamespace(
            text=r["text"], status="decided", human_action=action, proposed_action=None, decided_at=float(i + 1),
            details={"actions": list(ACTIONS), "records": {}}, assessment={"facts": {}}, reviewed_facts=None,
            outcome=outcome(r, action) if outcome else None, row=r,
        ))
    return cases


def splits() -> List[Tuple[str, List[Dict[str, Any]], List[Dict[str, Any]]]]:
    formal, emirati = messages("formal UAE"), messages("Emirati")

    def by_phrasing(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        return ([r for r in rows if r["phrasing"] <= TRAIN_PHRASINGS], [r for r in rows if r["phrasing"] > TRAIN_PHRASINGS])

    f_train, f_test = by_phrasing(formal)
    e_train, e_test = by_phrasing(emirati)
    return [
        ("formal UAE -> formal UAE", f_train, f_test),
        ("Emirati -> Emirati", e_train, e_test),
        ("formal UAE -> Emirati", formal, emirati),
        ("both -> both", f_train + e_train, f_test + e_test),
    ]


def shuffled(rows: Sequence[Dict[str, Any]], seed: int) -> List[Dict[str, Any]]:
    rows = list(rows)
    random.Random(seed).shuffle(rows)  # the network holds out its most recent cases: mix the situations in time
    return rows


def network_splits() -> List[Tuple[str, List[Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]]]]:
    """Each split as (train, test) rounds. Within a register, every phrasing is tested once, by a network that never
    saw it: 24 distinct test sentences per register, not 6."""
    formal, emirati = messages("formal UAE"), messages("Emirati")

    def rounds(*groups: List[Dict[str, Any]]) -> List[Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]]:
        rows = [r for g in groups for r in g]
        return [([r for r in rows if r["phrasing"] not in f], [r for r in rows if r["phrasing"] in f]) for f in FOLDS]

    return [
        ("formal UAE -> formal UAE", rounds(formal)),
        ("Emirati -> Emirati", rounds(emirati)),
        ("formal UAE -> Emirati", [(formal, emirati)]),
        ("both -> both", rounds(formal, emirati)),
    ]


def run_network(encoders: Dict[str, Callable[[str], List[float]]]) -> List[Dict[str, Any]]:
    results = []
    for name, rounds in network_splits():
        for enc_name, encode in encoders.items():
            right, by_register, common_hits, tested = [], {}, 0, 0
            for seed in SEEDS:
                hits = 0
                for train_rows, test_rows in rounds:
                    cases = as_cases(shuffled(train_rows, seed), lambda r: r["fits"])
                    scorer, _ = train(cases, encode, enc_name, seed=seed)
                    for r in test_rows:
                        scores = scorer.score(r["text"], {"facts": {}}, {}, list(ACTIONS))
                        ok = max(scores, key=scores.get) == r["fits"]
                        hits += ok
                        by_register.setdefault(r["register"], []).append(ok)
                    if seed == SEEDS[0]:
                        counts = {a: sum(r["fits"] == a for r in train_rows) for a in ACTIONS}
                        common = max(sorted(counts), key=counts.get)
                        common_hits += sum(r["fits"] == common for r in test_rows)
                        tested += len(test_rows)
                right.append(hits / tested)
            results.append({
                "split": name, "encoder": enc_name, "train": len(rounds[0][0]), "test": tested,
                "accuracy": sum(right) / len(right), "low": min(right), "high": max(right),
                "most_common": common_hits / tested,
                "by_register": {k: sum(v) / len(v) for k, v in by_register.items()},
            })
            log(f"  network {name} [{short(enc_name)}]: {results[-1]['accuracy']:.0%}")
    return results


def world_decide(seed: int) -> Tuple[Callable, Callable]:
    rng = random.Random(seed)

    def decide(r: Dict[str, Any]) -> str:
        if rng.random() < CHOSE_FITTING:
            return r["fits"]
        return rng.choice([a for a in ACTIONS if a != r["fits"]])

    def outcome(r: Dict[str, Any], action: str) -> Dict[str, Any]:
        return {"resolved": rng.random() < (RESOLVED_IF_FITS if action == r["fits"] else RESOLVED_IF_NOT)}

    return decide, outcome


def run_world_model(embedders: Dict[str, Optional[Callable[[str], List[float]]]]) -> List[Dict[str, Any]]:
    pack = load_pack(PACK)
    results = []
    for name, train_rows, test_rows in splits():
        decide, outcome = world_decide(seed=7)
        train_cases = as_cases(shuffled(train_rows, 0), decide, outcome)
        test_cases = as_cases(test_rows, decide, outcome)
        averages: Dict[str, float] = {}
        for a in ACTIONS:
            seen = [c.outcome["resolved"] for c in train_cases if c.human_action == a]
            averages[a] = sum(seen) / len(seen)
        for enc_name, embed in embedders.items():
            model = WorkflowWorldModel(pack, train_cases, embed=embed, encoder=enc_name if embed else None)
            report = model.report()["outcomes"]["resolved"]
            model_brier, avg_brier, unfamiliar = [], [], 0
            for c in test_cases:
                actual = float(c.outcome["resolved"])
                imagined = model.imagine({}, {}, c.text) or {"actions": {}}
                p = imagined["actions"].get(c.human_action, {}).get("resolved", {}).get("probability", averages[c.human_action])
                model_brier.append((p - actual) ** 2)
                avg_brier.append((averages[c.human_action] - actual) ** 2)
                unfamiliar += model.familiarity({}, {}, c.text)["unfamiliar"]
            results.append({
                "split": name, "encoder": enc_name, "reads_text": model.reads_text is not None,
                "used": report.get("case_model") if report.get("used") == "this_case" else "action average",
                "own_check": report, "test": len(test_cases),
                "test_brier": sum(model_brier) / len(model_brier), "average_brier": sum(avg_brier) / len(avg_brier),
                "unfamiliar": unfamiliar / len(test_cases),
            })
            log(f"  world model {name} [{short(enc_name)}]: uses {results[-1]['used']}")
    return results


def short(name: str) -> str:
    if name == HASHED_ENCODER:
        return "hashed words"
    base = name.split("/")[-1].split("@")[0]
    return f"dialect reader ({base})" if name.endswith(DIALECT_READER_SUFFIX) else base


def log(*parts: Any) -> None:
    print(*parts, file=sys.stderr, flush=True)


def load_encoder(args: argparse.Namespace) -> Tuple[Optional[str], Optional[Callable[[str], List[float]]]]:
    if args.no_encoder:
        return None, None
    os.environ.setdefault("CDM_TEXT_ENCODER", DEFAULT_ENCODER)
    if os.environ["CDM_TEXT_ENCODER"] == DEFAULT_ENCODER:
        os.environ.setdefault("CDM_TEXT_ENCODER_REVISION", DEFAULT_REVISION)
    from cdm.memory.embedder import SemanticMemoryEmbedder
    from cdm.memory.text_encoder import encoder_name, load_text_encoder

    loaded = load_text_encoder()
    if not loaded:
        sys.exit(f"The text encoder {os.environ['CDM_TEXT_ENCODER']} could not load (set CDM_TEXT_ENCODER_DOWNLOAD=1 "
                 "to download it, or pass --no-encoder).")
    embedder = SemanticMemoryEmbedder(language_encoder=loaded[0], tokenizer=loaded[1])
    embed = functools.lru_cache(maxsize=None)(lambda text: tuple(embedder.embed(text)))
    return encoder_name(), lambda text: list(embed(text))  # each message is encoded once, however many trainings


def commit() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, check=True).stdout.strip()
        return f"`{sha}`" + (" (with uncommitted changes)" if dirty else "")
    except Exception:
        return "unknown"


def pct(x: float) -> str:
    return f"{x:.0%}"


def report(network: List[Dict[str, Any]], world: List[Dict[str, Any]], enc: Optional[str], seconds: float) -> str:
    lines = [
        "# Neural network and world model on Arabic cases",
        "",
        "> Generated by `python scripts/arabic_learning_check.py` from a live run. The messages, the situations, the",
        "> decisions and the outcome rule were written for this check (not real customers), so these numbers show whether",
        "> the models can learn from Arabic text at all, not how they will do on your cases.",
        "",
        f"- Date: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %z')}; commit {commit()}; "
        f"{platform.platform()}; Python {platform.python_version()}. Run time: {seconds:.0f} s.",
        f"- Text encoder: {enc or 'none (hashed words only)'}.",
        "- Cases: refund_request, 3 situations x 8 phrasings x 5 items = 120 per register (formal UAE, Emirati). No facts"
        " and no records: only the Arabic message tells the cases apart. No LLM is used.",
        "- Network, within a register: four rounds, each testing 2 of the 8 phrasings on a network trained on the other"
        " 6, so every phrasing is tested once and never seen in its training: 24 distinct test sentences per register"
        " (each with 5 items). One sentence read wrong moves a score by about 4 points.",
        "- World model, within a register: phrasings 1-6 train and 7-8 test.",
        "- **dialect reader**: the network's optional reader (`CDM_NETWORK_DIALECT_READING`): the encoder reads the"
        " message with its Emirati words put in formal Arabic, next to the message's own words. Its word list comes"
        " from CDM's list of Emirati words (`cdm/language.py`), not from these messages, but both were written in the"
        " same project, so a gain here still needs confirming on real Emirati cases.",
        "",
        "> [!WARNING]",
        "> The Emirati phrasings are drafts not yet checked by a native Emirati speaker.",
        "",
        "## Neural network: does its top action match the decision?",
        "",
        f"The decision is the situation's action every time. Mean over training seeds {', '.join(map(str, SEEDS))} "
        "(lowest-highest). **most common**: always proposing the training set's most common decision.",
        "",
        "| Train -> test | Reader | trained on | tested on | network | lowest-highest | most common |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in network:
        lines.append(f"| {r['split']} | {short(r['encoder'])} | {r['train']} | {r['test']} | {pct(r['accuracy'])} | "
                     f"{pct(r['low'])}-{pct(r['high'])} | {pct(r['most_common'])} |")
    both = [r for r in network if r["split"] == "both -> both"]
    if both:
        lines += ["", "Trained on both registers, by register of the test case (all seeds together):", "",
                  "| Reader | formal UAE | Emirati |", "|---|---:|---:|"]
        for r in both:
            lines.append(f"| {short(r['encoder'])} | {pct(r['by_register'].get('formal UAE', 0))} | "
                         f"{pct(r['by_register'].get('Emirati', 0))} |")
    lines += [
        "",
        "## World model: does reading the message predict whether the case is resolved?",
        "",
        f"A person chose the situation's action {CHOSE_FITTING:.0%} of the time, another action otherwise; the case was "
        f"resolved with chance {RESOLVED_IF_FITS:.0%} when the action fit the situation and {RESOLVED_IF_NOT:.0%} when it "
        "did not. Only the message says which situation it is. **used**: what the world model chose to show, by its own "
        "held-out check (a case model only when it beats the per-action average in 99% of resamples). **test error**: "
        "Brier score on the test cases (lower is better) of what it shows, next to the per-action average's. "
        "**unfamiliar**: share of test cases it flags as unlike past cases.",
        "",
        "| Train -> test | Reader | reads the text | used | own check: model / average error, win share | "
        "test error: shown / average | unfamiliar |",
        "|---|---|---|---|---|---:|---:|",
    ]
    for r in world:
        own = r["own_check"]
        check = (f"{own['model_error']:.3f} / {own['average_error']:.3f}, {own['win_share']:.0%}"
                 if "model_error" in own else own.get("reason", "-"))
        reader = short(r["encoder"]) if r["encoder"] != HASHED_ENCODER else "no encoder"
        lines.append(f"| {r['split']} | {reader} | {'yes' if r['reads_text'] else 'no'} | {r['used']} | "
                     f"{check} | {r['test_brier']:.3f} / {r['average_brier']:.3f} | {pct(r['unfamiliar'])} |")
    lines += [
        "",
        "Without a text encoder the world model reads facts and records only, so with neither it can only give the"
        " per-action average: that row is the floor the encoder has to beat. Its only varying input is then the action,"
        " so it says so and shows the average, and it never finds a case unfamiliar.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", help="write the Markdown report here (default: print it)")
    parser.add_argument("--no-encoder", action="store_true", help="hashed words only, no text encoder")
    args = parser.parse_args()

    started = time.time()
    enc_name, embed = load_encoder(args)
    encoders: Dict[str, Callable[[str], List[float]]] = {HASHED_ENCODER: hashed_words}
    embedders: Dict[str, Optional[Callable[[str], List[float]]]] = {HASHED_ENCODER: None}
    if embed is not None:
        encoders[enc_name] = embed
        encoders[enc_name + DIALECT_READER_SUFFIX] = dialect_reader(embed)
        embedders[enc_name] = embed
    log("Neural network...")
    network = run_network(encoders)
    log("World model...")
    world = run_world_model(embedders)
    text = report(network, world, enc_name, time.time() - started)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        log(f"Wrote {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
