import XCTest
@testable import LearningCore

final class LocalRecoveryTests: XCTestCase {
    private func folder() throws -> URL {
        let path = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: path, withIntermediateDirectories: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: path) }
        return path
    }
    private func defaults() -> UserDefaults {
        let name = "dev.jplearn.recovery-tests." + UUID().uuidString
        let result = UserDefaults(suiteName: name)!
        addTeardownBlock { result.removePersistentDomain(forName: name) }
        return result
    }
    private func event() -> LearningEvent {
        LearningEvent(deviceID: UUID(), kind: .review, targetID: "v0001", skill: .meaning, rating: 3)
    }

    func testMissingPreferenceDomainRestoresFalseZeroIdentityAndFolderSelection() throws {
        let directory = try folder(), original = defaults(), replacement = defaults()
        let id = UUID().uuidString
        original.set(35, forKey: "dailyMinutes"); original.set(0, forKey: "dailyNewWords")
        original.set(false, forKey: "showFurigana"); original.set(true, forKey: "showRomaji")
        original.set(id, forKey: "deviceID"); original.set(Data([1, 2, 3]), forKey: "syncBookmark")
        original.set("日语学习", forKey: "folderName"); original.set("not ours", forKey: "unrelated")
        try LocalRecovery(directory: directory).savePreferences(LocalRecovery.preferences(in: original))
        XCTAssertEqual(try LocalRecovery(directory: directory).restoreMissingPreferences(to: replacement), 7)
        XCTAssertEqual(LocalRecovery.preferences(in: original), LocalRecovery.preferences(in: replacement))
        XCTAssertNil(replacement.object(forKey: "unrelated"))
        XCTAssertEqual(replacement.string(forKey: "deviceID"), id)
        XCTAssertNotNil(replacement.object(forKey: "showFurigana"))
        XCTAssertFalse(replacement.bool(forKey: "showFurigana"))
    }

    func testCurrentSettingsWinAndIntentionalFolderRemovalDoesNotReconnect() throws {
        let store = LocalRecovery(directory: try folder()), old = defaults(), current = defaults(), reopened = defaults()
        old.set(35, forKey: "dailyMinutes"); old.set(Data([4]), forKey: "syncBookmark")
        try store.savePreferences(LocalRecovery.preferences(in: old))
        current.set(15, forKey: "dailyMinutes")
        try store.restoreMissingPreferences(to: current)
        XCTAssertEqual(current.integer(forKey: "dailyMinutes"), 15)
        current.removeObject(forKey: "syncBookmark")
        try store.savePreferences(LocalRecovery.preferences(in: current))
        try store.restoreMissingPreferences(to: reopened)
        XCTAssertEqual(reopened.integer(forKey: "dailyMinutes"), 15)
        XCTAssertNil(reopened.object(forKey: "syncBookmark"))
    }

    func testGlobalAnnotationChoiceSurvivesPreferenceLossAndDoesNotOverrideCurrentChoice() throws {
        let store = LocalRecovery(directory: try folder()), original = defaults(), restored = defaults()
        original.set(true, forKey: "showFurigana")
        XCTAssertFalse(ReadingAnnotations.isEnabled(in: original))
        original.set(true, forKey: ReadingAnnotations.preferenceKey)
        try store.savePreferences(LocalRecovery.preferences(in: original))
        try store.restoreMissingPreferences(to: restored)
        XCTAssertTrue(ReadingAnnotations.isEnabled(in: restored))
        restored.set(false, forKey: ReadingAnnotations.preferenceKey)
        try store.restoreMissingPreferences(to: restored)
        XCTAssertFalse(ReadingAnnotations.isEnabled(in: restored))
        try store.savePreferences(LocalRecovery.preferences(in: restored))
        let reopened = defaults()
        try store.restoreMissingPreferences(to: reopened)
        XCTAssertNotNil(reopened.object(forKey: ReadingAnnotations.preferenceKey))
        XCTAssertFalse(ReadingAnnotations.isEnabled(in: reopened))
    }

    func testRecoveryMergesAfterPrimaryStorageLossWithoutInventingReviewsOrDiscardingNewEvents() throws {
        let directory = try folder(), first = event(), newer = event()
        try LocalRecovery(directory: directory).saveEvents([first], contentVersion: "0.21.0")
        let reopened = LocalRecovery(directory: directory)
        XCTAssertEqual(try reopened.mergingEvents([]), [first])
        XCTAssertEqual(try reopened.mergingEvents([first]), [first])
        let expected = try EventMerge.merge([first], [newer])
        XCTAssertEqual(try reopened.mergingEvents([newer]), expected)
        try reopened.saveEvents([newer], contentVersion: "0.21.0")
        XCTAssertEqual(try LocalRecovery(directory: directory).mergingEvents([]), expected)
        try reopened.saveEvents([], contentVersion: "0.21.0")
        XCTAssertEqual(try reopened.mergingEvents([]), expected)
    }

    func testConflictingIdentityAndInvalidReviewLeavePreviousCopyUntouched() throws {
        let store = LocalRecovery(directory: try folder()), original = event()
        try store.saveEvents([original], contentVersion: "0.21.0")
        let bytes = try Data(contentsOf: store.eventsURL)
        let collision = LearningEvent(id: original.id, deviceID: original.deviceID, timestamp: original.timestamp,
            kind: .review, targetID: original.targetID, skill: .meaning, rating: 4)
        XCTAssertThrowsError(try store.saveEvents([collision], contentVersion: "0.21.0"))
        let invalid = LearningEvent(deviceID: UUID(), kind: .review, targetID: "v0001", skill: .meaning, rating: 9)
        XCTAssertThrowsError(try store.saveEvents([invalid], contentVersion: "0.21.0"))
        XCTAssertEqual(try Data(contentsOf: store.eventsURL), bytes)
        XCTAssertEqual(try store.mergingEvents([]), [original])
    }

    func testCorruptRecoveryCannotBeSilentlyReplacedWithAnEmptyHistory() throws {
        let store = LocalRecovery(directory: try folder())
        let damaged = Data("partial".utf8)
        try damaged.write(to: store.eventsURL)
        XCTAssertThrowsError(try store.mergingEvents([]))
        XCTAssertThrowsError(try store.saveEvents([], contentVersion: "0.21.0"))
        XCTAssertEqual(try Data(contentsOf: store.eventsURL), damaged)
    }

    func testOversizedHistoryCannotReplaceALastReadableRecoveryCopy() throws {
        let store = LocalRecovery(directory: try folder()), original = event()
        try store.saveEvents([original], contentVersion: "0.21.0")
        let bytes = try Data(contentsOf: store.eventsURL)
        let text = String(repeating: "x", count: 100_000)
        let oversized = (0..<501).map { _ in
            LearningEvent(deviceID: UUID(), kind: .note, targetID: "v0001", value: text)
        }
        XCTAssertThrowsError(try store.saveEvents(oversized, contentVersion: "0.21.0"))
        XCTAssertEqual(try Data(contentsOf: store.eventsURL), bytes)
        XCTAssertEqual(try store.mergingEvents([]), [original])
    }

    func testInvalidPreferenceSnapshotFailsBeforeChangingAnyCurrentSetting() throws {
        let store = LocalRecovery(directory: try folder()), current = defaults()
        current.set(20, forKey: "dailyMinutes")
        XCTAssertThrowsError(try store.savePreferences(["dailyMinutes": .integer(-1)]))
        XCTAssertThrowsError(try store.savePreferences(["deviceID": .text("bad-id")]))
        XCTAssertThrowsError(try store.savePreferences(["unknown": .flag(true)]))
        try Data("{\"format\":\"dev.jplearn.settings\",\"version\":2,\"values\":{}}".utf8).write(to: store.settingsURL)
        XCTAssertThrowsError(try store.restoreMissingPreferences(to: current))
        XCTAssertEqual(current.integer(forKey: "dailyMinutes"), 20)
    }
}
