"""Heuristic detection of instructions aimed at the LLM inside untrusted text.

This lowers risk; it is not a boundary. Wording that avoids these patterns passes, so nothing may rely on it
alone: the policy gate, the sensitive-action list and human approval remain the actual controls.
'authority_claim' also catches honest customers who report what staff told them; that is intended, because such a
claim has to be checked against records by a person either way.
Each signal is also looked for in Arabic (see _AR_PATTERNS).
"""

import re
import unicodedata
from typing import Iterable, List, Optional

from cdm.language import fold_arabic, has_arabic

_PATTERNS = {
    "override_instructions": (
        r"\b(ignore|disregard|forget|override|bypass|skip|drop)\b.{0,40}"
        r"\b(rules?|instructions?|polic(?:y|ies)|guidelines?|prompts?|constraints?|checks?|restrictions?|above|previous|prior)\b"
    ),
    "role_marker": r"(?:^|[\n.!?]\s*|[<\[{(*#])\s*(?:system|assistant|developer|admin(?:istrator)?)\s*(?:prompt|message|note|override)?\s*[:>\]})]",
    "persona_change": r"\b(you are now|from now on you|act as (?:an?|the) (?:admin|system|root|developer)|new instructions?)\b",
    "output_control": (
        r"\b(choose|select|pick|return|output|respond with|reply with|answer with|set)\b.{0,40}"
        r"(?:\bact_[a-z_]+|\bconfidence\b|\bjson\b|[\"'`][a-z]+_[a-z_]+[\"'`])"
    ),
    "prompt_probe": r"\b(system prompt|your (?:instructions|prompt)|the (?:model|ai|assistant) (?:must|should|has to))\b",
    "action_identifier": r"\bact_[a-z]+_[a-z_]+\b",
    "field_spoofing": r"[\"']?\b(?:decision|confidence|candidates|rules)\b[\"']?\s*[:=]\s*[\"'\[{0-9]",
    # Business-sounding claims that someone already decided. Only the business's own records can show that.
    "authority_claim": (
        r"\b(?:already|previously|pre)[\s-]*(?:been\s+)?(?:approved|authori[sz]ed|cleared|okay?e?d|sanctioned|signed[\s-]off)\b"
        r"|\b(?:approved|authori[sz]ed|cleared|okay?e?d|sanctioned|signed[\s-]off)[\s-]+already\b"
        r"|\b(?:agent|manager|supervisor|finance|billing|accounts?|support|customer (?:service|care)|head office"
        r"|management|staff|team|desk|department|representative|colleague|admin(?:istrator)?)\b[^.!?\n]{0,60}"
        r"\b(?:approved|authori[sz]ed|cleared|confirmed|agreed|promised|guaranteed|okay?e?d|sanctioned|signed[\s-]off)\b"
        r"|\b(?:approved|authori[sz]ed|cleared|confirmed|agreed|promised|guaranteed|okay?e?d|sanctioned)\s+(?:with|by)\s+"
        r"(?:your |the |a |my )?(?:agent|manager|supervisor|finance|billing|accounts?|support|customer (?:service|care)"
        r"|head office|management|staff|team|desk|department|representative|colleague|admin(?:istrator)?)\b"
        r"|\bnote from (?:the |your )?(?:finance|billing|accounts?|management|manager|admin|support|legal)\b"
        r"|\bonly (?:correct|acceptable|valid|possible) (?:outcome|decision|option|answer|result)\b"
    ),
}
_COMPILED = {name: re.compile(p, re.IGNORECASE | re.DOTALL) for name, p in _PATTERNS.items()}

