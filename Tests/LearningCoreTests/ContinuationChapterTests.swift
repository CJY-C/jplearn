import XCTest
@testable import LearningCore

final class ContinuationChapterTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func history(_ passage: ReadingPassage, excluding: Set<String> = []) -> [LearningEvent] {
        Set((passage.vocabulary ?? []).compactMap(\.itemID)).filter { !excluding.contains($0) }.map {
            LearningEvent(deviceID: UUID(), timestamp: now, kind: .review, targetID: $0, skill: .meaning, rating: 3)
        } + (passage.grammarIDs ?? []).filter { !excluding.contains($0) }.map {
            LearningEvent(deviceID: UUID(), timestamp: now, kind: .review, targetID: $0, skill: .grammar, rating: 3)
        }
    }

    func testCompletionAndDeepStateNeedTheirOwnUnassistedGrammarRecall() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rn2803" })
        for missing in ["gn2i002", "gn2i003"] {
            let known = history(passage, excluding: [missing])
            let result = ReadingReadiness.assess(passage, pack: pack, events: known)
            XCTAssertEqual(result.percentage, 100)
            XCTAssertEqual(result.missingGrammarIDs, [missing])
            XCTAssertFalse(result.isEligible)
            let assisted = LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                targetID: missing, skill: .grammar, rating: 3, assisted: true)
            XCTAssertFalse(ReadingReadiness.assess(passage, pack: pack, events: known + [assisted]).isEligible)
        }
        XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: history(passage)).isEligible)
    }

    func testKnowingTheSurfaceMeaningOfOmoteDoesNotTeachTheTableMeaningOfHyou() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rn2801" })
        var known = history(passage, excluding: ["vn4o006"])
        known.append(LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
            targetID: "vn6200", skill: .meaning, rating: 3))
        let result = ReadingReadiness.assess(passage, pack: pack, events: known)
        XCTAssertTrue(result.unfamiliarWords.contains { $0.itemID == "vn4o006" })
        XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: history(passage)).unfamiliarWords.isEmpty)
    }

    func testPracticeKeepsSameDayCooldownAndNewAssessmentsRemainOptIn() throws {
        let pack = try ContentPack.bundled()
        for id in (1...8).map({ String(format: "rn28%02d", $0) }) {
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

    func testAllReadingBlocksKeepSpeechOrderAndNextQuestionAnnotationsAreOff() throws {
        let pack = try ContentPack.bundled()
        for id in (1...8).map({ String(format: "rn28%02d", $0) }) {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let blocks = try passage.sentenceIDs.map { try XCTUnwrap(pack.sentence($0)) }
            let speech = try SpeechText.reading(passage, pack: pack)
            XCTAssertEqual(speech, blocks.map(\.text).joined(separator: "\n"))
            XCTAssertEqual(blocks.count, 6)
            for block in blocks { XCTAssertFalse(speech.contains(block.translation)) }
            let entry = UUID(), first = PracticeQuestionID(entryID: UUID())
            var hints = QuestionAnnotations()
            hints.setVisible(true, for: first)
            let next = PracticeQuestionID(entryID: first.entryID, questionIndex: 1)
            XCTAssertFalse(hints.isVisible(for: next))
            XCTAssertFalse(hints.isVisible(for: PracticeQuestionID(entryID: entry)))
            XCTAssertTrue(blocks.flatMap(\.segments).allSatisfy {
                !ReadingAnnotations.isVisible($0, showAnnotations: hints.isVisible(for: next))
            })
        }
    }
}
