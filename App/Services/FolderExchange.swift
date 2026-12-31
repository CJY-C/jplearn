import Foundation
import LearningCore

struct FolderExchangeResult {
    let events: [LearningEvent]
    let pendingDownloads: Int
    let written: Int
    enum Authorization {
        case unchanged
        case saved(Data, name: String)
        case oneTime
    }
    var authorization: Authorization = .unchanged
}

enum FolderExchange {
    enum Source {
        case selected(URL)
        case saved(Data)
    }

    /// Keep the picker grant open for the entire first exchange. Only return a
    /// replacement bookmark once the provider has accepted a write.
    static func exchange(source: Source, events: [LearningEvent], contentVersion: String) throws -> FolderExchangeResult {
        let directory: URL
        var renew = false
        switch source {
        case .selected(let url):
            directory = url
            renew = true
        case .saved(let data):
            do {
                directory = try URL(resolvingBookmarkData: data, options: [.withoutUI],
                                    relativeTo: nil, bookmarkDataIsStale: &renew)
            } catch {
                throw LearningError.invalid("无法恢复上次的文件夹授权。请在“文件”中确认目录可用，再重新选择。")
            }
        }
        guard directory.startAccessingSecurityScopedResource() else {
            throw LearningError.invalid("无法访问同步文件夹。请检查系统“文件与文件夹”权限，再重新选择。")
        }
        defer { directory.stopAccessingSecurityScopedResource() }
        var result = try exchange(directory: directory, events: events, contentVersion: contentVersion,
                                  verifyWritable: renew)
        if renew {
            do {
                let bookmark = try directory.bookmarkData(options: .minimalBookmark,
                    includingResourceValuesForKeys: nil, relativeTo: nil)
                result.authorization = .saved(bookmark, name: directory.lastPathComponent)
            } catch {
                // The picker grant can work even when saving it across launches fails.
                result.authorization = .oneTime
            }
        }
        return result
    }

    static func exchange(directory: URL, events: [LearningEvent], contentVersion: String,
                         verifyWritable: Bool = false) throws -> FolderExchangeResult {
        let (remote, pending) = try readBatches(in: directory)
        let merged = try EventMerge.merge(events, remote)
        let remoteIDs = Set(remote.map(\.id))
        let outgoing = events.filter { !remoteIDs.contains($0.id) }
        if !outgoing.isEmpty || verifyWritable {
            let data = outgoing.isEmpty ? nil : try ArchiveCodec.encode(
                ExchangeArchive(events: outgoing, contentVersion: contentVersion))
            do {
                // Coordinate the granted folder, including both names of the new file.
                try coordinated(directory, writing: true) { folder in
                    try publish(data, in: folder)
                }
            } catch {
                throw LearningError.invalid(writeFailure(error))
            }
        }
        return FolderExchangeResult(events: merged, pendingDownloads: pending, written: outgoing.count)
    }

    /// Keep all writes inside the selected directory. Other devices ignore a
    /// staging file even if the process stops before the same-directory rename.
    static func publish(_ data: Data?, in directory: URL, batchID: UUID = UUID()) throws {
        let manager = FileManager.default
        let staged = directory.appendingPathComponent(UUID().uuidString + ".jplearntmp")
        try (data ?? Data([0])).write(to: staged, options: .withoutOverwriting)
        guard data != nil else {
            try manager.removeItem(at: staged)
            return
        }
        let destination = directory.appendingPathComponent(batchID.uuidString + ".jplearnsync")
        do {
            try manager.moveItem(at: staged, to: destination)
        } catch {
            try? manager.removeItem(at: staged)
            throw error
        }
    }

    private static func permissionDenied(_ error: Error) -> Bool {
        let cause = error as NSError
        let underlying = cause.userInfo[NSUnderlyingErrorKey] as? NSError
        let codes = [NSFileReadNoPermissionError, NSFileWriteNoPermissionError, NSFileWriteVolumeReadOnlyError]
        return [cause, underlying].compactMap { $0 }.contains {
            ($0.domain == NSCocoaErrorDomain && codes.contains($0.code)) ||
            ($0.domain == NSPOSIXErrorDomain && [Int(EACCES), Int(EPERM), Int(EROFS)].contains($0.code))
        }
    }

    static func writeFailure(_ error: Error) -> String {
        if permissionDenied(error) {
            return "同步文件夹无写入权限。请在“文件”中确认可以新建文件，检查系统“文件与文件夹”权限，再重新选择专用文件夹。"
        }
        return "无法写入同步文件夹。\n" + error.localizedDescription
    }

    static func readFailure(_ error: Error, file: URL? = nil) -> String {
        let subject = file.map { "同步文件“\($0.lastPathComponent)”" } ?? "同步文件夹的内容"
        if permissionDenied(error) {
            return "没有权限读取\(subject)。请检查系统“文件与文件夹”权限，在应用内重新选择 iCloud Drive 中的专用文件夹。"
        }
        return "无法读取\(subject)。\n" + error.localizedDescription
    }

    private static func readBatches(in directory: URL) throws -> ([LearningEvent], Int) {
        let files: [URL]
        do {
            files = try coordinated(directory, writing: false) { folder in
                // Enumerate names first. Unrelated files may have different grants.
                try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [],
                    options: [.skipsHiddenFiles]).filter { $0.pathExtension == "jplearnsync" }
            }
        } catch {
            throw LearningError.invalid(readFailure(error))
        }
        var remote: [LearningEvent] = []
        var pending = 0
        for file in files.sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) {
            do {
                let values = try file.resourceValues(forKeys: [.isRegularFileKey, .isUbiquitousItemKey,
                                                                .ubiquitousItemDownloadingStatusKey])
                guard values.isRegularFile == true else { continue }
                if values.isUbiquitousItem == true,
                   values.ubiquitousItemDownloadingStatus != .current,
                   values.ubiquitousItemDownloadingStatus != .downloaded {
                    try FileManager.default.startDownloadingUbiquitousItem(at: file)
                    pending += 1
                    continue
                }
                let data: Data = try coordinated(file, writing: false) { url in
                    let size = try url.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0
                    guard size <= 70_000_000 else { throw LearningError.invalid("同步文件过大。") }
                    return try Data(contentsOf: url)
                }
                remote += try ArchiveCodec.decode(data).events
            } catch {
                throw LearningError.invalid(readFailure(error, file: file))
            }
        }
        return (remote, pending)
    }

    private static func coordinated<T>(_ url: URL, writing: Bool, body: @escaping (URL) throws -> T) throws -> T {
        let coordinator = NSFileCoordinator(filePresenter: nil)
        var coordinationError: NSError?
        var result: Result<T, Error>?
        if writing {
            coordinator.coordinate(writingItemAt: url, options: [], error: &coordinationError) { location in
                result = Result { try body(location) }
            }
        } else {
            coordinator.coordinate(readingItemAt: url, options: [], error: &coordinationError) { location in
                result = Result { try body(location) }
            }
        }
        if let error = coordinationError { throw error }
        guard let result = result else { throw LearningError.invalid("文件服务暂时不可用，请稍后重试。") }
        return try result.get()
    }
}
