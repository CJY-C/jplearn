import XCTest
import LearningCore
@testable import JPLearn

final class PersistenceTests: XCTestCase {
    private func directory() throws -> URL {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        addTeardownBlock { try? FileManager.default.removeItem(at: url) }
        return url
    }
    private func event() -> LearningEvent {
        LearningEvent(deviceID: UUID(), kind: .review, targetID: "v0001", skill: .reading, rating: 3)
    }

    @MainActor func testJournalSurvivesReopeningAndDuplicateImport() throws {
        let folder = try directory()
        let first = try EventStore(directory: folder)
        let original = event()
        let saved = try first.append([original], existing: [])
        _ = try first.append([original], existing: saved)
        let second = try EventStore(directory: folder)
        XCTAssertEqual(try second.load(), [original])
    }

    @MainActor func testInvalidBatchDoesNotPartiallyCommit() throws {
        let store = try EventStore(directory: directory())
        let original = event()
        let saved = try store.append([original], existing: [])
        let invalid = LearningEvent(deviceID: UUID(), kind: .review, targetID: "v0002", skill: .reading, rating: 9)
        XCTAssertThrowsError(try store.append([event(), invalid], existing: saved))
        XCTAssertEqual(try store.load(), [original])
    }

    func testTwoDevicesExchangeOfflineAnswersWithoutOverwriting() throws {
        let folder = try directory()
        let a = event(), b = event()
        let first = try FolderExchange.exchange(directory: folder, events: [a], contentVersion: "test")
        XCTAssertEqual(first.written, 1)
        let second = try FolderExchange.exchange(directory: folder, events: [b], contentVersion: "test")
        XCTAssertEqual(second.events.count, 2)
        let third = try FolderExchange.exchange(directory: folder, events: first.events, contentVersion: "test")
        XCTAssertEqual(third.events, second.events)
        XCTAssertEqual(third.written, 0)
        let again = try FolderExchange.exchange(directory: folder, events: third.events, contentVersion: "test")
        XCTAssertEqual(again.events.count, 2)
        XCTAssertEqual(try FileManager.default.contentsOfDirectory(atPath: folder.path).count, 2)
    }

    func testCorruptFileDoesNotPublishAnotherBatch() throws {
        let folder = try directory()
        try Data("partial".utf8).write(to: folder.appendingPathComponent("damaged.jplearnsync"))
        XCTAssertThrowsError(try FolderExchange.exchange(directory: folder, events: [event()], contentVersion: "test"))
        XCTAssertEqual(try FileManager.default.contentsOfDirectory(atPath: folder.path), ["damaged.jplearnsync"])
    }

    func testEmptySelectionChecksWritesWithoutPublishingAnEmptyBatch() throws {
        let folder = try directory()
        let result = try FolderExchange.exchange(directory: folder, events: [], contentVersion: "test", verifyWritable: true)
        XCTAssertEqual(result.written, 0)
        XCTAssertTrue(try FileManager.default.contentsOfDirectory(atPath: folder.path).isEmpty)
    }

    func testInterruptedStagingFileIsIgnoredAndNeverReused() throws {
        let folder = try directory()
        let partial = folder.appendingPathComponent("existing.jplearntmp")
        try Data("partial".utf8).write(to: partial)
        let original = event()
        let result = try FolderExchange.exchange(directory: folder, events: [original], contentVersion: "test", verifyWritable: true)
        XCTAssertEqual(result.written, 1)
        let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
        XCTAssertEqual(files.count, 2)
        XCTAssertEqual(try Data(contentsOf: partial), Data("partial".utf8))
        let batch = try XCTUnwrap(files.first { $0.pathExtension == "jplearnsync" })
        XCTAssertEqual(try ArchiveCodec.decode(Data(contentsOf: batch)).events, [original])
    }

    func testPublishCollisionPreservesExistingBatchAndCleansOwnTemporaryFile() throws {
        let folder = try directory(), id = UUID()
        let existing = folder.appendingPathComponent(id.uuidString + ".jplearnsync")
        let data = Data("preserve".utf8)
        try data.write(to: existing)
        XCTAssertThrowsError(try FolderExchange.publish(Data("new".utf8), in: folder, batchID: id))
        XCTAssertEqual(try Data(contentsOf: existing), data)
        XCTAssertEqual(try FileManager.default.contentsOfDirectory(atPath: folder.path), [existing.lastPathComponent])
    }

    func testReadDenialDistinguishesDirectoryFromBatchWithoutExposingPaths() {
        let error = NSError(domain: NSCocoaErrorDomain, code: NSFileReadNoPermissionError)
        let directory = FolderExchange.readFailure(error)
        XCTAssertTrue(directory.contains("没有权限读取同步文件夹"))
        XCTAssertFalse(directory.contains("写入"))
        let batch = FolderExchange.readFailure(error, file: URL(fileURLWithPath: "/private/a.jplearnsync"))
        XCTAssertTrue(batch.contains("a.jplearnsync"))
        XCTAssertFalse(batch.contains("/private"))
        XCTAssertFalse(FolderExchange.readFailure(CocoaError(.fileReadCorruptFile)).contains("权限"))
    }

    func testWritePermissionMessageIsDistinctFromStorageFull() {
        let wrapped = NSError(domain: NSCocoaErrorDomain, code: NSFileWriteUnknownError,
                              userInfo: [NSUnderlyingErrorKey: NSError(domain: NSPOSIXErrorDomain, code: Int(EACCES))])
        for error in [wrapped, NSError(domain: NSCocoaErrorDomain, code: NSFileWriteVolumeReadOnlyError),
                      NSError(domain: NSCocoaErrorDomain, code: NSFileWriteNoPermissionError)] {
            XCTAssertTrue(FolderExchange.writeFailure(error).contains("无写入权限"))
        }
        XCTAssertFalse(FolderExchange.writeFailure(CocoaError(.fileWriteOutOfSpace)).contains("无写入权限"))
    }

    @MainActor func testFailedFolderSelectionPreservesExistingConnectionAndEvents() async throws {
        let suite = "dev.jplearn.sync-tests." + UUID().uuidString
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let old = Data("previous".utf8)
        defaults.set(old, forKey: "syncBookmark")
        defaults.set("original", forKey: "folderName")
        let app = try AppModel(storageDirectory: directory(), defaults: defaults)
        let original = event()
        try app.append([original])
        let missing = try directory().appendingPathComponent("missing", isDirectory: true)
        await app.sync(selectedFolder: missing)
        XCTAssertEqual(app.events, [original])
        XCTAssertEqual(defaults.data(forKey: "syncBookmark"), old)
        XCTAssertEqual(app.folderName, "original")
        XCTAssertTrue(app.syncMessage.contains("未更改同步设置"))
        XCTAssertFalse(app.isSyncing)
    }
}
