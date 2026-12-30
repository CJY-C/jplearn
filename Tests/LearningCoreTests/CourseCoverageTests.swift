import XCTest
@testable import LearningCore

final class CourseCoverageTests: XCTestCase {
    func testRouteCrossesEveryLevelAndPlannerReachesFinalVocabularyAfterRestore() throws {
        let pack = try ContentPack.bundled()
        let device = UUID()
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = try XCTUnwrap(TimeZone(secondsFromGMT: 0))
        let midnight = calendar.startOfDay(for: Date(timeIntervalSince1970: 1_800_000_000))
        let prior = midnight.addingTimeInterval(-60)
        let now = midnight.addingTimeInterval(60)
        var events: [LearningEvent] = []
        var seen = Set<String>()
        let finalLesson = try XCTUnwrap(pack.lessons.first { $0.id == "lvn2re21" })
        let lastWords = Set(finalLesson.itemIDs)
        XCTAssertEqual(lastWords.count, 5)

        func record(_ id: String) throws {
            guard seen.insert(id).inserted else { return }
            let item = try XCTUnwrap(pack.item(id))
            for skill in item.skills {
                events.append(LearningEvent(deviceID: device, timestamp: prior, kind: .review,
                                            targetID: id, skill: skill, rating: 4))
            }
        }
        for level in ["N5", "N4", "N3", "N2"] {
            let lessons = pack.lessons.filter { $0.level == level }
            let first = try XCTUnwrap(lessons.first)
            XCTAssertEqual(LearningOverview(pack: pack, events: events, tasks: []).nextLessonID, first.id)
            for lesson in lessons {
                for id in lesson.itemIDs where !lastWords.contains(id) { try record(id) }
                if let id = lesson.readingID {
                    events.append(LearningEvent(deviceID: device, timestamp: prior, kind: .readingAttempt,
                                                targetID: id, value: "correct"))
                }
            }
        }
        XCTAssertTrue(lastWords.isDisjoint(with: seen))
        XCTAssertEqual(seen.union(lastWords), Set(pack.items.map(\.id)))
        let backup = try ArchiveCodec.encode(ExchangeArchive(events: events, contentVersion: pack.version))
        let restored = try BackupRestorePlan(archive: ArchiveCodec.decode(backup), pack: pack,
                                             existing: [], current: nil, now: now)
        events = restored.events
        let tasks = try SessionPlanner.make(pack: pack, events: events, minutes: 20,
                                            now: now, calendar: calendar, newWordLimit: 5)
        let overview = LearningOverview(pack: pack, events: events, tasks: tasks)
        XCTAssertEqual(overview.nextLessonID, finalLesson.id)
        let targets = tasks.compactMap { task -> String? in
            if case .recall(let key) = task { return key.itemID }
            return nil
        }
        XCTAssertEqual(Set(targets), lastWords)
        for id in lastWords { try record(id) }
        XCTAssertNil(LearningOverview(pack: pack, events: events, tasks: []).nextLessonID)
    }
}
