import XCTest
@testable import LearningCore

final class ToolsMotionVocabularyTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func recall(_ id: String, _ skill: Skill, assisted: Bool = false) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                      targetID: id, skill: skill, rating: 3, assisted: assisted)
    }

    func testPantsMeaningsShareRecognitionWithoutBorrowingUnderwearRecall() throws {
        let pack = try ContentPack.bundled(), trousers = try XCTUnwrap(pack.item("vn2s076"))
        XCTAssertEqual(trousers.lexemeID, "vn2s010")
        XCTAssertEqual(trousers.readingOwnerID, "vn2s010")
        XCTAssertEqual(trousers.skills, [.meaning])
        XCTAssertEqual(pack.items.filter { $0.kind == "word" && $0.jmdictEntryID == 1103270 && $0.isLexeme }.count, 1)
        let known = [recall("vn2s010", .reading), recall("vn2s010", .meaning)]
        XCTAssertFalse(ReadingKnowledge(pack: pack, events: known, now: now).canApply(trousers.id, .meaning))
        XCTAssertFalse(ReadingKnowledge(pack: pack,
            events: known + [recall(trousers.id, .meaning, assisted: true)], now: now).canApply(trousers.id, .meaning))
        XCTAssertTrue(ReadingKnowledge(pack: pack,
            events: known + [recall(trousers.id, .meaning)], now: now).canApply(trousers.id, .meaning))
    }

    func testHomophonesAndMotionPairsStillNeedTheirOwnWrittenFormAndMeaning() throws {
        let pack = try ContentPack.bundled()
        for (known, unknown) in [("v0026", "vn2s036"), ("vn5035", "vn2s036"),
                                 ("vn4820", "vn2s056"), ("vn3d027", "vn2s055"),
                                 ("vn2s046", "vn2s047"), ("vn2s043", "vn2s044")] {
            let state = ReadingKnowledge(pack: pack,
                events: [recall(known, .reading), recall(known, .meaning)], now: now)
            XCTAssertFalse(state.canApply(unknown, .reading))
            XCTAssertFalse(state.canApply(unknown, .meaning))
        }
    }

    func testModernReadingsKeepTheWholeWordAndValidBackCarryingAlternative() throws {
        let pack = try ContentPack.bundled()
        for (id, answer) in [("vn2s008", "かいしょく"), ("vn2s033", "なのめ")] {
            let word = try XCTUnwrap(pack.item(id))
            XCTAssertFalse(AnswerChecker.matches(answer, reading: word.reading, alternatives: word.acceptedReadings ?? []))
        }
        let carry = try XCTUnwrap(pack.item("vn2s043"))
        for answer in ["せおう", "しょう"] {
            XCTAssertTrue(AnswerChecker.matches(answer, reading: carry.reading, alternatives: carry.acceptedReadings ?? []))
        }
        let expected = try XCTUnwrap(pack.item("vn2s071"))
        XCTAssertTrue(AnswerChecker.matches("さすが", reading: expected.reading))
        XCTAssertFalse((expected.readingCue ?? "").contains("さすが"))
        let squeeze = try XCTUnwrap(pack.item("vn2s037"))
        XCTAssertTrue(AnswerChecker.matches("シボル", reading: squeeze.reading))
    }

    func testNewLoanwordsAndContextsHaveDefaultOffAnnotationsAndJapaneseSpeech() throws {
        let pack = try ContentPack.bundled()
        var loans = 0
        for id in (1...76).map({ String(format: "vn2s%03d", $0) }) {
            let word = try XCTUnwrap(pack.item(id))
            if ReadingAnnotations.isKatakana(word.text) {
                loans += 1
                let segments = ReadingAnnotations.wordSegments(word)
                XCTAssertTrue(ReadingAnnotations.hasReadings(in: segments))
                XCTAssertTrue(segments.allSatisfy { !ReadingAnnotations.isVisible($0) })
                XCTAssertTrue(segments.contains { ReadingAnnotations.isVisible($0, showAnnotations: true) })
            }
            for sid in word.exampleSentenceIDs ?? [] {
                let sentence = try XCTUnwrap(pack.sentence(sid))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
                XCTAssertFalse(sentence.text.contains(sentence.translation))
                XCTAssertTrue(sentence.segments.allSatisfy { !ReadingAnnotations.isVisible($0) })
            }
        }
        XCTAssertEqual(loans, 26)
    }
}
