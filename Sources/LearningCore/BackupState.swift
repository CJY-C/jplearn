import Foundation

/// Optional backup-only state. Event-only archives and sync batches remain readable.
public struct BackupState: Codable {
    public let schemaVersion: Int
    public let preferences: [String: LocalRecovery.Preference]
    public let checkpoint: SessionCheckpoint?
    public static let preferenceKeys: Set<String> = [
        "dailyMinutes", "dailyNewWords", "showRomaji", ReadingAnnotations.preferenceKey, "voiceID"
    ]

    public init(defaults: UserDefaults, checkpoint: SessionCheckpoint?) {
        schemaVersion = 1
        preferences = LocalRecovery.preferences(in: defaults).filter { Self.preferenceKeys.contains($0.key) }
        self.checkpoint = checkpoint
    }

    public func validate() throws {
        guard schemaVersion == 1, Set(preferences.keys).isSubset(of: Self.preferenceKeys) else {
            throw LearningError.invalid("备份中的学习设置版本不受支持，请更新应用后再恢复。")
        }
        try LocalRecovery.validate(preferences)
        try checkpoint?.validate()
    }

    /// On an empty installation restore the saved choices; a merge keeps current choices.
    @discardableResult public func restorePreferences(to defaults: UserDefaults, overwrite: Bool) throws -> Int {
        try validate()
        var count = 0
        for (key, value) in preferences where overwrite || defaults.object(forKey: key) == nil {
            switch value {
            case .integer(let value): defaults.set(value, forKey: key)
            case .flag(let value): defaults.set(value, forKey: key)
            case .text(let value): defaults.set(value, forKey: key)
            case .bytes: continue
            }
            count += 1
        }
        return count
    }
}

/// Validate before any journal write, and never replace a current local session.
public struct BackupRestorePlan {
    public let events: [LearningEvent]
    public let checkpoint: SessionCheckpoint?
    public let addedEvents: Int
    public let duplicateEvents: Int
    public let restoredSession: Bool
    public let unknownReviewEvents: Int
    public let removedPendingTasks: Int

    public init(archive: ExchangeArchive, pack: ContentPack, existing: [LearningEvent],
                current: SessionCheckpoint?, now: Date = Date()) throws {
        try archive.backupState?.validate()
        events = try EventMerge.merge(existing, archive.events)
        try ReviewScheduler().validateHistory(events)
        let existingIDs = Set(existing.map(\.id))
        let incomingIDs = Set(archive.events.map(\.id))
        addedEvents = incomingIDs.subtracting(existingIDs).count
        duplicateEvents = incomingIDs.intersection(existingIDs).count
        unknownReviewEvents = archive.events.filter { $0.kind == .review && pack.item($0.targetID) == nil }.count
        let active = current?.current == nil ? nil : current
        var pending = active ?? archive.backupState?.checkpoint
        var removed = 0
        if var value = pending {
            try value.validate()
            value.recover(recordedIDs: Set(events.map(\.id)))
            let remaining = value.entries.count - value.index
            value.removeUnavailableRecalls(pack: pack)
            value.removeUnavailableRules(pack: pack)
            value.removeUnavailableReadings(pack: pack, events: events, now: now)
            removed = remaining - (value.entries.count - value.index)
            pending = value.current == nil ? nil : value
        }
        checkpoint = pending
        restoredSession = active == nil && pending != nil
        removedPendingTasks = removed
    }
}
