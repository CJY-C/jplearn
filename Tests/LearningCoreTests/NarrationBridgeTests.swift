import XCTest
@testable import LearningCore

final class NarrationBridgeTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func history(_ passage: ReadingPassage, excluding: Set<String> = [],
                         wordSkill: Skill = .meaning) -> [LearningEvent] {
        Set((passage.vocabulary ?? []).compactMap(\.itemID)).filter { !excluding.contains($0) }.map {
            LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                targetID: $0, skill: wordSkill, rating: 3)
        } + (passage.grammarIDs ?? []).filter { !excluding.contains($0) }.map {
            LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                targetID: $0, skill: .grammar, rating: 3)
        }
    }

    func testReadingAQuoteNeedsItsOwnReferenceAndBeneficiaryKnowledge() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rnbn002" })
        let missingIDs: Set<String> = ["g019", "gn403"]
        let events = history(passage, excluding: missingIDs)
        let missing = ReadingReadiness.assess(passage, pack: pack, events: events)
        XCTAssertEqual(missing.percentage, 100)
        XCTAssertEqual(Set(missing.missingGrammarIDs), missingIDs)
        XCTAssertFalse(missing.isEligible)
        let hints = missingIDs.map {
            LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                targetID: $0, skill: .grammar, rating: 3, assisted: true)
        }
        XCTAssertFalse(ReadingReadiness.assess(passage, pack: pack, events: events + hints).isEligible)
        XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: history(passage)).isEligible)
        let onlyDecoding = ReadingReadiness.assess(passage, pack: pack, events: history(passage, wordSkill: .reading))
        XCTAssertEqual(onlyDecoding.percentage, 0)
        XCTAssertFalse(onlyDecoding.isEligible)
    }

    func testActualDiaryKeepsFourUnknownNameOccurrencesWithoutInventingMastery() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rnbn003" })
        XCTAssertEqual(Set(passage.properNames ?? []), ["直樹", "葵"])
        let events = history(passage)
        let result = ReadingReadiness.assess(passage, pack: pack, events: events)
        XCTAssertEqual(result.totalOccurrences, 154)
        XCTAssertEqual(result.knownOccurrences, 150)
        XCTAssertEqual(result.coverage, 150.0 / 154.0, accuracy: 0.000001)
        XCTAssertEqual(Set(result.unfamiliarWords.map(\.text)), ["直樹", "葵"])
        XCTAssertEqual(result.maximumParagraphUnknown, 2)
        XCTAssertTrue(result.isEligible)
        XCTAssertFalse(pack.items.contains { ["直樹", "葵"].contains($0.text) })
        XCTAssertFalse(events.contains { ["直樹", "葵"].contains($0.targetID) })
    }

    func testNarrativeAssessmentStaysOutOfPracticeAndFinishedStoriesDoNotLoop() throws {
        let pack = try ContentPack.bundled()
        let assessment = try XCTUnwrap(pack.readings.first { $0.id == "rnbn003" })
        XCTAssertFalse(SessionPlanner.readingAvailable(assessment, pack: pack, events: history(assessment), now: now))
        XCTAssertTrue(SessionPlanner.readingAvailable(assessment, pack: pack, events: history(assessment),
            now: now, includeAssessments: true))
        for id in ["rnbn001", "rnbn002"] {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let known = history(passage)
            XCTAssertTrue(SessionPlanner.readingAvailable(passage, pack: pack, events: known, now: now))
            let finished = LearningEvent(deviceID: UUID(), timestamp: now, kind: .readingAttempt,
                targetID: id, value: "correct")
            XCTAssertFalse(SessionPlanner.readingAvailable(passage, pack: pack, events: known + [finished],
                now: now.addingTimeInterval(600)))
        }
    }

    func testNewNarrativesSpeakTheWholeBodyInOrderWithoutQuestionsOrRubyCopies() throws {
        let pack = try ContentPack.bundled()
        for id in ["rnbn001", "rnbn002", "rnbn003"] {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let blocks = try passage.sentenceIDs.map { try XCTUnwrap(pack.sentence($0)) }
            let spoken = try SpeechText.reading(passage, pack: pack)
            XCTAssertEqual(spoken, blocks.map(\.text).joined(separator: "\n"))
            XCTAssertEqual(spoken.components(separatedBy: "\n").count, 6)
            XCTAssertTrue(spoken.hasPrefix(try XCTUnwrap(blocks.first).text))
            XCTAssertTrue(spoken.hasSuffix(try XCTUnwrap(blocks.last).text))
            for question in passage.questions ?? [] { XCTAssertFalse(spoken.contains(question.prompt)) }
            XCTAssertFalse(spoken.contains("|"))
            XCTAssertFalse(spoken.contains(try XCTUnwrap(blocks.first).translation))
        }
    }
}