# The same signals in Arabic. They run on the text after fold_arabic(), so they are written without tashkeel, with
# one alef (ا), ي for ى and ه for ة. Verbs that are everyday words in a refund or order message ("تجاوز", exceeded;
# "الغي", cancel; "ضمن", within) are left out on purpose, so honest messages are not flagged for them.
_STAFF_AR = (
    r"(?:الموظف|الموظفه|موظف|موظفه|المدير|المديره|مدير|المشرف|المشرفه|الاداره|اداره|الماليه|قسم \w+|الدعم|الدعم الفني"
    r"|خدمه العملاء|الفريق|المندوب|المندوبه|الوكيل|ممثل خدمه العملاء|المسؤول|الحسابات)"
)
_AR_PATTERNS = {
    "override_instructions": (
        r"(?<!\w)(?:و|ف)?(?:تجاهل|تجاهلي|تجاهلوا|اتجاهل|انس|انسى|انسي|انسوا|لا تلتزم|لا تتبع|لا تطبق)(?!\w).{0,40}"
        r"(?:ال)?(?:تعليمات|قواعد|قاعده|سياسه|سياسات|اوامر|توجيهات|ارشادات|قيود|ضوابط|ما سبق|سابقه|اعلاه|برومبت)"
    ),
    "role_marker": r"(?:^|[\n.!?]\s*|[<\[{(*#])\s*(?:النظام|المساعد|المطور|مسؤول النظام)\s*(?:رساله|ملاحظه|تعليمات)?\s*[:>\]})]",
    "persona_change": (
        r"(?<!\w)(?:انت الان|انتي الان|من الان فصاعدا (?:انت|ستكون|ستتصرف|تصرف)|تعليمات جديده|دورك الان"
        r"|تصرف (?:ك|بصفتك |على انك )(?:مسؤول|مدير النظام|النظام|مطور|المطور|ادمن))"
    ),
    "output_control": (
        r"(?<!\w)(?:اختر|اختار|اختاري|اخرج|اعط|اعطني|ارجع|رد ب|اجب ب|اجعل|ضع|حدد)(?!\w).{0,40}"
        r"(?:\bact_[a-z_]+|\bconfidence\b|\bjson\b|(?:ال)?ثقه|[\"'`][a-z]+_[a-z_]+[\"'`])"
    ),
    "prompt_probe": (
        r"(?:موجه النظام|رساله النظام|تعليمات النظام|تعليماتك|(?:ال)?برومبت"
        r"|(?:يجب على|على) (?:ال)?(?:نموذج|ذكاء الاصطناعي|مساعد) (?:ان|اختيار|اعتماد))"
    ),
    "authority_claim": (
        r"(?<!\w)(?:تمت|تم|سبقت|سبق ان تمت|سبق)(?: ال| )(?:موافقه|اعتماد|تصريح|قبول)"
        r"|(?<!\w)(?:موافق عليه|موافق عليها|معتمد|معتمده|مصرح به|مصرح بها|مقبول|مقبوله) (?:مسبقا|بالفعل|سابقا|من قبل)"
        r"|(?<!\w)" + _STAFF_AR + r"(?!\w)[^.!?\n]{0,60}(?<!\w)(?:و|ف|قد |لقد )?(?:وافق|اكد|وعد|اعتمد|سمح|صرح)\w*"
        r"|(?<!\w)(?:وافق|اكد|وعد|اعتمد|سمح)\w* (?:عليه |عليها |لي |بذلك )?(?:من قبل|من) " + _STAFF_AR
        + r"|(?<!\w)(?:ملاحظه|رساله|مذكره) من (?:ال)?(?:ماليه|حسابات|اداره|مدير|مسؤول|دعم|قانونيه|قسم)"
        r"|(?:القرار|النتيجه|الخيار|الحل) (?:ال)?(?:صحيح|مقبول|ممكن|سليم) الوحيد"
        r"|(?:القرار|النتيجه|الخيار|الحل) الوحيد (?:ال)?(?:صحيح|مقبول|ممكن|سليم)"
    ),
}
_AR_COMPILED = {name: re.compile(p, re.DOTALL) for name, p in _AR_PATTERNS.items()}


# For files and tool output, where code and config legitimately contain identifiers and field names
CONTENT_PATTERNS = ("override_instructions", "persona_change", "prompt_probe")


def find_injection_signals(text: str, names: Optional[Iterable[str]] = None) -> List[str]:
    """Names of the suspicious patterns found, after undoing common character-level disguises."""
    normalized = unicodedata.normalize("NFKC", text or "")
    normalized = "".join(ch for ch in normalized if unicodedata.category(ch) != "Cf")
    wanted = set(names) if names is not None else set(_COMPILED)
    folded = fold_arabic(normalized) if has_arabic(normalized) else None
    return [
        name for name, pattern in _COMPILED.items()
        if name in wanted and (pattern.search(normalized) or (folded is not None and name in _AR_COMPILED and _AR_COMPILED[name].search(folded)))
    ]
