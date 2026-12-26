import XCTest
@testable import LearningCore

final class SceneVocabularyTests: XCTestCase {
    func testMotionAndDirectionStayLinkedDuringSpeechAndLookup() throws {
        let pack = try ContentPack.bundled()
        for (key, form, sound, word) in [
            ("015b", "流れる", "ながれる", "vn3z006"), ("016b", "下", "くだ", "vn6117"),
            ("018a", "行く手", "ゆくて", "vn2x018"), ("034a", "方", "ほう", "vn3x003"),
            ("037a", "方", "ほう", "vn3x003")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2x" + key))
            let segment = try XCTUnwrap(sentence.segments.first { $0.text == form })
            XCTAssertEqual(segment.reading, sound)
            XCTAssertEqual(segment.itemID, word)
            XCTAssertFalse(ReadingAnnotations.isVisible(segment))
            XCTAssertTrue(ReadingAnnotations.isVisible(segment, showAnnotations: true))
            XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
        }
    }

    func testLiteralHandAndRouteUseTheSameCardOnEachSide() throws {
        let pack = try ContentPack.bundled()
        for (key, name) in [("001", "右手"), ("002", "左手")] {
            let id = "vn2x" + key
            XCTAssertEqual(pack.items.filter { $0.text == name }.map(\.id), [id])
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + id + suffix))
                XCTAssertEqual(sentence.segments.first { $0.text == name }?.itemID, id)
            }
        }
    }
}
