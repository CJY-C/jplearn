import XCTest
@testable import LearningCore

final class MoveVocabularyTests: XCTestCase {
    func testMovementVariantsAreLimitedToTheDisplayedSpelling() throws {
        let pack = try ContentPack.bundled()
        for (suffix, reading, expected) in [
            ("013", "いりこむ", true), ("035", "あとじさる", false),
            ("056", "かたげる", true), ("095", "つかねる", true),
            ("101", "ゆきかう", true), ("003", "かけくだる", false)
        ] {
            let item = try XCTUnwrap(pack.item("vn2mg" + suffix))
            XCTAssertEqual(AnswerChecker.matches(reading, reading: item.reading,
                                                 alternatives: item.acceptedReadings ?? []), expected, item.text)
        }
    }

    func testChangingTheSubjectChangesTheVerbCard() throws {
        let pack = try ContentPack.bundled()
        for (suffix, surface, lemma) in [
            ("029b", "跳ね返っ", "跳ね返る"), ("030a", "跳ね返し", "跳ね返す"),
            ("045a", "横たわっ", "横たわる"), ("046a", "横たえ", "横たえる"),
            ("086a", "巻き付い", "巻き付く"), ("087a", "巻き付け", "巻き付ける"),
            ("038a", "下げ", "下げる"), ("048b", "足", "足")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2mg" + suffix))
            let part = try XCTUnwrap(sentence.segments.first { $0.text == surface })
            let id = try XCTUnwrap(part.itemID)
            XCTAssertEqual(pack.item(id)?.text, lemma)
        }
    }

    func testInflectedTargetsKeepTheirSentenceForSpeechAndOptionalReadings() throws {
        let pack = try ContentPack.bundled()
        for number in 1...105 {
            let id = String(format: "vn2mg%03d", number)
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + id + suffix))
                let targets = sentence.segments.filter { $0.itemID == id }
                XCTAssertEqual(targets.count, 1)
                let part = try XCTUnwrap(targets.first)
                XCTAssertFalse(ReadingAnnotations.isVisible(part))
                XCTAssertTrue(ReadingAnnotations.isVisible(part, showAnnotations: true))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
            }
        }
    }
}
