import XCTest
@testable import LearningCore

final class HonorificBridgeTests: XCTestCase {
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

    func testRecognizingWordsDoesNotSubstituteForBenefactiveViewpointKnowledge() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rnbh002" })
        let missing: Set<String> = ["gn401", "gn402", "gn404"]
        let events = history(passage, excluding: missing)
        let result = ReadingReadiness.assess(passage, pack: pack, events: events)
        XCTAssertEqual(result.percentage, 100)
        XCTAssertEqual(Set(result.missingGrammarIDs), missing)
        XCTAssertFalse(result.isEligible)
        let hints = missing.map {
            LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                targetID: $0, skill: .grammar, rating: 3, assisted: true)
        }
        XCTAssertFalse(ReadingReadiness.assess(passage, pack: pack, events: events + hints).isEligible)
        XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: history(passage)).isEligible)
        XCTAssertEqual(ReadingReadiness.assess(passage, pack: pack,
            events: history(passage, wordSkill: .reading)).percentage, 0)
    }

    func testActualCounterConversationCannotHideFourLocalUnknownsInWholeTextCoverage() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rnbh002" })
        let spellings: Set<String> = ["旅館", "準備", "大切", "財布"]
        let ids = Set(pack.items.filter { spellings.contains($0.text) }.map(\.id))
        XCTAssertEqual(ids.count, 4)
        let result = ReadingReadiness.assess(passage, pack: pack, events: history(passage, excluding: ids))
        XCTAssertEqual(result.totalOccurrences, 137)
        XCTAssertGreaterThanOrEqual(result.coverage, 0.95)
        XCTAssertEqual(result.maximumParagraphUnknown, 4)
        XCTAssertFalse(result.isEligible)
        XCTAssertEqual(Set(result.unfamiliarWords.map(\.text)), spellings)
    }

    func testHonorificAssessmentStaysHeldOutAndCompletedPracticeDoesNotRepeatThatDay() throws {
        let pack = try ContentPack.bundled()
        let assessment = try XCTUnwrap(pack.readings.first { $0.id == "rnbh003" })
        XCTAssertFalse(SessionPlanner.readingAvailable(assessment, pack: pack, events: history(assessment), now: now))
        XCTAssertTrue(SessionPlanner.readingAvailable(assessment, pack: pack, events: history(assessment),
            now: now, includeAssessments: true))
        for id in ["rnbh001", "rnbh002"] {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let known = history(passage)
            XCTAssertTrue(SessionPlanner.readingAvailable(passage, pack: pack, events: known, now: now))
            let finished = LearningEvent(deviceID: UUID(), timestamp: now, kind: .readingAttempt,
                targetID: id, value: "correct")
            XCTAssertFalse(SessionPlanner.readingAvailable(passage, pack: pack, events: known + [finished],
                now: now.addingTimeInterval(600)))
        }
    }

    func testHonorificAudioKeepsLetterDiaryAndReportOrderWithoutAnswersOrTranslation() throws {
        let pack = try ContentPack.bundled()
        for id in ["rnbh001", "rnbh002", "rnbh003"] {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let blocks = try passage.sentenceIDs.map { try XCTUnwrap(pack.sentence($0)) }
            let spoken = try SpeechText.reading(passage, pack: pack)
            XCTAssertEqual(spoken, blocks.map(\.text).joined(separator: "\n"))
            XCTAssertEqual(spoken.components(separatedBy: "\n").count, 6)
            for block in blocks { XCTAssertFalse(spoken.contains(block.translation)) }
            for question in passage.questions ?? [] { XCTAssertFalse(spoken.contains(question.prompt)) }
            XCTAssertFalse(spoken.contains("["))
        }
    }
}
