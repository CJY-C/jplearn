import XCTest
@testable import LearningCore

final class TimeChapterTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func recall(_ id: String, _ skill: Skill, assisted: Bool = false,
                        offset: TimeInterval = 0) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now.addingTimeInterval(offset), kind: .review,
            targetID: id, skill: skill, rating: 3, assisted: assisted)
    }

    private func prepared(_ passage: ReadingPassage, excluding: Set<String> = []) -> [LearningEvent] {
        Set((passage.vocabulary ?? []).compactMap(\.itemID)).filter { !excluding.contains($0) }
            .map { recall($0, .meaning) } + (passage.grammarIDs ?? []).filter { !excluding.contains($0) }
            .map { recall($0, .grammar) }
    }

    func testCompletionSenseAndDifferentKanjiReadingsKeepTheirOwnMeaningEvidence() throws {
        let pack = try ContentPack.bundled()
        let complete = try XCTUnwrap(pack.item("vn2k001"))
        XCTAssertEqual(complete.lexemeID, "vn3k065")
        XCTAssertEqual(complete.readingOwnerID, "vn3k065")
        XCTAssertEqual(complete.skills, [.meaning])
        let old = ReadingKnowledge(pack: pack, events: [recall("vn3k065", .meaning)], now: now)
        XCTAssertTrue(old.canApply("vn3k065", .meaning))
        XCTAssertFalse(old.canApply(complete.id, .meaning))
        let own = ReadingKnowledge(pack: pack, events: [recall(complete.id, .meaning)], now: now)
        XCTAssertTrue(own.canApply(complete.id, .meaning))
        for (newID, oldID) in [("vn3x003", "vn5710"), ("vn3x005", "vn6202")] {
            let word = try XCTUnwrap(pack.item(newID)), earlier = try XCTUnwrap(pack.item(oldID))
            XCTAssertEqual(word.text, earlier.text)
            XCTAssertNotEqual(word.reading, earlier.reading)
            XCTAssertTrue(word.requiresReadingRecall)
            XCTAssertFalse(AnswerChecker.matches(earlier.reading, reading: word.reading,
                alternatives: word.acceptedReadings ?? []))
            let knowledge = ReadingKnowledge(pack: pack,
                events: [recall(oldID, .reading), recall(oldID, .meaning)], now: now)
            XCTAssertFalse(knowledge.canApply(newID, .reading))
            XCTAssertFalse(knowledge.canApply(newID, .meaning))
        }
    }

    func testImmediateAndDependentShidaiNeedSeparateUnassistedRecall() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rn2502" })
        let missing: Set<String> = ["gn2f004", "gn2f006"]
        let events = prepared(passage, excluding: missing)
        let unprepared = ReadingReadiness.assess(passage, pack: pack, events: events)
        XCTAssertEqual(unprepared.percentage, 100)
        XCTAssertEqual(Set(unprepared.missingGrammarIDs), missing)
        XCTAssertFalse(unprepared.isEligible)
        let hints = events + missing.flatMap {
            [recall($0, .reading, offset: 1), recall($0, .grammar, assisted: true, offset: 1)]
        }
        XCTAssertFalse(ReadingReadiness.assess(passage, pack: pack, events: hints).isEligible)
        let one = hints + [recall("gn2f004", .grammar, offset: 2)]
        XCTAssertEqual(ReadingReadiness.assess(passage, pack: pack, events: one).missingGrammarIDs, ["gn2f006"])
        XCTAssertFalse(ReadingReadiness.assess(passage, pack: pack, events: one).isEligible)
        XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack,
            events: one + [recall("gn2f006", .grammar, offset: 3)]).isEligible)
    }

    func testParagraphDensityStillBlocksReadingWhenOverallCoverageReachesNinetyFivePercent() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rn2506" })
        let introduced = Set(pack.items.filter {
            $0.id.hasPrefix("vn2k") || $0.id.hasPrefix("vn3x") || $0.id == "vn4v001"
        }.map(\.id))
        let oldKnowledge = prepared(passage, excluding: introduced)
        let initial = ReadingReadiness.assess(passage, pack: pack, events: oldKnowledge)
        XCTAssertEqual(initial.totalOccurrences, 127)
        XCTAssertEqual(initial.knownOccurrences, 119)
        XCTAssertEqual(initial.maximumParagraphUnknown, 5)
        XCTAssertFalse(initial.isEligible)
        let withNursing = oldKnowledge + [recall("vn2k003", .meaning, offset: 2)]
        let dense = ReadingReadiness.assess(passage, pack: pack, events: withNursing)
        XCTAssertEqual(dense.knownOccurrences, 121)
        XCTAssertEqual(dense.coverage, 121.0 / 127.0, accuracy: 0.000001)
        XCTAssertEqual(dense.percentage, 95)
        XCTAssertEqual(dense.maximumParagraphUnknown, 4)
        XCTAssertFalse(dense.isEligible)
        let hints = introduced.subtracting(["vn2k003"]).flatMap {
            [recall($0, .reading, offset: 3), recall($0, .meaning, assisted: true, offset: 3)]
        }
        let seen = LearningEvent(deviceID: UUID(), timestamp: now.addingTimeInterval(4), kind: .readingAttempt,
            targetID: passage.id, value: "correct")
        let afterHints = ReadingReadiness.assess(passage, pack: pack, events: withNursing + hints + [seen])
        XCTAssertEqual(afterHints.knownOccurrences, 121)
        XCTAssertFalse(afterHints.isEligible)
        let independent = introduced.map { recall($0, .meaning, offset: 5) }
        let ready = ReadingReadiness.assess(passage, pack: pack, events: withNursing + hints + [seen] + independent)
        XCTAssertEqual(ready.percentage, 100)
        XCTAssertEqual(ready.maximumParagraphUnknown, 0)
        XCTAssertTrue(ready.isEligible)
    }

    func testNewPracticeDoesNotLoopTheSameDayAndHeldoutArticlesStaySeparate() throws {
        let pack = try ContentPack.bundled()
        for number in 1...10 {
            let id = String(format: "rn25%02d", number)
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let events = prepared(passage)
            if number <= 8 {
                XCTAssertTrue(SessionPlanner.readingAvailable(passage, pack: pack, events: events, now: now))
                let done = LearningEvent(deviceID: UUID(), timestamp: now, kind: .readingAttempt,
                    targetID: id, value: "correct")
                XCTAssertFalse(SessionPlanner.readingAvailable(passage, pack: pack, events: events + [done],
                    now: now.addingTimeInterval(600)))
            } else {
                XCTAssertFalse(SessionPlanner.readingAvailable(passage, pack: pack, events: events, now: now))
                XCTAssertTrue(SessionPlanner.readingAvailable(passage, pack: pack, events: events,
                    now: now, includeAssessments: true))
            }
        }
    }

    func testWholeArticleSpeechKeepsBodyOrderAndExcludesTranslationsAndQuestions() throws {
        let pack = try ContentPack.bundled()
        for number in 1...10 {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == String(format: "rn25%02d", number) })
            let blocks = try passage.sentenceIDs.map { try XCTUnwrap(pack.sentence($0)) }
            let spoken = try SpeechText.reading(passage, pack: pack)
            XCTAssertEqual(blocks.count, 6)
            XCTAssertEqual(spoken, blocks.map(\.text).joined(separator: "\n"))
            XCTAssertFalse(spoken.contains("|"))
            for block in blocks { XCTAssertFalse(spoken.contains(block.translation)) }
            for question in passage.questions ?? [] { XCTAssertFalse(spoken.contains(question.prompt)) }
        }
    }
}
