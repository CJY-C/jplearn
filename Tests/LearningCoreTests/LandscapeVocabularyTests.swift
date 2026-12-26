import XCTest
@testable import LearningCore

final class LandscapeVocabularyTests: XCTestCase {
    func testVoicingAndRepeatedCharactersAreSpecificToEachWord() throws {
        let pack = try ContentPack.bundled()
        for (suffix, answer, wrong) in [
            ("011", "よぞら", "よそら"), ("012", "ほしぞら", "ほしそら"),
            ("013", "ほしぼし", "ほしほし"), ("046", "やまやま", "やまざま"),
            ("080", "しまじま", "しましま"), ("104", "はなばな", "はなはな"),
            ("036", "ごうう", "ごう"), ("063", "かわづら", "かわめん"),
            ("093", "きのは", "きのば")
        ] {
            let item = try XCTUnwrap(pack.item("vn2wl" + suffix))
            let variants = item.acceptedReadings ?? []
            XCTAssertTrue(AnswerChecker.matches(answer, reading: item.reading, alternatives: variants))
            XCTAssertFalse(AnswerChecker.matches(wrong, reading: item.reading, alternatives: variants))
        }
    }

    func testGrowingAndGatheringKeepTransitiveAndIntransitiveLookupTargets() throws {
        let pack = try ContentPack.bundled()
        for (suffix, text, reading, owner) in [
            ("048a", "育", "そだ", "育つ"), ("090a", "育", "そだ", "育てる"),
            ("067b", "集", "あつ", "集まる"), ("094a", "集", "あつ", "集める")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2wl" + suffix))
            let part = try XCTUnwrap(sentence.segments.first { $0.text == text })
            XCTAssertEqual(part.reading, reading)
            let id = try XCTUnwrap(part.itemID)
            XCTAssertEqual(pack.item(id)?.text, owner)
        }
    }

    func testLandscapeSpeechAndOptionalAnnotationsCoverBothScenes() throws {
        let pack = try ContentPack.bundled()
        for number in 1...110 {
            let id = String(format: "vn2wl%03d", number)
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
