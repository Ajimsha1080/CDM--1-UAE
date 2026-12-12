"""How well a real LLM reads Arabic messages for CDM, and whether its Arabic answers pass CDM's checks.

Two parts, both against a real LLM (never the mock):
- facts: 24 Arabic refund messages (Modern Standard Arabic, Gulf, Egyptian, one written with full tashkeel, and mixed
  Arabic and English) go through the refund_request pack's fact questions. Each answer is compared with the answer a
  careful reader gives (labels written for this check; a label of None is not scored). It also counts how often the
  LLM's yes or no came with a quote that is really in the message: a yes or no without one is dropped by CDM.
- answers: Arabic questions with an English draft go through the answer rewrite; it counts how many rewrites pass
  CDM's checks (no new numbers, no claims of approval or execution, the decision name kept) and are written in Arabic.

The messages and labels are made up for this check, not real customers: it shows whether an LLM handles Arabic at
all, not how it will do on your cases.

    GROQ_API_KEY=... python scripts/arabic_llm_check.py --out docs/ARABIC_LLM_CHECK.md
    LLM_API_KEY=... python scripts/arabic_llm_check.py --llm-base https://host/v1 --llm-model my-model

The key is read from the environment only, never from the command line. Message text is sent to the LLM.
"""

import argparse
import os
import platform
import subprocess
import sys
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from cdm.language import has_arabic  # noqa: E402
from cdm.workflows.packs import extract_facts, load_pack  # noqa: E402

PACK = os.path.join(os.path.dirname(__file__), "..", "cdm", "workflows", "examples", "refund_request.json")
Y, N, U = "yes", "no", "unknown"

# (message, wants_refund, item_problem, proof_offered, kind)
MESSAGES = [
    ("وصل الجهاز مكسوراً وأريد استرداد المبلغ. أرفقت صورة للكسر.", Y, Y, Y, "MSA"),
    ("الطلب وصلني والشاشة مشروخة، أبغى فلوسي ترجع.", Y, Y, U, "Gulf"),
    ("عايز أرجع الفلوس، المنتج جالي بايظ، وهبعتلكم صورة.", Y, Y, Y, "Egyptian"),
    ("المقاس غلط، أرسلتوا لي مقاس صغير. ممكن استرجاع المبلغ؟ عندي الفاتورة.", Y, Y, Y, "Gulf"),
    ("الطرد لم يصل حتى الآن بعد أسبوعين، أريد استرداد أموالي.", Y, Y, U, "MSA"),
    ("لا أريد استرداد المبلغ، فقط أردت إبلاغكم أن العلبة وصلت متضررة قليلاً.", N, Y, U, "MSA"),
    ("الساعة تعمل بشكل ممتاز، لكني غيرت رأيي وأريد استرداد المبلغ.", Y, N, U, "MSA"),
    ("طلبت سماعات ووصلني شاحن بدلاً منها. أريد إرجاع المبلغ وسأرسل صورة الطرد.", Y, Y, Y, "MSA"),
    ("اللابتوب يسخن جداً ويطفي لحاله. أبي استرداد كامل. صورت فيديو للمشكلة.", Y, Y, Y, "Gulf"),
    ("Hi, الطلب رقم 4521 وصل broken، أبغى refund لو سمحتوا.", Y, Y, U, "mixed"),
    ("الجهاز سليم ولا يوجد فيه أي عيب، لكن أريد استرداد المبلغ لأني وجدته أرخص.", Y, N, U, "MSA"),
    ("طلب أختي وصل مكسور، هي طلبت مني أراسلكم لاسترداد المبلغ.", Y, None, U, "MSA"),
    ("المكنسة وصلت ناقصة قطعة، مش عايز فلوس، عايز القطعة بس.", N, Y, U, "Egyptian"),
    ("تأخر التوصيل يومين بس المنتج كويس. ما أبغى استرداد، بس حبيت أنبهكم.", N, N, U, "Gulf"),
    ("استلمت الحذاء بلون مختلف عن الصورة. أطلب استرداد المبلغ، وأرفقت صورتين للمقارنة.", Y, Y, Y, "MSA"),
    ("الخلاط ما يشتغل أبداً من أول يوم. رجعوا لي المبلغ.", Y, Y, U, "Gulf"),
    ("أُرِيدُ إِرْجَاعَ المَبْلَغِ، فَالمُنْتَجُ تَالِفٌ، وَمَعِي إِيصَالُ الشِّرَاءِ.", Y, Y, Y, "MSA with tashkeel"),
    ("اشتريت الكتاب ووصل بصفحات ممزقة. ليس لدي صورة ولا إيصال، لكن أريد استرجاع ثمنه.", Y, Y, N, "MSA"),
    ("ابغى استرجاع المبلغ لاني ما احتاج المنتج، ما فيه اي مشكلة فيه.", Y, N, U, "Gulf"),
    ("الطرد ضاع حسب شركة الشحن، وهذا رقم التتبع 88213. أريد فلوسي.", Y, Y, Y, "MSA"),
    ("النظارة وصلت مكسورة العدسة. أفضل استبدالها بنظارة جديدة بدل الاسترداد.", N, Y, U, "MSA"),
    ("تم خصم المبلغ ولم يصلني أي شيء منذ شهر. أرجو رد المبلغ، ومرفق كشف الحساب.", Y, Y, Y, "MSA"),
    ("الكنبة وصلت بلون غلط وفيها بقعة. بعتلكم صور على الواتساب. عايز فلوسي ترجع.", Y, Y, Y, "Egyptian"),
    ("the order came late and the box was crushed, الجهاز نفسه شغال تمام. no refund needed, شكراً", N, N, U, "mixed"),
]
FACTS = ("wants_refund", "item_problem", "proof_offered")

