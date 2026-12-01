import XCTest
import LearningCore
@testable import JPLearn

final class KanaPracticeTests: XCTestCase {
    private func directory() throws -> URL {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: folder) }
        return folder
    }

    @MainActor func testLessonStartsWithHiraganaMeaningAndKeepsRealReadingTasks() throws {
        let model = try AppModel(storageDirectory: directory())
        let lesson = try XCTUnwrap(model.pack.lessons.first { $0.itemIDs.contains("v0049") })
        try model.startLesson(lesson)
        let ids = model.checkpoint?.entries.map { $0.task.id } ?? []
        XCTAssertTrue(ids.contains("recall:v0049:meaning"))
        XCTAssertFalse(ids.contains("recall:v0049:reading"))
        let decoding = lesson.itemIDs.compactMap { model.pack.item($0) }.filter {
            $0.skills.contains(.reading)
        }
        XCTAssertFalse(decoding.isEmpty)
        XCTAssertTrue(decoding.allSatisfy { ids.contains("recall:\($0.id):reading") })
        XCTAssertTrue(model.events.isEmpty)
    }

    @MainActor func testRelaunchPersistsPrunedQueueAndKeepsJournalAndBackupUnchanged() throws {
        let folder = try directory()
        let old = LearningEvent(deviceID: UUID(), kind: .review, targetID: "v0049", skill: .reading, rating: 3)
        _ = try EventStore(directory: folder).append([old], existing: [])
        var queue = SessionCheckpoint(tasks: [.recall(ReviewKey(itemID: "v0049", skill: .reading)),
            .recall(ReviewKey(itemID: "v0049", skill: .meaning))])
        let retired = queue.entries[0].id, retained = queue.entries[1].id
        queue.assistedEntryIDs.insert(retired)
        let sessionURL = folder.appendingPathComponent("session.json")
        try ExchangeCoding.encoder().encode(queue).write(to: sessionURL, options: .atomic)
        let model = try AppModel(storageDirectory: folder)
        XCTAssertEqual(model.checkpoint?.current?.id, retained)
        XCTAssertEqual(model.events, [old])
        XCTAssertEqual(model.checkpoint?.assistedEntryIDs, [])
        let saved = try ExchangeCoding.decoder().decode(SessionCheckpoint.self, from: Data(contentsOf: sessionURL))
        XCTAssertEqual(saved.entries.map(\.id), [retained])
        XCTAssertEqual(saved.id, queue.id)
        XCTAssertEqual(try ArchiveCodec.decode(model.exportBackup()).events, [old])
        let reopened = try AppModel(storageDirectory: folder)
        try reopened.resumeSession()
        XCTAssertEqual(reopened.checkpoint?.current?.id, retained)
        try reopened.recordAnswer(entryID: retired, rating: 4, assisted: false)
        XCTAssertEqual(reopened.events, [old], "A stale view cannot rate a retired task")
        try reopened.answer(entryID: retained, rating: 3, assisted: false)
        XCTAssertNil(reopened.checkpoint?.current)
        XCTAssertEqual(reopened.events.filter { $0.kind == .review && $0.skill == .reading }, [old])
        XCTAssertEqual(reopened.events.filter { $0.kind == .review && $0.skill == .meaning }.count, 1)
        XCTAssertFalse(reopened.events.contains { $0.kind == .lessonCompleted })
    }
}
