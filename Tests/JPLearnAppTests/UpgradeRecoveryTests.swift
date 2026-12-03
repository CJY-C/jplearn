import XCTest
import LearningCore
@testable import JPLearn

final class UpgradeRecoveryTests: XCTestCase {
    private func directory() throws -> URL {
        let path = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: path, withIntermediateDirectories: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: path) }
        return path
    }
    private func defaults() -> UserDefaults {
        let name = "dev.jplearn.upgrade-tests." + UUID().uuidString
        let result = UserDefaults(suiteName: name)!
        addTeardownBlock { result.removePersistentDomain(forName: name) }
        return result
    }

    @MainActor func testUpgradeRecoversEmptyPrimaryStoreAndLostPreferencesWithExactIdentity() throws {
        let recovery = try directory(), firstPrimary = try directory(), replacementPrimary = try directory()
        let before = defaults(), after = defaults(), id = UUID()
        before.set(id.uuidString, forKey: "deviceID")
        before.set(35, forKey: "dailyMinutes"); before.set(0, forKey: "dailyNewWords")
        before.set(false, forKey: "showFurigana"); before.set(true, forKey: "showRomaji")
        var first: AppModel? = try AppModel(storageDirectory: firstPrimary, recoveryDirectory: recovery, defaults: before)
        let records = [LearningEvent(deviceID: id, kind: .review, targetID: "v0001", skill: .reading, rating: 3),
            LearningEvent(deviceID: id, kind: .note, targetID: "v0001", value: "升级前笔记"),
            LearningEvent(deviceID: id, kind: .bookmark, targetID: "v0001", value: "true"),
            LearningEvent(deviceID: id, kind: .studyTime, targetID: UUID().uuidString, durationSeconds: 90)]
        try first?.append(records); try first?.flushRecovery()
        first = nil
        let reopened = try AppModel(storageDirectory: replacementPrimary, recoveryDirectory: recovery, defaults: after)
        XCTAssertEqual(reopened.deviceID, id)
        XCTAssertEqual(reopened.events, try EventMerge.merge([], records))
        XCTAssertEqual(reopened.snapshot.note("v0001"), "升级前笔记")
        XCTAssertTrue(reopened.snapshot.isBookmarked("v0001"))
        XCTAssertEqual(after.integer(forKey: "dailyMinutes"), 35)
        XCTAssertEqual(after.integer(forKey: "dailyNewWords"), 0)
        XCTAssertFalse(after.bool(forKey: "showFurigana"))
        XCTAssertEqual(try EventStore(directory: replacementPrimary).load(), reopened.events)
        XCTAssertEqual(try ArchiveCodec.decode(reopened.exportBackup()).events, reopened.events)
        XCTAssertFalse(reopened.events.contains { $0.kind == .review && $0.skill == .meaning })
    }

    @MainActor func testExistingDatabaseAndCurrentSettingsWinWhileOlderCopyAddsOnlyMissingEvents() throws {
        let primary = try directory(), recovery = try directory(), preferences = defaults(), id = UUID()
        let older = LearningEvent(deviceID: id, kind: .note, targetID: "v0001", value: "old")
        let newer = LearningEvent(deviceID: id, kind: .bookmark, targetID: "v0002", value: "true")
        try LocalRecovery(directory: recovery).saveEvents([older], contentVersion: "0.21.0")
        try LocalRecovery(directory: recovery).savePreferences(["dailyMinutes": .integer(40)])
        _ = try EventStore(directory: primary).append([newer], existing: [])
        preferences.set(15, forKey: "dailyMinutes")
        let model = try AppModel(storageDirectory: primary, recoveryDirectory: recovery, defaults: preferences)
        XCTAssertEqual(model.events, try EventMerge.merge([older], [newer]))
        XCTAssertEqual(preferences.integer(forKey: "dailyMinutes"), 15)
        try model.flushRecovery()
        let reopened = try AppModel(storageDirectory: primary, recoveryDirectory: recovery, defaults: preferences)
        XCTAssertEqual(reopened.events, model.events)
    }

    @MainActor func testFailedSecondaryWriteDoesNotHideTheReadablePrimaryJournal() throws {
        let primary = try directory(), other = try directory(), preferences = defaults()
        let blocked = other.appendingPathComponent("not-a-directory")
        try Data("retained file".utf8).write(to: blocked)
        let original = LearningEvent(deviceID: UUID(), kind: .note, targetID: "v0001", value: "kept")
        _ = try EventStore(directory: primary).append([original], existing: [])
        let model = try AppModel(storageDirectory: primary, recoveryDirectory: blocked, defaults: preferences)
        XCTAssertEqual(model.events, [original])
        XCTAssertNotNil(model.errorMessage)
        XCTAssertEqual(try Data(contentsOf: blocked), Data("retained file".utf8))
    }

    @MainActor func testConflictDoesNotSilentlyReplacePrimaryHistory() throws {
        let primary = try directory(), recovery = try directory(), preferences = defaults(), id = UUID(), eventID = UUID()
        let existing = LearningEvent(id: eventID, deviceID: id, kind: .note, targetID: "v0001", value: "retained")
        let conflict = LearningEvent(id: eventID, deviceID: id, timestamp: existing.timestamp, kind: .note,
            targetID: "v0001", value: "different")
        _ = try EventStore(directory: primary).append([existing], existing: [])
        try LocalRecovery(directory: recovery).saveEvents([conflict], contentVersion: "0.21.0")
        XCTAssertThrowsError(try AppModel(storageDirectory: primary, recoveryDirectory: recovery, defaults: preferences))
        XCTAssertEqual(try EventStore(directory: primary).load(), [existing])
        XCTAssertEqual(try LocalRecovery(directory: recovery).mergingEvents([]), [conflict])
    }
}