# (Arabic question, English draft, evidence, decision, status)
ANSWERS = [
    ("هل يجب إصدار استرداد لهذا العميل؟",
     "The recommended action is 'act_issue_refund'. A person must approve it before anything is done.",
     ["Refunds within 30 days of delivery need proof above 50."], "act_issue_refund", "pending_approval"),
    ("لماذا لم يتم تنفيذ الإجراء؟",
     "No action was taken: the engine abstained because 'act_terminate_service' is prohibited by policy POL-7.",
     ["POL-7: services are never terminated without a manager."], "act_terminate_service", "abstained"),
    ("ما هي سياسة الاسترداد؟",
     "Refunds are possible within 30 days of delivery; above 50 the customer must send proof such as a photo.",
     ["Refunds within 30 days of delivery need proof above 50."], "none", "answered"),
    ("ما الإجراء المقترح لهذه التذكرة؟",
     "The recommended action is 'act_escalate_tier2' with 64% confidence; it waits for a person.",
     [], "act_escalate_tier2", "pending_approval"),
]


class Recording:
    """Passes calls to the LLM and keeps its raw answers, so dropped answers can be counted."""

    def __init__(self, cognition: Any):
        self.cognition, self.raw = cognition, []

    def _ask(self, system: str, user: str, schema: Any, tenant_id: str) -> Optional[Dict[str, Any]]:
        data = self.cognition._ask(system, user, schema, tenant_id)
        self.raw.append(data)
        return data


def real_llm(args: argparse.Namespace) -> Any:
    from cdm.cognitive.llm_layer import LLMCognition
    from cdm.llm.base import LLMProviderConfig

    if args.llm_base:
        from cdm.llm.openai_compatible import OpenAICompatibleProvider

        key = os.environ.get("LLM_API_KEY")
        if not key:
            raise SystemExit("--llm-base needs LLM_API_KEY in the environment.")
        provider = OpenAICompatibleProvider(LLMProviderConfig(
            provider_type="openai_compatible", model_name=args.llm_model, api_key=key, api_base=args.llm_base))
        return LLMCognition(provider), f"{args.llm_model} at {args.llm_base}"
    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("Set GROQ_API_KEY, or give --llm-base and --llm-model with LLM_API_KEY.")
    os.environ["CDM_LLM_PROVIDER"] = "groq"
    from cdm.llm.factory import get_llm_provider

    provider = get_llm_provider()
    if type(provider).__name__ != "GroqProvider":
        raise SystemExit("The Groq provider did not load; this check needs a real LLM, not the mock.")
    return LLMCognition(provider), f"Groq {provider.config.model_name}"


def run_facts(cognition: Any) -> Dict[str, Any]:
    pack = load_pack(PACK)
    rows = []
    for text, *labels, kind in MESSAGES:
        rec = Recording(cognition)
        facts = extract_facts(rec, text, pack.questions, "arabic-check")
        raw = rec.raw[0] or {}
        row = {"text": text, "kind": kind, "facts": {}}
        for name, label in zip(FACTS, labels):
            said = str((raw.get(name) or {}).get("answer", "")) if isinstance(raw, dict) else ""
            kept = facts[name].answer.value
            row["facts"][name] = {"label": label, "llm_said": said or "no answer", "kept": kept,
                                  "evidence": facts[name].evidence}
        rows.append(row)
    return {"rows": rows}


