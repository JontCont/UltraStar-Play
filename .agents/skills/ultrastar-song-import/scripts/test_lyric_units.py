"""Unit tests for lyric_units. Lyric strings are invented or single dictionary words."""

import unittest
from unittest import mock

import chart_core as core
import lyric_units as units


def display(phrases):
    return [[text for text, _ in phrase] for phrase in phrases]


def romans(phrases):
    return [roman for phrase in phrases for _, roman in phrase]


class EnglishTests(unittest.TestCase):
    def test_syllable_counts(self):
        expected = {"bye": 1, "side": 1, "loved": 1, "wanted": 2, "other": 2, "paradise": 3, "fire": 1,
                    "little": 2, "table": 2, "maybe": 2, "yellow": 2, "beyond": 2, "nation": 2,
                    "breathes": 1, "dances": 2, "crying": 2, "don't": 1, "baby": 2, "radio": 3,
                    "you": 1, "eye": 1, "running": 2, "strength": 1, "hmm": 1, "queen": 1}
        for word, count in expected.items():
            with self.subTest(word=word):
                parts = units.syllables(word)
                self.assertEqual(len(parts), count, parts)
                self.assertEqual("".join(parts), word)

    def test_consonant_le_stays_together(self):
        self.assertEqual(units.syllables("twinkle"), ["twin", "kle"])
        self.assertEqual(units.syllables("little"), ["lit", "tle"])

    def test_words_keep_spaces_between_but_not_after_a_phrase(self):
        self.assertEqual(display(units.lyric_units("Hello, table!\nGo", "en")),
                         [["Hel", "lo ", "ta", "ble"], ["Go"]])

    def test_letters_are_lowercase_ascii(self):
        self.assertEqual(romans(units.lyric_units("Don\u2019t caf\u00e9", "en")), ["don't", "ca", "fe"])

    def test_section_labels_are_ignored(self):
        self.assertEqual(len(units.lyric_units("[Chorus]\ngo\n", "en")), 1)

    def test_long_lines_split_between_words(self):
        phrases = units.lyric_units("table " * 20, "en")
        self.assertGreater(len(phrases), 1)
        self.assertTrue(all(len("".join(p)) <= units.ENGLISH_PHRASE_CHARACTERS for p in display(phrases)))

    def test_rejects_digits_cjk_and_empty(self):
        for text in ("room 5", "甲乙", "...\n"):
            with self.subTest(text=text), self.assertRaises(core.ChartError):
                units.lyric_units(text, "en")


class JapaneseTests(unittest.TestCase):
    def test_kana_morae(self):
        phrases = units.lyric_units("きょうがっこー シャツ", "ja")
        self.assertEqual(display(phrases), [["きょ", "う", "がっ", "こー"], ["しゃ", "つ"]])
        self.assertEqual(romans(phrases), ["kyo", "u", "ga", "ko", "sha", "tsu"])

    def test_foreign_kana(self):
        self.assertEqual(romans(units.lyric_units("ファティウェヴァ", "ja")), ["fa", "ti", "we", "va"])

    def test_supplied_reading_replaces_kanji(self):
        with mock.patch.object(units, "kanji_segments", side_effect=AssertionError):
            self.assertEqual(display(units.lyric_units("あ漢字{かんじ}い", "ja")),
                             [["あ", "か", "ん", "じ", "い"]])

    def test_particle_after_kanji_is_sung_wa(self):
        with mock.patch.object(units, "kanji_segments", return_value=[("山", "やま"), ("は", "は")]):
            self.assertEqual(romans(units.lyric_units("山は", "ja")), ["ya", "ma", "wa"])

    def test_latin_words_share_a_phrase(self):
        self.assertEqual(display(units.lyric_units("go table あい", "ja")), [["go ", "ta", "ble"], ["あ", "い"]])

    def test_long_phrases_are_chunked(self):
        self.assertEqual([len(p) for p in units.lyric_units("あ" * 40, "ja")], [18, 18, 4])

    def test_kanji_without_pykakasi_is_a_clear_error(self):
        with mock.patch.dict("sys.modules", {"pykakasi": None}):
            with self.assertRaisesRegex(core.ChartError, "pykakasi"):
                units.lyric_units("山", "ja")


class IdentityTests(unittest.TestCase):
    def test_chinese_shape_is_unchanged(self):
        self.assertEqual(units.lyric_identity("甲乙 丙", "zh"), {"phrases": ["甲乙", "丙"]})

    def test_units_match_the_chart_checker(self):
        source = units.lyric_identity("Hello little table", "en")
        step = core.beat_seconds(274)
        flat = [(text, 0) for phrase in source["units"] for text, _ in phrase]
        measured = [{"text": text, "phrase": phrase, "kind": ":", "pitch": k,
                     "start": 3 * k * step, "end": (3 * k + 2) * step} for k, (text, phrase) in enumerate(flat)]
        notes, _ = core.quantize_notes(measured, 274)
        headers = core.chart_headers({"title": "T", "artist": "A", "audio": "a.mp3"}, 274, "English")
        text = core.chart_text(notes, headers)
        self.assertEqual(core.check_chart(text, source["phrases"], 10)["notes"], 6)
        self.assertIn("#LANGUAGE:English", text)


if __name__ == "__main__":
    unittest.main()
