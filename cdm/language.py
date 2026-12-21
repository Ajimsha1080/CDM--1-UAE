"""One way to compare text, so Arabic (and any other script) is read the same everywhere.

Arabic is written with optional short vowels (tashkeel), a stretching character (tatweel), several forms of alef,
alef maqsura and ya used interchangeably, ta marbuta and ha used interchangeably, and its own digits. The same word
can therefore arrive in many spellings: "إسترداد", "استرداد", "اسـتـرداد" and "اِسْتِرْدَاد" are one word. fold_text()
makes them one string, so phrase rules, quote checks, word matching and memory treat them as the same.

Folding is only for comparing. It is never shown to a person and never stored in place of what was written.
"""

import re
import unicodedata

# Short vowels and other marks written above or below letters, plus the Quranic annotation signs.
_TASHKEEL = re.compile("[ؐ-ًؚ-ٰٟۖ-ۜ۟-۪ۨ-ۭ]")
_TATWEEL = "ـ"
_LETTERS = str.maketrans({
    "آ": "ا",  # alef with madda
    "أ": "ا",  # alef with hamza above
    "إ": "ا",  # alef with hamza below
    "ٱ": "ا",  # alef wasla
    "ى": "ي",  # alef maqsura -> ya
    "ة": "ه",  # ta marbuta -> ha
    "ی": "ي",  # Farsi ya -> ya
    "ک": "ك",  # keheh -> kaf
    # Arabic-Indic and extended (Persian/Urdu) digits -> 0-9
    **{chr(0x0660 + i): str(i) for i in range(10)},
    **{chr(0x06F0 + i): str(i) for i in range(10)},
    "٫": ".",  # Arabic decimal separator
    "٬": ",",  # Arabic thousands separator
    "،": ",",  # Arabic comma
    "؛": ";",  # Arabic semicolon
    "؟": "?",  # Arabic question mark
    "٪": "%",  # Arabic percent sign
    "’": "'",
    "‘": "'",
})
_ARABIC = re.compile("[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]")


def has_arabic(text: str) -> bool:
    return bool(_ARABIC.search(text or ""))


def fold_arabic(text: str) -> str:
    """Arabic spelling variants made one: no tashkeel or tatweel, one alef, one ya, ha for ta marbuta, 0-9 digits."""
    return _TASHKEEL.sub("", (text or "").replace(_TATWEEL, "")).translate(_LETTERS)


def fold_text(text: str) -> str:
    """How text is compared: NFKC (which also undoes Arabic presentation forms), no invisible format characters,
    lower case, Arabic spelling variants made one, single spaces."""
    t = unicodedata.normalize("NFKC", text or "")
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    return " ".join(fold_arabic(t.lower()).split())


# Words that are only dialect, never formal Arabic (فصحى), as written after folding: Emirati and Gulf, Egyptian,
# Levantine. Words that are also formal Arabic with another meaning are left out: ابي (my father), زين (adorn; a name),
# الحين (the time), باغي (aggressor), هذي, نبي (prophet), بدي, ماشي (walking).
DIALECT_WORDS = frozenset({
    # Emirati and Gulf
    "مب", "ابا", "ابغي", "تبغي", "نبغي", "شو", "وش", "ليش", "وايد", "اللحين", "عشان", "علشان", "بيزات", "بيزاتي",
    "ياني", "ياتني", "خربان", "خربانه", "عطلان", "عطلانه", "مافيه", "مافي", "مو", "ربيعي", "ربيعتي", "امايه", "ابويه",
    # found in real Emirati speech (Emirati TV and podcast transcripts) and never in formal UAE government text
    "اللي", "بس", "وين", "منو", "انزين", "هيه", "هاي", "هاذي", "ويانا", "خلنا", "بعدين", "يلا", "شوف", "نشوف", "شي",
    "انتوا", "وانتوا",
    # frequent in half of the Emirati TV transcripts of eabayed/EmiratiDialictShowsAudioTranscription (AFL-3.0) and in
    # none of the eight UAE government guides; the other half measures them (scripts/emirati_speech_check.py)
    "شويه", "هني", "احنا", "دايما", "ماي", "بيكون", "بتكون",
    # Egyptian
    "مش", "عايز", "عايزه", "عاوز", "عاوزه", "ازاي", "كده", "دلوقتي", "بتاع", "بتاعه", "بتاعي", "بايظ", "بايظه", "مفيش",
    # Levantine
    "هلق", "منيح", "منيحه",
})


