import XCTest
@testable import LearningCore

final class ToneVocabularyTests: XCTestCase {
    func testReplyThatNeverCameAndReplyThatArrivedHaveDifferentReadings() throws {
        let pack = try ContentPack.bundled()
        for (suffix, inflection, reading) in [("028a", "来ない", "こ"), ("045b", "来た", "き")] {
            let sentence = try XCTUnwrap(pack.sentence("svn2dv" + suffix))
            XCTAssertTrue(sentence.text.contains("返事が" + inflection))
            let segment = try XCTUnwrap(sentence.segments.first { $0.text == "来" })
            XCTAssertEqual(segment.itemID, "v0031")
            XCTAssertEqual(segment.reading, reading)
        }
    }

    func testDescriptiveWordsUseTheirOwnVoicingAndGeminates() throws {
        let pack = try ContentPack.bundled()
        for (suffix, reading, wrong) in [
            ("004", "よわよわしい", "よわぼわしい"), ("009", "かるやか", "かるい"),
            ("046", "てきびしい", "てぎびしい"), ("059", "おくぶかい", "おくあさい"),
            ("066", "ここちいい", "こころちよい"), ("082", "こくこく", "こくごく"),
            ("092", "ふかぶか", "ふかふか"), ("093", "すっぽり", "すぽり")
        ] {
            let item = try XCTUnwrap(pack.item("vn2dv" + suffix))
            let variants = item.acceptedReadings ?? []
            XCTAssertTrue(AnswerChecker.matches(reading, reading: item.reading, alternatives: variants))
            XCTAssertFalse(AnswerChecker.matches(wrong, reading: item.reading, alternatives: variants))
        }
    }

    func testToneExamplesKeepTheSpokenTextAndDefaultToHiddenReadings() throws {
        let pack = try ContentPack.bundled()
        for number in 1...100 {
            let id = String(format: "vn2dv%03d", number)
            let item = try XCTUnwrap(pack.item(id))
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + id + suffix))
                let targets = sentence.segments.filter { $0.itemID == id }
                XCTAssertEqual(targets.count, 1)
                let part = try XCTUnwrap(targets.first)
                XCTAssertEqual(part.text, item.text)
                XCTAssertEqual(part.reading, item.reading)
                XCTAssertFalse(ReadingAnnotations.isVisible(part))
                XCTAssertTrue(ReadingAnnotations.isVisible(part, showAnnotations: true))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
            }
        }
    }
}
