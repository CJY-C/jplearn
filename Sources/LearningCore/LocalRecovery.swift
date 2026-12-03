import Foundation

/// A second, atomic copy inside Documents, independent of Core Data and preferences domains.
/// It cannot survive deleting the whole app container; exported backups remain separate.
public final class LocalRecovery {
    public enum Preference: Codable, Equatable {
        case integer(Int), flag(Bool), text(String), bytes(Data)
    }
    private struct Settings: Codable {
        let format: String
        let version: Int
        let values: [String: Preference]
    }
    public static let preferenceKeys = ["dailyMinutes", "dailyNewWords", "showRomaji", "showFurigana",
        "showKatakanaFurigana", ReadingAnnotations.preferenceKey, "voiceID", "deviceID", "syncBookmark", "folderName"]
    private let directory: URL
    public init(directory: URL) { self.directory = directory }
    public var eventsURL: URL { directory.appendingPathComponent("learning-records.json") }
    public var settingsURL: URL { directory.appendingPathComponent("settings.json") }

    public static func preferences(in defaults: UserDefaults) -> [String: Preference] {
        var values: [String: Preference] = [:]
        for key in preferenceKeys {
            guard defaults.object(forKey: key) != nil else { continue }
            switch key {
            case "dailyMinutes", "dailyNewWords": values[key] = .integer(defaults.integer(forKey: key))
            case "showRomaji", "showFurigana", "showKatakanaFurigana", ReadingAnnotations.preferenceKey:
                values[key] = .flag(defaults.bool(forKey: key))
            case "syncBookmark": if let value = defaults.data(forKey: key) { values[key] = .bytes(value) }
            default: if let value = defaults.string(forKey: key) { values[key] = .text(value) }
            }
        }
        return values
    }

    /// Existing settings win. Restore only values missing after a preferences-domain change.
    @discardableResult public func restoreMissingPreferences(to defaults: UserDefaults) throws -> Int {
        guard FileManager.default.fileExists(atPath: settingsURL.path) else { return 0 }
        let data = try Data(contentsOf: settingsURL)
        guard data.count <= 2_000_000 else { throw LearningError.invalid("本机设置恢复副本过大，未覆盖现有设置。") }
        let saved = try ExchangeCoding.decoder().decode(Settings.self, from: data)
        guard saved.format == "dev.jplearn.settings", saved.version == 1 else {
            throw LearningError.invalid("本机设置恢复副本版本不受支持，文件已保留。")
        }
        try Self.validate(saved.values)
        var restored = 0
        for (key, value) in saved.values where defaults.object(forKey: key) == nil {
            switch value {
            case .integer(let value): defaults.set(value, forKey: key)
            case .flag(let value): defaults.set(value, forKey: key)
            case .text(let value): defaults.set(value, forKey: key)
            case .bytes(let value): defaults.set(value, forKey: key)
            }
            restored += 1
        }
        return restored
    }

    public func savePreferences(_ values: [String: Preference]) throws {
        try Self.validate(values)
        let saved = Settings(format: "dev.jplearn.settings", version: 1, values: values)
        try write(ExchangeCoding.encoder().encode(saved), to: settingsURL)
    }

    /// Union by immutable event identity. Conflicts and invalid history fail before any write.
    public func mergingEvents(_ current: [LearningEvent]) throws -> [LearningEvent] {
        guard FileManager.default.fileExists(atPath: eventsURL.path) else { return try EventMerge.merge([], current) }
        let saved = try ExchangeArchive.decode(Data(contentsOf: eventsURL))
        return try EventMerge.merge(current, saved.events)
    }

    public func saveEvents(_ events: [LearningEvent], contentVersion: String) throws {
        let merged = try mergingEvents(events)
        let snapshot = ExchangeArchive(events: merged, contentVersion: contentVersion)
        let data = try snapshot.encoded()
        guard data.count <= 50_000_000 else {
            throw LearningError.invalid("恢复副本超过当前可读取大小，之前的副本已保留。")
        }
        try write(data, to: eventsURL)
    }

    private func write(_ data: Data, to url: URL) throws {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try data.write(to: url, options: .atomic)
    }

    private static func validate(_ values: [String: Preference]) throws {
        guard Set(values.keys).isSubset(of: Set(preferenceKeys)) else {
            throw LearningError.invalid("设置恢复副本含未知字段，未覆盖现有设置。")
        }
        for (key, value) in values {
            let valid: Bool
            switch (key, value) {
            case ("dailyMinutes", .integer(let value)): valid = (1...1_440).contains(value)
            case ("dailyNewWords", .integer(let value)): valid = (0...100).contains(value)
            case ("showRomaji", .flag), ("showFurigana", .flag), ("showKatakanaFurigana", .flag),
                 (ReadingAnnotations.preferenceKey, .flag): valid = true
            case ("deviceID", .text(let value)): valid = UUID(uuidString: value) != nil
            case ("voiceID", .text(let value)), ("folderName", .text(let value)): valid = value.utf8.count <= 10_000
            case ("syncBookmark", .bytes(let value)): valid = value.count <= 1_000_000
            default: valid = false
            }
            guard valid else { throw LearningError.invalid("设置恢复副本含无效值，未覆盖现有设置。") }
        }
    }
}
