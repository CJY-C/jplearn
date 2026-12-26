import XCTest
@testable import LearningCore

final class KinVocabularyTests: XCTestCase {
    func testTimeAndRelationshipWordsRequireDistinctReadings() throws {
        let pack = try ContentPack.bundled()
        for (suffix, reading, wrong) in [
            ("007", "ひとりっこ", "ひとりむすめ"), ("008", "ひとりむすめ", "ひとりっこ"),
            ("012", "せいご", "しご"), ("066", "せいぜん", "せいご"), ("068", "しご", "せいご"),
            ("046", "わがいえ", "わがけ"), ("052", "じょうじゅう", "えいじゅう"),
            ("074", "はかまいり", "ぼさん"), ("080", "ひとりぼっち", "ひとりぽっち")
        ] {
            let item = try XCTUnwrap(pack.item("vn2kl" + suffix))
            let variants = item.acceptedReadings ?? []
            XCTAssertTrue(AnswerChecker.matches(reading, reading: item.reading, alternatives: variants))
            XCTAssertFalse(AnswerChecker.matches(wrong, reading: item.reading, alternatives: variants))
        }
    }

    func testPerformAndGoRemainDistinctInTheSameWrittenPastTense() throws {
        let pack = try ContentPack.bundled()
        for (suffix, reading, owner) in [("001a", "おこな", "vn4037"), ("035b", "い", "v0030"),
                                          ("070b", "おこな", "vn4037"), ("074a", "い", "v0030")] {
            let sentence = try XCTUnwrap(pack.sentence("svn2kl" + suffix))
            XCTAssertTrue(sentence.text.hasSuffix("行った。"))
            let part = try XCTUnwrap(sentence.segments.first { $0.text == "行" })
            XCTAssertEqual(part.itemID, owner)
            XCTAssertEqual(part.reading, reading)
        }
    }

    func testFamilyExamplesPreserveTheSpokenSurfaceAndHideReadingsUntilRequested() throws {
        let pack = try ContentPack.bundled()
        for number in 1...80 {
            let id = String(format: "vn2kl%03d", number)
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + id + suffix))
                let parts = sentence.segments.filter { $0.itemID == id }
                XCTAssertEqual(parts.count, 1)
                let word = try XCTUnwrap(parts.first)
                XCTAssertFalse(ReadingAnnotations.isVisible(word))
                XCTAssertTrue(ReadingAnnotations.isVisible(word, showAnnotations: true))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
            }
        }
    }
}
