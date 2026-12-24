import XCTest
@testable import LearningCore

final class JourneyReadingTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func recall(_ id: String, _ skill: Skill, assisted: Bool = false) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                      targetID: id, skill: skill, rating: 3, assisted: assisted)
    }

    func testCommonAndInterruptedAreIndependentDespiteSharedPronunciation() throws {
        let pack = try ContentPack.bundled()
        let common = try XCTUnwrap(pack.item("vn4048"))
        let interrupted = try XCTUnwrap(pack.item("vn2u018"))
        XCTAssertEqual(common.reading, interrupted.reading)
        XCTAssertEqual(interrupted.text, "不通")
        let knowledge = ReadingKnowledge(pack: pack, events: [
            recall(common.id, .meaning), recall(common.id, .reading)
        ], now: now)
        XCTAssertTrue(knowledge.canApply(common.id, .meaning))
        XCTAssertFalse(knowledge.canApply(interrupted.id, .meaning))
        XCTAssertFalse(knowledge.canApply(interrupted.id, .reading))
    }

    func testPracticeNeedsWordMeaningsAndGrammarAndNeverOffersTheFireworksAssessment() throws {
        let pack = try ContentPack.bundled()
        for id in ["rn2m001", "rn2m002", "rn2m003"] {
            let reading = try XCTUnwrap(pack.readings.first { $0.id == id })
            let words = Set(try XCTUnwrap(reading.vocabulary).compactMap(\.itemID))
            let grammar = try XCTUnwrap(reading.grammarIDs)
            let meanings = words.map { recall($0, .meaning) }
            let rules = grammar.map { recall($0, .grammar) }
            let onlyPronunciation = words.map { recall($0, .reading) }
            XCTAssertFalse(SessionPlanner.readingAvailable(reading, pack: pack, events: [], now: now,
                                                           includeAssessments: true))
            XCTAssertFalse(SessionPlanner.readingAvailable(reading, pack: pack, events: onlyPronunciation + rules,
                                                           now: now, includeAssessments: true))
            let missing = try XCTUnwrap(grammar.first)
            let assisted = meanings + rules.dropFirst() + [recall(missing, .grammar, assisted: true)]
            XCTAssertFalse(SessionPlanner.readingAvailable(reading, pack: pack, events: assisted, now: now,
                                                           includeAssessments: true))
            XCTAssertTrue(SessionPlanner.readingAvailable(reading, pack: pack, events: meanings + rules,
                                                          now: now, includeAssessments: true))
            XCTAssertEqual(SessionPlanner.readingAvailable(reading, pack: pack, events: meanings + rules,
                                                           now: now), id != "rn2m003")
        }
    }

    func testJourneySpeechIncludesAllBlocksInOrderWithAnnotationsInitiallyHidden() throws {
        let pack = try ContentPack.bundled()
        for id in ["rn2m001", "rn2m002", "rn2m003"] {
            let reading = try XCTUnwrap(pack.readings.first { $0.id == id })
            let blocks = try reading.sentenceIDs.map { try XCTUnwrap(pack.sentence($0)) }
            XCTAssertEqual(blocks.count, 6)
            XCTAssertEqual(try SpeechText.reading(reading, pack: pack), blocks.map(\.text).joined(separator: "\n"))
            for block in blocks {
                XCTAssertTrue(block.segments.allSatisfy { !ReadingAnnotations.isVisible($0) })
                XCTAssertTrue(block.segments.contains { ReadingAnnotations.isVisible($0, showAnnotations: true) })
            }
        }
    }
}
