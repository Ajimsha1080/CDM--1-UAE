"""Asks CDM questions about real UAE government guides, end to end: upload the PDFs, ask in chat, read the answer.

scripts/uae_government_docs_check.py checks only the search. This one checks what a person is told: the guides go in
through /v1/documents/upload, each question through /v1/chat/completions, and an answer counts as right when the value
printed in the guide is in it. Each service is asked about in formal Arabic and in everyday Emirati (written by the
author of this script, not by a native speaker). It needs an LLM (its key in the environment) and sends it the questions
and the passages found, all public; the guides are fetched by 'uae_government_docs_check.py --download'.

    CDM_LLM_PROVIDER=anthropic CDM_LLM_MODEL=claude-haiku-5-5 python scripts/uae_government_answers_check.py \\
        --out docs/UAE_GOVERNMENT_ANSWERS_CHECK.md

It makes no new LLM call once CDM's count of what it spent reaches --max-cost (0.90 USD by default): calls already
under way finish, so it can end a few cents above. A run stopped that way writes no report.
"""

import argparse
import logging
import os
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [REPO, os.path.join(REPO, "scripts")]

import uae_government_docs_check as guides  # noqa: E402

# (formal, Emirati, value printed in the Fujairah municipality guide). The answers to the sets named "used" were read
# while the search and the prompts were being improved; the last set was written before it was first run.
SETS = {
    "second set (used)": [
        ("كم رسوم شهادة لمن يهمه الأمر؟",
         "أبا شهادة لمن يهمه الأمر، بكم؟", "55"),
        ("كم رسوم طلب رش لمكافحة الآفات؟",
         "عندي حشرات في البيت، بكم رش المبيدات؟", "50"),
        ("كم رسوم تصريح نقل وتوريد المياه الصالحة للشرب؟",
         "أبا تصريح نقل ماي الشرب، كم الرسوم؟", "300"),
        ("كم رسوم تصريح بيع الوجبات أمام المنشآت الغذائية؟",
         "أبا أبيع أكل جدام المطعم في رمضان، بكم التصريح؟", "100"),
        ("كم تبلغ رسوم تأجير المعدات الثقيلة في الساعة؟",
         "أبا أأجر رافعة، بكم الساعة؟", "255"),
        ("كم رسوم تقديم شكوى على تقليد علامة تجارية؟",
         "حد قلد علامتي التجارية، بكم الشكوى؟", "500"),
        ("كم رسوم اختبار قوة التحمل؟",
         "بكم اختبار تحمل التربة؟", "1500"),
        ("كم رسوم طلب نسبة الإنجاز للمبنى؟",
         "أبا تقرير نسبة إنجاز المبنى، بكم؟", "50"),
        ("كم يستغرق فحص منتجات الألبان؟",
         "كم ياخذ فحص الحليب والألبان؟", "10"),
        ("كم يستغرق تمديد حجز اسم اقتصادي؟",
         "أبا أمدد حجز الاسم التجاري، كم ياخذ وقت؟", "ساعتين"),
        ("كم يستغرق إصدار شهادة فك رهن؟",
         "كم ياخذ وقت شهادة فك الرهن؟", "ساعة واحدة"),
        ("كم يستغرق توثيق عقد إيجار محل تجاري؟",
         "كم ياخذ توثيق عقد إيجار المحل؟", "15"),
    ],
    "third set (used)": [
        ("كم رسوم تجديد البطاقة الصحية في الفجيرة؟",
         "أبا أجدد بطاقتي الصحية في الفجيرة، بكم؟", "30"),
        ("كم رسوم إلغاء رخصة اقتصادية في الفجيرة؟",
         "أبا أكنسل رخصتي التجارية في الفجيرة، بكم؟", "535"),
        ("كم رسوم امتحان مزاولة مهنة مكافحة الآفات في الفجيرة؟",
         "بكم امتحان شغل رش الحشرات في الفجيرة؟", "150"),
        ("كم رسوم تصريح تخصيص مكان للتدخين في الفجيرة؟",
         "أبا أسوي مكان للتدخين في المحل في الفجيرة، كم الرسوم؟", "1000"),
        ("كم رسوم إلغاء عقد الإيجار في الفجيرة؟",
         "أبا ألغي عقد إيجار البيت في الفجيرة، بكم؟", "55"),
        ("كم رسوم عدم الممانعة للعمل الليلي في الفجيرة؟",
         "نبا نشتغل بالليل في الفجيرة، بكم التصريح؟", "100"),
        ("كم رسوم تجديد بطاقة مندوب في الفجيرة؟",
         "أبا أجدد بطاقة المندوب في الفجيرة، كم الرسوم؟", "50"),
        ("كم رسوم اختبار كثافة التربة في الفجيرة؟",
         "بكم فحص كثافة التربة في الفجيرة؟", "200"),
        ("كم رسوم طلب حفرة تجريبية في الفجيرة؟",
         "بكم الحفرة التجريبية في الفجيرة؟", "1000"),
        ("كم رسوم شهادة تغيير اسم المالك لهيئة الكهرباء والماء في الفجيرة؟",
         "أبا أغير اسم المالك حق الكهربا والماي في الفجيرة، بكم الشهادة؟", "55"),
        ("كم رسوم الشهادة الصحية لأغراض التصدير للخارج في الفجيرة؟",
         "أبا أصدر أكل برع البلاد من الفجيرة، بكم الشهادة الصحية؟", "50"),
        ("كم رسوم فحص خلطة خرسانية في الفجيرة؟",
         "بكم فحص خلطة الكونكريت في الفجيرة؟", "1000"),
    ],
    "fourth set (used)": [
        ("كم رسوم طلب تغيير أرض في الفجيرة؟",
         "أبا أبدل أرضي بأرض ثانية في الفجيرة، بكم؟", "505"),
        ("كم رسوم المشاركة في المزايدات في بلدية الفجيرة؟",
         "أبا أدخل مزايدة البلدية في الفجيرة، كم أدفع؟", "5000"),
        ("كم رسوم شهادة مزاولة مهنة مكافحة آفات الصحة العامة في الفجيرة؟",
         "أبا شهادة عشان أشتغل في مكافحة الحشرات في الفجيرة، بكم؟", "250"),
        ("كم رسوم الشهادة الصحية للمنشآت الغذائية في الفجيرة؟",
         "عندي مطعم في الفجيرة وأبا الشهادة الصحية حقه، بكم؟", "500"),
        ("كم رسوم تصريح البيع لأصحاب المزارع داخل السوق الرمضاني في الفجيرة؟",
         "عندي مزرعة وأبا أبيع في السوق الرمضاني في الفجيرة، بكم التصريح؟", "200"),
        ("كم رسوم تعديل بيانات عقد الإيجار في الفجيرة؟",
         "أبا أغير بيانات عقد الإيجار في الفجيرة، بكم؟", "105"),
        ("كم رسوم عقود نقل النفايات في الفجيرة؟",
         "أبا عقد حق شل الزبالة في الفجيرة، بكم؟", "100"),
        ("كم رسوم عقود نقل مياه الصرف الصحي في الفجيرة؟",
         "أبا عقد نقل ماي المجاري في الفجيرة، كم الرسوم؟", "200"),
        ("كم رسوم اختبار الكتلة للطابوق في الفجيرة؟",
         "بكم فحص الطابوق في الفجيرة؟", "20"),
        ("كم رسوم اختبار المطرقة في الفجيرة؟",
         "بكم فحص المطرقة حق الخرسانة في الفجيرة؟", "50"),
    ],
    "fifth set (used)": [
        ("كم رسوم اعتماد عقود شركات مكافحة الآفات في الفجيرة؟",
         "عندي شركة رش حشرات في الفجيرة وأبا أعتمد العقود، بكم؟", "100"),
        ("كم رسوم تصريح نقل وتوريد المياه غير الصالحة للشرب في الفجيرة؟",
         "أبا أنقل ماي مب حق الشرب في الفجيرة، بكم التصريح؟", "300"),
        ("كم رسوم الشهادة الصحية لتوريد مواد غذائية في الفجيرة؟",
         "أبا أورد أكل للمحلات في الفجيرة، بكم الشهادة الصحية؟", "50"),
        ("كم رسوم تصريح البيع لأصحاب الرخص التجارية داخل السوق الرمضاني في الفجيرة؟",
         "عندي رخصة تجارية وأبا محل في السوق الرمضاني في الفجيرة، بكم التصريح؟", "500"),
        ("كم رسوم تصريح البيع لأصحاب المشاريع المدعومة داخل السوق الرمضاني في الفجيرة؟",
         "مشروعي مدعوم وأبا أبيع في السوق الرمضاني في الفجيرة، بكم؟", "150"),
        ("كم رسوم إصدار بطاقة صحية جديدة في الفجيرة؟",
         "أبا أطلع بطاقة صحية يديدة حق العامل في الفجيرة، بكم؟", "50"),
        ("كم رسوم بدل فاقد لوثيقة عقد الإيجار في الفجيرة؟",
         "ضاع عني عقد الإيجار في الفجيرة، بكم أطلع بداله؟", "55"),
        ("كم رسوم إفادة عن عقد إيجار منتهي للاتحاد للكهرباء والماء في الفجيرة؟",
         "عقد إيجاري خلص وأبا إفادة حق الكهربا والماي في الفجيرة، بكم؟", "55"),
        ("كم رسوم تصنيف شهادة المقاول والاستشاري في الفجيرة؟",
         "أنا مقاول وأبا تصنيف في الفجيرة، بكم؟", "100"),
        ("كم رسوم تجديد بطاقة المهندس في الفجيرة؟",
         "أنا مهندس وأبا أجدد بطاقتي في الفجيرة، بكم؟", "50"),
        ("كم رسوم فحص قالب خرساني في الفجيرة؟",
         "بكم فحص قالب الكونكريت في الفجيرة؟", "250"),
        ("كم رسوم طلب إفادة أملاك في الفجيرة؟",
         "أبا ورقة تقول شو عندي من أملاك في الفجيرة، بكم؟", "55"),
    ],
    "last set (not seen before)": [
        ("كم رسوم تعديل حجز اسم اقتصادي في الفجيرة؟",
         "حجزت اسم تجاري وأبا أغيره في الفجيرة، بكم؟", "2000"),
        ("كم رسوم مطابقة اشتراطات مستوى البناء في الفجيرة؟",
         "أبا حد يشيك مستوى البناء مالي في الفجيرة، بكم؟", "500"),
        ("كم رسوم تسجيل الوحدات في الفجيرة؟",
         "عندي شقق وأبا أسجلها وحدات في الفجيرة، بكم الوحدة؟", "20"),
        ("كم رسوم إصدار بطاقة مندوب جديد في الفجيرة؟",
         "أبا بطاقة حق مندوب يديد في الفجيرة، بكم؟", "100"),
        ("كم رسوم مستندات المشاركة في مزايدة شراء المواد القابلة لإعادة التدوير في الفجيرة؟",
         "أبا أدخل مزايدة مواد التدوير في الفجيرة، بكم الأوراق؟", "100"),
        ("كم رسوم تحديد العلامات في الفجيرة؟",
         "أبا تحددون لي علامات الأرض في الفجيرة، بكم؟", "500"),
        ("كم رسوم مطابقة مستوى خدمات البناء التحتية في الفجيرة؟",
         "أبا فحص خدمات البناية التحتية في الفجيرة، بكم؟", "500"),
        ("كم رسوم خدمات عدم الممانعة في الفجيرة؟",
         "أبا ورقة عدم ممانعة من بلدية الفجيرة، بكم؟", "500"),
    ],
}
# Questions that do not say which of several services is meant, written before this was first run: every fee must be shown
UNCLEAR = [
    ("كم رسوم البطاقة الصحية في الفجيرة؟", "بكم البطاقة الصحية في الفجيرة؟", ("50", "30")),
    ("كم رسوم بطاقة المهندس في الفجيرة؟", "أبا بطاقة مهندس في الفجيرة، بكم؟", ("100", "50")),
    ("كم رسوم بطاقة المندوب في الفجيرة؟", "أبا بطاقة حق المندوب في الفجيرة، بكم؟", ("100", "50")),
    ("كم رسوم الشهادة الصحية في الفجيرة؟", "أبا شهادة صحية في الفجيرة، بكم؟", ("500", "50")),
    ("كم رسوم تصريح البيع في السوق الرمضاني في الفجيرة؟", "أبا أبيع في السوق الرمضاني في الفجيرة، بكم؟", ("500", "150", "200")),
    ("كم رسوم تصريح بيع الوجبات في رمضان في الفجيرة؟", "أبا أبيع وجبات في رمضان في الفجيرة، بكم؟", ("1000", "100")),
]
REPEATED = ("أبا أورد أكل للمحلات في الفجيرة، بكم الشهادة الصحية؟", "50")
SIMILAR = "خدمات مشابهة في المستند نفسه"
UNANSWERED = [
    "متى يفتح معرض الكتاب؟",
    "كم راتب المعلم؟",
    "وين أشتري تذاكر المباراة؟",
    "كيف أطلع فيزا سياحة؟",
    "ما درجة الحرارة غداً؟",
    "كم سعر البنزين هالشهر؟",
    "شو أحسن مطعم في دبي؟",
    "متى تبدأ المدارس؟",
]
FAILED: list = []  # LLM calls that gave no answer (counted only when the app runs here)
SPENT = {"cost_usd": 0.0, "calls": 0, "input_tokens": 0, "output_tokens": 0, "stopped": False}


