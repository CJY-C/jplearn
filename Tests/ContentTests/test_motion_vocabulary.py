import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from build_content import make_pack
from check_n2_motion import check_sources, check_prior_changes, previous, RESOURCE
from check_dialogue_bridge import check_prior_changes as check_dialogue_history


class MotionVocabularyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()

    def test_new_contexts_keep_prior_grade_words_and_heldout_text_isolated(self):
        proof = check_sources()
        self.assertEqual(proof["earlierBackfills"], {"N5": 2, "N4": 5, "N3": 8})
        self.assertEqual(proof["newN2Roots"], proof["newRoots"] - 15)
        self.assertTrue(proof["allMarkedWordsLearnable"])
        self.assertEqual((proof["laterStageContextWords"], proof["oldHeldoutLeaks"]), (0, 0))
        self.assertEqual(proof["independentLanguageReviews"], 0)
        self.assertFalse(proof["nativeIOSCompiled"])

    def test_reconstruction_rejects_old_translation_binding_and_new_answer_changes(self):
        self.assertTrue(check_prior_changes(self.pack)["oldCollectionsPreservedExceptReviewedLinks"])
        for field in ["translation", "association", "answer"]:
            changed = copy.deepcopy(self.pack)
            sentence = next(s for s in changed["sentences"] if s["id"] == "svn5965b")
            if field == "translation":
                sentence["translation"] = "Unreviewed alteration"
            elif field == "association":
                next(s for s in sentence["segments"] if s["itemID"] == "vn5u001")["itemID"] = "vn5965"
            else:
                question = next(e for e in changed["exercises"] if e["targetID"] == "vn2i001")
                question["answerIndex"] = (question["answerIndex"] + 1) % len(question["choices"])
            with self.subTest(field=field), self.assertRaises(AssertionError):
                check_prior_changes(changed)

    def test_older_dialogue_check_validates_live_data_before_its_frozen_handoff(self):
        self.assertTrue(check_dialogue_history(self.pack)["subsequentMotionVerified"])
        changed = copy.deepcopy(self.pack)
        next(s for s in changed["sentences"] if s["id"] == "rnbd001sc")["translation"] = "Hidden change"
        with self.assertRaises(AssertionError):
            check_dialogue_history(changed)

    def test_neck_example_only_gains_the_two_reviewed_word_associations(self):
        before = next(s for s in json.loads(previous(RESOURCE))["sentences"] if s["id"] == "svn5965b")
        expected = copy.deepcopy(before)
        for segment in expected["segments"]:
            if segment["text"] in {"マフラー", "巻"}:
                self.assertIsNone(segment["itemID"])
                segment["itemID"] = {"マフラー": "vn5u002", "巻": "vn5u001"}[segment["text"]]
        current = next(s for s in self.pack["sentences"] if s["id"] == "svn5965b")
        self.assertEqual(current, expected)
        self.assertEqual(check_prior_changes(self.pack)["changedSentences"], 26)
