import XCTest
@testable import LearningCore

final class CompoundActionTests: XCTestCase {
    func testSharedFirstOrLastVerbDoesNotAutomaticallyAnswerOtherCompounds() throws {
        let pack = try ContentPack.bundled()
        let now = Date(timeIntervalSince1970: 1_800_000_000)
        for (first, second) in [("001", "002"), ("003", "004"), ("009", "013"),
                                ("034", "035"), ("021", "043"), ("005", "044")] {
            let firstID = "vn2ca" + first
            let otherID = "vn2ca" + second
            let events = [Skill.meaning, .reading].map {
                LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                              targetID: firstID, skill: $0, rating: 3)
            }
            let knowledge = ReadingKnowledge(pack: pack, events: events, now: now)
            XCTAssertTrue(knowledge.canApply(firstID, .meaning))
            XCTAssertFalse(knowledge.canApply(otherID, .meaning))
            XCTAssertFalse(knowledge.canApply(otherID, .reading))
            let firstWord = try XCTUnwrap(pack.item(firstID))
            let other = try XCTUnwrap(pack.item(otherID))
            XCTAssertFalse(AnswerChecker.matches(firstWord.reading, reading: other.reading,
                                                 alternatives: other.acceptedReadings ?? []))
        }
    }

    func testEachInflectedTargetLinksBothHalvesAndSpeaksOnlyTheSentence() throws {
        let pack = try ContentPack.bundled()
        for index in 1...60 {
            let target = String(format: "vn2ca%03d", index)
            let item = try XCTUnwrap(pack.item(target))
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + target + suffix))
                let parts = sentence.segments.filter { $0.itemID == target }
                XCTAssertEqual(parts.count, 1)
                let segment = try XCTUnwrap(parts.first)
                XCTAssertTrue(item.text.hasPrefix(segment.text))
                XCTAssertGreaterThanOrEqual(segment.text.count, item.text.count - 2)
                XCTAssertTrue(item.reading.hasPrefix(try XCTUnwrap(segment.reading)))
                XCTAssertFalse(ReadingAnnotations.isVisible(segment))
                XCTAssertTrue(ReadingAnnotations.isVisible(segment, showAnnotations: true))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
            }
        }
    }
}
