import XCTest
@testable import LearningCore

final class CommerceVocabularyTests: XCTestCase {
    func testDatesAndPeopleUseCounterReadingsWithoutTeachingTheStandaloneWord() throws {
        let pack = try ContentPack.bundled()
        for (key, spelling, expected) in [
            ("002b", "五人", "ごにん"), ("004a", "百人", "ひゃくにん"),
            ("016a", "四月", "しがつ"), ("017b", "九月", "くがつ"), ("018a", "二月", "にがつ")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2w" + key))
            let start = try XCTUnwrap(sentence.segments.firstIndex { $0.text == String(spelling.prefix(1)) })
            let pair = sentence.segments.dropFirst(start).prefix(2)
            XCTAssertEqual(pair.map(\.text).joined(), spelling)
            XCTAssertEqual(pair.compactMap(\.reading).joined(), expected)
            XCTAssertNil(pair.last?.itemID)
            XCTAssertTrue(pair.allSatisfy { !ReadingAnnotations.isVisible($0) })
            XCTAssertTrue(pair.allSatisfy { ReadingAnnotations.isVisible($0, showAnnotations: true) })
            XCTAssertTrue(SpeechText.sentence(sentence).contains(spelling))
        }
    }

    func testContextDistinguishesServingSizeSubtractionAndNumberOfBooks() throws {
        let pack = try ContentPack.bundled()
        for (key, form, sound, word) in [
            ("028b", "引く", "ひく", "vn5s001"), ("033a", "分", "ぶん", "vn3u013"),
            ("039b", "何", "なん", "v0024")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2w" + key))
            let segment = try XCTUnwrap(sentence.segments.first { $0.text == form })
            XCTAssertEqual(segment.reading, sound)
            XCTAssertEqual(segment.itemID, word)
        }
    }
}
