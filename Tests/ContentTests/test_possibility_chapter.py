import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from audit_curriculum import audit
from build_content import make_pack
from check_n2_possibility import check_sources, check_prior_changes, source_batches, handoff_data, IDS, READING_IDS
from check_n2_motion import check_prior_changes as check_motion_history


class PossibilityChapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make_pack()

    def test_functions_have_practice_witnesses_and_heldout_questions_have_evidence(self):
        proof = check_sources()
        self.assertTrue(proof["registered"])
        self.assertEqual((proof["wordRoots"], proof["n3FoundationRoots"], proof["n2Roots"]), (15, 2, 13))
        self.assertEqual((proof["grammarFunctions"], proof["referencePatterns"], proof["grammarContexts"]), (12, 13, 72))
        self.assertEqual((proof["practiceReadings"], proof["assessments"], proof["readingQuestions"]), (8, 2, 20))
        self.assertEqual((proof["oldSourcesChecked"], proof["appliedOldAssociations"], proof["oldHeldoutLeaks"]), (105, 2, 0))
        self.assertTrue(all(p["japaneseCharacters"] >= 350 and p["unlinkedOccurrences"] == 0 for p in proof["passageChecks"]))
        self.assertEqual(proof["independentLanguageReviews"], 0)
        self.assertFalse(proof["nativeIOSCompiled"])

    def test_exact_reconstruction_rejects_historical_edits_and_new_answer_or_binding_changes(self):
        self.assertTrue(check_prior_changes(self.pack)["oldCollectionsPreservedExceptReviewedLinks"])
        for field in ["translation", "association", "answer"]:
            changed = copy.deepcopy(self.pack)
            old = next(s for s in changed["sentences"] if s["id"] == "svn3b030a")
            if field == "translation":
                old["translation"] = "Unreviewed historical edit"
            elif field == "association":
                next(s for s in old["segments"] if s["itemID"] == "vn3w001")["itemID"] = None
            else:
                question = next(r for r in changed["readings"] if r["id"] == "rn2409")["questions"][0]
                question["answerIndex"] = (question["answerIndex"] + 1) % len(question["choices"])
            with self.subTest(field=field), self.assertRaises(AssertionError):
                check_prior_changes(changed)

    def test_older_motion_check_cannot_hide_a_change_in_the_newest_chapter(self):
        self.assertTrue(check_motion_history(self.pack)["subsequentPossibilityVerified"])
        changed = copy.deepcopy(self.pack)
        passage = next(r for r in changed["readings"] if r["id"] == "rn2410")
        next(s for s in changed["sentences"] if s["id"] == passage["sentenceIDs"][0])["translation"] = "Hidden new edit"
        with self.assertRaises(AssertionError):
            check_motion_history(changed)

    def test_assessments_remain_unexposed_and_completion_requirements_are_preserved(self):
        heldout = {sid for r in self.pack["readings"] if r["id"] in READING_IDS[-2:] for sid in r["sentenceIDs"]}
        self.assertEqual(len(heldout), 12)
        self.assertTrue(all(not heldout.intersection(i.get("exampleSentenceIDs", [])) for i in self.pack["items"]))
        self.assertTrue(all(e["sentenceID"] not in heldout for e in self.pack["exercises"]))
        self.assertTrue(all(l.get("readingID") not in READING_IDS[-2:] and not heldout.intersection(l["sentenceIDs"]) for l in self.pack["lessons"]))
        syllabus = json.loads(handoff_data("content/syllabus.json"))
        self.assertEqual(syllabus["grammarCoverage"]["N2:mai"]["itemIDs"], IDS[9:11])
        actual = audit(source_batches()[0], syllabus, json.loads((ROOT / "content/reference/openjlpt-grammar.json").read_text()))
        n2 = actual["stages"][-1]
        self.assertEqual(n2["required"], dict(words=2500, knowledgePoints=140, readings=140, lessons=100, assessments=28))
        self.assertEqual(n2["grammarPatterns"]["required"], 123)
        self.assertEqual(n2["actual"], dict(words=547, knowledgePoints=60, readings=46, lessons=153, assessments=10))
        self.assertEqual([(b["actual"], b["required"]) for b in actual["readingBridges"]], [(3, 3)] + [(0, 3)] * 5)
        self.assertFalse(actual["complete"])
        self.assertFalse(actual["errors"])
