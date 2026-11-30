import XCTest
@testable import LearningCore

final class MotionVocabularyTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func recall(_ id: String, _ skill: Skill) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
            targetID: id, skill: skill, rating: 3)
    }

    func testReadingsAcceptCheckedVariantsWithoutBorrowingAnotherSpellingOrMeaning() throws {
        let pack = try ContentPack.bundled()
        for (id, answer, accepted) in [
            ("vn2i065", "くぼみ", true), ("vn2i065", "へこみ", false),
            ("vn2i066", "とつおう", true), ("vn2i066", "だくぼく", false),
            ("vn2i095", "さむけ", true), ("vn2i095", "かんき", false),
            ("vn2i097", "ねもと", true), ("vn2i097", "こんげん", false),
            ("vn2i113", "うでる", true), ("vn3v006", "がく", false),
            ("vn3v008", "はく", true), ("vn3v008", "つく", false)
        ] {
            let word = try XCTUnwrap(pack.item(id))
            XCTAssertEqual(AnswerChecker.matches(answer, reading: word.reading,
                alternatives: word.acceptedReadings ?? []), accepted, "\(word.text): \(answer)")
        }
    }

    func testHomophonesKeepIndependentWordAndSkillHistory() throws {
        let pack = try ContentPack.bundled()
        for (known, fresh) in [("vn2i001", "vn2i002"), ("vn3u020", "vn2i011"), ("vn4141", "vn2i094")] {
            XCTAssertEqual(try XCTUnwrap(pack.item(known)).reading, try XCTUnwrap(pack.item(fresh)).reading)
            let history = [recall(known, .reading), recall(known, .meaning)]
            let old = ReadingKnowledge(pack: pack, events: history, now: now)
            XCTAssertTrue(old.canApply(known, .meaning))
            XCTAssertFalse(old.canApply(fresh, .meaning))
            XCTAssertFalse(old.canApply(fresh, .reading))
            let readOnly = ReadingKnowledge(pack: pack, events: history + [recall(fresh, .reading)], now: now)
            XCTAssertTrue(readOnly.canApply(fresh, .reading))
            XCTAssertFalse(readOnly.canApply(fresh, .meaning))
        }
    }

    func testReviewingNeckOrSeeingItsExampleDoesNotMasterScarfAndWrapping() throws {
        let pack = try ContentPack.bundled()
        let example = try XCTUnwrap(pack.sentence("svn5965b"))
        XCTAssertTrue(Set(example.segments.compactMap(\.itemID)).isSuperset(of: ["vn5u001", "vn5u002"]))
        let seen = LearningEvent(deviceID: UUID(), timestamp: now, kind: .readingAttempt,
            targetID: example.id, value: "correct")
        let knowledge = ReadingKnowledge(pack: pack,
            events: [recall("vn5965", .reading), recall("vn5965", .meaning), seen], now: now)
        XCTAssertTrue(knowledge.canApply("vn5965", .meaning))
        for id in ["vn5u001", "vn5u002"] {
            XCTAssertFalse(knowledge.canApply(id, .reading))
            XCTAssertFalse(knowledge.canApply(id, .meaning))
        }
    }
}
