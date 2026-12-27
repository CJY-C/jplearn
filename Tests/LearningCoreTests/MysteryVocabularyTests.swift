import XCTest
@testable import LearningCore

final class MysteryVocabularyTests: XCTestCase {
    func testBothInflectionsOfSuspicionLeadToTheSameVerb() throws {
        let pack = try ContentPack.bundled()
        for (suffix, surface, reading) in [("a", "怪しん", "あやしん"), ("b", "怪し", "あやし")] {
            let sentence = try XCTUnwrap(pack.sentence("svn2mt011" + suffix))
            let part = try XCTUnwrap(sentence.segments.first { $0.text == surface })
            XCTAssertEqual(part.itemID, "vn2mt011")
            XCTAssertEqual(part.reading, reading)
            let owner = try XCTUnwrap(part.itemID)
            XCTAssertEqual(pack.item(owner)?.text, "怪しむ")
        }
    }

    func testIdenticalNounsCannotReplaceThePredicateInADetectiveStory() throws {
        let pack = try ContentPack.bundled()
        for (suffix, surface, lemma) in [
            ("043b", "答え", "答える"), ("048a", "感じ", "感じる"),
            ("011b", "話", "話"), ("038b", "話し", "話す")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2mt" + suffix))
            let part = try XCTUnwrap(sentence.segments.first { $0.text == surface })
            let owner = try XCTUnwrap(part.itemID)
            XCTAssertEqual(pack.item(owner)?.text, lemma)
        }
    }

    func testTestimonyExamplesKeepTheirOriginalSpokenFormWithoutGivingAwayReadings() throws {
        let pack = try ContentPack.bundled()
        for number in 1...80 {
            let id = String(format: "vn2mt%03d", number)
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + id + suffix))
                let parts = sentence.segments.filter { $0.itemID == id }
                XCTAssertEqual(parts.count, 1)
                let segment = try XCTUnwrap(parts.first)
                XCTAssertFalse(ReadingAnnotations.isVisible(segment))
                XCTAssertTrue(ReadingAnnotations.isVisible(segment, showAnnotations: true))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
            }
        }
    }
}