def dialect_words(text: str) -> set:
    """The words of a text that are only dialect, never formal Arabic, also with a joined 'and': 'وأبا' is 'أبا'."""
    return {w if w in DIALECT_WORDS else w[1:] for w in words(text)
            if w in DIALECT_WORDS or (w[0] == "و" and w[1:] in DIALECT_WORDS)}


# Words of any script: letters and digits, never the underscore.
WORD = re.compile(r"[^\W_]+")


def words(text: str) -> list:
    """The words of a text after folding, in any script."""
    return WORD.findall(fold_text(text))


# Words that ask something wherever they stand in an Arabic sentence, formal and Emirati, after folding
_ASKING = frozenset({"كم", "بكم", "كيف", "متي", "اين", "وين", "شو", "وش", "ليش", "لماذا", "ماذا", "منو", "هل"})


def is_question(text: str) -> bool:
    """Whether a text asks something: it ends with ? or the Arabic ؟, or it is Arabic with a question word. People often
    leave the mark out when they type."""
    folded = fold_text(text).strip()
    if folded.endswith("?"):
        return True
    return has_arabic(text) and (folded.startswith(("ما هي ", "ما هو ")) or bool(_ASKING & set(WORD.findall(folded))))


# Emirati and Gulf words (the first group of DIALECT_WORDS, and the Emirati forms the refund pack names) with the
# formal Arabic word of the same meaning, keyed as written after folding. A text encoder trained mostly on formal
# Arabic reads the formal word better; used only by the network's dialect reader (CDM_NETWORK_DIALECT_READING).
EMIRATI_TO_FORMAL = {
    "مب": "ليس", "مو": "ليس", "ابا": "أريد", "ابغي": "أريد", "تبغي": "تريد", "نبغي": "نريد", "شو": "ماذا", "وش": "ماذا",
    "ليش": "لماذا", "وايد": "كثيرا", "اللحين": "الآن", "عشان": "لأن", "علشان": "لأن", "بيزات": "نقود", "بيزاتي": "نقودي",
    "ياني": "جاءني", "ياتني": "جاءتني", "خربان": "معطل", "خربانه": "معطلة", "عطلان": "معطل", "عطلانه": "معطلة",
    "مافيه": "لا يوجد فيه", "مافي": "لا يوجد", "ربيعي": "صديقي", "ربيعتي": "صديقتي", "امايه": "أمي", "ابويه": "أبي",
    "اللي": "الذي", "بس": "لكن", "وين": "أين", "منو": "من", "انزين": "حسنا", "هيه": "نعم", "هاي": "هذه", "هاذي": "هذه",
    "ويانا": "معنا", "خلنا": "دعنا", "يلا": "هيا", "شوف": "انظر", "نشوف": "نرى", "شي": "شيء", "انتوا": "أنتم",
    "زين": "جيد", "شويه": "قليلا", "هني": "هنا", "احنا": "نحن", "دايما": "دائما", "ماي": "ماء", "بيكون": "سيكون",
    "بتكون": "ستكون",
}


def emirati_to_formal(text: str) -> str:
    """The text with each Emirati word above replaced by its formal Arabic word, in any spelling; the rest unchanged."""
    def formal(m: "re.Match") -> str:
        word = fold_text(m.group(0))
        if word in EMIRATI_TO_FORMAL:
            return EMIRATI_TO_FORMAL[word]
        # With the article: البيزات -> النقود (only for a one-word formal form)
        rest = EMIRATI_TO_FORMAL.get(word[2:]) if word.startswith("ال") else None
        return "ال" + rest if rest and " " not in rest else m.group(0)

    return WORD.sub(formal, text)


def decode_text(data: bytes) -> str:
    """Bytes of a text file as text: UTF-8 when they are UTF-8; Windows Arabic (cp1256), the usual encoding of older
    Arabic files, when that reads as mostly Arabic letters; otherwise Latin-1, which reads any bytes."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    try:
        arabic = data.decode("cp1256")
    except UnicodeDecodeError:
        arabic = None
    if arabic is not None:
        letters = [ch for ch in arabic if ch.isalpha()]
        if letters and sum(1 for ch in letters if _ARABIC.match(ch)) / len(letters) >= 0.5:
            return arabic
    return data.decode("latin-1")
