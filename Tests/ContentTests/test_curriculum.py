import copy
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from audit_curriculum import audit
from build_content import make_pack, report, validate
from word_links import validate_lexemes, word_lookup
from compile_grammar import compile_manuscript
from compile_readings import compile_manuscript as compile_readings, markup_sentence
from compile_words import compile_manuscript as compile_words
import compile_course


class CurriculumDeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()
        cls.syllabus = json.loads((ROOT / "content/syllabus.json").read_text())
        cls.reference = json.loads((ROOT / "content/reference/openjlpt-grammar.json").read_text())
        manifest = json.loads((ROOT / 'content/manuscripts.json').read_text())
        declared = {r['source']: {line.split('\t')[1]
            for line in (ROOT / 'content/authoring' / r['source']).read_text().splitlines()
            if line.startswith('W\t')} for r in manifest['entries']}
        static = {w['id'] for w in cls.pack['items'] if w['kind'] == 'word'} - set().union(*declared.values())
        cls.vocabulary_contexts = compile_course.vocabulary_snapshots(manifest['entries'], manifest, static, declared)

    def manuscript_pack(self, source):
        allowed = self.vocabulary_contexts.get(source)
        if allowed is None:
            return self.pack
        return dict(self.pack, items=[w for w in self.pack['items'] if w['kind'] != 'word' or w['id'] in allowed])

    def test_additional_senses_do_not_inflate_the_word_delivery_contract(self):
        targets = [w for w in self.pack["items"] if w["kind"] == "word"]
        senses = [w for w in targets if w.get("lexemeID")]
        self.assertEqual({w["id"] for w in senses}, {"vn4960", "vn4961", "vn4962", "vn4963", "vn5s001", "vn5s002", "vn3a133", "vn4o002", "vn4o003", "vn4o007", "vn3g010", "vn3g011", "vn3i084", "vn4q001", "vn4q002", "vn4q003", "vn3l121", "vn3l122", "vn3l123", "vn3l124", "vn3m066", "vn3m067", "vn3n007", "vn4r002",
            "vn4s006", "vn4s007", "vn3p002", "vn3p003", "vn3p004", "vn3p005", "vn2b019", "vn2b020", "vn2b021", "vn2e112", "vn3s004", "vn2g077", "vn2g090", "vn3u015", "vn2k001", "vn2p024", "vn3z006", "vn2q025", "vn2q026", "vn3ab009", "vn2s076"})
        expected = len({w.get("lexemeID") or w["id"] for w in targets})
        self.assertEqual(report(self.pack)["words"], expected)
        self.assertEqual(report(self.pack)["wordTargets"], expected + len(senses))
        result = audit(self.pack, self.syllabus, self.reference)
        self.assertEqual(sum(s["actual"]["words"] for s in result["stages"]), expected)
        self.assertEqual(result["stages"][1]["required"]["words"], 1000)
        words = {w["id"]: w for w in targets}
        self.assertEqual(words["vn2s076"]["lexemeID"], "vn2s010")
        self.assertEqual(words["vn2s076"]["readingOwnerID"], "vn2s010")
        for sense in senses:
            owner = words[sense["lexemeID"]]
            same_readings = set([sense["reading"]] + sense.get("acceptedReadings", [])) == set([owner["reading"]] + owner.get("acceptedReadings", []))
            if sense["text"] == owner["text"] and same_readings:
                self.assertEqual(sense["readingOwnerID"], owner["id"])
            else:
                self.assertNotIn("readingOwnerID", sense)
                if sense["text"] != owner["text"]:
                    self.assertEqual(sense["jmdictEntryID"], owner["jmdictEntryID"])
        self.assertEqual({w["id"] for w in senses if w["text"] != words[w["lexemeID"]]["text"]},
                         {"vn4q001", "vn4q002", "vn4q003"})
        for sid, wid in [("sgn442e", "vn4960"), ("svn4641b", "vn4961"), ("svn4302a", "vn4963"),
                         ("rn4414s6", "vn5s001"), ("svn5335b", "vn5s002"), ("svn5224a", "vn5224"),
                         ("svn4i174b", "vn3a133"), ("svn4j065b", "vn3a101"),
                         ("svn4i011a", "vn4q001"), ("svn4i020b", "vn4q002")]:
            sentence = next(s for s in self.pack["sentences"] if s["id"] == sid)
            self.assertTrue(any(s["itemID"] == wid for s in sentence["segments"]), sid)

    def test_ambiguous_forms_require_explicit_ids_in_either_index_order(self):
        for items in (self.pack["items"], list(reversed(self.pack["items"]))):
            words = word_lookup(items)
            _, occurrences = markup_sentence("[抜|ぬ|@vn4869]ける。[抜|ぬ|@vn4960]ける。[抜|ぬ|@vn4961]ける。", words)
            self.assertEqual([w["itemID"] for w in occurrences], ["vn4869", "vn4960", "vn4961"])
            with self.assertRaisesRegex(ValueError, "Ambiguous word reference"):
                markup_sentence("[抜|ぬ|抜ける]ける。", words)
            with self.assertRaisesRegex(ValueError, "Unknown explicit word reference"):
                markup_sentence("[抜|ぬ|@missing-word]ける。", words)

    def test_sense_associations_reject_invalid_owners_and_different_reading_constraints(self):
        owner = dict(id="physical", kind="word", text="抱く", reading="だく", acceptedReadings=["いだく"], meaning="身体拥抱")
        sense = dict(id="abstract", kind="word", text="抱く", reading="いだく", meaning="怀有想法", lexemeID="physical")
        validate_lexemes([owner, sense])
        with self.assertRaisesRegex(AssertionError, "different reading constraints"):
            validate_lexemes([owner, dict(sense, readingOwnerID="physical")])
        for bad in [dict(sense, lexemeID="missing"), dict(sense, lexemeID="abstract"),
                    dict(sense, lexemeID=""), dict(sense, text="違う語"), dict(sense, reading="なまもの"),
                    dict(sense, meaning=owner["meaning"])]:
            with self.assertRaises(AssertionError): validate_lexemes([owner, bad])
        broken = copy.deepcopy(self.pack)
        item = next(w for w in broken["items"] if w["id"] == "vn4960")
        item["exampleSentenceIDs"] = next(w for w in broken["items"] if w["id"] == "vn4869")["exampleSentenceIDs"]
        with self.assertRaisesRegex(AssertionError, "different meaning"): validate(broken)

    def test_full_goal_is_not_shrunk_to_the_delivered_batch(self):
        requirements = self.syllabus["levels"]
        self.assertEqual([r["level"] for r in requirements], ["N5", "N4", "N3", "N2"])
        self.assertEqual(sum(r["words"] for r in requirements), 6000)
        self.assertEqual(sum(r["knowledgePoints"] for r in requirements), 400)
        self.assertEqual(sum(r["readings"] for r in requirements), 440)
        self.assertEqual(sum(r["lessons"] for r in requirements), 260)
        self.assertEqual(len(self.syllabus["readingBridges"]), 6)

    def test_invalid_pitch_readings_morae_drops_and_sources_are_rejected(self):
        for changes in [dict(dropAfter=9), dict(morae="あめ"),
                        dict(reading="あま", morae=["あ", "ま"]),
                        dict(citations=[dict(sourceID="missing", locator="invented", status="sourceChecked")])]:
            broken = copy.deepcopy(self.pack)
            word = next(w for w in broken["items"] if w["id"] == "v0083")
            word["pitchAccents"][0].update(changes)
            with self.assertRaises(AssertionError): validate(broken)

    def test_different_written_senses_need_explicit_dictionary_identity(self):
        owner = dict(id="photo", kind="word", text="撮る", reading="とる", meaning="拍照", jmdictEntryID=1298790)
        sense = dict(id="audio", kind="word", text="録る", reading="とる", meaning="录音", lexemeID="photo", jmdictEntryID=1298790)
        validate_lexemes([owner, sense])
        lookup = word_lookup([owner, sense])
        self.assertEqual(lookup["撮る"]["id"], "photo")
        self.assertEqual(lookup["録る"]["id"], "audio")
        for broken in [dict(sense, jmdictEntryID=None), dict(sense, jmdictEntryID=1),
                       dict(sense, jmdictEntryID=0), dict(sense, reading="さつ"),
                       dict(sense, readingOwnerID="photo"), dict(sense, lexemeID=None)]:
            with self.assertRaises(AssertionError): validate_lexemes([owner, broken])

    def test_compiled_written_sense_preserves_new_kanji_reading_skill(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sense.tsv"
            path.write_text("H\tN3\nL\ttest-lesson\t录音\n"
                "W\ttest-record\t録る\tとる\ttoru\t录制声音\t他动词\ttest-lesson\t拍照\t抄写\n"
                "G\ttest-record\tvn5036\nJ\ttest-record\t1298790\t义项34541：录音\n"
                "E\ttest-record\ta\t[音|おと]を[録|と|@test-record]りました。\t录了声音。\n"
                "E\ttest-record\tb\t[声|こえ]を[録|と|@test-record]って[聞|き|聞く]きました。\t录下声音后听了一遍。\n")
            batch = compile_words(path, self.pack)
        item = batch["items"][0]
        self.assertEqual((item["text"], item["reading"], item["lexemeID"], item["jmdictEntryID"]),
                         ("録る", "とる", "vn5036", 1298790))
        self.assertNotIn("readingOwnerID", item)
        self.assertEqual(len(item["exampleSentenceIDs"]), 2)
        self.assertIn("jmdict", item["sourceIDs"])

    def test_n5_reference_patterns_have_actual_teaching_and_contexts(self):
        result = audit(self.pack, self.syllabus, self.reference)
        n5 = result["stages"][0]
        self.assertEqual(n5["grammarPatterns"]["covered"], 81)
        self.assertEqual(n5["grammarPatterns"]["missing"], [])
        self.assertFalse(result["errors"])
        self.assertFalse(result["wordContextGaps"])

    def test_manuscript_compiles_to_the_committed_batch(self):
        compiled, _ = compile_manuscript(ROOT / "content/authoring/n5-structures.tsv", self.pack)
        expected = json.loads((ROOT / "content/batches/002-n5-structures.json").read_text())
        self.assertEqual(compiled, expected)
        self.assertEqual(len(compiled["items"]), 42)
        self.assertEqual(len(compiled["exercises"]), 252)

    def test_lesson_recommendation_order_preserves_beginner_progression(self):
        order = {level: index for index, level in enumerate(["N5", "N4", "N3", "N2"])}
        levels = [order[l["level"]] for l in self.pack["lessons"]]
        self.assertEqual(levels, sorted(levels))

    def test_relabeling_a_later_stage_does_not_prove_beginner_coverage(self):
        syllabus = copy.deepcopy(self.syllabus)
        syllabus["grammarCoverage"]["N5:ga-subject"]["itemIDs"] = ["g017"]
        result = audit(self.pack, syllabus, self.reference)
        self.assertIn("N5:ga-subject", result["stages"][0]["grammarPatterns"]["missing"])
        self.assertTrue(any("taught after" in e for e in result["errors"]))

    def test_duplicate_sentence_ids_are_not_distinct_contexts(self):
        pack = copy.deepcopy(self.pack)
        first = next(e for e in pack["exercises"] if e["targetID"] == "gn501")["sentenceID"]
        for exercise in pack["exercises"]:
            if exercise["targetID"] == "gn501": exercise["sentenceID"] = first
        result = audit(pack, self.syllabus, self.reference)
        self.assertIn("N5:ga-subject", result["stages"][0]["grammarPatterns"]["missing"])
        self.assertTrue(any("distinct contexts" in e for e in result["errors"]))

    def test_a_missing_mapping_stays_missing_even_with_enough_items(self):
        syllabus = copy.deepcopy(self.syllabus)
        del syllabus["grammarCoverage"]["N5:ga-subject"]
        result = audit(self.pack, syllabus, self.reference)
        self.assertGreaterEqual(result["stages"][0]["actual"]["knowledgePoints"], 60)
        self.assertIn("N5:ga-subject", result["stages"][0]["grammarPatterns"]["missing"])
        self.assertFalse(result["stages"][0]["complete"])

    def test_reading_and_word_manuscripts_match_committed_batches(self):
        for compiler, source, batch in [
            (compile_readings, "n5-readings.tsv", "003-n5-readings.json"),
            (compile_words, "n5-reading-words.tsv", "004-n5-reading-vocabulary.json"),
            (compile_words, "n5-core-words.tsv", "005-n5-core-vocabulary.json"),
            (compile_words, "n5-everyday-words.tsv", "006-n5-everyday-vocabulary.json"),
            (compile_words, "n5-numbers-and-reading-words.tsv", "007-n5-numbers-and-reading-vocabulary.json"),
            (compile_words, "n5-expanded-context-words.tsv", "008-n5-expanded-context-vocabulary.json"),
            (compile_words, "n5-scene-words.tsv", "009-n5-scene-vocabulary.json"),
            (compile_words, "n5-foundation-actions.tsv", "010-n5-foundation-actions.json")]:
            self.assertEqual(compiler(ROOT / "content/authoring" / source, self.manuscript_pack(source)),
                json.loads((ROOT / "content/batches" / batch).read_text()))

    def test_n5_reading_delivery_includes_real_heldout_questions(self):
        n5 = [r for r in self.pack["readings"] if r["level"] == "N5"]
        self.assertGreaterEqual(len(n5), 80)
        self.assertGreaterEqual(sum(r.get("purpose") == "assessment" for r in n5), 16)
        new = [r for r in n5 if r["id"].startswith("rn5")]
        self.assertEqual(len(new), 56)
        for reading in new:
            self.assertEqual(len(reading["questions"]), 2)
            self.assertEqual(len(reading["paragraphs"]), 2)
        for n in range(1, 43):
            lesson = next(l for l in self.pack["lessons"] if l["id"] == f"lgn5{n:02d}")
            self.assertEqual(lesson["readingID"], f"rn5{n:03d}")

    def test_new_homophones_keep_separate_targets_and_sense_cues(self):
        words = {w["text"]: w for w in self.pack["items"] if w["kind"] == "word"}
        for first, second in [("早い", "速い"), ("いる", "要る"), ("閉める", "締める"), ("箸", "橋"),
                ("送る", "贈る"), ("亡くなる", "無くなる")]:
            self.assertNotEqual(words[first]["id"], words[second]["id"])
            self.assertEqual(words[first]["reading"], words[second]["reading"])
            self.assertTrue(words[second].get("readingCue"), second)
        _, occurrences = markup_sentence(
            "[ネクタイ|ねくたい]を[締|し|締める]めて、[ドア|どあ]を[閉|し|閉める]めます。", words)
        self.assertEqual([w["itemID"] for w in occurrences],
            [words[t]["id"] for t in ["ネクタイ", "締める", "ドア", "閉める"]])
        _, occurrences = markup_sentence(
            "[母|はは]に[花|はな]を[贈|おく|贈る]る。[駅|えき]まで[母|はは]を[送|おく|送る]る。"
            "[祖父|そふ]が[亡|な|亡くなる]くなる。[鍵|かぎ]が[無|な|無くなる]くなる。", words)
        targets = [o["itemID"] for o in occurrences]
        self.assertEqual([t for t in targets if t in {words[w]["id"] for w in
            ["贈る", "送る", "亡くなる", "無くなる"]}],
            [words[w]["id"] for w in ["贈る", "送る", "亡くなる", "無くなる"]])

    def test_alternative_readings_are_same_sense_with_a_source(self):
        words = {w["text"]: w for w in self.pack["items"] if w["kind"] == "word"}
        for spelling, variant in [("毎月", "まいげつ"), ("毎年", "まいねん"),
                ("昨夜", "さくや"), ("一昨日", "いっさくじつ"), ("一昨年", "いっさくねん"), ("頬", "ほほ")]:
            word = words[spelling]
            self.assertIn(variant, word["acceptedReadings"])
            self.assertTrue(any(c["sourceID"] == "jmdict" and c["status"] == "reference"
                for c in word["citations"]))
        self.assertNotIn("つらい", words["辛い"].get("acceptedReadings", []))
        self.assertNotIn("つら", words["頬"].get("acceptedReadings", []))
        _, occurrences = markup_sentence("[頬|ほお]。[頬|ほほ]。[頬|つら]。", words)
        self.assertEqual([o["itemID"] for o in occurrences], [words["頬"]["id"], words["頬"]["id"], None])

    def test_new_words_cannot_claim_other_readings_of_the_same_spelling(self):
        words = word_lookup(self.pack['items'])
        segments, occurrences = markup_sentence(
            "[空|から]の[箱|はこ]。[一日|ついたち]。[方|ほう|@vn5710]。[年|ねん]。", words)
        self.assertEqual([o["itemID"] for o in occurrences],
            [None, words["箱"]["id"], None, None, None])
        self.assertIsNone(segments[0]["itemID"])
        with self.assertRaisesRegex(ValueError, 'Ambiguous word reference'):
            markup_sentence('[方|ほう]。', words)
        _, occurrences = markup_sentence("[実|じつ]は。[側|そば]に。[縁|えん]。", words)
        self.assertTrue(all(o["itemID"] is None for o in occurrences))
        _, occurrences = markup_sentence("[実|み]。[側|がわ]。[縁|ふち]。", words)
        self.assertEqual([o["itemID"] for o in occurrences], [words[t]["id"] for t in ["実", "側", "縁"]])
        _, known = markup_sentence("[何|なん]。[四|し]。[読|よ|読む]みます。", words)
        self.assertEqual([o["itemID"] for o in known],
            [words[t]["id"] for t in ["何", "四", "読む"]])
        train = next(s for s in self.pack["sentences"] if s["id"] == "sgn531e")
        self.assertIsNone(next(s for s in train["segments"] if s["text"] == "空")["itemID"])

    def test_partial_ruby_checks_pronunciation_without_losing_regular_inflections(self):
        words = word_lookup(self.pack["items"])
        _, wrong = markup_sentence("[開|ひら|@v0106]く。[止|や|@v0320]める。[空い|あい|空]ている。", words)
        self.assertTrue(all(w["itemID"] is None for w in wrong))
        fixtures = word_lookup([dict(id=t, kind="word", text=t, reading=r) for t, r in
            [("帰る", "かえる"), ("来る", "くる"), ("する", "する"), ("いい", "いい"),
             ("お嬢さん", "おじょうさん"), ("すれ違う", "すれちがう")]])
        _, correct = markup_sentence("[帰った|かえった|帰る]。[来|き|来る]た。[し|し|する]た。"
            "[良|よ|いい]かった。お[嬢|じょう|お嬢さん]さんとすれ[違|ちが|すれ違う]った。", fixtures)
        self.assertEqual([w["itemID"] for w in correct], ["帰る", "来る", "する", "いい", "お嬢さん", "すれ違う"])
        _, polite = markup_sentence("[お仕事|おしごと|仕事]。[ご予約|ごよやく|予約]。"
            "[お礼|おれい|礼]。[お開|おひら|@v0106]き。", words)
        self.assertEqual([w["itemID"] for w in polite], [words[t]["id"] for t in ["仕事", "予約", "礼"]] + [None])

    def test_reading_cues_do_not_print_the_accepted_kana_answer(self):
        for word in self.pack["items"]:
            if word["kind"] != "word" or not re.search("[一-龯]", word["text"]): continue
            cue = word.get("readingCue", "")
            for answer in [word["reading"]] + word.get("acceptedReadings", []):
                self.assertNotIn(answer, cue, word["id"])

    def test_a_new_words_own_examples_can_use_its_alternative_reading(self):
        source = "\n".join([
            "L\tlesson\t测试",
            "W\tword\t明日\tあした\tashita\t明天\t名词\tlesson\t昨天\t后天",
            "E\tword\ta\t[明日|あした]です。\t是明天。",
            "E\tword\tb\t[明日|あす]にします。\t改到明天。",
            "A\tword\tあす\tjmdict\t同义读音",
            "N\tword\t明天的两种读音。"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "words.tsv"; path.write_text(source)
            result = compile_words(path, {"items": []})
        self.assertEqual(result["items"][0]["acceptedReadings"], ["あす"])
        self.assertTrue(result["items"][0]["explanation"].endswith("明天的两种读音。"))
        for sentence in result["sentences"]:
            self.assertEqual(sentence["segments"][0]["itemID"], "word")

    def test_n5_foundation_stage_meets_its_existing_delivery_contract(self):
        n5 = audit(self.pack, self.syllabus, self.reference)["stages"][0]
        self.assertTrue(n5["complete"])
        self.assertFalse(n5["deficits"])

    def test_all_registered_manuscripts_match_batches_in_either_compile_order(self):
        normal = compile_course.compile_all()
        records = compile_course.entries()
        with patch.object(compile_course, "entries", return_value=list(reversed(records))):
            self.assertEqual(normal, compile_course.compile_all())
        for path, batch in normal.items():
            self.assertEqual(batch, json.loads(path.read_text()), path.name)

    def test_n4_stage_meets_its_delivery_contract_without_later_levels(self):
        result = audit(self.pack, self.syllabus, self.reference)
        n4 = next(stage for stage in result["stages"] if stage["level"] == "N4")
        self.assertTrue(n4["complete"])
        self.assertFalse(n4["deficits"])
        self.assertEqual(n4["grammarPatterns"]["covered"], 98)
        self.assertFalse(result["errors"])
        self.assertFalse(result["wordContextGaps"])
        # The milestone stands on its own N4 material, not later-level previews.
        foundations = copy.deepcopy(self.pack)
        for field in ["items", "lessons", "readings"]:
            foundations[field] = [row for row in foundations[field] if row["level"] in ["N5", "N4"]]
        separate = audit(foundations, self.syllabus, self.reference)
        self.assertEqual(separate["stages"][1], n4)
        self.assertFalse(separate["complete"])

    def test_new_n4_batches_keep_their_level_and_actual_contexts(self):
        for record in compile_course.entries():
            if not record["source"].startswith("n4-"): continue
            batch = json.loads((ROOT / "content/batches" / record["batch"]).read_text())
            self.assertTrue(all(i["level"] == "N4" for i in batch.get("items", []) + batch.get("lessons", [])), record["source"])
        result = audit(self.pack, self.syllabus, self.reference)
        n4 = result["stages"][1]
        self.assertEqual(n4["grammarPatterns"]["covered"], 98)
        self.assertEqual(n4["grammarPatterns"]["missing"], [])
        self.assertEqual(n4["required"]["words"], 1000)
        self.assertEqual(n4["required"]["readings"], 100)
        self.assertFalse(result["errors"])
        words = {w["id"]: w for w in self.pack["items"]}
        self.assertEqual(words["vn4037"]["register"], "较正式")
        self.assertIn("にっぽん", words["vn4026"]["acceptedReadings"])

    def test_invalid_or_late_level_headers_fail_instead_of_relabeling_content(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.tsv"
            for compiler, content in [(compile_words, "H\tN1"),
                    (compile_words, "L\tlesson\t标题\nH\tN4"),
                    (compile_manuscript, "H\tN4\nH\tN3")]:
                path.write_text(content)
                with self.assertRaises(ValueError): compiler(path, self.pack)

    def test_additional_grammar_references_propagate_and_reject_unknown_sources(self):
        path = ROOT / "content/authoring/n4-completion-structures.tsv"
        context = self.manuscript_pack(path.name)
        batch, _ = compile_manuscript(path, context)
        unit = next(i for i in batch["items"] if i["id"] == "gn439")
        self.assertIn("tufsgrammar", unit["sourceIDs"])
        related = [e for e in batch["exercises"] if e["targetID"] == unit["id"]]
        sentences = {e["sentenceID"] for e in related}
        for record in [unit] + related + [s for s in batch["sentences"] if s["id"] in sentences]:
            citation = next(c for c in record["citations"] if c["sourceID"] == "tufsgrammar")
            self.assertEqual(citation["status"], "reference")
            self.assertIn("083.html", citation["locator"])
        with tempfile.TemporaryDirectory() as directory:
            bad = Path(directory) / "grammar.tsv"
            for suffix, error in [
                ("B\tgn439\tmissing-source\tlocation\n", "Unknown grammar reference source"),
                ("B\tmissing-unit\ttufsgrammar\tlocation\n", "orphan grammar reference")]:
                bad.write_text(path.read_text() + suffix)
                with self.assertRaisesRegex(AssertionError, error): compile_manuscript(bad, context)

    def test_controlled_n4_readings_are_teachable_and_link_each_new_structure(self):
        readings = {r["id"]: r for r in self.pack["readings"] if r["id"].startswith(("rn41", "rn42", "rn43", "rn44"))}
        self.assertEqual(len(readings), 62)
        self.assertEqual(sum(r["purpose"] == "assessment" for r in readings.values()), 14)
        for reading in readings.values():
            self.assertEqual(len(reading["paragraphs"]), 2)
            self.assertEqual(len(reading["questions"]), 2)
            self.assertGreaterEqual(len(reading["sentenceIDs"]), 6)
            self.assertTrue(all(w["itemID"] is not None for w in reading["vocabulary"]), reading["id"])
        for n in range(434, 495):
            unit = f"gn{n}"
            lesson = next(l for l in self.pack["lessons"] if l["id"] == "l" + unit)
            reading = readings[lesson["readingID"]]
            self.assertEqual(reading["purpose"], "practice")
            self.assertIn(unit, reading["grammarIDs"])

    def test_first_n3_chapter_connects_teaching_to_controlled_and_heldout_reading(self):
        items = {item["id"]: item for item in self.pack["items"]}
        sentences = {sentence["id"]: sentence for sentence in self.pack["sentences"]}
        readings = {r["id"]: r for r in self.pack["readings"] if r["id"] in {f"rn{n}" for n in range(3001, 3011)}}
        self.assertEqual(len(readings), 10)
        self.assertEqual({r["id"] for r in readings.values() if r["purpose"] == "assessment"}, {"rn3009", "rn3010"})
        for reading in readings.values():
            self.assertEqual(reading["level"], "N3")
            self.assertEqual(len(reading["paragraphs"]), 2)
            self.assertEqual(len(reading["questions"]), 2)
            self.assertGreaterEqual(sum(len("".join(s["text"] for s in sentences[sid]["segments"])) for sid in reading["sentenceIDs"]), 300)
            self.assertTrue(all(w["itemID"] in items for w in reading["vocabulary"]), reading["id"])
            self.assertTrue(all(items[w["itemID"]]["level"] in ["N5", "N4", "N3"] for w in reading["vocabulary"]))
        for number in range(301, 309):
            gid = f"gn{number}"
            self.assertEqual(items[gid]["level"], "N3")
            lesson = next(l for l in self.pack["lessons"] if l["id"] == "l" + gid)
            passage = readings[lesson["readingID"]]
            self.assertEqual(passage["purpose"], "practice")
            self.assertIn(gid, passage["grammarIDs"])
        result = audit(self.pack, self.syllabus, self.reference)
        n3 = next(stage for stage in result["stages"] if stage["level"] == "N3")
        self.assertGreaterEqual(n3["actual"]["words"], 132)
        self.assertGreaterEqual(n3["grammarPatterns"]["covered"], 8)
        self.assertFalse(result["errors"])
        self.assertFalse(result["wordContextGaps"])

    def test_n3_inference_chapter_keeps_senses_and_unseen_transfer_separate(self):
        items = {item["id"]: item for item in self.pack["items"]}
        sentences = {sentence["id"]: sentence for sentence in self.pack["sentences"]}
        readings = {r["id"]: r for r in self.pack["readings"] if r["id"] in {f"rn{n}" for n in range(3011, 3031)}}
        self.assertEqual(len(readings), 20)
        self.assertEqual({r["id"] for r in readings.values() if r["purpose"] == "assessment"},
                         {f"rn{n}" for n in range(3027, 3031)})
        for passage in readings.values():
            self.assertEqual(passage["level"], "N3")
            self.assertEqual(len(passage["paragraphs"]), 2)
            self.assertEqual(len(passage["questions"]), 2)
            self.assertGreaterEqual(sum(len("".join(s["text"] for s in sentences[sid]["segments"]))
                                        for sid in passage["sentenceIDs"]), 300)
            self.assertTrue(all(w["itemID"] in items for w in passage["vocabulary"]), passage["id"])
            self.assertTrue(all(items[w["itemID"]]["level"] in ["N5", "N4", "N3"] for w in passage["vocabulary"]))
        for number in range(309, 325):
            gid = f"gn{number}"
            self.assertEqual(items[gid]["level"], "N3")
            lesson = next(l for l in self.pack["lessons"] if l["id"] == "l" + gid)
            passage = readings[lesson["readingID"]]
            self.assertEqual(passage["purpose"], "practice")
            self.assertIn(gid, passage["grammarIDs"])
        for pattern, ids in [("tte", ["gn318", "gn319"]), ("to-iu-koto-da", ["gn316", "gn317"])]:
            self.assertEqual(self.syllabus["grammarCoverage"]["N3:" + pattern]["itemIDs"], ids)
            self.assertNotEqual(items[ids[0]]["meaning"], items[ids[1]]["meaning"])
        # Lexical idioms contribute their own meaning recall, rather than being
        # excluded from the readiness denominator as if they were grammar.
        for sid, wid in [("rn3012s2", "vn4j015"), ("rn3024s2", "vn4j012"), ("rn3029s2", "vn4j012")]:
            self.assertIn(wid, [segment["itemID"] for segment in sentences[sid]["segments"]])
        self.assertNotIn(next(i["id"] for i in items.values() if i["text"] == "追う"),
                         [segment["itemID"] for segment in sentences["rn3024s5"]["segments"]])
        result = audit(self.pack, self.syllabus, self.reference)
        self.assertFalse(result["errors"])
        self.assertTrue(result["stages"][2]["complete"])

    def test_complete_course_meets_each_stage_and_bridge_independently(self):
        result = audit(self.pack, self.syllabus, self.reference)
        self.assertTrue(result["complete"], result)
        self.assertFalse(result["errors"] or result["wordContextGaps"])
        self.assertGreaterEqual(self.syllabus["minimumWordContexts"], 2)
        self.assertGreaterEqual(self.syllabus["minimumGrammarContexts"], 6)
        minimums = {
            "N5": (1000, 60, 80, 50, 16, 81),
            "N4": (1000, 80, 100, 50, 20, 98),
            "N3": (1500, 120, 120, 60, 24, 101),
            "N2": (2500, 140, 140, 100, 28, 123),
        }
        self.assertEqual([s["level"] for s in result["stages"]], list(minimums))
        for stage in result["stages"]:
            level = stage["level"]
            with self.subTest(level=level):
                self.assertTrue(stage["complete"])
                self.assertFalse(stage["deficits"])
                metrics = ["words", "knowledgePoints", "readings", "lessons", "assessments"]
                for metric, minimum in zip(metrics, minimums[level][:-1], strict=True):
                    self.assertGreaterEqual(stage["required"][metric], minimum)
                    self.assertGreaterEqual(stage["actual"][metric], stage["required"][metric])
                grammar = stage["grammarPatterns"]
                self.assertGreaterEqual(grammar["required"], minimums[level][-1])
                self.assertEqual(grammar["covered"], grammar["required"])
                self.assertFalse(grammar["missing"])
        bridges = result["readingBridges"]
        self.assertGreaterEqual(len({b["id"] for b in bridges}), 6)
        self.assertTrue(all(b["complete"] and b["actual"] >= b["required"] >= 3 for b in bridges))
        ids = [rid for b in self.syllabus["readingBridges"] for rid in b["readingIDs"]]
        self.assertEqual(len(set(ids)), len(ids))

    def test_n3_norms_chapter_preserves_function_and_reading_boundaries(self):
        items = {item["id"]: item for item in self.pack["items"]}
        sentences = {sentence["id"]: sentence for sentence in self.pack["sentences"]}
        readings = {r["id"]: r for r in self.pack["readings"] if r["id"] in {f"rn{n}" for n in range(3031, 3046)}}
        self.assertEqual(len(readings), 15)
        self.assertEqual({r["id"] for r in readings.values() if r["purpose"] == "assessment"},
                         {"rn3043", "rn3044", "rn3045"})
        for passage in readings.values():
            self.assertEqual(passage["level"], "N3")
            self.assertEqual(len(passage["paragraphs"]), 2)
            self.assertEqual(len(passage["questions"]), 2)
            self.assertGreaterEqual(sum(len("".join(s["text"] for s in sentences[sid]["segments"]))
                                        for sid in passage["sentenceIDs"]), 350)
            self.assertTrue(all(w["itemID"] in items for w in passage["vocabulary"]), passage["id"])
            self.assertTrue(all(items[w["itemID"]]["level"] in ["N5", "N4", "N3"] for w in passage["vocabulary"]))
        for number in range(325, 335):
            gid = f"gn{number}"
            lesson = next(l for l in self.pack["lessons"] if l["id"] == "l" + gid)
            passage = readings[lesson["readingID"]]
            self.assertEqual(passage["purpose"], "practice")
            self.assertIn(gid, passage["grammarIDs"])
        # Recollection and generalization are taught separately without counting
        # one reference pattern twice. Productive 方 uses its existing unit.
        self.assertEqual(self.syllabus["grammarCoverage"]["N3:mono-da"]["itemIDs"], ["gn325", "gn326"])
        self.assertNotEqual(items["gn325"]["meaning"], items["gn326"]["meaning"])
        self.assertIn("gn419", readings["rn3033"]["grammarIDs"])
        words = word_lookup(self.pack["items"])
        self.assertNotIn("言い方", words)
        _, occurrences = markup_sentence("[素振り|そぶり]。[素振り|すぶり]。[質|しつ]。[質|たち]。", words)
        self.assertEqual([w["itemID"] for w in occurrences], ["vn3d043", None, "vn3d124", None])
        for sid in ["svn3b097a", "rn3042s5"]:
            self.assertIn("vn3d122", [segment["itemID"] for segment in sentences[sid]["segments"]])
        self.assertIn("vn3e034", [segment["itemID"] for segment in sentences["sgn327f"]["segments"]])

    def test_n3_time_chapter_keeps_functions_controlled_reading_and_transfer(self):
        items = {i["id"]: i for i in self.pack["items"]}
        sentences = {s["id"]: s for s in self.pack["sentences"]}
        readings = {r["id"]: r for r in self.pack["readings"] if r["id"] in {f"rn{n}" for n in range(3046, 3066)}}
        self.assertEqual(len(readings), 20)
        self.assertEqual({r["id"] for r in readings.values() if r["purpose"] == "assessment"},
                         {f"rn{n}" for n in range(3062, 3066)})
        for passage in readings.values():
            self.assertEqual(passage["level"], "N3")
            self.assertEqual(len(passage["paragraphs"]), 2)
            self.assertEqual(len(passage["questions"]), 2)
            self.assertEqual(len(passage["sentenceIDs"]), 6)
            self.assertGreaterEqual(sum(len("".join(s["text"] for s in sentences[sid]["segments"]))
                                        for sid in passage["sentenceIDs"]), 350)
            self.assertTrue(all(w["itemID"] in items for w in passage["vocabulary"]), passage["id"])
            self.assertTrue(all(items[w["itemID"]]["level"] in ["N5", "N4", "N3"] for w in passage["vocabulary"]))
        for number in range(335, 351):
            gid = f"gn{number}"
            lesson = next(l for l in self.pack["lessons"] if l["id"] == "l" + gid)
            passage = readings[lesson["readingID"]]
            self.assertEqual(passage["purpose"], "practice")
            self.assertIn(gid, passage["grammarIDs"])
        for pattern, ids in [("you-to-suru", ["gn336", "gn337", "gn338"]),
                             ("uchi-ni", ["gn340", "gn341"]),
                             ("tokoro-ni-tokoro-e-tokoro-o", ["gn342", "gn343", "gn349", "gn350"])]:
            self.assertEqual(self.syllabus["grammarCoverage"]["N3:" + pattern]["itemIDs"], ids)
            self.assertEqual(len({items[gid]["meaning"] for gid in ids}), len(ids))

    def test_n3_relations_chapter_has_controlled_reading_and_all_four_tomoni_functions(self):
        items = {i["id"]: i for i in self.pack["items"]}
        sentences = {s["id"]: s for s in self.pack["sentences"]}
        readings = {r["id"]: r for r in self.pack["readings"] if r["id"] in {f"rn{n}" for n in range(3066, 3091)}}
        self.assertEqual(len(readings), 25)
        self.assertEqual({r["id"] for r in readings.values() if r["purpose"] == "assessment"},
                         {f"rn{n}" for n in range(3086, 3091)})
        for passage in readings.values():
            self.assertEqual(len(passage["paragraphs"]), 2)
            self.assertEqual(len(passage["questions"]), 2)
            self.assertEqual(len(passage["sentenceIDs"]), 6)
            self.assertGreaterEqual(sum(len("".join(s["text"] for s in sentences[sid]["segments"]))
                                        for sid in passage["sentenceIDs"]), 350)
            self.assertTrue(all(w["itemID"] in items for w in passage["vocabulary"]), passage["id"])
            self.assertTrue(all(items[w["itemID"]]["level"] in ["N5", "N4", "N3"] for w in passage["vocabulary"]))
        for number in range(351, 377):
            gid = f"gn{number}"
            lesson = next(l for l in self.pack["lessons"] if l["id"] == "l" + gid)
            passage = readings[lesson["readingID"]]
            self.assertEqual(passage["purpose"], "practice")
            self.assertIn(gid, passage["grammarIDs"])
        for pattern, ids in [("ni-taishite", ["gn351", "gn352", "gn353"]),
                             ("ni-yotte-ni-yoru", ["gn354", "gn355", "gn356", "gn357"]),
                             ("to-tomo-ni", ["gn366", "gn367", "gn375", "gn376"])]:
            self.assertEqual(self.syllabus["grammarCoverage"]["N3:" + pattern]["itemIDs"], ids)
            self.assertEqual(len({items[gid]["meaning"] for gid in ids}), len(ids))
        for sid, target in [("rn3068s2", "vn4j012"), ("rn3078s6", "vn4426"), ("rn3087s6", "vn4426")]:
            self.assertIn(target, [s["itemID"] for s in sentences[sid]["segments"]], sid)

    def test_relations_vocabulary_preserves_senses_and_does_not_count_a_repeat(self):
        items = {i["id"]: i for i in self.pack["items"]}
        sentences = {s["id"]: s for s in self.pack["sentences"]}
        self.assertNotIn("vn3i143", items)  # 時間帯 already exists as vn3f151.
        self.assertEqual(items["vn3i084"]["lexemeID"], "vn5246")
        self.assertEqual(items["vn3i084"]["readingOwnerID"], "vn5246")
        for sid in ["svn5246a", "svn5246b", "sgn482c", "sgn490a", "rn4114s4"]:
            self.assertIn("vn5246", [s["itemID"] for s in sentences[sid]["segments"]])
            self.assertNotIn("vn3i084", [s["itemID"] for s in sentences[sid]["segments"]])
        for sid in ["rn3078s4", "rn3082s6"]:
            self.assertIn("vn3i084", [s["itemID"] for s in sentences[sid]["segments"]])
        for sid, surface in [("svn5424a", "新鮮"), ("svn4605b", "会計"), ("svn3f056b", "電子")]:
            self.assertIsNone(next(s["itemID"] for s in sentences[sid]["segments"] if s["text"] == surface))
        lookup = word_lookup(self.pack["items"])
        with self.assertRaisesRegex(ValueError, "Ambiguous word reference"):
            markup_sentence("[つ|つ|つける]けます。", lookup)
        _, occurrences = markup_sentence("[出所|しゅっしょ]。[出所|でどこ]。[後日|ごにち]。[行き先|ゆきさき]。", lookup)
        self.assertEqual([w["itemID"] for w in occurrences], ["vn3i023", "vn3i023", "vn3i065", "vn3i052"])
        self.assertNotIn("いちじょう", items["vn3i120"].get("acceptedReadings", []))
        self.assertNotIn("ほどける", items["vn3i164"].get("acceptedReadings", []))

    def test_condition_words_do_not_claim_untaught_senses_in_existing_contexts(self):
        sentences = {s["id"]: s for s in self.pack["sentences"]}
        for sid, surface in [("svn6132b", "骨"), ("svn4i171b", "針"),
                             ("svn3d075b", "注"), ("svn3h067a", "通"),
                             ("svn3h110a", "限"), ("svn3b043b", "限"),
                             ("svn3j089a", "流"), ("svn3j152b", "払")]:
            segment = next(s for s in sentences[sid]["segments"] if s["text"] == surface)
            self.assertIsNone(segment["itemID"], (sid, surface))
        for sid, target in [("svn4648a", "vn3j175"), ("svn4833a", "vn3j167"),
                            ("svn3j163b", "vn3j163"), ("svn3j165b", "vn5224"),
                            ("svn3j185a", "vn4963"), ("svn3j189a", "vn5s001")]:
            self.assertIn(target, [s["itemID"] for s in sentences[sid]["segments"]], sid)

    def test_condition_word_readings_require_the_taught_sense_and_written_form(self):
        lookup = word_lookup(self.pack["items"])
        for markup, target in [("[悪口|わるくち]", "vn3j048"), ("[悪口|あっこう]", "vn3j048"),
                               ("[命|めい]", "vn3j055"), ("[陸|おか]", "vn3j132"),
                               ("[革|つくりかわ]", "vn3j146"), ("[鉄|くろがね]", "vn3j149"),
                               ("[粉|こ]", "vn3j151"), ("[肌|はだえ]", "vn3j160"),
                               ("[尻|けつ]", "vn3j164"), ("[注ぐ|つぐ]", "vn3j175"),
                               ("[国境|くにざかい]", "vn3j178")]:
            _, occurrences = markup_sentence(markup, lookup)
            self.assertEqual(occurrences[0]["itemID"], target, markup)
        for markup in ["[綿|わた]", "[作物|さくぶつ]", "[利益|りやく]", "[境|きょう]",
                       "[国境|こっかい]", "[革|つくりがわ]", "[陸|ろく]", "[埃|あい]"]:
            _, occurrences = markup_sentence(markup, lookup)
            self.assertIsNone(occurrences[0]["itemID"], markup)

    def test_condition_chapter_keeps_functions_readiness_and_fresh_assessments_separate(self):
        items = {i["id"]: i for i in self.pack["items"]}
        sentences = {s["id"]: s for s in self.pack["sentences"]}
        readings = {r["id"]: r for r in self.pack["readings"]
                    if r["id"] in {f"rn{n}" for n in range(3091, 3111)}}
        self.assertEqual(len(readings), 20)
        self.assertEqual({r["id"] for r in readings.values() if r["purpose"] == "assessment"},
                         {f"rn{n}" for n in range(3107, 3111)})
        for r in readings.values():
            self.assertEqual(len(r["paragraphs"]), 2)
            self.assertEqual(len(r["sentenceIDs"]), 6)
            self.assertEqual(len(r["questions"]), 2)
            self.assertGreaterEqual(sum(len("".join(x["text"] for x in sentences[sid]["segments"]))
                                        for sid in r["sentenceIDs"]), 350)
            self.assertTrue(all(w["itemID"] in items for w in r["vocabulary"]), r["id"])
            self.assertTrue(all(items[w["itemID"]]["level"] in ["N5", "N4", "N3"] for w in r["vocabulary"]))
        for n in range(1, 38):
            gid = f"gn3a{n:03d}"
            lesson = next(l for l in self.pack["lessons"] if l["id"] == "l" + gid)
            r = readings[lesson["readingID"]]
            self.assertEqual(r["purpose"], "practice")
            self.assertIn(gid, r["grammarIDs"])
        for pattern, numbers in [("ni-shite-mo", [9, 10, 29, 30]),
                                 ("tatte-datte", [12, 31, 34]),
                                 ("wari-ni-wari-ni-wa", [18, 19, 33]),
                                 ("nanka-nante", [26, 27, 28, 37, 32]),
                                 ("kke", [22, 35]), ("masu-you-ni", [23, 36])]:
            self.assertEqual(self.syllabus["grammarCoverage"]["N3:" + pattern]["itemIDs"],
                             [f"gn3a{n:03d}" for n in numbers])
        for sid, wid in [("rn3094sa", "vn4o008"), ("rn3095sc", "vn4o003"),
                         ("rn3097sc", "vn4j019"), ("rn3102sb", "vn5s002"),
                         ("rn3104sd", "v0323"), ("rn3106sd", "vn3i084")]:
            self.assertIn(wid, [s["itemID"] for s in sentences[sid]["segments"]], sid)

    def test_condition_prerequisites_do_not_merge_homophones_or_untaught_readings(self):
        lookup = word_lookup(self.pack["items"])
        for markup, wid in [("[行き届く|ゆきとどく]", "vn3k007"), ("[巻|まき]", "vn3k009"),
                            ("[徒歩|かち]", "vn3k017"), ("[短冊|たんじゃく]", "vn3k028"),
                            ("[平日|ひらび]", "vn3k039"), ("[配達|はいだつ]", "vn3k068")]:
            _, occurrences = markup_sentence(markup, lookup)
            self.assertEqual(occurrences[0]["itemID"], wid, markup)
        for markup in ["[人気|ひとけ]", "[人気|じんき]", "[様々|さまさま]", "[名簿|みょうぶ]",
                       "[冊子|そうし]", "[埋める|うずめる]", "[空間|あきま]"]:
            _, occurrences = markup_sentence(markup, lookup)
            self.assertIsNone(occurrences[0]["itemID"], markup)
        _, occurrences = markup_sentence("[個々|ここ]と[ここ|ここ]。[いつか|いつか]。", lookup)
        self.assertEqual([w["itemID"] for w in occurrences], ["vn3k056", "vn5307", "vn3k031"])
        sentence = next(s for s in self.pack["sentences"] if s["id"] == "svn5748b")
        self.assertIsNone(next(s["itemID"] for s in sentence["segments"] if s["text"] == "そんな"))

    def test_receive_senses_and_untaught_physical_senses_stay_separate(self):
        items = {i["id"]: i for i in self.pack["items"]}
        sentences = {s["id"]: s for s in self.pack["sentences"]}
        for target, owner in [("vn4o007", "vn6159"), ("vn3g011", "vn6159"), ("vn3g010", "vn6157")]:
            self.assertEqual(items[target]["lexemeID"], owner)
            self.assertEqual(items[target]["readingOwnerID"], owner)
        for sid, target in [("rn4201s4", "vn4o007"), ("sgn330f", "vn3g010"),
                            ("rn3048s2", "vn3g010"), ("sgn347e", "vn3g011")]:
            self.assertIn(target, [s["itemID"] for s in sentences[sid]["segments"]])
        for sid, surface in [("svn5563a", "削"), ("svn4575a", "流")]:
            self.assertIsNone(next(s["itemID"] for s in sentences[sid]["segments"] if s["text"] == surface))
        for sid in ["sgn311c", "sgn332a"]:
            self.assertIn(dict(text="十分", reading="じゅっぷん", itemID="vn5031"), sentences[sid]["segments"])

    def test_hiraku_contexts_do_not_borrow_aku_or_another_hiraku_meaning(self):
        items = {item["id"]: item for item in self.pack["items"]}
        sentences = {sentence["id"]: sentence for sentence in self.pack["sentences"]}
        self.assertEqual(items["v0106"]["reading"], "あく")
        self.assertEqual(items["vn4o001"]["reading"], "ひらく")
        self.assertNotIn("lexemeID", items["vn4o001"])
        for target in ["vn4o002", "vn4o003"]:
            self.assertEqual(items[target]["lexemeID"], "vn4o001")
            self.assertEqual(items[target]["readingOwnerID"], "vn4o001")
        for sid, target in [("svn4341a", "vn4o002"), ("rn4115s1", "vn4o002"),
                            ("rn3012s1", "vn4o002"), ("rn3021s6", "vn4o002"),
                            ("rn3034s1", "vn4o001"), ("rn3035s5", "vn4o003")]:
            self.assertIn(target, [segment["itemID"] for segment in sentences[sid]["segments"]])
            self.assertNotIn("v0106", [segment["itemID"] for segment in sentences[sid]["segments"]])
        for sid in ["sxv01061", "sxv01062", "sxv01591"]:
            for segment in sentences[sid]["segments"]:
                if segment["text"] == "開き": self.assertEqual(segment["reading"], "あき")
                if segment["text"] == "九": self.assertEqual(segment["reading"], "く")
        with self.assertRaisesRegex(ValueError, "Ambiguous word reference"):
            markup_sentence("[開|ひら|開く]く。", word_lookup(self.pack["items"]))

    def test_telephone_answering_uses_its_own_target_including_omitted_object(self):
        items = {i["id"]: i for i in self.pack["items"]}
        phone = next(i for i in items.values() if i["text"] == "電話に出る")
        exit_word = next(i for i in items.values() if i["text"] == "出る")
        self.assertNotEqual(phone["id"], exit_word["id"])
        self.assertEqual(exit_word["meaning"], "出去；离开")
        for sid in ["sgn530e", "sgn417d", "rn4011s2", "rn4013s3"]:
            sentence = next(s for s in self.pack["sentences"] if s["id"] == sid)
            self.assertTrue(any(s["itemID"] == phone["id"] for s in sentence["segments"]), sid)
            self.assertFalse(any(s["itemID"] == exit_word["id"] for s in sentence["segments"]), sid)
        departure = next(s for s in self.pack["sentences"] if s["id"] == "rn4007s1")
        self.assertTrue(any(s["itemID"] == exit_word["id"] for s in departure["segments"]))

    def test_registry_cannot_silently_omit_a_new_manuscript(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); folder = root / "content/authoring"; folder.mkdir(parents=True)
            (folder / "unregistered.tsv").write_text("H\tN4\n")
            (root / "content/manuscripts.json").write_text(json.dumps(dict(version=1, entries=[], staticBatches=[])))
            with patch.object(compile_course, "ROOT", root), self.assertRaisesRegex(AssertionError, "Unregistered"):
                compile_course.entries()

    def test_new_n4_readings_keep_assessments_and_unknown_senses_separate(self):
        new = [r for r in self.pack["readings"] if r["id"].startswith("rn40")]
        self.assertGreaterEqual(len(new), 20)
        self.assertGreaterEqual(sum(r["purpose"] == "assessment" for r in new), 4)
        for reading in new:
            self.assertEqual(len(reading["questions"]), 2)
            self.assertEqual(len(reading["paragraphs"]), 2)
        ordinary_out = next(w["id"] for w in self.pack["items"] if w["kind"] == "word" and w["text"] == "出る")
        for sid in ["rn4011s2", "rn4013s3"]:
            sentence = next(s for s in self.pack["sentences"] if s["id"] == sid)
            response = next(s for s in sentence["segments"] if "出" in s["text"])
            self.assertNotEqual(response["itemID"], ordinary_out, "An exit-word review does not prove the telephone-answering sense")

    def test_heldout_sentences_cannot_become_word_examples(self):
        pack = copy.deepcopy(self.pack)
        pack["items"][0]["exampleSentenceIDs"].append("rn5045s1")
        result = audit(pack, self.syllabus, self.reference)
        self.assertTrue(any("Held-out sentence leaked" in e for e in result["errors"]))
        self.assertFalse(result["complete"])

    def test_same_text_under_another_id_cannot_leak_heldout_sentences(self):
        pack = copy.deepcopy(self.pack)
        original = next(s for s in pack["sentences"] if s["id"] == "rn5045s1")
        duplicate = copy.deepcopy(original); duplicate["id"] = "leakcopy"
        pack["sentences"].append(duplicate)
        pack["items"][0]["exampleSentenceIDs"].append("leakcopy")
        self.assertTrue(any("leakcopy" in e for e in audit(pack, self.syllabus, self.reference)["errors"]))

    def test_proper_names_and_grammar_are_not_false_word_mastery(self):
        words = {"森": dict(id="forest", text="森"), "本": dict(id="book", text="本")}
        _, occurrences = markup_sentence("[森|もり|?]で[本|ほん]を[読|よ|読む]みます。[方|ほう|-]", words)
        self.assertEqual(occurrences[0], dict(text="森", itemID=None))
        self.assertEqual(occurrences[1], dict(text="本", itemID="book"))
        self.assertEqual(occurrences[2], dict(text="読む", itemID=None))
        self.assertEqual(len(occurrences), 3)

    def test_historical_exposure_cannot_be_undone_by_deleting_references(self):
        retired = {r["id"]: r for r in self.syllabus["retiredAssessments"]}
        self.assertEqual(set(retired), {"r036", "r039"})
        pack = copy.deepcopy(self.pack)
        for reading in pack["readings"]:
            if reading["id"] == "r039": reading["purpose"] = "assessment"
        result = audit(pack, self.syllabus, self.reference)
        self.assertTrue(any("Historically exposed assessment must stay retired: r039" == e for e in result["errors"]))
