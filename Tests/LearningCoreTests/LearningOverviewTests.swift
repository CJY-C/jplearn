import XCTest
@testable import LearningCore

final class LearningOverviewTests: XCTestCase {
    private func review(_ id: String, _ skill: Skill) -> LearningEvent {
        LearningEvent(deviceID: UUID(), kind: .review, targetID: id, skill: skill, rating: 1, assisted: true)
    }

    func testDailyPracticeMovesRouteBeyondIntroducedUnitWithoutClaimingMastery() throws {
        let pack = try ContentPack.bundled(), first = try XCTUnwrap(pack.lessons.first)
        var events = first.itemIDs.compactMap { pack.item($0) }.flatMap { item in item.skills.map { review(item.id, $0) } }
        if let id = first.readingID { events.append(LearningEvent(deviceID: UUID(), kind: .readingAttempt, targetID: id, value: "incorrect")) }
        let overview = LearningOverview(pack: pack, events: events, tasks: [])
        XCTAssertNotEqual(overview.nextLessonID, first.id)
        XCTAssertFalse(LearningSnapshot(events: events).completedLessons.contains(first.id))
        XCTAssertTrue(events.filter { $0.kind == .review }.allSatisfy { $0.rating == 1 && $0.assisted })
    }

    func testOneReadingAnswerDoesNotFinishMeaningAndGrammarInTheRoute() throws {
        let pack = try ContentPack.bundled(), first = try XCTUnwrap(pack.lessons.first)
        let word = try XCTUnwrap(first.itemIDs.compactMap { pack.item($0) }.first { $0.skills.contains(.reading) })
        let overview = LearningOverview(pack: pack, events: [review(word.id, .reading)], tasks: [])
        XCTAssertEqual(overview.nextLessonID, first.id)
        XCTAssertLessThan(overview.practisedItemsInLesson, overview.totalItemsInLesson)
    }

    func testPlanDescriptionCountsActualPendingTasksAndGroupsNewWordSkills() throws {
        let pack = try ContentPack.bundled()
        let events = [review("v0001", .reading)]
        let tasks: [SessionTask] = [.recall(ReviewKey(itemID: "v0001", skill: .reading)),
            .recall(ReviewKey(itemID: "v0001", skill: .meaning)),
            .recall(ReviewKey(itemID: "v0002", skill: .reading)),
            .recall(ReviewKey(itemID: "v0002", skill: .meaning)),
            .exercise("e001a"), .reading("r001"), .rule("sample-rule")]
        let overview = LearningOverview(pack: pack, events: events, tasks: tasks)
        XCTAssertEqual(overview.planDescription, "复习 1 题 · 新词 1 项 · 补练 1 题 · 词句 1 题 · 阅读 1 篇 · 规则 1 组")
    }
}
