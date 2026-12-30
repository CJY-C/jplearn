import XCTest
@testable import LearningCore

final class LiteratureVocabularyTests: XCTestCase {
    func testPublishingAndArtReadingsPreserveSmallKanaAndLongVowels() throws {
        let pack = try ContentPack.bundled()
        for (suffix, correct, incorrect) in [
            ("006", "はっかん", "はつかん"), ("007", "げっかん", "げつかん"),
            ("019", "いっせつ", "いちせつ"), ("043", "ほったん", "はったん"),
            ("047", "ししゅう", "ししゅ"), ("049", "いっく", "いちく"),
            ("083", "さいしょく", "さいいろ"), ("085", "がろう", "がろ")
        ] {
            let item = try XCTUnwrap(pack.item("vn2la" + suffix))
            let variants = item.acceptedReadings ?? []
            XCTAssertTrue(AnswerChecker.matches(correct, reading: item.reading, alternatives: variants), item.text)
            XCTAssertFalse(AnswerChecker.matches(incorrect, reading: item.reading, alternatives: variants), item.text)
        }
    }

    func testOpeningABookAndAnOpenWindowUseDifferentReadings() throws {
        let pack = try ContentPack.bundled()
        for (id, reading, owner) in [
            ("svn2la023b", "ひらい", "vn4o001"), ("svn2mg076b", "あい", "v0106")
        ] {
            let sentence = try XCTUnwrap(pack.sentence(id))
            let stem = try XCTUnwrap(sentence.segments.first { $0.text == "開い" })
            XCTAssertEqual(stem.reading, reading)
            XCTAssertEqual(stem.itemID, owner)
            XCTAssertEqual(pack.item(owner)?.text, "開く")
        }
    }

    func testLiteraturePracticeUsesTheSecondContextWithReadingsInitiallyHidden() throws {
        let pack = try ContentPack.bundled()
        for number in 1...105 {
            let id = String(format: "vn2la%03d", number)
            let sentence = try XCTUnwrap(pack.sentence("s" + id + "b"))
            let target = try XCTUnwrap(sentence.segments.first { $0.itemID == id })
            XCTAssertFalse(ReadingAnnotations.isVisible(target))
            XCTAssertTrue(ReadingAnnotations.isVisible(target, showAnnotations: true))
            XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
        }
    }
}