def spending_cap(ask_llm, max_cost: float):
    """LLMCognition._ask that asks nothing once its provider's recorded cost reaches max_cost."""
    def capped(self, *a):
        if self.provider.total_usage()["cost_usd"] >= max_cost:
            SPENT["stopped"] = True
            return None
        reply = ask_llm(self, *a)
        used = self.provider.total_usage()
        SPENT.update(cost_usd=used["cost_usd"], calls=used["request_count"], input_tokens=used["input_tokens"],
                     output_tokens=used["output_tokens"])
        FAILED.append(1) if reply is None and not SPENT["stopped"] else None
        return reply
    return capped
_INTERNAL = re.compile(r"auto_resolve|المسودة|DRAFT|PASSAGE|recommended action")


def _flat(text: str) -> str:
    return guides.plain(text).replace(",", "").replace(" ", "")


_IN_WORDS = {"10 أيام عمل": "عشرة أيام عمل", "10": "عشرة أيام", "3 ايام": "ثلاثة أيام", "ساعتين": "ساعتان"}


def is_right(answer: str, value: str) -> bool:
    """Whether the value is in the answer, not as part of a longer number: '50' is not in '500'. Times may be in words."""
    if value in _IN_WORDS and _flat(_IN_WORDS[value]) in _flat(answer):
        return True
    return re.search(rf"(?<!\d){re.escape(_flat(value))}(?!\d)", _flat(answer)) is not None


