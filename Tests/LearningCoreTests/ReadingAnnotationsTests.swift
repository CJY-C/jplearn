import XCTest
@testable import LearningCore

final class ReadingAnnotationsTests: XCTestCase {
    func testKatakanaIncludesHalfWidthAndLongVowelsWithoutTreatingMixedKanjiAsALoanword() {
        for value in ["カメラ", "スーパー", "ｶﾞｲﾄﾞ", "コンピューター・ゲーム"] {
            XCTAssertTrue(ReadingAnnotations.isKatakana(value), value)
        }
        for value in ["", "ー", "・", "かめら", "カ月", "ページ数", "USB"] {
            XCTAssertFalse(ReadingAnnotations.isKatakana(value), value)
        }
    }

    func testGeneralFuriganaDoesNotTurnOnKatakanaAnnotationsByDefault() {
        let loan = RubySegment(text: "カメラ", reading: "かめら", itemID: nil)
        let kanji = RubySegment(text: "写真", reading: "しゃしん", itemID: nil)
        XCTAssertFalse(ReadingAnnotations.isVisible(loan, showReading: true))
        XCTAssertFalse(ReadingAnnotations.isVisible(loan, showReading: false))
        XCTAssertTrue(ReadingAnnotations.isVisible(kanji, showReading: true))
        XCTAssertFalse(ReadingAnnotations.isVisible(kanji, showReading: false))
    }

    func testKatakanaSwitchWorksIndependentlyAndCannotCreateUnauthoredRuby() {
        let loan = RubySegment(text: "カメラ", reading: "かめら", itemID: nil)
        let kanji = RubySegment(text: "写真", reading: "しゃしん", itemID: nil)
        XCTAssertTrue(ReadingAnnotations.isVisible(loan, showReading: false, showKatakana: true))
        XCTAssertFalse(ReadingAnnotations.isVisible(kanji, showReading: false, showKatakana: true))
        for reading in [nil, ""] as [String?] {
            let unknown = RubySegment(text: "カメラ", reading: reading, itemID: nil)
            XCTAssertFalse(ReadingAnnotations.isVisible(unknown, showReading: true, showKatakana: true))
            XCTAssertFalse(ReadingAnnotations.hasKatakana(in: [unknown]))
        }
    }

    func testAWordCardCanShowItsCheckedLoanwordReadingWhenTheSwitchIsEnabled() throws {
        let pack = try ContentPack.bundled()
        let loan = try XCTUnwrap(pack.item("vn5001"))
        let segments = ReadingAnnotations.wordSegments(loan)
        XCTAssertEqual(segments, [RubySegment(text: "カメラ", reading: loan.reading, itemID: loan.id)])
        XCTAssertTrue(ReadingAnnotations.hasKatakana(in: segments))
        XCTAssertFalse(ReadingAnnotations.isVisible(segments[0], showReading: true))
        XCTAssertTrue(ReadingAnnotations.isVisible(segments[0], showReading: true, showKatakana: true))
    }

    func testKanjiWordAlignmentKeepsItsExistingCheckedReadingGuide() throws {
        let word = try XCTUnwrap(ContentPack.bundled().item("v0001"))
        XCTAssertEqual(ReadingAnnotations.wordSegments(word),
            WordReadingGuide.segments(text: word.text, reading: word.reading, itemID: word.id))
    }
}
