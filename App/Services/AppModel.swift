import SwiftUI
import Combine
import LearningCore

@MainActor final class AppModel: ObservableObject {
    let pack: ContentPack
    let speech = SpeechService()
    let studyClock = StudyClock()
    let deviceID: UUID
    private let store: EventStore
    private let checkpointURL: URL
    private let defaults: UserDefaults
    private let recovery: LocalRecovery
    private let recoveryQueue = DispatchQueue(label: "dev.jplearn.recovery", qos: .utility)
    private var recoveryWork: DispatchWorkItem?
    private var preferenceObserver: AnyCancellable?
    @Published private(set) var events: [LearningEvent]
    @Published private(set) var checkpoint: SessionCheckpoint?
    @Published var errorMessage: String?
    @Published var isSyncing = false
    @Published var syncMessage = "尚未选择同步文件夹"
    @Published var folderName: String
    private var cachedPlanKey: String?
    private var cachedPlan: [SessionTask] = []
    private var cachedDueCount = 0
    private(set) var readingKnowledge = ReadingKnowledge(events: [])

    var dueCount: Int { cachedDueCount }

    var snapshot: LearningSnapshot { LearningSnapshot(events: events) }

    init(storageDirectory: URL? = nil, recoveryDirectory: URL? = nil, defaults: UserDefaults = .standard) throws {
        pack = try ContentPack.bundled()
        self.defaults = defaults
        let directory = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask,
                                                    appropriateFor: nil, create: true)
        var dataDirectory = storageDirectory ?? directory.appendingPathComponent("JPLearn", isDirectory: true)
        #if DEBUG
        if let testID = ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_SESSION"], UUID(uuidString: testID) != nil {
            dataDirectory = directory.appendingPathComponent("JPLearn-UITests-" + testID, isDirectory: true)
        }
        #endif
        try FileManager.default.createDirectory(at: dataDirectory, withIntermediateDirectories: true)
        let copyDirectory: URL
        if let recoveryDirectory = recoveryDirectory { copyDirectory = recoveryDirectory }
        else if storageDirectory != nil || dataDirectory.lastPathComponent.hasPrefix("JPLearn-UITests-") {
            copyDirectory = dataDirectory.appendingPathComponent("Recovery", isDirectory: true)
        } else {
            let documents = try FileManager.default.url(for: .documentDirectory, in: .userDomainMask,
                                                        appropriateFor: nil, create: true)
            copyDirectory = documents.appendingPathComponent("JPLearn-Recovery", isDirectory: true)
        }
        let localRecovery = LocalRecovery(directory: copyDirectory)
        recovery = localRecovery
        try localRecovery.restoreMissingPreferences(to: defaults)
        if let value = defaults.string(forKey: "deviceID"), let id = UUID(uuidString: value) { deviceID = id }
        else { let generated = UUID(); deviceID = generated; defaults.set(generated.uuidString, forKey: "deviceID") }
        let eventStore = try EventStore(directory: dataDirectory)
        store = eventStore
        let journal = try eventStore.load()
        let recovered = try localRecovery.mergingEvents(journal)
        try ReviewScheduler().validateHistory(recovered)
        var loadedEvents = recovered == journal ? journal : try eventStore.append(recovered, existing: journal)
        #if DEBUG
        if ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_KNOWN_VOCABULARY"] == "1",
           ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_SESSION"] != nil, loadedEvents.isEmpty {
            let fixtureDeviceID = deviceID
            let exhausted = ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_EXHAUSTED"] == "1"
            let longReading = ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_LONG_READING"] == "1"
            var seed = pack.items.flatMap { item -> [LearningEvent] in
                let skills: [Skill] = item.kind == "word" || exhausted || longReading ? item.skills : (item.id == "g001" ? [.grammar] : [])
                return skills.map { LearningEvent(deviceID: fixtureDeviceID, kind: .review, targetID: item.id, skill: $0, rating: 3) }
            }
            if exhausted {
                seed += pack.readings.map { LearningEvent(deviceID: fixtureDeviceID, kind: .readingAttempt, targetID: $0.id, value: "correct") }
                for rule in pack.learningRules ?? [] {
                    let set = rule.practiceSets[0], context = UUID().uuidString
                    seed += set.questions.map { LearningEvent(deviceID: fixtureDeviceID, kind: .questionAttempt,
                        targetID: $0.id, value: String($0.answerIndex), contextID: context, correct: true) }
                    seed.append(LearningEvent(deviceID: fixtureDeviceID, kind: .placement,
                        targetID: set.id, value: "passed", contextID: context))
                }
            }
            loadedEvents = try eventStore.append(seed, existing: [])
        }
        #endif
        events = loadedEvents
        try ReviewScheduler().validateHistory(loadedEvents)
        let sessionURL = dataDirectory.appendingPathComponent("session.json")
        checkpointURL = sessionURL
        var checkpointIssue: String?
        if FileManager.default.fileExists(atPath: sessionURL.path) {
            do {
                let stored = try Data(contentsOf: sessionURL)
                var restored = try ExchangeCoding.decoder().decode(SessionCheckpoint.self, from: stored)
                try restored.validate()
                restored.recover(recordedIDs: Set(loadedEvents.map(\.id)))
                restored.removeUnavailableRecalls(pack: pack)
                restored.removeUnavailableReadings(pack: pack, events: loadedEvents)
                let updated = try ExchangeCoding.encoder().encode(restored)
                if updated != stored { try updated.write(to: sessionURL, options: .atomic) }
                checkpoint = restored
            } catch {
                checkpointIssue = "上次学习安排无法恢复。已完成的学习记录仍保留，可以重新开始。"
            }
        }
        folderName = defaults.string(forKey: "folderName") ?? ""
        #if DEBUG
        if ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_ANNOTATION_SEQUENCE"] == "1",
           let session = ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_SESSION"],
           UUID(uuidString: session) != nil, checkpoint == nil {
            let fixture = SessionCheckpoint(tasks: [
                .recall(ReviewKey(itemID: "vn5001", skill: .reading)),
                .recall(ReviewKey(itemID: "v0001", skill: .meaning)),
                .exercise("e001a"), .exercise("e002a")
            ])
            try ExchangeCoding.encoder().encode(fixture).write(to: sessionURL, options: .atomic)
            checkpoint = fixture
        }
        if ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_LONG_READING"] == "1",
           ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_SESSION"] != nil, checkpoint == nil {
            let readingID = ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_READING_ID"] ?? "r024"
            let fixture = SessionCheckpoint(tasks: [.reading(readingID)])
            try ExchangeCoding.encoder().encode(fixture).write(to: sessionURL, options: .atomic)
            checkpoint = fixture
        }
        if let wordID = ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_WORD_ID"],
           ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_SESSION"] != nil,
           let item = pack.item(wordID), item.kind == "word", checkpoint == nil,
           let skill = item.skills.first {
            let fixture = SessionCheckpoint(tasks: [.recall(ReviewKey(itemID: wordID, skill: skill))])
            try ExchangeCoding.encoder().encode(fixture).write(to: sessionURL, options: .atomic)
            checkpoint = fixture
        }
        if let exerciseID = ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_EXERCISE_ID"],
           ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_SESSION"] != nil,
           pack.exercises.contains(where: { $0.id == exerciseID }), checkpoint == nil {
            let fixture = SessionCheckpoint(tasks: [.exercise(exerciseID)])
            try ExchangeCoding.encoder().encode(fixture).write(to: sessionURL, options: .atomic)
            checkpoint = fixture
        }
        if let setID = ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_RULE_SET_ID"],
           ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_SESSION"] != nil,
           pack.rule(forSet: setID) != nil, checkpoint == nil {
            let fixture = SessionCheckpoint(tasks: [.rule(setID)])
            try ExchangeCoding.encoder().encode(fixture).write(to: sessionURL, options: .atomic)
            checkpoint = fixture
        }
        #endif
        if !folderName.isEmpty { syncMessage = "本机已保存，可同步学习记录" }
        errorMessage = checkpointIssue
        readingKnowledge = ReadingKnowledge(pack: pack, events: loadedEvents)
        cachedDueCount = (try? ReviewScheduler().dueKeys(events: loadedEvents, pack: pack).count) ?? 0
        studyClock.onInterval = { [weak self] id, interval in
            guard let self = self else { throw LearningError.invalid("暂时无法保存学习时间。") }
            try self.append([LearningEvent(deviceID: self.deviceID, timestamp: interval.end, kind: .studyTime,
                                           targetID: id.uuidString, durationSeconds: interval.duration)])
        }
        studyClock.onError = { [weak self] error in self?.errorMessage = error.localizedDescription }
        do {
            try localRecovery.saveEvents(loadedEvents, contentVersion: pack.version)
            try localRecovery.savePreferences(LocalRecovery.preferences(in: defaults))
        } catch {
            errorMessage = "学习记录已保存在本机，但恢复副本未能更新：" + error.localizedDescription
        }
        preferenceObserver = NotificationCenter.default.publisher(for: UserDefaults.didChangeNotification, object: defaults)
            .receive(on: RunLoop.main).sink { [weak self] _ in self?.scheduleRecovery() }
    }

    private func scheduleRecovery() {
        recoveryWork?.cancel()
        let events = events, version = pack.version, preferences = LocalRecovery.preferences(in: defaults)
        let recovery = recovery
        let work = DispatchWorkItem { [weak self] in
            do {
                try recovery.saveEvents(events, contentVersion: version)
                try recovery.savePreferences(preferences)
            } catch {
                DispatchQueue.main.async { self?.errorMessage = "学习记录已保存在本机，但恢复副本未能更新：" + error.localizedDescription }
            }
        }
        recoveryWork = work
        recoveryQueue.asyncAfter(deadline: .now() + 0.5, execute: work)
    }

    /// Flush before suspension or explicit settings dismissal; queued writes never touch Core Data.
    func flushRecovery() throws {
        recoveryWork?.cancel()
        let events = events, version = pack.version, preferences = LocalRecovery.preferences(in: defaults)
        try recoveryQueue.sync {
            try recovery.saveEvents(events, contentVersion: version)
            try recovery.savePreferences(preferences)
        }
    }

    deinit { recoveryWork?.cancel() }

    func perform(_ action: () throws -> Void) {
        do { try action() } catch { errorMessage = error.localizedDescription }
    }

    func append(_ incoming: [LearningEvent]) throws {
        // Validate scheduler replay before the store transaction, including imported records.
        let merged = try EventMerge.merge(events, incoming)
        if incoming.contains(where: { $0.kind == .review }) { try ReviewScheduler().validateHistory(merged) }
        events = try store.append(incoming, existing: events)
        scheduleRecovery()
        if incoming.contains(where: { [.review, .readingAttempt, .placement, .lessonCompleted].contains($0.kind) }) {
            cachedPlanKey = nil
            if incoming.contains(where: { [.review, .placement].contains($0.kind) }) {
                readingKnowledge = ReadingKnowledge(pack: pack, events: events)
                cachedDueCount = try ReviewScheduler().dueKeys(events: events, pack: pack).count
            }
        }
    }

    func startToday(minutes: Int) throws {
        if checkpoint != nil { try resumeSession(); return }
        let tasks = try plannedTasks(minutes: minutes)
        guard !tasks.isEmpty else { return }
        try saveCheckpoint(SessionCheckpoint(tasks: tasks))
    }

    func plannedTasks(minutes: Int, newWordLimit: Int? = nil) throws -> [SessionTask] {
        let remaining = StudyTime.remainingSeconds(targetMinutes: minutes, studiedSeconds: StudyTime.today(events: events))
        let plannedMinutes = remaining > 0 ? max(1, Int(ceil(remaining / 60))) : minutes
        let limit = newWordLimit ?? (defaults.object(forKey: "dailyNewWords") as? Int ?? 10)
        let key = "\(Int(Date().timeIntervalSince1970 / 30)):\(plannedMinutes):\(limit)"
        if cachedPlanKey == key { return cachedPlan }
        let result = try SessionPlanner.make(pack: pack, events: events, minutes: plannedMinutes, newWordLimit: limit)
        cachedPlan = result; cachedPlanKey = key
        return result
    }

    func canStartToday(minutes: Int, newWordLimit: Int? = nil) -> Bool {
        checkpoint != nil || ((try? plannedTasks(minutes: minutes, newWordLimit: newWordLimit).isEmpty) == false)
    }

    func learningOverview(minutes: Int, newWordLimit: Int) -> LearningOverview {
        let tasks: [SessionTask]
        if let current = checkpoint, current.current != nil {
            tasks = current.entries.dropFirst(current.index).map(\.task)
        } else {
            tasks = (try? plannedTasks(minutes: minutes, newWordLimit: newWordLimit)) ?? []
        }
        return LearningOverview(pack: pack, events: events, tasks: tasks)
    }

    func resumeSession() throws {
        guard var current = checkpoint else { return }
        current.recover(recordedIDs: Set(events.map(\.id)))
        current.removeUnavailableRecalls(pack: pack)
        if let entry = current.current, case .reading(let id) = entry.task,
           let reading = pack.readings.first(where: { $0.id == id }) {
            let answered = Set(events.filter { $0.kind == .questionAttempt && $0.contextID == entry.id.uuidString }.map(\.targetID))
            let index = reading.allQuestions.prefix { answered.contains($0.id) }.count
            current.questionIndex = index
            if index == reading.allQuestions.count {
                try completeReading(entry: entry, reading: reading)
                current.recover(recordedIDs: Set(events.map(\.id)))
                current.questionIndex = nil
            }
        }
        if let entry = current.current, case .rule(let id) = entry.task,
           let rule = pack.rule(forSet: id), let set = rule.practiceSets.first(where: { $0.id == id }) {
            let answered = Set(events.filter { $0.kind == .questionAttempt && $0.contextID == entry.id.uuidString }.map(\.targetID))
            let index = set.questions.prefix { answered.contains($0.id) }.count
            current.questionIndex = index
            if index == set.questions.count {
                try completeRule(entry: entry, set: set)
                current.recover(recordedIDs: Set(events.map(\.id)))
                current.questionIndex = nil
            }
        }
        current.removeUnavailableReadings(pack: pack, events: events)
        try saveCheckpoint(current)
    }

    func startLesson(_ lesson: Lesson) throws {
        guard checkpoint == nil else { throw LearningError.invalid("请先继续或结束上一次练习，再开始这个单元。") }
        let due = Set(try ReviewScheduler().dueKeys(events: events, pack: pack))
        let introduced = Set(events.compactMap { event -> ReviewKey? in
            guard event.kind == .review, let skill = event.skill else { return nil }
            return ReviewKey(itemID: event.targetID, skill: skill)
        })
        var tasks: [SessionTask] = lesson.itemIDs.compactMap { pack.item($0) }.flatMap { item -> [SessionTask] in
            item.kind == "word" ? item.skills.map { .recall(ReviewKey(itemID: item.id, skill: $0)) } : []
        }
        // Known words remain available in the lesson, while scheduled due work stays on Today.
        let rules = RuleKnowledge(pack: pack, events: events)
        tasks = tasks.filter { task in
            guard case .recall(let key) = task else { return true }
            return !rules.consolidatedKeys.contains(key) && (!introduced.contains(key) || due.contains(key))
        }
        tasks += lesson.exerciseIDs.compactMap { id -> SessionTask? in
            guard let exercise = pack.exercise(id),
                  !rules.consolidatedKeys.contains(ReviewKey(itemID: exercise.targetID, skill: exercise.skill ?? .grammar)) else { return nil }
            return .exercise(id)
        }
        for rule in pack.learningRules ?? [] where rule.regularItemIDs.contains(where: { lesson.itemIDs.contains($0) }) {
            if let state = rules.progress[rule.id], state.verified { tasks.append(.rule(state.nextSetID)) }
        }
        if let readingID = lesson.readingID, let reading = pack.readings.first(where: { $0.id == readingID }),
           SessionPlanner.readingAvailable(reading, pack: pack, events: events) { tasks.append(.reading(readingID)) }
        try saveCheckpoint(SessionCheckpoint(tasks: tasks, lessonID: lesson.id))
    }

    func markAssisted(entryID: UUID) throws {
        guard var current = checkpoint, current.current?.id == entryID,
              !events.contains(where: { $0.id == entryID }) else { return }
        current.assistedEntryIDs.insert(entryID)
        try saveCheckpoint(current)
    }

    func recordAnswer(entryID: UUID, rating: Int, assisted: Bool) throws {
        guard let current = checkpoint?.current, current.id == entryID else { return }
        try studyClock.flush()
        let wasAssisted = assisted || (checkpoint?.assistedEntryIDs.contains(entryID) ?? false)
        if !events.contains(where: { $0.id == entryID }) {
            let event: LearningEvent
            switch current.task {
            case .recall(let key):
                event = LearningEvent(id: entryID, deviceID: deviceID, kind: .review, targetID: key.itemID,
                                      skill: key.skill, rating: rating, assisted: wasAssisted)
            case .exercise(let id):
                guard let exercise = pack.exercise(id) else { throw LearningError.invalid("练习内容缺失。") }
                event = LearningEvent(id: entryID, deviceID: deviceID, kind: .review, targetID: exercise.targetID,
                                      skill: exercise.skill ?? .grammar, rating: rating, assisted: wasAssisted)
            case .reading(let id):
                event = LearningEvent(id: entryID, deviceID: deviceID, kind: .readingAttempt, targetID: id,
                                      assisted: wasAssisted, value: rating > 1 && !wasAssisted ? "correct" : "incorrect")
            case .rule: return
            }
            try append([event])
        }
    }

    func answer(entryID: UUID, rating: Int, assisted: Bool) throws {
        guard checkpoint?.current?.id == entryID else { return }
        try recordAnswer(entryID: entryID, rating: rating, assisted: assisted)
        guard var next = checkpoint else { return }
        next.index += 1
        next.questionIndex = nil
        next.removeUnavailableRecalls(pack: pack)
        next.removeUnavailableReadings(pack: pack, events: events)
        try saveCheckpoint(next)
        if next.current == nil { try studyClock.setVisible(false) }
        if next.index % 5 == 0 { Task { await sync() } }
    }

    func recordReadingSelection(entryID: UUID, questionID: String, selection: Int, assisted: Bool) throws {
        guard let checkpoint = checkpoint, let entry = checkpoint.current, entry.id == entryID,
              case .reading(let id) = entry.task, let reading = pack.readings.first(where: { $0.id == id }),
              reading.allQuestions.indices.contains(checkpoint.questionIndex ?? 0) else { return }
        let question = reading.allQuestions[checkpoint.questionIndex ?? 0]
        guard question.id == questionID, question.choices.indices.contains(selection) else { return }
        try studyClock.flush()
        let help = assisted || checkpoint.assistedEntryIDs.contains(entryID)
        let records = ReadingAttemptJournal.answer(reading: reading, entryID: entryID, deviceID: deviceID,
            questionID: questionID, selection: selection, assisted: help, events: events)
        if !records.isEmpty { try append(records) }
    }

    func advanceReadingQuestion(entryID: UUID, questionID: String) throws {
        guard var current = checkpoint, let entry = current.current, entry.id == entryID,
              case .reading(let id) = entry.task, let reading = pack.readings.first(where: { $0.id == id }) else { return }
        let index = current.questionIndex ?? 0
        guard reading.allQuestions.indices.contains(index), reading.allQuestions[index].id == questionID,
              events.contains(where: { $0.kind == .questionAttempt && $0.contextID == entryID.uuidString && $0.targetID == questionID }) else { return }
        if index + 1 < reading.allQuestions.count {
            current.questionIndex = index + 1
        } else {
            try completeReading(entry: entry, reading: reading)
            current.index += 1; current.questionIndex = nil
            current.removeUnavailableRecalls(pack: pack)
            current.removeUnavailableReadings(pack: pack, events: events)
        }
        try saveCheckpoint(current)
        if current.current == nil { try studyClock.setVisible(false) }
    }

    private func completeReading(entry: SessionEntry, reading: ReadingPassage) throws {
        guard !events.contains(where: { $0.id == entry.id }) else { return }
        guard let completion = ReadingAttemptJournal.completion(reading: reading, entryID: entry.id,
            deviceID: deviceID, events: events) else { throw LearningError.invalid("请先完成这篇阅读的问题。") }
        try append([completion])
    }

    func startRule(_ rule: LearningRule, mode: RuleStudyMode? = nil) throws {
        guard checkpoint == nil else { throw LearningError.invalid("请先继续或结束上一次练习。") }
        let knowledge = RuleKnowledge(pack: pack, events: events)
        guard let canonical = pack.learningRules?.first(where: { $0.id == rule.id }),
              let state = knowledge.progress[rule.id], mode != nil || knowledge.ready(canonical) else {
            throw LearningError.invalid("请先完成本规则列出的前置学习，再开始练习。")
        }
        // Manual learning and diagnosis are available to people with prior knowledge.
        // Automatic scheduling still checks prerequisites; no prerequisite word reviews are invented.
        var current = SessionCheckpoint(tasks: [.rule(state.nextSetID)])
        if let mode = mode, let entry = current.current {
            try current.selectRuleStudyMode(mode, entryID: entry.id)
        }
        try saveCheckpoint(current)
    }

    func selectRuleStudyMode(_ mode: RuleStudyMode, entryID: UUID) throws {
        guard var current = checkpoint, current.current?.id == entryID else { return }
        try current.selectRuleStudyMode(mode, entryID: entryID)
        try saveCheckpoint(current)
    }

    func recordRuleSelection(entryID: UUID, questionID: String, selection: Int) throws {
        guard let current = checkpoint, let entry = current.current, entry.id == entryID,
              case .rule(let id) = entry.task, let rule = pack.rule(forSet: id),
              let set = rule.practiceSets.first(where: { $0.id == id }),
              set.questions.indices.contains(current.questionIndex ?? 0) else { return }
        let question = set.questions[current.questionIndex ?? 0]
        guard question.id == questionID, question.choices.indices.contains(selection),
              !events.contains(where: { $0.kind == .questionAttempt && $0.contextID == entryID.uuidString && $0.targetID == questionID }) else { return }
        try studyClock.flush()
        let assisted = current.assistedEntryIDs.contains(entryID)
        try append([LearningEvent(deviceID: deviceID, kind: .questionAttempt, targetID: questionID,
            assisted: assisted, value: String(selection), contextID: entryID.uuidString,
            correct: selection == question.answerIndex && !assisted)])
    }

    func advanceRuleQuestion(entryID: UUID, questionID: String) throws {
        guard var current = checkpoint, let entry = current.current, entry.id == entryID,
              case .rule(let id) = entry.task, let rule = pack.rule(forSet: id),
              let set = rule.practiceSets.first(where: { $0.id == id }) else { return }
        let index = current.questionIndex ?? 0
        guard set.questions.indices.contains(index), set.questions[index].id == questionID,
              events.contains(where: { $0.kind == .questionAttempt && $0.contextID == entryID.uuidString && $0.targetID == questionID }) else { return }
        if index + 1 < set.questions.count { current.questionIndex = index + 1 }
        else {
            try completeRule(entry: entry, set: set)
            current.index += 1; current.questionIndex = nil
            current.removeUnavailableRecalls(pack: pack)
            current.removeUnavailableReadings(pack: pack, events: events)
        }
        try saveCheckpoint(current)
        if current.current == nil { try studyClock.setVisible(false) }
    }

    private func completeRule(entry: SessionEntry, set: RulePracticeSet) throws {
        guard !events.contains(where: { $0.id == entry.id }) else { return }
        let attempts = events.filter { $0.kind == .questionAttempt && $0.contextID == entry.id.uuidString }
        let assisted = checkpoint?.assistedEntryIDs.contains(entry.id) ?? false
        let passed = !assisted && set.questions.allSatisfy { question in
            attempts.contains { $0.targetID == question.id && $0.value == String(question.answerIndex) && $0.correct == true && !$0.assisted }
        }
        try append([LearningEvent(id: entry.id, deviceID: deviceID, kind: .placement, targetID: set.id,
            assisted: assisted, value: passed ? "passed" : "review", contextID: entry.id.uuidString)])
    }

    func recordPlacement(moduleID: String, passed: Bool) throws {
        try append([LearningEvent(deviceID: deviceID, kind: .placement, targetID: moduleID, value: passed ? "passed" : "review")])
    }

    func startAssessment(_ reading: ReadingPassage) throws {
        guard checkpoint == nil else { throw LearningError.invalid("请先继续或结束上一次练习。") }
        guard reading.purpose == "assessment", !events.contains(where: { $0.kind == .readingAttempt && $0.targetID == reading.id }) else {
            throw LearningError.invalid("这篇材料已检测过，请选择其他未见材料。")
        }
        try saveCheckpoint(SessionCheckpoint(tasks: [.reading(reading.id)]))
    }

    func finishSession() throws {
        try studyClock.setVisible(false)
        guard var current = checkpoint else { return }
        current.recover(recordedIDs: Set(events.map(\.id)))
        if let entry = current.current, case .reading(let id) = entry.task,
           let reading = pack.readings.first(where: { $0.id == id }),
           let completion = ReadingAttemptJournal.completion(reading: reading, entryID: entry.id,
                deviceID: deviceID, events: events) {
            try append([completion])
            current.recover(recordedIDs: Set(events.map(\.id)))
        }
        if current.current == nil, let lessonID = current.lessonID,
           !events.contains(where: { $0.id == current.id }) {
            try append([LearningEvent(id: current.id, deviceID: deviceID, kind: .lessonCompleted, targetID: lessonID)])
        }
        try saveCheckpoint(nil)
        Task { await sync() }
    }

    private func saveCheckpoint(_ value: SessionCheckpoint?) throws {
        if let value = value {
            try ExchangeCoding.encoder().encode(value).write(to: checkpointURL, options: .atomic)
        } else if FileManager.default.fileExists(atPath: checkpointURL.path) {
            try FileManager.default.removeItem(at: checkpointURL)
        }
        checkpoint = value
    }

    func bookmark(_ id: String) {
        perform { try append([LearningEvent(deviceID: deviceID, kind: .bookmark, targetID: id,
                                            value: snapshot.isBookmarked(id) ? "false" : "true")]) }
    }
    func saveNote(_ note: String, for id: String) throws {
        guard note != snapshot.note(id) else { return }
        try append([LearningEvent(deviceID: deviceID, kind: .note, targetID: id, value: note)])
    }
    func exportBackup() throws -> Data {
        try studyClock.flush()
        let state = BackupState(defaults: defaults, checkpoint: checkpoint)
        return try ArchiveCodec.encode(ExchangeArchive(events: events, contentVersion: pack.version, backupState: state))
    }

    func updateStudyTiming() throws {
        guard let current = checkpoint, current.current != nil else {
            try studyClock.setVisible(false)
            return
        }
        try studyClock.bind(sessionID: current.id, recordedSeconds: StudyTime.seconds(events: events, sessionID: current.id))
        try studyClock.setVisible(true)
    }
    @discardableResult func importBackup(_ url: URL) throws -> String {
        let accessed = url.startAccessingSecurityScopedResource()
        defer { if accessed { url.stopAccessingSecurityScopedResource() } }
        var result: Result<Data, Error>?
        var coordinationError: NSError?
        NSFileCoordinator().coordinate(readingItemAt: url, options: [], error: &coordinationError) { location in
            result = Result {
                guard (try location.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0) <= 70_000_000 else {
                    throw LearningError.invalid("备份文件过大，未导入。")
                }
                return try Data(contentsOf: location)
            }
        }
        if let error = coordinationError { throw error }
        guard let result = result else { throw LearningError.invalid("无法打开备份。") }
        return try importBackup(data: result.get())
    }

    @discardableResult func importBackup(data: Data) throws -> String {
        let archive = try ArchiveCodec.decode(data)
        let freshInstallation = events.isEmpty && checkpoint == nil
        let plan = try BackupRestorePlan(archive: archive, pack: pack, existing: events, current: checkpoint)
        try append(archive.events)
        var details = ["已读取课程 \(archive.contentVersion) 的备份。",
                       "新增 \(plan.addedEvents) 条记录，\(plan.duplicateEvents) 条已有记录未重复添加。"]
        if archive.events.isEmpty { details.append("这份备份没有已完成的学习记录。") }
        do {
            try saveCheckpoint(plan.checkpoint)
            let settings = try archive.backupState?.restorePreferences(to: defaults, overwrite: freshInstallation) ?? 0
            if plan.restoredSession { details.append("已恢复未完成练习，可在首页继续。") }
            if settings > 0 { details.append("已恢复 \(settings) 项学习设置。") }
            if archive.backupState == nil {
                details.append("旧版备份不含本轮位置和设置；学习进度与复习计划已按记录重建。")
            }
        } catch {
            details.append("学习记录已保存，但本轮位置或设置未能完整恢复：" + error.localizedDescription)
        }
        do { try flushRecovery() }
        catch { details.append("本机记录已保存，但恢复副本暂未更新：" + error.localizedDescription) }
        if plan.unknownReviewEvents > 0 {
            details.append("另保留 \(plan.unknownReviewEvents) 条当前课程尚未收录项目的复习记录。")
        }
        if plan.removedPendingTasks > 0 {
            details.append("原安排中 \(plan.removedPendingTasks) 项已不可用或无需重复，已重新核对待练内容。")
        }
        cachedPlanKey = nil
        details.append("当前到期复习 \(dueCount) 项；学习路线与本轮安排可在首页查看。")
        syncMessage = "备份已合并，本机记录已保存"
        return details.joined(separator: "\n")
    }

    func disconnectFolder() {
        defaults.removeObject(forKey: "syncBookmark")
        defaults.removeObject(forKey: "folderName")
        folderName = ""; syncMessage = "同步已关闭，本机记录已保存"
        perform { try flushRecovery() }
    }
    func sync(selectedFolder: URL? = nil) async {
        guard !isSyncing else {
            if selectedFolder != nil { errorMessage = "正在同步，请稍后重新选择文件夹。" }
            return
        }
        let source: FolderExchange.Source
        if let selected = selectedFolder {
            source = .selected(selected)
        } else if let bookmark = defaults.data(forKey: "syncBookmark") {
            source = .saved(bookmark)
        } else { return }

        isSyncing = true
        syncMessage = selectedFolder == nil ? "正在交换学习记录…" : "正在验证文件夹并交换记录…"
        defer { isSyncing = false }
        let local = events, version = pack.version
        do {
            let result = try await Task.detached(priority: .utility) {
                try FolderExchange.exchange(source: source, events: local, contentVersion: version)
            }.value
            // New answers may have been saved while the exchange was running.
            try append(result.events)
            switch result.authorization {
            case .unchanged:
                break
            case .oneTime:
                // Never send records just imported from a newly selected folder
                // to a previous folder on the next automatic exchange.
                disconnectFolder()
            case .saved(let bookmark, let name):
                defaults.set(bookmark, forKey: "syncBookmark")
                defaults.set(name, forKey: "folderName")
                folderName = name
                perform { try flushRecovery() }
            }
            let time = Date().formatted(date: .omitted, time: .shortened)
            let summary = result.written > 0 ? "已写入 \(result.written) 条记录" : "没有待写入的新记录"
            let pending = result.pendingDownloads > 0 ? "，另有 \(result.pendingDownloads) 个文件等待下载" : ""
            syncMessage = "\(time) 已与文件夹交换，\(summary)\(pending)"
            if case .oneTime = result.authorization {
                syncMessage += "\n本次交换已完成，但系统未保存授权。自动同步已关闭，下次请重新选择文件夹。"
            }
        } catch {
            let status = selectedFolder == nil ? "同步未完成" : "未更改同步设置"
            syncMessage = "\(status)。本机记录保留。\n" + error.localizedDescription
        }
    }
}
