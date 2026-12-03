import XCTest
@testable import LearningCore

final class DegreeEmotionTests: XCTestCase {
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

    func testAppraisalExpectationAndStartingPointStillNeedTheirOwnUnassistedRecall() throws {
        let pack = try ContentPack.bundled()
        for (readingID, missing, other) in [("rn2705", "gn2h009", "gn2h008"),
                                           ("rn2706", "gn2h011", "gn2b004"),
                                           ("rn2707", "gn373", "gn2h012")] {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == readingID })
            let known = history(passage, excluding: [missing])
            XCTAssertTrue(known.contains { $0.targetID == other && $0.skill == .grammar })
            let result = ReadingReadiness.assess(passage, pack: pack, events: known)
            XCTAssertEqual(result.percentage, 100)
            XCTAssertEqual(result.missingGrammarIDs, [missing])
            XCTAssertFalse(result.isEligible)
            let assisted = LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                targetID: missing, skill: .grammar, rating: 3, assisted: true)
            XCTAssertFalse(ReadingReadiness.assess(passage, pack: pack, events: known + [assisted]).isEligible)
            XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: history(passage)).isEligible)
        }
    }

    func testFourUnknownsInOneInstructionParagraphCannotHideBehindWholeTextCoverage() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rn2706" })
        let missing: Set<String> = ["vn5047", "vn6170", "vn4122", "vn5557"]
        let result = ReadingReadiness.assess(passage, pack: pack, events: history(passage, excluding: missing))
        XCTAssertEqual(result.totalOccurrences, 161)
        XCTAssertGreaterThanOrEqual(result.coverage, 0.95)
        XCTAssertEqual(result.maximumParagraphUnknown, 4)
        XCTAssertEqual(Set(result.unfamiliarWords.map(\.text)), ["町", "紹介", "慣れる", "単語"])
        XCTAssertFalse(result.isEligible)
        XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: history(passage)).isEligible)
        XCTAssertFalse(ReadingReadiness.assess(passage, pack: pack,
            events: history(passage, wordSkill: .reading)).isEligible)
    }

    func testDegreePracticeKeepsSameDayCooldownAndBothAssessmentsStayHeldOut() throws {
        let pack = try ContentPack.bundled()
        for id in (1...10).map({ String(format: "rn27%02d", $0) }) {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let known = history(passage)
            if passage.purpose == "assessment" {
                XCTAssertFalse(SessionPlanner.readingAvailable(passage, pack: pack, events: known, now: now))
                XCTAssertTrue(SessionPlanner.readingAvailable(passage, pack: pack, events: known,
                    now: now, includeAssessments: true))
            } else {
                XCTAssertTrue(SessionPlanner.readingAvailable(passage, pack: pack, events: known, now: now))
                let finished = LearningEvent(deviceID: UUID(), timestamp: now, kind: .readingAttempt,
                    targetID: id, value: "correct")
                XCTAssertFalse(SessionPlanner.readingAvailable(passage, pack: pack, events: known + [finished],
                    now: now.addingTimeInterval(600)))
            }
        }
    }

    func testDegreeReadingAudioKeepsEveryJapaneseBlockWithoutTranslationsOrAnswers() throws {
        let pack = try ContentPack.bundled()
        for id in (1...10).map({ String(format: "rn27%02d", $0) }) {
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
