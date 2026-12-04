import XCTest
@testable import LearningCore

final class BodyVocabularyTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func recall(_ id: String, _ skill: Skill, assisted: Bool = false) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                      targetID: id, skill: skill, rating: 3, assisted: assisted)
    }

    func testFoodAndUnderstandingAndWaterAndMusicShareReadingButRequireTheirOwnMeaningRecall() throws {
        let pack = try ContentPack.bundled()
        for (additionalID, ownerID) in [("vn2p024", "vn2p007"), ("vn3z006", "vn3g055")] {
            let word = try XCTUnwrap(pack.item(additionalID))
            XCTAssertEqual(word.lexemeID, ownerID)
            XCTAssertEqual(word.readingOwnerID, ownerID)
            XCTAssertEqual(word.skills, [.meaning])
            XCTAssertFalse(word.isLexeme)
            let prior = [recall(ownerID, .reading), recall(ownerID, .meaning)]
            XCTAssertFalse(ReadingKnowledge(pack: pack, events: prior, now: now).canApply(additionalID, .meaning))
            XCTAssertFalse(ReadingKnowledge(pack: pack, events: prior + [recall(additionalID, .meaning, assisted: true)], now: now)
                .canApply(additionalID, .meaning))
            XCTAssertTrue(ReadingKnowledge(pack: pack, events: prior + [recall(additionalID, .meaning)], now: now)
                .canApply(additionalID, .meaning))
        }
    }

    func testHealthDepartmentsAndCleanlinessDoNotShareUnpracticedWordEvidence() throws {
        let pack = try ContentPack.bundled()
        for (known, unknown) in [("vn2p005", "vn2p015"), ("vn2p011", "vn2p008"),
                                 ("vn4i147", "vn2p020"), ("vn2p013", "vn2p016")] {
            let knowledge = ReadingKnowledge(pack: pack,
                events: [recall(known, .meaning), recall(known, .reading)], now: now)
            XCTAssertTrue(knowledge.canApply(known, .meaning))
            XCTAssertFalse(knowledge.canApply(unknown, .meaning))
            XCTAssertFalse(knowledge.canApply(unknown, .reading))
        }
    }

    func testDictionaryAlternatesStayWithTheCheckedSenseAndDoNotCreateDuplicateCards() throws {
        let pack = try ContentPack.bundled()
        for (id, accepted, rejected) in [
            ("vn2p001", ["かゆい", "かいい"], "かい"),
            ("vn2p009", ["しょうもう", "しょうこう"], "しょうも"),
            ("vn2p023", ["やけど", "かしょう", "ヤケド"], "かしょ"),
            ("vn3z002", ["くだ", "かん"], "くた")
        ] {
            let word = try XCTUnwrap(pack.item(id))
            for reading in accepted {
                XCTAssertTrue(AnswerChecker.matches(reading, reading: word.reading,
                                                    alternatives: word.acceptedReadings ?? []))
            }
            XCTAssertFalse(AnswerChecker.matches(rejected, reading: word.reading,
                                                  alternatives: word.acceptedReadings ?? []))
            XCTAssertEqual(pack.items.filter { $0.kind == "word" && $0.text == word.text }.count, 1)
            XCTAssertFalse(word.readingCue?.contains(word.reading) == true)
        }
    }

    func testBurnAndEyelidTeachVerifiedWordGroupsAndPracticeAnnotationsRemainOff() throws {
        let pack = try ContentPack.bundled()
        for (id, text, reading) in [("vn2p023", "火傷", "やけど"), ("vn2p021", "瞼", "まぶた")] {
            let word = try XCTUnwrap(pack.item(id))
            let guide = WordReadingGuide.segments(text: word.text, reading: word.reading, itemID: id)
            XCTAssertEqual(guide.count, 1)
            XCTAssertEqual(guide.first?.text, text)
            XCTAssertEqual(guide.first?.reading, reading)
            XCTAssertFalse(ReadingAnnotations.isVisible(try XCTUnwrap(guide.first)))
            XCTAssertTrue(ReadingAnnotations.isVisible(try XCTUnwrap(guide.first), showAnnotations: true))
        }
        let question = PracticeQuestionID(entryID: UUID())
        var hints = QuestionAnnotations(); hints.setVisible(true, for: question)
        XCTAssertFalse(hints.isVisible(for: PracticeQuestionID(entryID: UUID())))
    }

    func testBodyExamplesSpeakOriginalJapaneseWithoutTranslationsOrAnnotationCopies() throws {
        let pack = try ContentPack.bundled()
        let ids = (1...24).map { String(format: "vn2p%03d", $0) }
            + (1...6).map { String(format: "vn3z%03d", $0) }
        for id in ids {
            let word = try XCTUnwrap(pack.item(id))
            for sid in word.exampleSentenceIDs ?? [] {
                let sentence = try XCTUnwrap(pack.sentence(sid))
                let body = sentence.segments.map(\.text).joined()
                XCTAssertEqual(SpeechText.sentence(sentence), body)
                XCTAssertFalse(body.contains(sentence.translation))
                XCTAssertFalse(body.contains("@"))
            }
        }
    }
}
