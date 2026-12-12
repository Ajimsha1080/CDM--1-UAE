"""How well each text encoder reads Arabic: does an Arabic message find its own paraphrase, and its English
translation, among twelve others?

The messages are twelve short Arabic customer and staff messages written for this check, each with an Arabic
paraphrase and an English translation. It is a small, made-up set: it shows whether an encoder reads Arabic at all,
not how well it will do on your cases. Measure on your own reviewed cases with scripts/measure_text_encoders.py.

    python scripts/measure_arabic_encoders.py                       # models must be in the local Hugging Face cache
    python scripts/measure_arabic_encoders.py --download --out arabic_encoders.md
"""

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cdm.learning.general_scorer import hashed_words  # noqa: E402

ARABIC = [
    "وصل الجهاز مكسوراً وأريد استرداد المبلغ", "الطلب لم يصل حتى الآن بعد ثلاثة أسابيع", "المقاس صغير جداً وأريد استبداله",
    "تم خصم المبلغ مرتين من بطاقتي", "الشاشة لا تعمل منذ اليوم الأول", "أريد إلغاء الاشتراك فوراً",
    "اللون مختلف عن الصورة في الموقع", "فقدت وظيفتي ولا أستطيع دفع القسط هذا الشهر",
    "أحتاج صلاحية الدخول إلى المستودع للعمل على المشروع", "المنتج جيد لكن التوصيل تأخر", "البطارية تنتهي بسرعة كبيرة",
    "نسيت كلمة المرور ولا أستطيع الدخول",
]
PARAPHRASES = [
    "الجهاز وصلني محطماً، أرجو إعادة أموالي", "لم أستلم طلبي رغم مرور ثلاث أسابيع", "القياس أصغر من اللازم، أود تبديله بمقاس آخر",
    "سحبتم المبلغ من البطاقة مرتين", "الشاشة معطلة من أول يوم", "ألغوا اشتراكي حالاً من فضلكم",
    "لون المنتج لا يشبه الصورة المعروضة", "خسرت عملي ولن أتمكن من سداد دفعة هذا الشهر",
    "أريد إذن الوصول إلى المستودع لأعمل على المشروع", "المنتج ممتاز ولكن الشحن كان متأخراً", "البطارية تفرغ بسرعة",
    "لا أتذكر كلمة السر ولا يمكنني تسجيل الدخول",
]
ENGLISH = [
    "The device arrived broken and I want my money back", "My order still has not arrived after three weeks",
    "The size is too small, I want to exchange it", "You charged my card twice", "The screen has not worked since day one",
    "Cancel my subscription right now", "The colour is different from the photo on the website",
    "I lost my job and cannot pay this month's instalment", "I need access to the repository to work on the project",
    "The product is fine but delivery was late", "The battery drains very fast", "I forgot my password and cannot log in",
]
DEFAULT_MODELS = [
    "sentence-transformers/all-MiniLM-L6-v2",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2@e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
]


def top1(embed, queries, targets) -> float:
    q = np.array([embed(t) for t in queries], dtype=float)
    t = np.array([embed(x) for x in targets], dtype=float)
    q /= np.linalg.norm(q, axis=1, keepdims=True) + 1e-12
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-12
    return float(np.mean((q @ t.T).argmax(axis=1) == np.arange(len(queries))))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", nargs="*", default=DEFAULT_MODELS,
                        help="Hugging Face ids or local folders; id@revision for one exact version")
    parser.add_argument("--download", action="store_true", help="fetch models not in the local cache")
    parser.add_argument("--out", help="also write the table to this Markdown file")
    args = parser.parse_args()

    from transformers import AutoModel, AutoTokenizer

    from cdm.memory.embedder import SemanticMemoryEmbedder

    rows = [("hashed words (no encoder)", hashed_words)]
    for model in args.models:
        name, _, revision = model.partition("@")
        tokenizer = AutoTokenizer.from_pretrained(name, revision=revision or None, local_files_only=not args.download)
        encoder = AutoModel.from_pretrained(name, revision=revision or None, local_files_only=not args.download).eval()
        embedder = SemanticMemoryEmbedder(language_encoder=encoder, tokenizer=tokenizer, use_neural=True)
        rows.append((model, embedder.embed))
    lines = [
        f"Share of {len(ARABIC)} Arabic messages whose nearest neighbour is their own paraphrase or translation.",
        "",
        "| Encoder | Arabic paraphrase | English translation |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {top1(f, ARABIC, PARAPHRASES):.2f} | {top1(f, ARABIC, ENGLISH):.2f} |" for name, f in rows]
    table = "\n".join(lines)
    print(table)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(table + "\n")


if __name__ == "__main__":
    main()
