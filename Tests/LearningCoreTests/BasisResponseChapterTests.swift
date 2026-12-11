import XCTest
@testable import LearningCore

final class BasisResponseChapterTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func history(_ passage: ReadingPassage, excluding: Set<String> = [],
                         wordSkill: Skill = .meaning) -> [LearningEvent] {
        Set((passage.vocabulary ?? []).compactMap(\.itemID)).filter { !excluding.contains($0) }.map {
            LearningEvent(deviceID: UUID(), timestamp: now, kind: .review, targetID: $0, skill: wordSkill, rating: 3)
        } + (passage.grammarIDs ?? []).filter { !excluding.contains($0) }.map {
            LearningEvent(deviceID: UUID(), timestamp: now, kind: .review, targetID: $0, skill: .grammar, rating: 3)
        }
    }

    func testPerUnitAndNoticeReasonRequireSeparateUnassistedRecall() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rn2908" })
        for missing in ["gn2j008", "gn2j009"] {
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

    func testContrastAssessmentsRequireAllFourDistinctGrammarFunctions() throws {
        let pack = try ContentPack.bundled()
        for id in ["rn2k009", "rn2k010"] {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let targets = try XCTUnwrap(passage.grammarIDs).filter { $0.hasPrefix("gn2k") }
            XCTAssertEqual(Set(targets).count, 4)
            for missing in targets {
                let assisted = LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                    targetID: missing, skill: .grammar, rating: 3, assisted: true)
                let events = history(passage, excluding: [missing]) + [assisted]
                let result = ReadingReadiness.assess(passage, pack: pack, events: events)
                XCTAssertEqual(result.percentage, 100)
                XCTAssertEqual(result.missingGrammarIDs, [missing])
                XCTAssertFalse(result.isEligible)
            }
        }
    }

    func testRecordingAndBookOpeningKeepTheirOwnMeaningEvidence() throws {
        let pack = try ContentPack.bundled()
        for (id, missing, other) in [("rn2903", "vn4q003", "vn4o005"), ("rn2906", "vn4o001", "v0106"),
                                     ("rn2k007", "vn3x003", "vn5710"), ("rn2k008", "vn5710", "vn3x003"),
                                     ("rn2k009", "v0106", "vn4o001"), ("rn2k010", "vn4o001", "v0106")] {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let unrelated = LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                targetID: other, skill: .meaning, rating: 3)
            let result = ReadingReadiness.assess(passage, pack: pack,
                events: history(passage, excluding: [missing]) + [unrelated])
            XCTAssertTrue(result.unfamiliarWords.contains { $0.itemID == missing })
            XCTAssertFalse(ReadingReadiness.assess(passage, pack: pack,
                events: history(passage, wordSkill: .reading)).isEligible)
        }
    }

    func testFourLocalUnknownsCannotHideBehindHighWholePassageCoverage() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rn2908" })
        let words = try XCTUnwrap(passage.vocabulary)
        let paragraph = try XCTUnwrap(passage.paragraphs?.first)
        let counts = Dictionary(grouping: words.compactMap(\.itemID), by: { $0 }).mapValues(\.count)
        let candidates = Set(paragraph.vocabulary.compactMap(\.itemID)).filter { counts[$0] == 1 }.sorted()
        XCTAssertGreaterThanOrEqual(candidates.count, 4)
        let missing = Set(candidates.prefix(4))
        let result = ReadingReadiness.assess(passage, pack: pack, events: history(passage, excluding: missing))
        XCTAssertGreaterThanOrEqual(result.coverage, 0.95)
        XCTAssertEqual(result.maximumParagraphUnknown, 4)
        XCTAssertFalse(result.isEligible)
        XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: history(passage)).isEligible)
    }

    func testNewReadingsKeepCooldownHeldoutIsolationAndJapaneseSpeechOrder() throws {
        let pack = try ContentPack.bundled()
        let basis = (1...10).map { String(format: "rn29%02d", $0) }
        let contrast = (1...10).map { String(format: "rn2k%03d", $0) }
        for id in basis + contrast {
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
            let blocks = try passage.sentenceIDs.map { try XCTUnwrap(pack.sentence($0)) }
            let spoken = try SpeechText.reading(passage, pack: pack)
            XCTAssertEqual(spoken, blocks.map(\.text).joined(separator: "\n"))
            XCTAssertEqual(blocks.count, 6)
            for block in blocks { XCTAssertFalse(spoken.contains(block.translation)) }
            for question in passage.questions ?? [] { XCTAssertFalse(spoken.contains(question.prompt)) }
            XCTAssertFalse(spoken.contains("["))
        }
    }
}
