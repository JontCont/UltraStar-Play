"""Split English and Japanese lyrics into singable units with romanized spelling.

A unit is one note: an English syllable or a Japanese mora. Each unit is
[display text, letters a-z and '], where the letters feed the MMS forced aligner.
Standard library only, except that Japanese kanji without a {reading} need
pykakasi. Error messages never contain lyric text.
"""

from __future__ import annotations

import re
import unicodedata

from chart_core import ChartError, lyric_phrases

LANGUAGES = {"zh": "Chinese (Traditional)", "en": "English", "ja": "Japanese"}
ENGLISH_PHRASE_CHARACTERS = 40
JAPANESE_PHRASE_UNITS = 18

KANJI = "\u3400-\u4dbf\u4e00-\u9fff\u3005\u3006\u30f6"
KANA = "\u3041-\u3096\u30fc"
LATIN = "A-Za-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u024f"
WORD = re.compile(rf"'?[{LATIN}]+(?:'[{LATIN}]+)*'?-?")
RUBY = re.compile(rf"[{KANJI}]+\{{([^{{}}]*)\}}")
SECTION = re.compile(r"^\s*[\[【].*[\]】]\s*$")
VOWEL_GROUP = re.compile(r"[aeiouy]+")
ONSETS = {"bl", "br", "ch", "cl", "cr", "dr", "dw", "fl", "fr", "gl", "gr", "ph", "pl", "pr", "qu",
          "sc", "sh", "sk", "sl", "sm", "sn", "sp", "st", "sw", "th", "tr", "tw", "wh", "wr",
          "scr", "shr", "spl", "spr", "str", "thr"}

_ROWS = {
    "": "あいうえお", "k": "かきくけこ", "s": "さしすせそ", "t": "たちつてと", "n": "なにぬねの",
    "h": "はひふへほ", "m": "まみむめも", "r": "らりるれろ", "g": "がぎぐげご", "z": "ざじずぜぞ",
    "d": "だぢづでど", "b": "ばびぶべぼ", "p": "ぱぴぷぺぽ",
}
ROMAJI = {kana: consonant + vowel for consonant, row in _ROWS.items() for kana, vowel in zip(row, "aiueo")}
ROMAJI.update({"し": "shi", "ち": "chi", "つ": "tsu", "ふ": "fu", "じ": "ji", "ぢ": "ji", "づ": "zu",
               "や": "ya", "ゆ": "yu", "よ": "yo", "わ": "wa", "ゐ": "i", "ゑ": "e", "を": "o",
               "ん": "n", "ゔ": "vu", "ゕ": "ka", "ゖ": "ke", "ゎ": "wa"})
SMALL_GLIDES = {"ゃ": "ya", "ゅ": "yu", "ょ": "yo"}
SMALL_VOWELS = {"ぁ": "a", "ぃ": "i", "ぅ": "u", "ぇ": "e", "ぉ": "o"}


def romanize_latin(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).lower()
    return re.sub(r"[^a-z']", "", plain).strip("'")


def syllables(word: str) -> list[str]:
    """Heuristic English syllables; their concatenation is always the input word."""
    # One plain letter per input character keeps indices valid for accented letters.
    lower = "".join(unicodedata.normalize("NFKD", char)[0] for char in word.lower())
    # A y that starts a word or follows a vowel is a consonant before another vowel.
    masked = re.sub(r"(?<![bcdfghjklmnpqrstvwxz])y(?=[aeiou])", "j", lower)
    groups = [match.span() for match in VOWEL_GROUP.finditer(masked)]
    # These vowel pairs are normally two syllables.
    split = []
    for start, end in groups:
        pair = re.search(r"ia|io|eo|ua(?!r)|iu|y[aeiou]", masked[start:end])
        before = masked[max(0, start - 1):start]
        if pair and not (before in ("t", "c", "s", "g", "q") or masked[start:end] in ("eou", "iou")):
            split += [(start, start + pair.start() + 1), (start + pair.start() + 1, end)]
        else:
            split.append((start, end))
    groups = split
    letters = re.sub(r"[^a-z]", "", lower)
    if len(groups) > 1:
        start, end = groups[-1]
        tail = re.match(r"[a-z]*", masked[start:])[0]
        stem = masked[:start]
        silent = (tail == "e" and not re.search(r"[^aeiou]l$", stem)
                  or tail == "es" and not re.search(r"(s|x|z|ch|sh|c|g)$", stem)
                  or tail == "ed" and not re.search(r"[td]$", stem))
        if silent and end - start == 1 and word[start].isascii() and letters not in ("maybe", "recipe"):
            groups = groups[:-1]
    if len(groups) < 2:
        return [word]
    cuts = [0]
    for (_, left_end), (right_start, _) in zip(groups, groups[1:]):
        between = masked[left_end:right_start]
        if "'" in between:
            cuts.append(left_end + between.index("'"))
        elif len(between) <= 1:
            cuts.append(left_end)
        elif between[-3:] in ONSETS and len(between) > 3:
            cuts.append(right_start - 3)
        elif between in ("ck", "x"):
            cuts.append(right_start)
        elif between[-2:] in ONSETS or between[-2:] in ("dl", "tl", "kl", "zl"):
            cuts.append(right_start - 2)
        else:
            cuts.append(right_start - 1)
    cuts.append(len(word))
    parts = [word[a:b] for a, b in zip(cuts, cuts[1:])]
    return parts if all(romanize_latin(part) for part in parts) else [word]


def english_word_units(word: str) -> list[list[str]]:
    units = [[part, romanize_latin(part)] for part in syllables(word)]
    if not all(roman for _, roman in units):
        raise ChartError("A lyric word has no letters the aligner can use")
    return units