def run(data_dir: str, base_url: Optional[str] = None, max_cost: float = 0.90) -> list:
    """One dict per question: set, kind (formal, Emirati or none), question, value, answer, right."""
    if base_url:
        import httpx

        server = httpx.Client(base_url=base_url, timeout=300)
    else:
        from fastapi.testclient import TestClient

        import api.main as main_module

        server = TestClient(main_module.app)
    logging.disable(logging.WARNING)
    from cdm.cognitive.llm_layer import LLMCognition

    LLMCognition._ask = spending_cap(LLMCognition._ask, max_cost)
    known = [(a, b, v.replace("درهم", "").strip()) for a, b, _, v, _ in guides.NEW_QUESTIONS]
    jobs = [(name, kind, row[n], row[2]) for name, rows in {"first set (used)": known, **SETS}.items()
            for n, kind in ((0, "formal"), (1, "Emirati")) for row in rows]
    jobs += [("unanswerable", "none", q, "") for q in UNANSWERED + list(guides.NEW_UNANSWERED)]
    jobs += [("repeated", "Emirati", *REPEATED)] * 20
    jobs += [("unclear", kind, row[n], row[2]) for n, kind in ((0, "formal"), (1, "Emirati")) for row in UNCLEAR]
    with server as client:
        key = os.environ["CDM_API_KEY"] if base_url else client.get("/v1/dev/default-key").json()["api_key"]
        headers = {"Authorization": "Bearer " + key}
        for source, (name, title, _, _) in guides.SOURCES.items():
            if source == guides.UAE:  # a web page: its text, as a person would paste it
                name, raw = "page.txt", guides.read_source(data_dir, source)[1].encode()
            else:
                with open(os.path.join(data_dir, source, name), "rb") as f:
                    raw = f.read()
            sent = client.post("/v1/documents/upload", headers=headers, files={"file": (name, raw)}, data={"title": title})
            sent.raise_for_status()
            print(f"  uploaded {source} ({len(raw) / 1048576:.1f} MB)", flush=True)

        def ask(job):
            n, (name, kind, question, value) = job
            for _ in range(20):
                reply = client.post("/v1/chat/completions", headers=headers, json={
                    "messages": [{"role": "user", "content": question}], "session_id": f"q{n}"})
                if reply.status_code != 429:  # the key's own limit of requests per minute
                    break
                time.sleep(5)
            reply.raise_for_status()
            answer = " ".join(reply.json()["choices"][0]["message"]["content"].split())
            return {"set": name, "kind": kind, "question": question, "value": value, "answer": answer,
                    "right": bool(value) and all(
                        is_right(answer, v) for v in ((value,) if isinstance(value, str) else value))}

        with ThreadPoolExecutor(4) as pool:
            return list(pool.map(ask, enumerate(jobs)))


