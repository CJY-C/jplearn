import XCTest
import LearningCore
@testable import JPLearn

final class BackupRestoreTests: XCTestCase {
    private func directory() throws -> URL {
        let path = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: path, withIntermediateDirectories: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: path) }
        return path
    }

    private func defaults() -> UserDefaults {
        let name = "dev.jplearn.backup-app-tests." + UUID().uuidString
        let value = UserDefaults(suiteName: name)!
        addTeardownBlock { value.removePersistentDomain(forName: name) }
        return value
    }

    @MainActor func testEventOnly0212BackupRebuildsRouteReviewsNotesAndTimeAfterReopening() throws {
        let path = try directory(), preferences = defaults(), model = try AppModel(storageDirectory: path, defaults: preferences)
        let first = try XCTUnwrap(model.pack.lessons.first), device = UUID()
        let earlier = Date().addingTimeInterval(-7 * 86_400)
        var records = first.itemIDs.compactMap { model.pack.item($0) }.flatMap { item in item.skills.map {
            LearningEvent(deviceID: device, timestamp: earlier, kind: .review, targetID: item.id, skill: $0, rating: 3)
        } }
        if let reading = first.readingID { records.append(LearningEvent(deviceID: device, timestamp: earlier,
            kind: .readingAttempt, targetID: reading, value: "correct")) }
        records += [LearningEvent(deviceID: device, kind: .note, targetID: "v0001", value: "旧版笔记"),
                    LearningEvent(deviceID: device, kind: .bookmark, targetID: "v0001", value: "true"),
                    LearningEvent(deviceID: device, kind: .studyTime, targetID: UUID().uuidString, durationSeconds: 90)]
        // Same event-only payload and checksum envelope as the 0.21.2 exporter.
        let bytes = try ArchiveCodec.encode(ExchangeArchive(events: records, contentVersion: "0.21.0"))
        let result = try model.importBackup(data: bytes)
        XCTAssertTrue(result.contains("旧版备份不含本轮位置和设置"))
        XCTAssertEqual(model.events, try EventMerge.merge([], records))
        XCTAssertGreaterThan(model.dueCount, 0)
        XCTAssertNotEqual(model.learningOverview(minutes: 20, newWordLimit: 10).nextLessonID, first.id)
        XCTAssertEqual(model.snapshot.note("v0001"), "旧版笔记")
        XCTAssertTrue(model.snapshot.isBookmarked("v0001"))
        XCTAssertTrue(try model.importBackup(data: bytes).contains("新增 0 条记录"))
        let empty = try ArchiveCodec.encode(ExchangeArchive(events: [], contentVersion: "0.21.0"))
        XCTAssertTrue(try model.importBackup(data: empty).contains("没有已完成的学习记录"))
        XCTAssertEqual(model.events, try EventMerge.merge([], records))
        let reopened = try AppModel(storageDirectory: path, defaults: preferences)
        XCTAssertEqual(reopened.events, model.events)
        XCTAssertEqual(reopened.dueCount, model.dueCount)
        XCTAssertEqual(StudyTime.today(events: reopened.events), 90, accuracy: 0.001)
    }

    @MainActor func testFullBackupRestoresPendingRoundAndSettingsToAnEmptyInstallation() throws {
        let before = defaults(), after = defaults()
        before.set(35, forKey: "dailyMinutes"); before.set(5, forKey: "dailyNewWords")
        let first = try AppModel(storageDirectory: directory(), defaults: before)
        try first.startToday(minutes: 5)
        let original = try XCTUnwrap(first.checkpoint), entry = try XCTUnwrap(original.current)
        try first.markAssisted(entryID: entry.id)
        let bytes = try first.exportBackup(), path = try directory()
        let replacement = try AppModel(storageDirectory: path, defaults: after)
        let id = replacement.deviceID
        let result = try replacement.importBackup(data: bytes)
        XCTAssertTrue(result.contains("已恢复未完成练习"))
        XCTAssertEqual(replacement.checkpoint?.id, original.id)
        XCTAssertEqual(replacement.checkpoint?.current?.id, entry.id)
        XCTAssertTrue(replacement.checkpoint?.assistedEntryIDs.contains(entry.id) == true)
        XCTAssertEqual(after.integer(forKey: "dailyMinutes"), 35)
        XCTAssertEqual(after.integer(forKey: "dailyNewWords"), 5)
        XCTAssertEqual(replacement.deviceID, id)
        let reopened = try AppModel(storageDirectory: path, defaults: after)
        XCTAssertEqual(reopened.checkpoint?.id, original.id)
        XCTAssertTrue(reopened.checkpoint?.assistedEntryIDs.contains(entry.id) == true)
    }

    @MainActor func testRejectedBackupCannotPartiallyReplaceCurrentHistoryOrPendingRound() throws {
        let model = try AppModel(storageDirectory: directory(), defaults: defaults())
        let original = LearningEvent(deviceID: UUID(), kind: .note, targetID: "v0001", value: "保留")
        try model.append([original]); try model.startToday(minutes: 5)
        let session = model.checkpoint?.id
        let conflict = LearningEvent(id: original.id, deviceID: original.deviceID, timestamp: original.timestamp,
                                     kind: .note, targetID: original.targetID, value: "不能覆盖")
        let bytes = try ArchiveCodec.encode(ExchangeArchive(events: [conflict], contentVersion: "0.21.0"))
        XCTAssertThrowsError(try model.importBackup(data: bytes))
        XCTAssertEqual(model.events, [original])
        XCTAssertEqual(model.checkpoint?.id, session)
        XCTAssertThrowsError(try model.importBackup(data: Data(bytes.dropLast(8))))
        XCTAssertEqual(model.events, [original])
        XCTAssertEqual(model.checkpoint?.id, session)
    }

    @MainActor func testSessionWriteFailureReportsAlreadySavedRecordsInsteadOfClaimingAnEmptyRestore() throws {
        let source = try AppModel(storageDirectory: directory(), defaults: defaults())
        let note = LearningEvent(deviceID: UUID(), kind: .note, targetID: "v0001", value: "已恢复的笔记")
        try source.append([note]); try source.startToday(minutes: 5)
        let data = try source.exportBackup(), path = try directory()
        let model = try AppModel(storageDirectory: path, defaults: defaults())
        try FileManager.default.createDirectory(at: path.appendingPathComponent("session.json"), withIntermediateDirectories: false)
        let message = try model.importBackup(data: data)
        XCTAssertTrue(message.contains("学习记录已保存，但本轮位置或设置未能完整恢复"))
        XCTAssertEqual(model.events, [note])
        XCTAssertEqual(try EventStore(directory: path).load(), [note])
        XCTAssertNil(model.checkpoint)
    }
}