def to_hiragana(text: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "\u30a1" <= c <= "\u30f6" else c for c in text)


def morae(kana: str) -> list[list[str]]:
    units: list[list[str]] = []
    for char in to_hiragana(kana):
        if char in ("っ", "ー"):
            # A geminate or long mark is held on the previous note.
            if units:
                units[-1][0] += char
            continue
        if char in SMALL_GLIDES or char in SMALL_VOWELS:
            if not units:
                raise ChartError("A Japanese phrase starts with a small kana")
            text, roman = units[-1]
            if char in SMALL_GLIDES:
                stem = roman[:-1]
                glide = SMALL_GLIDES[char]
                roman = stem + (glide[1:] if stem in ("sh", "ch", "j") else glide)
            elif roman in ("u", "vu", "fu", "tsu"):
                roman = {"u": "w", "vu": "v", "fu": "f", "tsu": "ts"}[roman] + SMALL_VOWELS[char]
            else:
                roman = roman[:-1] + SMALL_VOWELS[char]
            units[-1] = [text + char, roman]
            continue
        if char not in ROMAJI:
            raise ChartError("A Japanese reading contains an unsupported character")
        units.append([char, ROMAJI[char]])
    return units


def kanji_segments(text: str) -> list[tuple[str, str]]:
    try:
        import pykakasi
    except ImportError as error:
        raise ChartError("Kanji lyrics need pykakasi (requirements-ml.txt) or readings such as "
                         "\u6f22\u5b57{\u304b\u3093\u3058}") from error
    return [(item["orig"], item["hira"]) for item in pykakasi.kakasi().convert(text)]


def japanese_run_units(text: str) -> list[list[str]]:
    """Units of one run of kana and kanji."""
    has_kanji = re.search(rf"[{KANJI}]", text)
    segments = kanji_segments(text) if has_kanji else [(text, text)]
    units: list[list[str]] = []
    for original, reading in segments:
        part = morae(reading)
        # The particles ha and he are sung wa and e.
        if part and has_kanji and (len(original) == 1 or re.match(rf"[{KANJI}]", original[-2])):
            if original[-1] == "は":
                part[-1][1] = "wa"
            elif original[-1] == "へ":
                part[-1][1] = "e"
        units += part
    return units


def _reject_digits(text: str) -> None:
    if any(char.isdigit() for char in text):
        raise ChartError("Lyrics contain digits; spell them out as they are sung")


def _normalize(line: str) -> str:
    line = unicodedata.normalize("NFKC", line)
    return re.sub("[\u2018\u2019\u02bc`\u00b4]", "'", line)


def english_phrases(lines: list[str]) -> list[list[list[str]]]:
    phrases = []
    for line in lines:
        if re.search(rf"[{KANJI}\u3041-\u30ff\uac00-\ud7af]", line):
            raise ChartError("English lyrics contain CJK characters; use --language ja or zh")
        current: list[list[str]] = []
        size = 0
        for word in WORD.findall(line):
            if current and size + len(word) > ENGLISH_PHRASE_CHARACTERS:
                phrases.append(current)
                current, size = [], 0
            units = english_word_units(word)
            if not word.endswith("-"):
                units[-1][0] += " "
            current += units
            size += len(word) + 1
        if current:
            phrases.append(current)
    return phrases


def japanese_phrases(lines: list[str]) -> list[list[list[str]]]:
    token = re.compile(rf"(?P<space>\s+)|(?P<word>{WORD.pattern})|(?P<ruby>{RUBY.pattern})"
                       rf"|(?P<kana>[{KANJI}{KANA}\u30a1-\u30f6]+?(?=[{KANJI}]+\{{|[^{KANJI}{KANA}\u30a1-\u30f6]|$))")
    phrases = []
    for line in lines:
        current: list[list[str]] = []
        previous = None
        pending_space = False

        def flush():
            nonlocal current
            if current:
                phrases.append(current)
            current = []

        for match in token.finditer(line):
            kind = match.lastgroup if match.lastgroup in ("space", "word", "ruby", "kana") else (
                "ruby" if match["ruby"] else "word")
            if kind == "space":
                pending_space = True
                continue
            # Spaces separate Japanese phrases but only words inside a Latin run.
            if pending_space and not (previous == "word" and kind == "word"):
                flush()
            pending_space = False
            if kind == "word":
                units = english_word_units(match[0])
                units[-1][0] += " "
            elif kind == "ruby":
                units = morae(RUBY.fullmatch(match[0])[1])
                if not units:
                    raise ChartError("A {reading} is empty")
            else:
                units = japanese_run_units(match[0])
            for unit in units:
                if len(current) >= JAPANESE_PHRASE_UNITS:
                    flush()
                current.append(unit)
            previous = kind
        flush()
    return phrases


def lyric_units(text: str, language: str, skip_lines: int = 0) -> list[list[list[str]]]:
    lines = [_normalize(line) for line in text.splitlines()[skip_lines:] if not SECTION.match(line)]
    _reject_digits("".join(lines))
    phrases = {"en": english_phrases, "ja": japanese_phrases}[language](lines)
    if not phrases:
        raise ChartError("No lyrics remain after skipping header lines")
    for phrase in phrases:
        phrase[-1][0] = phrase[-1][0].rstrip()
    return phrases


def lyric_identity(text: str, language: str, skip_lines: int = 0) -> dict:
    """The lyric part of source.json. Chinese keeps its original shape."""
    if language == "zh":
        return {"phrases": lyric_phrases(text, skip_lines)}
    units = lyric_units(text, language, skip_lines)
    return {"phrases": ["".join(display for display, _ in phrase) for phrase in units],
            "language": language, "units": units}
