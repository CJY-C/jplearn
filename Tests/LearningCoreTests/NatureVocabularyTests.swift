import XCTest
@testable import LearningCore

final class NatureVocabularyTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func recall(_ id: String, _ skill: Skill, assisted: Bool = false) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
            targetID: id, skill: skill, rating: 3, assisted: assisted)
    }

    func testHomophonesKeepIndependentKanjiReadingAndMeaningEvidence() throws {
        let pack = try ContentPack.bundled()
        for (newID, oldID) in [("vn2n095", "vn5320"), ("vn2n121", "vn2n003"),
                              ("vn2n128", "vn4j143")] {
            let word = try XCTUnwrap(pack.item(newID)), other = try XCTUnwrap(pack.item(oldID))
            XCTAssertEqual(word.reading, other.reading)
            XCTAssertNotEqual(word.text, other.text)
            XCTAssertNotEqual(word.meaning, other.meaning)
            XCTAssertNil(word.lexemeID)
            XCTAssertNil(word.readingOwnerID)
            let knowledge = ReadingKnowledge(pack: pack,
                events: [recall(oldID, .reading), recall(oldID, .meaning)], now: now)
            XCTAssertFalse(knowledge.canApply(newID, .reading))
            XCTAssertFalse(knowledge.canApply(newID, .meaning))
        }
    }

    func testDecodingAndAssistedRecallDoNotInventNatureWordMeaningMastery() throws {
        let pack = try ContentPack.bundled()
        for id in ["vn2n075", "vn2n077", "vn2n118", "vn2n119", "vn3y001"] {
            let reading = [recall(id, .reading)]
            let decoded = ReadingKnowledge(pack: pack, events: reading, now: now)
            XCTAssertTrue(decoded.canApply(id, .reading))
            XCTAssertFalse(decoded.canApply(id, .meaning))
            XCTAssertFalse(ReadingKnowledge(pack: pack,
                events: reading + [recall(id, .meaning, assisted: true)], now: now).canApply(id, .meaning))
            XCTAssertTrue(ReadingKnowledge(pack: pack,
                events: [recall(id, .meaning)], now: now).canApply(id, .meaning))
        }
    }

    func testRelatedMaterialsAndStatesDoNotShareUnpracticedWordEvidence() throws {
        let pack = try ContentPack.bundled()
        for (first, second) in [("vn2n075", "vn2n077"), ("vn2n093", "vn2n094"),
                                ("vn2n100", "vn2n101"), ("vn2n109", "vn2n110")] {
            let knowledge = ReadingKnowledge(pack: pack, events: [recall(first, .meaning)], now: now)
            XCTAssertTrue(knowledge.canApply(first, .meaning))
            XCTAssertFalse(knowledge.canApply(second, .meaning))
            XCTAssertFalse(knowledge.canApply(second, .reading))
        }
    }

    func testAcceptedReadingsRespectNounSenseAndThePrintedLoanwordForm() throws {
        let pack = try ContentPack.bundled()
        for (id, correct, wrong) in [("vn2n105", "つぶ", "りゅう"),
                                     ("vn2n062", "みかづき", "みかずき"),
                                     ("vn2n117", "でんぱ", "デムパ"),
                                     ("vn2n097", "ぷらすちっく", "ぷらすてぃっく"),
                                     ("vn2n098", "びにーる", "びにる")] {
            let word = try XCTUnwrap(pack.item(id))
            XCTAssertTrue(AnswerChecker.matches(correct, reading: word.reading,
                alternatives: word.acceptedReadings ?? []))
            XCTAssertFalse(AnswerChecker.matches(wrong, reading: word.reading,
                alternatives: word.acceptedReadings ?? []))
        }
        let copper = try XCTUnwrap(pack.item("vn2n095"))
        for reading in ["どう", "あか", "あかがね"] {
            XCTAssertTrue(AnswerChecker.matches(reading, reading: copper.reading,
                alternatives: copper.acceptedReadings ?? []))
        }
        XCTAssertEqual(pack.items.filter { $0.jmdictEntryID == copper.jmdictEntryID }.count, 1)
    }
}
