import XCTest
@testable import LearningCore

final class ReadingAnnotationsTests: XCTestCase {
    func testGlobalAnnotationsStartOffDespiteTheOldDefaultOnLookupPreference() throws {
        let name = "dev.jplearn.annotation-tests." + UUID().uuidString
        let defaults = try XCTUnwrap(UserDefaults(suiteName: name))
        defer { defaults.removePersistentDomain(forName: name) }
        defaults.set(true, forKey: "showFurigana")
        defaults.set(true, forKey: "showKatakanaFurigana")
        XCTAssertFalse(ReadingAnnotations.isEnabled(in: defaults))
        defaults.set(true, forKey: ReadingAnnotations.preferenceKey)
        XCTAssertTrue(ReadingAnnotations.isEnabled(in: defaults))
        defaults.set(false, forKey: ReadingAnnotations.preferenceKey)
        XCTAssertFalse(ReadingAnnotations.isEnabled(in: defaults))
    }

    func testOneGlobalSwitchCoversKanjiKatakanaAndMixedTextWithoutInventingReadings() {
        let segments = [RubySegment(text: "図書館", reading: "としょかん", itemID: nil),
            RubySegment(text: "カメラ", reading: "かめら", itemID: nil),
            RubySegment(text: "ページ数", reading: "ぺーじすう", itemID: nil),
            RubySegment(text: "ﾊﾟﾝ", reading: "ぱん", itemID: nil)]
        for segment in segments {
            XCTAssertFalse(ReadingAnnotations.isVisible(segment))
            XCTAssertTrue(ReadingAnnotations.isVisible(segment, showAnnotations: true))
            XCTAssertFalse(ReadingAnnotations.isVisible(segment, showAnnotations: false))
        }
        XCTAssertTrue(ReadingAnnotations.hasReadings(in: segments))
        let plain = [RubySegment(text: "未注記", reading: nil, itemID: nil),
            RubySegment(text: "。", reading: "", itemID: nil)]
        XCTAssertFalse(ReadingAnnotations.hasReadings(in: plain))
        XCTAssertTrue(plain.allSatisfy { !ReadingAnnotations.isVisible($0, showAnnotations: true) })
    }

    func testGlobalVisibilityDoesNotAlterBundledTextReadingsIdentityOrSpeech() throws {
        let pack = try ContentPack.bundled()
        let loanword = try XCTUnwrap(pack.item("vn5001"))
        let sentence = try XCTUnwrap(pack.sentence("rn5001s1"))
        let body = SpeechText.sentence(sentence)
        for segments in [ReadingAnnotations.wordSegments(loanword), sentence.segments] {
            let original = segments
            XCTAssertTrue(segments.allSatisfy { !ReadingAnnotations.isVisible($0) })
            XCTAssertEqual(segments.filter { ReadingAnnotations.isVisible($0, showAnnotations: true) },
                           segments.filter { $0.reading?.isEmpty == false })
            XCTAssertEqual(segments, original)
        }
        XCTAssertEqual(SpeechText.sentence(sentence), body)
    }

    func testKatakanaIncludesHalfWidthAndLongVowelsWithoutTreatingMixedKanjiAsALoanword() {
        for value in ["カメラ", "スーパー", "ｶﾞｲﾄﾞ", "コンピューター・ゲーム"] {
            XCTAssertTrue(ReadingAnnotations.isKatakana(value), value)
        }
        for value in ["", "ー", "・", "かめら", "カ月", "ページ数", "USB"] {
            XCTAssertFalse(ReadingAnnotations.isKatakana(value), value)
        }
    }

    func testAWordCardCanShowItsCheckedLoanwordReadingWhenTheSwitchIsEnabled() throws {
        let pack = try ContentPack.bundled()
        let loan = try XCTUnwrap(pack.item("vn5001"))
        let segments = ReadingAnnotations.wordSegments(loan)
        XCTAssertEqual(segments, [RubySegment(text: "カメラ", reading: loan.reading, itemID: loan.id)])
        XCTAssertTrue(ReadingAnnotations.hasReadings(in: segments))
        XCTAssertFalse(ReadingAnnotations.isVisible(segments[0]))
        XCTAssertTrue(ReadingAnnotations.isVisible(segments[0], showAnnotations: true))
    }

    func testKanjiWordAlignmentKeepsItsExistingCheckedReadingGuide() throws {
        let word = try XCTUnwrap(ContentPack.bundled().item("v0001"))
        XCTAssertEqual(ReadingAnnotations.wordSegments(word),
            WordReadingGuide.segments(text: word.text, reading: word.reading, itemID: word.id))
    }
}
