import XCTest
@testable import LearningCore

final class CivicVocabularyTests: XCTestCase {
    func testJobTitlesAndOrdersRetainTheirCompoundReadings() throws {
        let pack = try ContentPack.bundled()
        for (suffix, correct, incorrect) in [
            ("002", "ちょうちょう", "まちちょう"), ("004", "そんみん", "むらみん"),
            ("061", "かかりちょう", "けいちょう"), ("066", "ぶっぴん", "ぶつひん"),
            ("071", "はっちゅう", "はつちゅう"), ("074", "しゅっか", "しゅつか")
        ] {
            let item = try XCTUnwrap(pack.item("vn2pl" + suffix))
            XCTAssertTrue(AnswerChecker.matches(correct, reading: item.reading))
            XCTAssertFalse(AnswerChecker.matches(incorrect, reading: item.reading,
                                                  alternatives: item.acceptedReadings ?? []))
        }
    }

    func testCityAndStaffingActionsUseTheirContextualCard() throws {
        let pack = try ContentPack.bundled()
        for (suffix, surface, reading, id) in [
            ("008a", "市", "し", "vn5958"), ("013a", "開い", "ひらい", "vn4o002"),
            ("032b", "表", "ひょう", "vn4o006"), ("059b", "増やし", "ふやし", "vn6149"),
            ("025b", "分か", "わか", "v0101"), ("060a", "分か", "わか", "vn3m006")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2pl" + suffix))
            let part = try XCTUnwrap(sentence.segments.first { $0.text == surface })
            XCTAssertEqual(part.reading, reading)
            XCTAssertEqual(part.itemID, id)
        }
    }

    func testAllKatakanaWorkTermsStartHiddenAndRetainSpokenSpelling() throws {
        let pack = try ContentPack.bundled()
        for number in 96...105 {
            let id = String(format: "vn2pl%03d", number)
            let item = try XCTUnwrap(pack.item(id))
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + id + suffix))
                let part = try XCTUnwrap(sentence.segments.first { $0.itemID == id })
                XCTAssertEqual(part.text, item.text)
                XCTAssertFalse(ReadingAnnotations.isVisible(part))
                XCTAssertTrue(ReadingAnnotations.isVisible(part, showAnnotations: true))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
            }
        }
    }
}
