import XCTest
@testable import LearningCore

final class LegendVocabularyTests: XCTestCase {
    func testScenesUseTheCorrectWordEvenWithIdenticalCharacters() throws {
        let pack = try ContentPack.bundled()
        for (suffix, surface, reading, owner) in [
            ("007b", "渡", "わた", "vn5044"), ("009a", "渡", "わた", "vn5234"),
            ("012b", "流", "なが", "vn3z006"), ("037b", "流", "なが", "vn3g055"),
            ("028a", "灯", "とも", "vn2lg028"), ("029a", "灯", "とも", "vn2lg029"),
            ("045b", "描", "えが", "vn3p002"), ("076a", "描", "か", "vn5035")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2lg" + suffix))
            let segment = try XCTUnwrap(sentence.segments.first { $0.text == surface })
            XCTAssertEqual(segment.reading, reading)
            XCTAssertEqual(segment.itemID, owner)
        }
    }

    func testLightingALampDoesNotTeachTheIntransitiveVerb() throws {
        let pack = try ContentPack.bundled()
        let now = Date(timeIntervalSince1970: 1_800_000_000)
        let events = [Skill.meaning, .reading].map {
            LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                          targetID: "vn2lg029", skill: $0, rating: 3)
        }
        let knowledge = ReadingKnowledge(pack: pack, events: events, now: now)
        XCTAssertTrue(knowledge.canApply("vn2lg029", .meaning))
        XCTAssertFalse(knowledge.canApply("vn2lg028", .meaning))
        XCTAssertFalse(knowledge.canApply("vn2lg028", .reading))
        let word = try XCTUnwrap(pack.item("vn2lg029"))
        for (input, expected) in [("ともす", true), ("とぼす", true), ("ともる", false), ("とぼる", false)] {
            XCTAssertEqual(AnswerChecker.matches(input, reading: word.reading,
                alternatives: word.acceptedReadings ?? []), expected, input)
        }
    }

    func testLegendSpeechAndAnnotationVisibilityAcrossEveryContext() throws {
        let pack = try ContentPack.bundled()
        for index in 1...100 {
            let target = String(format: "vn2lg%03d", index)
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + target + suffix))
                let segment = try XCTUnwrap(sentence.segments.first { $0.itemID == target })
                XCTAssertFalse(ReadingAnnotations.isVisible(segment))
                XCTAssertTrue(ReadingAnnotations.isVisible(segment, showAnnotations: true))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
            }
        }
    }
}
