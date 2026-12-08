import XCTest
@testable import LearningCore

final class SocialSettingsVocabularyTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func recall(_ id: String, _ skill: Skill, assisted: Bool = false) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                      targetID: id, skill: skill, rating: 3, assisted: assisted)
    }

    func testWorkflowMeaningSharesTheOldReadingWithoutBorrowingPhysicalFlowUnderstanding() throws {
        let pack = try ContentPack.bundled(), flow = try XCTUnwrap(pack.item("vn3ab009"))
        XCTAssertEqual(flow.lexemeID, "vn3a049")
        XCTAssertEqual(flow.readingOwnerID, "vn3a049")
        XCTAssertEqual(flow.skills, [.meaning])
        XCTAssertEqual(pack.items.filter { $0.kind == "word" && $0.text == "流れ" && $0.isLexeme }.count, 1)
        let known = [recall("vn3a049", .reading), recall("vn3a049", .meaning)]
        XCTAssertFalse(ReadingKnowledge(pack: pack, events: known, now: now).canApply(flow.id, .meaning))
        XCTAssertFalse(ReadingKnowledge(pack: pack, events: known + [recall(flow.id, .meaning, assisted: true)], now: now)
            .canApply(flow.id, .meaning))
        XCTAssertTrue(ReadingKnowledge(pack: pack, events: known + [recall(flow.id, .meaning)], now: now)
            .canApply(flow.id, .meaning))
    }

    func testHomophonesDoNotTeachUnseenSpellingAndMeaning() throws {
        let pack = try ContentPack.bundled()
        for (known, unknown) in [("vn3l066", "vn2r006"), ("v0211", "vn2r010"),
                                 ("vn3i053", "vn2r011"), ("vn3l014", "vn2r012"),
                                 ("vn2n116", "vn2r026"), ("vn5991", "vn2r044")] {
            let knowledge = ReadingKnowledge(pack: pack,
                events: [recall(known, .reading), recall(known, .meaning)], now: now)
            XCTAssertFalse(knowledge.canApply(unknown, .reading))
            XCTAssertFalse(knowledge.canApply(unknown, .meaning))
        }
    }

    func testModernContextReadingsDoNotAcceptHistoricalOrRestrictedChoices() throws {
        let pack = try ContentPack.bundled()
        for (id, answer) in [("vn2r006", "こおり"), ("vn2r025", "ちょうじ"),
                             ("vn2r027", "さむらい"), ("vn2r045", "おもやく")] {
            let word = try XCTUnwrap(pack.item(id))
            XCTAssertFalse(AnswerChecker.matches(answer, reading: word.reading, alternatives: word.acceptedReadings ?? []))
        }
        let wife = try XCTUnwrap(pack.item("vn2r016"))
        XCTAssertTrue(AnswerChecker.matches("にょうぼ", reading: wife.reading, alternatives: wife.acceptedReadings ?? []))
        XCTAssertFalse(AnswerChecker.matches("にゅうぼう", reading: wife.reading, alternatives: wife.acceptedReadings ?? []))
    }

    func testAllContextsSpeakJapaneseAndPracticeAnnotationsRemainOffByDefault() throws {
        let pack = try ContentPack.bundled()
        for id in (1...50).map({ String(format: "vn2r%03d", $0) })
            + (1...9).map({ String(format: "vn3ab%03d", $0) }) {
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
