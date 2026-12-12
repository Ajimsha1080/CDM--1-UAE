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


# Words of any script: letters and digits, never the underscore.
WORD = re.compile(r"[^\W_]+")


def words(text: str) -> list:
    """The words of a text after folding, in any script."""
    return WORD.findall(fold_text(text))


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
