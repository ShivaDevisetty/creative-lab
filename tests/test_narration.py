import unittest

import narration as nr


class NarrationTests(unittest.TestCase):
    def test_split_keeps_inline_pronunciations_and_lines(self):
        script = "Hello there. Doctor [Nakamura](/nˌɑkəmˈʊɹə/) spoke! Did it work?\nNew line without stop"
        self.assertEqual(nr.split(script), ["Hello there.", "Doctor [Nakamura](/nˌɑkəmˈʊɹə/) spoke!", "Did it work?",
                                            "New line without stop"])
        self.assertEqual(nr.spoken("Doctor [Nakamura](/nˌɑkəmˈʊɹə/) spoke!"), "Doctor Nakamura spoke!")
        with self.assertRaises(ValueError):
            nr.split("x" * 601)

    def test_word_error_rate_distance(self):
        self.assertEqual(nr.distance(["a", "b", "c"], ["a", "b", "c"]), 0)
        self.assertEqual(nr.distance(["a", "b", "c"], ["a", "c"]), 1)
        self.assertEqual(nr.distance(["a", "b"], ["x", "y", "z"]), 3)
        self.assertEqual(nr.tokens("It removed 14 pauses."), ["it", "removed", "14", "pauses"])
        self.assertEqual(nr.tokens("Dr. Kim's talking-head take, sixteen LUFS"), nr.tokens("Doctor Kim's talking head take 16 LUFS"))
        self.assertEqual(nr.tokens("costs $49.99"), nr.tokens("costs $49 .99"))

    def test_timed_words_fill_gaps_between_heard_words(self):
        heard = [{"word": " Doctor", "start": 1.0, "end": 1.4}, {"word": " reviewed", "start": 2.0, "end": 2.5}]
        times = nr.timed(["Doctor", "Nakamura", "reviewed", "it."], heard, 1.0, 3.0)
        self.assertEqual(times[0], (1.0, 1.4))
        self.assertEqual(times[1], (1.4, 2.0))  # unmatched name spread over the gap
        self.assertEqual(times[2], (2.0, 2.5))
        self.assertEqual(times[3], (2.5, 3.0))
        self.assertTrue(all(b > a for a, b in times))

    def test_captions_chunk_script_words_with_times(self):
        rows = [{"text": "One two three four five six seven eight nine.", "offset": 0, "seconds": 4.5,
                 "heard_words": [{"word": w, "start": i * .5, "end": i * .5 + .4}
                                 for i, w in enumerate("one two three four five six seven eight nine".split())]}]
        caps = nr.captions(rows, chunk=7)
        self.assertEqual([len(c["words"]) for c in caps], [7, 2])
        self.assertEqual(caps[1]["text"], "eight nine.")
        self.assertEqual(caps[1]["start"], 3.5)

    def test_cache_key_changes_with_take_voice_and_speed(self):
        doc = nr.Narration(sentences=[{"text": "Hi."}])
        base = nr.key(doc, doc.sentences[0])
        self.assertNotEqual(base, nr.key(doc, nr.Sentence(text="Hi.", take=1)))
        self.assertNotEqual(base, nr.key(doc.model_copy(update={"voice": "bf_emma"}), doc.sentences[0]))
        self.assertNotEqual(base, nr.key(doc.model_copy(update={"speed": 1.1}), doc.sentences[0]))
        with self.assertRaises(ValueError):
            nr.Narration(voice="../evil")



class FilmNarrationTests(unittest.TestCase):
    def test_film_puts_narration_on_voice_bus_and_ducks_music(self):
        from unittest.mock import patch
        import studio_film
        film = studio_film.Film(seconds=5, fps=24, audio_mode="native-music", music="bed.wav", narration="narration.wav",
                                media_rights=True, shots=[{"frames": 120, "footage": "clip.mp4"}])
        facts = ([{"codec_type": "video"}, {"codec_type": "audio"}], 10.0)
        with patch.object(studio_film, "media_facts", return_value=facts):
            timeline = studio_film.assemble("demo", film)
            single = studio_film.assemble("demo", film, 1)
        self.assertEqual([(t["file"], t["bus"]) for t in timeline["audio"]], [("bed.wav", "music"), ("narration.wav", "voice")])
        self.assertEqual(timeline["mix"], {"duck": "medium"})
        self.assertNotIn("mix", single)
        self.assertEqual(len(single["audio"]), 1)
        with self.assertRaises(ValueError):
            studio_film.Film(narration="script.txt")


if __name__ == "__main__":
    unittest.main()
