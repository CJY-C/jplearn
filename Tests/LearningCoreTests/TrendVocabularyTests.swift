import XCTest
@testable import LearningCore

final class TrendVocabularyTests: XCTestCase {
    func testReadingsAcceptVariantsWithoutGivingCreditForPlaceNames() throws {
        let pack = try ContentPack.bundled()
        for (number, answer, expected) in [
            ("069", "としどし", true), ("093", "かくこく", true), ("093", "かっこく", true),
            ("094", "りょうこく", true), ("094", "りょうごく", false),
            ("096", "きそん", true), ("096", "きぞん", true)
        ] {
            let item = try XCTUnwrap(pack.item("vn2z" + number))
            XCTAssertEqual(AnswerChecker.matches(answer, reading: item.reading,
                alternatives: item.acceptedReadings ?? []), expected, answer)
        }
    }

    func testInflectionsAndWordBoundariesKeepTheIntendedLookup() throws {
        let pack = try ContentPack.bundled()
        let invitation = try XCTUnwrap(pack.sentence("svn2z005b"))
        XCTAssertEqual(invitation.text, "見出しだけでなく全文を読もう。")
        XCTAssertFalse(invitation.segments.contains { $0.itemID == "v0145" })
        for (number, form, owner) in [
            ("043b", "集", "vn6147"), ("056a", "集", "vn6146"),
            ("066b", "開", "vn4o002"), ("071b", "少", "vn5215"),
            ("094b", "話し合", "vn3g023"), ("100b", "話し合い", "vn4036")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2z" + number))
            XCTAssertEqual(sentence.segments.first { $0.text == form }?.itemID, owner)
        }
    }

    func testNewContextsSpeakJapaneseWithAnnotationsInitiallyHidden() throws {
        let pack = try ContentPack.bundled()
        for index in 1...100 {
            let target = String(format: "vn2z%03d", index)
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + target + suffix))
                let marked = sentence.segments.filter { $0.itemID == target }
                XCTAssertEqual(marked.count, 1)
                let segment = try XCTUnwrap(marked.first)
                XCTAssertFalse(ReadingAnnotations.isVisible(segment))
                XCTAssertTrue(ReadingAnnotations.isVisible(segment, showAnnotations: true))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text, sentence.id)
            }
        }
    }
}
