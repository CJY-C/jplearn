import XCTest
@testable import LearningCore

final class MediaVocabularyTests: XCTestCase {
    func testKatakanaTargetsRemainWholeAndHiddenByDefaultOnCardAndInBothContexts() throws {
        let pack = try ContentPack.bundled()
        for number in 1...100 {
            let word = try XCTUnwrap(pack.item(String(format: "vn2mm%03d", number)))
            XCTAssertTrue(ReadingAnnotations.isKatakana(word.text))
            XCTAssertEqual(AnswerChecker.normalizeKana(word.text), word.reading)
            let card = ReadingAnnotations.wordSegments(word)
            XCTAssertEqual(card.count, 1)
            let examples = try XCTUnwrap(word.exampleSentenceIDs)
            XCTAssertEqual(examples.count, 2)
            var targets = card
            for sid in examples {
                let sentence = try XCTUnwrap(pack.sentence(sid))
                let marked = sentence.segments.filter { $0.itemID == word.id }
                XCTAssertEqual(marked.count, 1)
                targets.append(contentsOf: marked)
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
                XCTAssertFalse(sentence.text.contains(sentence.translation))
            }
            for part in targets {
                XCTAssertEqual(part.text, word.text)
                XCTAssertEqual(part.reading, word.reading)
                XCTAssertFalse(ReadingAnnotations.isVisible(part))
                XCTAssertTrue(ReadingAnnotations.isVisible(part, showAnnotations: true))
            }
        }
    }

    func testReadingCreditRequiresTheSmallKanaAndLongVowels() throws {
        let pack = try ContentPack.bundled()
        for (suffix, answer, wrong) in [
            ("001", "すとーりー", "すとりー"), ("017", "チケット", "チケト"),
            ("028", "ふぉんと", "ふおんと"), ("078", "ふぁんたじー", "ふぁんたーじー")
        ] {
            let word = try XCTUnwrap(pack.item("vn2mm" + suffix))
            XCTAssertTrue(AnswerChecker.matches(answer, reading: word.reading))
            XCTAssertFalse(AnswerChecker.matches(wrong, reading: word.reading, alternatives: word.acceptedReadings ?? []))
        }
    }

    func testEventsAndTransportUseTheRightContextualReading() throws {
        let pack = try ContentPack.bundled()
        for (suffix, form, sound, owner) in [
            ("016a", "開", "ひら", "vn4o002"), ("018a", "開", "あ", "v0106"),
            ("067a", "降", "お", "v0307"), ("096b", "降", "ふ", "v0171"),
            ("004b", "描", "か", "vn5035"), ("078a", "描", "えが", "vn3p002")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2mm" + suffix))
            let segment = try XCTUnwrap(sentence.segments.first { $0.text == form })
            XCTAssertEqual(segment.reading, sound)
            XCTAssertEqual(segment.itemID, owner)
        }
    }
}
