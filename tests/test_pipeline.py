"""Unit tests for the pure parts of the pipeline (no ffmpeg/whisper needed)."""
import unittest

from montage import build, cuts, plan, transcribe


def w(text, start, end):
    return {"text": text, "start": start, "end": end}


class CutsTest(unittest.TestCase):
    def test_keep_segments_removes_silences_with_padding(self):
        segs = cuts.keep_segments(10.0, [(2.0, 4.0), (7.0, 8.0)], pad=0.1, min_keep=0.2)
        self.assertEqual(segs, [(0.0, 2.1), (3.9, 7.1), (7.9, 10.0)])

    def test_keep_segments_without_silence_keeps_everything(self):
        self.assertEqual(cuts.keep_segments(5.0, []), [(0.0, 5.0)])

    def test_keep_segments_merges_pads_that_overlap(self):
        segs = cuts.keep_segments(4.0, [(1.0, 1.1)], pad=0.1, min_keep=0.2)
        self.assertEqual(segs, [(0.0, 4.0)])

    def test_remap_time_snaps_into_next_segment(self):
        segs = [(0.0, 2.0), (3.0, 5.0)]
        self.assertAlmostEqual(cuts.remap_time(1.0, segs), 1.0)
        self.assertAlmostEqual(cuts.remap_time(2.5, segs), 2.0)
        self.assertAlmostEqual(cuts.remap_time(4.0, segs), 3.0)

    def test_parse_silences_closes_open_silence_at_end(self):
        stderr = "silence_start: 1.5\nsilence_end: 2.0 | x\nsilence_start: 9.0\n"
        self.assertEqual(cuts.parse_silences(stderr, 10.0), [(1.5, 2.0), (9.0, 10.0)])

    def test_cut_filter_has_one_concat_input_per_segment(self):
        f = cuts.build_cut_filter([(0.0, 1.0), (2.0, 3.0)])
        self.assertIn("concat=n=2:v=1:a=1", f)


class TranscribeTest(unittest.TestCase):
    def test_parse_drops_non_word_tokens(self):
        data = {"transcription": [
            {"text": " [музыка]", "offsets": {"from": 0, "to": 500}},
            {"text": " Привет мир", "offsets": {"from": 500, "to": 1500}},
        ]}
        self.assertEqual(transcribe.parse_whisper_json(data), [w("Привет мир", 0.5, 1.5)])

    def test_parse_drops_music_markers(self):
        data = {"transcription": [{"text": " *music*", "offsets": {"from": 0, "to": 23000}}]}
        self.assertEqual(transcribe.parse_whisper_json(data), [])

    def test_parse_drops_hallucinated_subtitle_credits(self):
        data = {"transcription": [
            {"text": " Редактор субтитров А.Семкин Корректор А.Егорова", "offsets": {"from": 0, "to": 23000}},
            {"text": " Продолжение следует...", "offsets": {"from": 23000, "to": 25000}},
        ]}
        self.assertEqual(transcribe.parse_whisper_json(data), [])

    def test_number_groups_are_glued_back(self):
        self.assertEqual(transcribe.join_number_groups(["всего", "4", "990", "тенге."]), ["всего", "4990", "тенге."])
        self.assertEqual(transcribe.join_number_groups(["1", "250", "000."]), ["1250000."])
        self.assertEqual(transcribe.join_number_groups(["8", "уроков"]), ["8", "уроков"])

    def test_split_into_words_spreads_time_by_length(self):
        words = transcribe.split_into_words([w("аа бббб", 0.0, 1.0)])
        self.assertEqual([x["text"] for x in words], ["аа", "бббб"])
        self.assertAlmostEqual(words[0]["end"], 3 / 8, places=3)
        self.assertAlmostEqual(words[1]["end"], 1.0, places=3)


class PlanTest(unittest.TestCase):
    def test_number_formatting_uses_thin_spaces(self):
        self.assertEqual(plan.format_number("4980"), "4 980")
        self.assertEqual(plan.format_number("1250000"), "1 250 000")
        self.assertEqual(plan.format_number("8"), "8")

    def test_price_needs_currency_or_three_digits(self):
        self.assertTrue(plan.is_price("4980", None))
        self.assertTrue(plan.is_price("5", "₸"))
        self.assertFalse(plan.is_price("8", None))

    def test_price_group_shows_currency_symbol(self):
        words = [w("Всего", 0, 0.3), w("за", 0.3, 0.4), w("4980", 0.4, 1.0), w("тенге.", 1.0, 1.5)]
        p = plan.build_plan(words, 2.0, "cut.mp4")
        g = p["groups"][0]
        self.assertEqual(g["kind"], "price")
        self.assertEqual(g["accent"]["text"], "4 980 ₸")
        self.assertEqual([x["text"] for x in g["line1"]], ["Всего", "за"])

    def test_groups_break_on_punctuation_and_never_overlap(self):
        words = [w("Один", 0, 0.3), w("два.", 0.3, 0.6), w("Три", 0.6, 0.7), w("четыре", 0.7, 1.0)]
        groups = plan.build_plan(words, 1.5, "cut.mp4")["groups"]
        self.assertEqual(len(groups), 2)
        for a, b in zip(groups, groups[1:]):
            self.assertLessEqual(a["end"], b["start"])

    def test_first_caption_does_not_start_at_zero(self):
        groups = plan.build_plan([w("Привет", 0.0, 0.5)], 1.0, "cut.mp4")["groups"]
        self.assertGreaterEqual(groups[0]["start"], 0.1)

    def test_accent_kinds_alternate(self):
        words = [w("первое.", 0, 0.5), w("второе.", 0.5, 1.0), w("третье.", 1.0, 1.5)]
        kinds = [g["kind"] for g in plan.build_plan(words, 2.0, "cut.mp4")["groups"]]
        self.assertEqual(kinds, ["script", "bold", "script"])


class BuildTest(unittest.TestCase):
    def test_fit_size_shrinks_long_words(self):
        self.assertEqual(build.fit_size("да", 128, "bold"), 128)
        self.assertLess(build.fit_size("сверхдлинноеслово", 128, "bold"), 128)

    def test_sfx_overlapping_cues_get_separate_lanes(self):
        p = {"duration": 5.0, "groups": [
            {"kind": "price", "start": 1.0, "end": 3.0, "accent": {"text": "1", "start": 1.05}},
        ]}
        cues = build.plan_sfx(p, {"whoosh-short.mp3": 0.5, "pop.mp3": 0.3})
        self.assertEqual(len(cues), 2)
        self.assertNotEqual(cues[0]["lane"], cues[1]["lane"])

    def test_captions_html_escapes_text_and_registers_timeline(self):
        p = plan.build_plan([w("<b>опасно</b>", 0.2, 0.8)], 1.0, "cut.mp4")
        html = build.captions_html(p)
        self.assertNotIn("<b>опасно", html)
        self.assertIn('window.__timelines["captions"]', html)


if __name__ == "__main__":
    unittest.main()
