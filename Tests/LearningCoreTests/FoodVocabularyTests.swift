import XCTest
@testable import LearningCore

final class FoodVocabularyTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func recall(_ id: String, _ skill: Skill, assisted: Bool = false) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                      targetID: id, skill: skill, rating: 3, assisted: assisted)
    }

    func testChoppingRhythmAndMemoryShareReadingButNeedIndependentMeaningRecall() throws {
        let pack = try ContentPack.bundled()
        XCTAssertEqual(pack.items.filter { $0.kind == "word" && $0.text == "刻む" && $0.isLexeme }.count, 1)
        for id in ["vn2q025", "vn2q026"] {
            let word = try XCTUnwrap(pack.item(id))
            XCTAssertEqual(word.lexemeID, "vn2q007")
            XCTAssertEqual(word.readingOwnerID, "vn2q007")
            XCTAssertEqual(word.skills, [.meaning])
            let known = [recall("vn2q007", .reading), recall("vn2q007", .meaning)]
            XCTAssertFalse(ReadingKnowledge(pack: pack, events: known, now: now).canApply(id, .meaning))
            XCTAssertFalse(ReadingKnowledge(pack: pack, events: known + [recall(id, .meaning, assisted: true)], now: now)
                .canApply(id, .meaning))
            XCTAssertTrue(ReadingKnowledge(pack: pack, events: known + [recall(id, .meaning)], now: now).canApply(id, .meaning))
        }
    }

    func testSharedPronunciationCannotTeachPepperFatOrPhysicalMelting() throws {
        let pack = try ContentPack.bundled()
        for (known, unknown) in [("vn4306", "vn2q008"), ("vn5584", "vn2q019"), ("vn3i164", "vn2q023")] {
            let knowledge = ReadingKnowledge(pack: pack,
                events: [recall(known, .reading), recall(known, .meaning)], now: now)
            XCTAssertTrue(knowledge.canApply(known, .meaning))
            XCTAssertFalse(knowledge.canApply(unknown, .reading))
            XCTAssertFalse(knowledge.canApply(unknown, .meaning))
        }
    }

    func testModernVariantsStayWithTheCheckedSpellingAndAtejiUsesAWordCluster() throws {
        let pack = try ContentPack.bundled()
        for (id, accepted, rejected) in [
            ("vn2q001", ["ウェイトレス", "ウエイトレス", "うぇいとれす"], "ウエートレス"),
            ("vn2q008", ["こしょう", "コショー"], "こしょ"),
            ("vn2q011", ["しおからい"], "からい")
        ] {
            let word = try XCTUnwrap(pack.item(id))
            for answer in accepted {
                XCTAssertTrue(AnswerChecker.matches(answer, reading: word.reading, alternatives: word.acceptedReadings ?? []))
            }
            XCTAssertFalse(AnswerChecker.matches(rejected, reading: word.reading, alternatives: word.acceptedReadings ?? []))
        }
        let word = try XCTUnwrap(pack.item("vn3aa001"))
        let guide = WordReadingGuide.segments(text: word.text, reading: word.reading, itemID: word.id)
        XCTAssertEqual(guide.map(\.text).joined(), "頑張る")
        XCTAssertTrue(guide.contains { $0.text == "頑張" && $0.reading == "がんば" })
        XCTAssertFalse(guide.contains { $0.text == "張" && $0.reading == "ば" })
    }

    func testFoodExamplesSpeakOnlyJapaneseAndAnnotationsStartOff() throws {
        let pack = try ContentPack.bundled()
        for id in (1...28).map({ String(format: "vn2q%03d", $0) })
            + (1...6).map({ String(format: "vn3aa%03d", $0) }) {
            let word = try XCTUnwrap(pack.item(id))
            for sid in word.exampleSentenceIDs ?? [] {
                let sentence = try XCTUnwrap(pack.sentence(sid))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
                XCTAssertFalse(sentence.text.contains(sentence.translation))
                XCTAssertTrue(sentence.segments.allSatisfy { !ReadingAnnotations.isVisible($0) })
            }
        }
    }
}
