import XCTest
@testable import LearningCore

final class HomeVocabularyTests: XCTestCase {
    func testCutsAndHeatUseTheCompoundReading() throws {
        let pack = try ContentPack.bundled()
        for (number, expected, incorrect) in [
            ("011", "うすぎり", "うすきり"), ("012", "わぎり", "わきり"),
            ("013", "せんぎり", "せんきり"), ("014", "ほそぎり", "ほそきり"),
            ("021", "よわび", "よわひ"), ("022", "ちゅうび", "なかび"),
            ("023", "つよび", "つよひ"), ("053", "さかや", "さけや")
        ] {
            let item = try XCTUnwrap(pack.item("vn2fh" + number))
            XCTAssertTrue(AnswerChecker.matches(expected, reading: item.reading))
            XCTAssertFalse(AnswerChecker.matches(incorrect, reading: item.reading,
                                                  alternatives: item.acceptedReadings ?? []))
        }
    }

    func testHouseholdActionsKeepTheCorrectSubjectAndObject() throws {
        let pack = try ContentPack.bundled()
        for (suffix, surface, lemma) in [
            ("081a", "開", "開ける"), ("081b", "開", "開く"),
            ("083a", "止", "止まる"), ("087a", "止", "止める"),
            ("071b", "集", "集まる"), ("091b", "集", "集める"),
            ("087a", "足", "足"), ("092a", "出", "出す")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2fh" + suffix))
            let part = try XCTUnwrap(sentence.segments.first { $0.text == surface })
            let owner = try XCTUnwrap(part.itemID)
            XCTAssertEqual(pack.item(owner)?.text, lemma)
        }
    }

    func testHomeExamplesUseTheOriginalSentenceAndOptionalAnnotations() throws {
        let pack = try ContentPack.bundled()
        for number in 1...100 {
            let id = String(format: "vn2fh%03d", number)
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + id + suffix))
                let targets = sentence.segments.filter { $0.itemID == id }
                XCTAssertEqual(targets.count, 1)
                let part = try XCTUnwrap(targets.first)
                XCTAssertFalse(ReadingAnnotations.isVisible(part))
                XCTAssertTrue(ReadingAnnotations.isVisible(part, showAnnotations: true))
                XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
            }
        }
    }
}
