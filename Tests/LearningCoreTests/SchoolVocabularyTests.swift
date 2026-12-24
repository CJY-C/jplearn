import XCTest
@testable import LearningCore

final class SchoolVocabularyTests: XCTestCase {
    func testDictionaryDirectionRequiresSeparateRecall() throws {
        let pack = try ContentPack.bundled()
        let fromJapanese = try XCTUnwrap(pack.item("vn2v023"))
        let fromEnglish = try XCTUnwrap(pack.item("vn2v024"))
        XCTAssertEqual(fromJapanese.text, "和英")
        XCTAssertEqual(fromEnglish.text, "英和")
        let now = Date(timeIntervalSince1970: 1_800_000_000)
        let events = [Skill.reading, .meaning].map {
            LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                          targetID: fromJapanese.id, skill: $0, rating: 3)
        }
        let knowledge = ReadingKnowledge(pack: pack, events: events, now: now)
        XCTAssertTrue(knowledge.canApply(fromJapanese.id, .meaning))
        XCTAssertFalse(knowledge.canApply(fromEnglish.id, .meaning))
        XCTAssertFalse(knowledge.canApply(fromEnglish.id, .reading))
    }

    func testAttendingSchoolAndPointValuesHaveContextualAnnotations() throws {
        let pack = try ContentPack.bundled()
        let school = try XCTUnwrap(pack.sentence("svn2v001a"))
        let commute = try XCTUnwrap(school.segments.first { $0.text == "通" })
        XCTAssertEqual(commute.reading, "かよ")
        XCTAssertEqual(commute.itemID, "vn6110")
        XCTAssertFalse(ReadingAnnotations.isVisible(commute))
        XCTAssertTrue(ReadingAnnotations.isVisible(commute, showAnnotations: true))
        let score = try XCTUnwrap(pack.sentence("svn2v017b"))
        XCTAssertEqual(score.segments.filter { $0.text == "点" }.compactMap(\.itemID), ["vn3a133", "vn3a133"])
        XCTAssertEqual(SpeechText.sentence(score), "妹の成績は五点満点で四点だった。")
    }
}
