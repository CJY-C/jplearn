import XCTest
@testable import LearningCore

final class RoleReadingTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func recall(_ id: String, _ skill: Skill, assisted: Bool = false) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                      targetID: id, skill: skill, rating: 3, assisted: assisted)
    }

    func testEachRoleNeedsIndependentRecallAndAssessmentsStayOutOfPractice() throws {
        let pack = try ContentPack.bundled()
        let readings = pack.readings.filter { $0.id.hasPrefix("rn2n") }
        XCTAssertEqual(readings.count, 9)
        var assessed = [String]()
        for reading in readings {
            let words = Set(try XCTUnwrap(reading.vocabulary).compactMap(\.itemID))
            let grammar = try XCTUnwrap(reading.grammarIDs)
            let meanings = words.map { recall($0, .meaning) }
            let rules = grammar.map { recall($0, .grammar) }
            let sounds = words.map { recall($0, .reading) }
            func eligible(_ events: [LearningEvent]) -> Bool {
                SessionPlanner.readingAvailable(reading, pack: pack, events: events, now: now,
                                                includeAssessments: true)
            }
            XCTAssertFalse(eligible(sounds + rules))
            for missing in grammar {
                let other = grammar.filter { $0 != missing }.map { recall($0, .grammar) }
                XCTAssertFalse(eligible(meanings + other + [recall(missing, .grammar, assisted: true)]), missing)
            }
            XCTAssertTrue(eligible(meanings + rules), reading.id)
            let heldOut = ["rn2n008", "rn2n009"].contains(reading.id)
            if heldOut { assessed += grammar }
            XCTAssertEqual(SessionPlanner.readingAvailable(reading, pack: pack, events: meanings + rules,
                                                           now: now), !heldOut)
        }
        XCTAssertEqual(assessed.sorted(), (1...12).map { String(format: "gn2m%03d", $0) })
    }

    func testReadingSpeechAndHiddenAnnotationsPreserveSense() throws {
        let pack = try ContentPack.bundled()
        for reading in pack.readings where reading.id.hasPrefix("rn2n") {
            let blocks = try reading.sentenceIDs.map { try XCTUnwrap(pack.sentence($0)) }
            XCTAssertEqual(blocks.count, 6)
            XCTAssertEqual(try SpeechText.reading(reading, pack: pack), blocks.map(\.text).joined(separator: "\n"))
            for block in blocks {
                XCTAssertTrue(block.segments.allSatisfy { !ReadingAnnotations.isVisible($0) })
                XCTAssertTrue(block.segments.contains { ReadingAnnotations.isVisible($0, showAnnotations: true) })
            }
        }
        for (id, sound, word) in [("rn2n001se", "ぎょう", "vn3i162"), ("rn2n004sb", "い", "v0030")] {
            let block = try XCTUnwrap(pack.sentence(id))
            let segment = try XCTUnwrap(block.segments.first { $0.text == "行" })
            XCTAssertEqual(segment.reading, sound)
            XCTAssertEqual(segment.itemID, word)
        }
    }
}
