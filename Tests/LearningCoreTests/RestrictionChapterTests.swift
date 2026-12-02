import XCTest
@testable import LearningCore

final class RestrictionChapterTests: XCTestCase {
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

    func testUnfortunateTimingDoesNotGrantPersonConfidenceOrConditionalIndependenceCounterexpectation() throws {
        let pack = try ContentPack.bundled()
        for (readingID, missing, unrelated) in [("rn2603", "gn2g003", "gn2g002"),
                                               ("rn2602", "gn2g008", "gn2g007")] {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == readingID })
            let known = history(passage, excluding: [missing])
            let other = LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                targetID: unrelated, skill: .grammar, rating: 3)
            let result = ReadingReadiness.assess(passage, pack: pack, events: known + [other])
            XCTAssertEqual(result.percentage, 100)
            XCTAssertEqual(result.missingGrammarIDs, [missing])
            XCTAssertFalse(result.isEligible)
            let assisted = LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                targetID: missing, skill: .grammar, rating: 3, assisted: true)
            XCTAssertFalse(ReadingReadiness.assess(passage, pack: pack, events: known + [other, assisted]).isEligible)
            XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: history(passage)).isEligible)
        }
    }

    func testPartialObservationStillRequiresLocalWordMeaningsDespiteHighWholeTextCoverage() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rn2607" })
        let missing: Set<String> = ["vn2l038", "vn3a084", "vn5538", "vn3a051"]
        let result = ReadingReadiness.assess(passage, pack: pack, events: history(passage, excluding: missing))
        XCTAssertEqual(result.totalOccurrences, 165)
        XCTAssertGreaterThanOrEqual(result.coverage, 0.95)
        XCTAssertEqual(result.maximumParagraphUnknown, 4)
        XCTAssertEqual(Set(result.unfamiliarWords.map(\.text)), ["個体", "印象", "数", "根拠"])
        XCTAssertFalse(result.isEligible)
        XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: history(passage)).isEligible)
        XCTAssertEqual(ReadingReadiness.assess(passage, pack: pack,
            events: history(passage, wordSkill: .reading)).percentage, 0)
    }

    func testRestrictionPracticeHasSameDayCooldownAndBothAssessmentsStayHeldOut() throws {
        let pack = try ContentPack.bundled()
        for id in (1...10).map({ String(format: "rn26%02d", $0) }) {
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

    func testNewReadingsSpeakOnlyOrderedJapaneseBodyAndKeepLoanwordAidsOff() throws {
        let pack = try ContentPack.bundled()
        var loanwords = 0
        for id in (1...10).map({ String(format: "rn26%02d", $0) }) {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let blocks = try passage.sentenceIDs.map { try XCTUnwrap(pack.sentence($0)) }
            let spoken = try SpeechText.reading(passage, pack: pack)
            XCTAssertEqual(spoken, blocks.map(\.text).joined(separator: "\n"))
            XCTAssertEqual(spoken.components(separatedBy: "\n").count, 6)
            for block in blocks { XCTAssertFalse(spoken.contains(block.translation)) }
            for question in passage.questions ?? [] { XCTAssertFalse(spoken.contains(question.prompt)) }
            XCTAssertFalse(spoken.contains("["))
            for segment in blocks.flatMap(\.segments) where ReadingAnnotations.isKatakana(segment.text) {
                loanwords += 1
                XCTAssertFalse(ReadingAnnotations.isVisible(segment, showReading: true))
                XCTAssertTrue(ReadingAnnotations.isVisible(segment, showReading: false, showKatakana: true))
            }
        }
        XCTAssertGreaterThan(loanwords, 0)
    }
}
