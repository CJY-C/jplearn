import XCTest
@testable import LearningCore

final class PossibilityChapterTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func recall(_ id: String, _ skill: Skill, assisted: Bool = false) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
            targetID: id, skill: skill, rating: 3, assisted: assisted)
    }

    private func prepared(_ passage: ReadingPassage, excluding: Set<String> = []) -> [LearningEvent] {
        Set((passage.vocabulary ?? []).compactMap(\.itemID)).filter { !excluding.contains($0) }
            .map { recall($0, .meaning) } + (passage.grammarIDs ?? []).filter { !excluding.contains($0) }
            .map { recall($0, .grammar) }
    }

    func testCheckedReadingVariantsDoNotBorrowHomophoneMeaning() throws {
        let pack = try ContentPack.bundled()
        for (id, answer, accepted) in [
            ("vn2j004", "よわね", true), ("vn2j004", "じゃくおん", false),
            ("vn2j005", "すんぽう", true), ("vn2j005", "すんぼう", false),
            ("vn2j006", "こしつ", true), ("vn2j006", "こしゅう", true),
            ("vn3w002", "かんきゃく", true), ("vn3w002", "かんかく", true)
        ] {
            let item = try XCTUnwrap(pack.item(id))
            XCTAssertEqual(AnswerChecker.matches(answer, reading: item.reading,
                alternatives: item.acceptedReadings ?? []), accepted, "\(item.text): \(answer)")
        }
        let knowledge = ReadingKnowledge(pack: pack, events: [recall("vn3w002", .reading)], now: now)
        XCTAssertTrue(knowledge.canApply("vn3w002", .reading))
        XCTAssertFalse(knowledge.canApply("vn3w002", .meaning))
        let sensation = try XCTUnwrap(pack.items.first { $0.text == "感覚" })
        XCTAssertFalse(knowledge.canApply(sensation.id, .reading))
        XCTAssertFalse(knowledge.canApply(sensation.id, .meaning))
    }

    func testNegativeWillAndConjectureNeedIndependentUnassistedGrammarRecall() throws {
        let pack = try ContentPack.bundled()
        let passage = try XCTUnwrap(pack.readings.first { $0.id == "rn2406" })
        XCTAssertTrue(Set(passage.grammarIDs ?? []).isSuperset(of: ["gn2e010", "gn2e011"]))
        for missingID in ["gn2e010", "gn2e011"] {
            let events = prepared(passage, excluding: [missingID])
            let missing = ReadingReadiness.assess(passage, pack: pack, events: events)
            XCTAssertEqual(missing.percentage, 100)
            XCTAssertEqual(missing.missingGrammarIDs, [missingID])
            XCTAssertFalse(missing.isEligible)
            let hints = events + [recall(missingID, .reading), recall(missingID, .meaning), recall(missingID, .grammar, assisted: true)]
            XCTAssertFalse(ReadingReadiness.assess(passage, pack: pack, events: hints).isEligible)
            XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: events + [recall(missingID, .grammar)]).isEligible)
        }
    }

    func testNewAssessmentsStayOutsidePracticeRotationAndReadingAloneDoesNotPrepareThem() throws {
        let pack = try ContentPack.bundled()
        for id in ["rn2409", "rn2410"] {
            let passage = try XCTUnwrap(pack.readings.first { $0.id == id })
            let ready = prepared(passage)
            XCTAssertTrue(ReadingReadiness.assess(passage, pack: pack, events: ready).isEligible)
            XCTAssertFalse(SessionPlanner.readingAvailable(passage, pack: pack, events: ready, now: now))
            XCTAssertTrue(SessionPlanner.readingAvailable(passage, pack: pack, events: ready, now: now, includeAssessments: true))
            let kanaOnly = Set((passage.vocabulary ?? []).compactMap(\.itemID)).map { recall($0, .reading) }
                + (passage.grammarIDs ?? []).map { recall($0, .grammar) }
            let result = ReadingReadiness.assess(passage, pack: pack, events: kanaOnly)
            XCTAssertEqual(result.percentage, 0)
            XCTAssertFalse(result.isEligible)
            XCTAssertFalse(SessionPlanner.readingAvailable(passage, pack: pack, events: kanaOnly, now: now, includeAssessments: true))
        }
    }

    func testSeeingOldExampleDoesNotMasterItsNewlyLinkedWord() throws {
        let pack = try ContentPack.bundled()
        let example = try XCTUnwrap(pack.sentence("svn3b030a"))
        XCTAssertTrue(example.segments.contains { $0.itemID == "vn3w001" })
        let seen = LearningEvent(deviceID: UUID(), timestamp: now, kind: .readingAttempt,
            targetID: example.id, value: "correct")
        let knowledge = ReadingKnowledge(pack: pack,
            events: [recall("vn3b030", .reading), recall("vn3b030", .meaning), seen], now: now)
        XCTAssertTrue(knowledge.canApply("vn3b030", .meaning))
        XCTAssertFalse(knowledge.canApply("vn3w001", .reading))
        XCTAssertFalse(knowledge.canApply("vn3w001", .meaning))
    }
}
