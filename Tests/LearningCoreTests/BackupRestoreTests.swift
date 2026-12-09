import XCTest
@testable import LearningCore

final class BackupRestoreTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)

    private func defaults() -> UserDefaults {
        let name = "dev.jplearn.backup-tests." + UUID().uuidString
        let value = UserDefaults(suiteName: name)!
        addTeardownBlock { value.removePersistentDomain(forName: name) }
        return value
    }

    private func review(_ id: String = "v0001") -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now, kind: .review, targetID: id, skill: .reading, rating: 3)
    }

    func testOldEventOnlySchemasRestoreAcrossContentVersionsAndRepeatedImportIsIdempotent() throws {
        let pack = try ContentPack.bundled(), event = review()
        for version in [1, 2, 3] {
            var object = try XCTUnwrap(JSONSerialization.jsonObject(with:
                ExchangeArchive(events: [event], contentVersion: "0.19.0").encoded()) as? [String: Any])
            object["schemaVersion"] = version
            object.removeValue(forKey: "backupState")
            let archive = try ArchiveCodec.decode(JSONSerialization.data(withJSONObject: object))
            XCTAssertNil(archive.backupState)
            let plan = try BackupRestorePlan(archive: archive, pack: pack, existing: [], current: nil, now: now)
            XCTAssertEqual(plan.events, [event])
            XCTAssertEqual(plan.addedEvents, 1)
            let again = try BackupRestorePlan(archive: archive, pack: pack, existing: plan.events, current: nil, now: now)
            XCTAssertEqual(again.events, [event])
            XCTAssertEqual(again.addedEvents, 0)
            XCTAssertEqual(again.duplicateEvents, 1)
        }
    }

    func testFullBackupPreservesSessionIdentityAssistanceAndPortableSettings() throws {
        let preferences = defaults()
        preferences.set(35, forKey: "dailyMinutes")
        preferences.set(0, forKey: "dailyNewWords")
        preferences.set(true, forKey: "showRomaji")
        preferences.set(UUID().uuidString, forKey: "deviceID")
        preferences.set(Data([1, 2]), forKey: "syncBookmark")
        preferences.set("other-device-folder", forKey: "folderName")
        var session = SessionCheckpoint(tasks: [.recall(ReviewKey(itemID: "v0001", skill: .reading)),
                                                .recall(ReviewKey(itemID: "v0002", skill: .meaning))])
        session.assistedEntryIDs.insert(session.entries[1].id)
        let done = LearningEvent(id: session.entries[0].id, deviceID: UUID(), timestamp: now,
                                 kind: .review, targetID: "v0001", skill: .reading, rating: 3)
        let bytes = try ArchiveCodec.encode(ExchangeArchive(events: [done], contentVersion: "0.21.0",
            backupState: BackupState(defaults: preferences, checkpoint: session)))
        let archive = try ArchiveCodec.decode(bytes)
        let state = try XCTUnwrap(archive.backupState)
        XCTAssertNil(state.preferences["deviceID"])
        XCTAssertNil(state.preferences["syncBookmark"])
        XCTAssertNil(state.preferences["folderName"])
        let plan = try BackupRestorePlan(archive: archive, pack: ContentPack.bundled(), existing: [], current: nil, now: now)
        XCTAssertTrue(plan.restoredSession)
        XCTAssertEqual(plan.checkpoint?.id, session.id)
        XCTAssertEqual(plan.checkpoint?.current?.id, session.entries[1].id)
        XCTAssertTrue(plan.checkpoint?.assistedEntryIDs.contains(session.entries[1].id) == true)
        let restored = defaults()
        restored.set(20, forKey: "dailyMinutes")
        try state.restorePreferences(to: restored, overwrite: true)
        XCTAssertEqual(restored.integer(forKey: "dailyMinutes"), 35)
        XCTAssertEqual(restored.integer(forKey: "dailyNewWords"), 0)
        XCTAssertTrue(restored.bool(forKey: "showRomaji"))
    }

    func testMergeKeepsLocalSessionAndSettingsAndUnknownWordHistory() throws {
        let preferences = defaults(), current = SessionCheckpoint(tasks: [.recall(ReviewKey(itemID: "v0001", skill: .meaning))])
        preferences.set(40, forKey: "dailyMinutes")
        let event = review("future-word")
        let archive = ExchangeArchive(events: [event], contentVersion: "future-course",
            backupState: BackupState(defaults: preferences, checkpoint: SessionCheckpoint(tasks: [])))
        let plan = try BackupRestorePlan(archive: archive, pack: ContentPack.bundled(), existing: [], current: current, now: now)
        XCTAssertEqual(plan.events, [event])
        XCTAssertEqual(plan.unknownReviewEvents, 1)
        XCTAssertEqual(plan.checkpoint?.id, current.id)
        XCTAssertFalse(plan.restoredSession)
        let local = defaults()
        local.set(15, forKey: "dailyMinutes")
        try archive.backupState?.restorePreferences(to: local, overwrite: false)
        XCTAssertEqual(local.integer(forKey: "dailyMinutes"), 15)
    }

    func testUnavailablePendingTasksAreRemovedWithoutChangingHistoryOrInventingProgress() throws {
        let session = SessionCheckpoint(tasks: [.recall(ReviewKey(itemID: "future-word", skill: .meaning)),
                                                .rule("future-rule"), .reading("future-reading")])
        let archive = ExchangeArchive(events: [review("future-word")], contentVersion: "future-course",
                                     backupState: BackupState(defaults: defaults(), checkpoint: session))
        let plan = try BackupRestorePlan(archive: archive, pack: ContentPack.bundled(), existing: [], current: nil, now: now)
        XCTAssertNil(plan.checkpoint)
        XCTAssertEqual(plan.removedPendingTasks, 3)
        XCTAssertEqual(plan.events, archive.events)
        XCTAssertFalse(plan.events.contains { $0.kind == .lessonCompleted })
    }

    func testBackupStateAndJournalAreBothCoveredByChecksumAndFutureFormatsAreRejected() throws {
        let state = BackupState(defaults: defaults(), checkpoint: nil)
        let data = try ArchiveCodec.encode(ExchangeArchive(events: [review()], contentVersion: "0.21.0", backupState: state))
        var envelope = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let payload = try XCTUnwrap(Data(base64Encoded: envelope["payload"] as! String))
        var object = try XCTUnwrap(JSONSerialization.jsonObject(with: payload) as? [String: Any])
        var altered = try XCTUnwrap(object["backupState"] as? [String: Any])
        altered["schemaVersion"] = 99
        object["backupState"] = altered
        let changed = try JSONSerialization.data(withJSONObject: object)
        envelope["payload"] = changed.base64EncodedString()
        XCTAssertThrowsError(try ArchiveCodec.decode(JSONSerialization.data(withJSONObject: envelope)))
        XCTAssertThrowsError(try ArchiveCodec.decode(changed))
        object["backupState"] = nil
        object["schemaVersion"] = 99
        XCTAssertThrowsError(try ArchiveCodec.decode(JSONSerialization.data(withJSONObject: object)))
        XCTAssertThrowsError(try ArchiveCodec.decode(Data("not a backup".utf8)))
    }

    func testConflictingEventIdentityIsRejectedBeforeAPlanCanBeUsed() throws {
        let old = review()
        let conflicting = LearningEvent(id: old.id, deviceID: old.deviceID, timestamp: old.timestamp,
                                        kind: .review, targetID: "v0002", skill: .reading, rating: 3)
        XCTAssertThrowsError(try BackupRestorePlan(archive: ExchangeArchive(events: [conflicting], contentVersion: "0.21.0"),
            pack: ContentPack.bundled(), existing: [old], current: nil, now: now))
    }
}