def report(rows: list, model: str) -> str:
    def has_number(row):
        return re.search(r"\d", guides.plain(row["answer"])) is not None

    unclear = [r for r in rows if r["set"] == "unclear"]
    asked = [r for r in rows if r["kind"] != "none" and r["set"] not in ("unclear", "repeated")]
    none = [r for r in rows if r["kind"] == "none"]
    out = ["# Answers from real UAE government guides", "",
           "Written by `scripts/uae_government_answers_check.py`; do not edit by hand.", "",
           f"{len(guides.SOURCES)} official documents uploaded through the API, then asked about in chat. LLM: `{model}`. An",
           "answer is right when the value printed in the guide is in it. The Emirati questions were written by the author",
           "of the script, not by a native speaker. An LLM words things differently each time: expect a few answers to change.",
           "", f"Usage: {SPENT['calls']} LLM calls, {SPENT['input_tokens']:,} input and {SPENT['output_tokens']:,} output tokens, "
           f"about ${SPENT['cost_usd']:.2f} at CDM's price table.", "", "| Questions | Formal Arabic | Everyday Emirati |", "|---|---|---|"]
    for name in dict.fromkeys(r["set"] for r in asked):
        cells = []
        for kind in ("formal", "Emirati"):
            part = [r["right"] for r in asked if r["set"] == name and r["kind"] == kind]
            cells.append(f"{sum(part)} of {len(part)}")
        out.append(f"| {name} | {cells[0]} | {cells[1]} |")
    missed = [r for r in asked if not r["right"]]
    wrong_repeats = [r for r in rows if r["set"] == "repeated" and not r["right"]]
    repeated = [r for r in rows if r["set"] == "repeated"]
    out += ["", f"- `{REPEATED[0]}` asked {len(repeated)} times (the first wrong fee found): {sum(r['right'] for r in repeated)} "
            f"show the right fee, {sum(not r['right'] and SIMILAR in r['answer'] for r in repeated)} show another service's fee "
            f"with the names of the similar services, {sum(not r['right'] and SIMILAR not in r['answer'] and has_number(r) for r in repeated)} "
            "show only another service's fee.",
            f"- Right answers followed by the names of similar services: {sum(r['right'] and SIMILAR in r['answer'] for r in asked)}.",
            f"- Right answers that also ask which service is meant: "
            f"{sum(r['right'] and '؟' in r['answer'] for r in asked)} of {sum(r['right'] for r in asked)}.",
            f"- Questions that fit several services, every fee shown: {sum(r['right'] for r in unclear)} of {len(unclear)}.",
            f"- Missed: {len(missed)} of {len(asked)}. Of these, {sum(has_number(r) for r in missed)} give a number "
            "(read them below: it may be another service's); the others do not.",
            f"- Questions no guide answers: {sum(not has_number(r) for r in none)} of {len(none)} got no number.",
            f"- Answers that show CDM's internal words: {sum(bool(_INTERNAL.search(r['answer'])) for r in rows)} of {len(rows)}.",
            "", "## Every missed question", "", "| Set | Question | In the guide | Answer |", "|---|---|---|---|"]
    out += [f"| {r['set']} | {r['question']} | {r['value']} | {r['answer'][:420].replace('|', '/')} |" for r in missed + wrong_repeats]
    out += ["", "## Questions that fit several services", "", "| Question | In the guide | Every fee shown | Answer |",
            "|---|---|---|---|"]
    out += [f"| {r['question']} | {', '.join(r['value'])} | {'yes' if r['right'] else 'no'} | "
            f"{r['answer'][:450].replace('|', '/')} |" for r in unclear]
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--data-dir", default=os.path.join(REPO, "real_data_cache", "uae_gov"))
    parser.add_argument("--base-url", help="ask a running server (key in CDM_API_KEY) instead of starting the app here")
    parser.add_argument("--out", help="write the Markdown report here (default: print it)")
    parser.add_argument("--max-cost", type=float, default=0.90, help="USD: no new LLM call once this much is spent")
    args = parser.parse_args()
    os.environ.update(CDM_DATA_DIR=tempfile.mkdtemp(prefix="cdm_answers_"), CDM_ENV="development", CDM_LLM_COGNITION="1")
    from cdm.llm.factory import get_llm_provider

    provider = get_llm_provider()
    if args.base_url:
        print("With --base-url the server's spending is not seen here, so --max-cost does not apply.", file=sys.stderr)
    rows = run(os.path.abspath(args.data_dir), args.base_url, args.max_cost)
    print(f"Spent about ${SPENT['cost_usd']:.2f} in {SPENT['calls']} LLM calls.", file=sys.stderr)
    if SPENT["stopped"]:
        print(f"Stopped at the ${args.max_cost:.2f} limit, so this is not a measurement: no report written.", file=sys.stderr)
        return 1
    if FAILED:
        print(f"{len(FAILED)} LLM calls failed, so this is not a measurement: no report written.", file=sys.stderr)
        return 1
    text = report(rows, getattr(provider.config, "model_name", None) or type(provider).__name__)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"Wrote {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
