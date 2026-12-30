import XCTest
@testable import LearningCore

final class RelationshipVocabularyTests: XCTestCase {
    func testIdenticalRegretSegmentsLeadToTheNounOrVerbInContext() throws {
        let pack = try ContentPack.bundled()
        for (suffix, lemma) in [("091a", "悔い"), ("091b", "悔い"), ("092a", "悔いる")] {
            let sentence = try XCTUnwrap(pack.sentence("svn2re" + suffix))
            let stem = try XCTUnwrap(sentence.segments.first { $0.text == "悔い" })
            XCTAssertEqual(stem.reading, "くい")
            XCTAssertEqual(pack.item(try XCTUnwrap(stem.itemID))?.text, lemma)
        }
    }

    func testMentalAndPhysicalActionsAreDistinctReviewTargets() throws {
        let pack = try ContentPack.bundled()
        for (suffix, stem, reading, owner) in [
            ("048a", "描い", "えがい", "vn3p002"),
            ("065b", "当て", "あて", "vn3l026"),
            ("079a", "抱い", "いだい", "vn3u015"),
            ("102b", "願っ", "ねがっ", "vn3k058")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2re" + suffix))
            let segment = try XCTUnwrap(sentence.segments.first { $0.text == stem })
            XCTAssertEqual(segment.itemID, owner)
            XCTAssertEqual(segment.reading, reading)
            XCTAssertFalse(ReadingAnnotations.isVisible(segment))
            XCTAssertTrue(ReadingAnnotations.isVisible(segment, showAnnotations: true))
            XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
        }
    }

    func testVariantsAndConsonantsForNewEmotionWords() throws {
        let pack = try ContentPack.bundled()
        for (suffix, valid, wrong) in [
            ("022", "あいづち", "あいつち"), ("051", "がんもう", "がんほう"),
            ("057", "ちゅうちょ", "ちゅちょう"), ("059", "おもいとどまる", "おもいとまる"),
            ("078", "けんお", "けのお"), ("079", "ぞうお", "ぞお")
        ] {
            let item = try XCTUnwrap(pack.item("vn2re" + suffix))
            let alternatives = item.acceptedReadings ?? []
            XCTAssertTrue(AnswerChecker.matches(valid, reading: item.reading, alternatives: alternatives), item.text)
            XCTAssertFalse(AnswerChecker.matches(wrong, reading: item.reading, alternatives: alternatives), item.text)
        }
    }
}
