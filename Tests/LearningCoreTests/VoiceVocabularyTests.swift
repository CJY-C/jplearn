import XCTest
@testable import LearningCore

final class VoiceVocabularyTests: XCTestCase {
    func testPronunciationFollowsMeaningAcrossScenes() throws {
        let pack = try ContentPack.bundled()
        for (suffix, surface, ruby, owner) in [
            ("014a", "方", "ほう", "vn3x003"), ("021b", "熱", "ねつ", "vn5962"),
            ("035b", "抱", "だ", "vn4854"), ("092a", "抱", "いだ", "vn3u015"),
            ("117a", "寝返りを打", "ねがえりをう", "vn2y117")
        ] {
            let sentence = try XCTUnwrap(pack.sentence("svn2y" + suffix))
            let segment = try XCTUnwrap(sentence.segments.first { $0.text == surface })
            XCTAssertEqual(segment.reading, ruby)
            XCTAssertEqual(segment.itemID, owner)
            XCTAssertFalse(ReadingAnnotations.isVisible(segment))
            XCTAssertTrue(ReadingAnnotations.isVisible(segment, showAnnotations: true))
            XCTAssertEqual(SpeechText.sentence(sentence), sentence.text)
        }
    }

    func testSharedStemsDoNotShareMeaningOrReadingCredit() throws {
        let pack = try ContentPack.bundled()
        let now = Date(timeIntervalSince1970: 1_800_000_000)
        for (a, b) in [("040", "052"), ("074", "075"), ("044", "043"), ("006", "064")] {
            let learned = try XCTUnwrap(pack.item("vn2y" + a))
            let other = try XCTUnwrap(pack.item("vn2y" + b))
            let events = [Skill.meaning, .reading].map {
                LearningEvent(deviceID: UUID(), timestamp: now, kind: .review,
                              targetID: learned.id, skill: $0, rating: 3)
            }
            let knowledge = ReadingKnowledge(pack: pack, events: events, now: now)
            XCTAssertTrue(knowledge.canApply(learned.id, .meaning))
            XCTAssertFalse(knowledge.canApply(other.id, .meaning))
            XCTAssertFalse(knowledge.canApply(other.id, .reading))
        }
    }

    func testEachVoiceContextHasAVisibleTargetOnlyWhenRequested() throws {
        let pack = try ContentPack.bundled()
        for number in 1...120 {
            let item = String(format: "vn2y%03d", number)
            for suffix in ["a", "b"] {
                let sentence = try XCTUnwrap(pack.sentence("s" + item + suffix))
                let marked = sentence.segments.filter { $0.itemID == item }
                XCTAssertEqual(marked.count, 1, sentence.id)
                let segment = try XCTUnwrap(marked.first)
                XCTAssertFalse(ReadingAnnotations.isVisible(segment))
                XCTAssertTrue(ReadingAnnotations.isVisible(segment, showAnnotations: true))
            }
        }
    }
}