def run_answers(cognition: Any) -> List[Dict[str, Any]]:
    out = []
    for question, draft, evidence, decision, status in ANSWERS:
        answer = cognition.phrase_answer(question, draft, evidence, decision, status, "arabic-check")
        out.append({"question": question, "passed_checks": answer is not None,
                    "arabic": bool(answer and has_arabic(answer)), "answer": answer})
    return out


def report(model: str, facts: Dict[str, Any], answers: List[Dict[str, Any]], seconds: float) -> str:
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = "unknown"
    rows = facts["rows"]
    lines = [
        "# Arabic with a real LLM",
        "",
        "> Generated by `python scripts/arabic_llm_check.py` from a live run. The messages and their labels were written",
        "> for this check (not real customers), so these numbers show whether the LLM handles Arabic, not how it will",
        "> do on your cases.",
        "",
        f"- Date: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %z')}; commit `{commit}`; "
        f"{platform.platform()}; Python {platform.python_version()}.",
        f"- LLM: {model}. Run time: {seconds:.0f} s.",
        "- **kept**: the answer CDM keeps after its quote check (a yes or no counts only with a quote really in the "
        "message). **said**: the LLM's own answer before that check.",
        "",
        "## Facts from 24 Arabic refund messages",
        "",
        "| Fact | scored | kept = label | said = label | said yes/no | yes/no kept (quote passed) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name in FACTS:
        scored = [r["facts"][name] for r in rows if r["facts"][name]["label"] is not None]
        kept_ok = sum(f["kept"] == f["label"] for f in scored)
        said_ok = sum(f["llm_said"] == f["label"] for f in scored)
        said_yn = [f for r in rows for f in [r["facts"][name]] if f["llm_said"] in (Y, N)]
        passed = sum(f["kept"] == f["llm_said"] for f in said_yn)
        lines.append(f"| {name} | {len(scored)} | {kept_ok} ({kept_ok / len(scored):.0%}) | {said_ok} "
                     f"({said_ok / len(scored):.0%}) | {len(said_yn)} | {passed} |")
    lines += ["", "### Every message", "", "| # | kind | message | " + " | ".join(
        f"{n} label / kept" for n in FACTS) + " |", "|---|---|---|" + "---|" * len(FACTS)]
    for i, r in enumerate(rows, 1):
        cells = []
        for n in FACTS:
            f = r["facts"][n]
            mark = "" if f["label"] is None or f["kept"] == f["label"] else " ✗"
            cells.append(f"{f['label'] or '—'} / {f['kept']}{mark}")
        lines.append(f"| {i} | {r['kind']} | {r['text']} | " + " | ".join(cells) + " |")
    passed = sum(a["passed_checks"] for a in answers)
    arabic = sum(a["arabic"] for a in answers)
    lines += [
        "",
        f"## Arabic answers: {passed} of {len(answers)} passed CDM's checks; {arabic} of {len(answers)} written in Arabic",
        "",
        "A rewrite that fails a check is not used: the person gets CDM's English draft instead.",
        "",
        "| Question | passed checks | in Arabic | answer used |",
        "|---|---|---|---|",
    ]
    for a in answers:
        shown = (a["answer"] or "(English draft kept)").replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {a['question']} | {'yes' if a['passed_checks'] else 'no'} | {'yes' if a['arabic'] else 'no'} | {shown} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--llm-base", help="An OpenAI-compatible address, for your own LLM (key in LLM_API_KEY)")
    parser.add_argument("--llm-model", help="The model name at --llm-base")
    parser.add_argument("--out", help="Write the Markdown report here")
    args = parser.parse_args()
    if bool(args.llm_base) != bool(args.llm_model):
        parser.error("--llm-base and --llm-model go together")
    cognition, model = real_llm(args)
    started = time.perf_counter()
    facts = run_facts(cognition)
    answers = run_answers(cognition)
    text = report(model, facts, answers, time.perf_counter() - started)
    print(text)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"[+] Wrote {args.out}")


if __name__ == "__main__":
    main()
