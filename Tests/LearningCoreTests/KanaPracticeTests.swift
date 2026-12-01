import XCTest
@testable import LearningCore

final class KanaPracticeTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 1_800_000_000)
    private static let bundled = Result { try ContentPack.bundled() }

    private func review(_ id: String, _ skill: Skill, grade: Int = 3,
                        assisted: Bool = false, ago: TimeInterval = 0) -> LearningEvent {
        LearningEvent(deviceID: UUID(), timestamp: now.addingTimeInterval(-ago), kind: .review,
            targetID: id, skill: skill, rating: grade, assisted: assisted)
    }

    private func word(_ id: String, _ text: String, _ reading: String, order: Int = 0) -> [String: Any] {
        ["id": id, "kind": "word", "level": "N5", "text": text, "reading": reading,
         "romaji": "", "meaning": "Meaning", "explanation": "", "sourceIDs": [], "status": "trial", "order": order]
    }

    private func fixture(_ words: [[String: Any]]? = nil) throws -> ContentPack {
        let value: [String: Any] = ["schemaVersion": 2, "id": "kana-test", "version": "test", "title": "Test",
            "notice": "", "references": [], "stages": [], "items": words ?? [
                word("kana", "ある", "ある"), word("kanji", "今日", "きょう", order: 1)],
            "sentences": [], "exercises": [], "lessons": [], "readings": []]
        return try JSONDecoder().decode(ContentPack.self, from: JSONSerialization.data(withJSONObject: value))
    }

    func testLiteralHiraganaRetiresOnlyTheDisplayedReadingAnswer() throws {
        for (text, reading, needed) in [
            ("ある", "ある", false), ("が", "か\u{3099}", false),
            ("ぼーっと", "ぼーっと", false), ("いすゞ", "いすゞ", false),
            ("カメラ", "かめら", true), ("カメラ", "カメラ", true),
            ("ｶﾒﾗ", "かめら", true), ("ありがとう", "ありがと", true),
            ("お早う", "おはよう", true), ("今日", "きょう", true), ("ー", "ー", true)
        ] {
            let pack = try fixture([word("sample", text, reading)])
            let item = try XCTUnwrap(pack.item("sample"))
            XCTAssertEqual(item.requiresReadingRecall, needed, text)
            XCTAssertEqual(item.skills, needed ? [.reading, .meaning] : [.meaning], text)
            XCTAssertEqual(item.historicalSkills, [.reading, .meaning])
        }
    }

    func testActualHiraganaWordsKeepMeaningAndTheBundledLessonsAndAccentData() throws {
        let pack = try Self.bundled.get()
        let literal = pack.items.filter { $0.kind == "word" && !$0.requiresReadingRecall }
        XCTAssertGreaterThan(literal.count, 300)
        XCTAssertTrue(literal.allSatisfy { $0.skills == [.meaning] })
        XCTAssertTrue(pack.items.filter { $0.kind == "grammar" }.allSatisfy { $0.skills == [.grammar] })
        XCTAssertEqual(pack.introModules?.count, 9)
        XCTAssertEqual(pack.items.flatMap { $0.pitchAccents ?? [] }.count, 8)
        XCTAssertEqual(pack.item("v0001")?.skills, [.reading, .meaning])
        XCTAssertEqual(try XCTUnwrap(pack.items.first { $0.text == "カメラ" }).skills, [.reading, .meaning])
        XCTAssertFalse(pack.exercises.contains {
            $0.skill == .reading && pack.item($0.targetID)?.requiresReadingRecall == false
        })
        try pack.validate()
    }

    func testNewWordQuotaIntroducesHiraganaMeaningWithoutFillingTimeWithCopying() throws {
        let pack = try fixture()
        let tasks = try SessionPlanner.make(pack: pack, events: [], minutes: 20, now: now,
            newWordLimit: 1, newGrammarLimit: 0)
        XCTAssertEqual(tasks.map(\.id), ["recall:kana:meaning"])
        XCTAssertFalse(ReadingKnowledge(pack: pack, events: [], now: now).canApply("kana", .meaning))
    }

    func testLegacyReadingOnlyStillGetsItsUnfinishedMeaningWithZeroNewWords() throws {
        let pack = try fixture()
        for ago: TimeInterval in [0, 90 * 86_400] {
            let old = review("kana", .reading, ago: ago)
            let tasks = try SessionPlanner.make(pack: pack, events: [old], minutes: 10, now: now,
                newWordLimit: 0, newGrammarLimit: 0)
            XCTAssertEqual(tasks.map(\.id), ["recall:kana:meaning"])
            XCTAssertFalse(ReadingKnowledge(pack: pack, events: [old], now: now).canApply("kana", .meaning))
        }
    }

    func testObsoleteReadingDoesNotConsumeTheNextNewWordSlot() throws {
        let pack = try fixture()
        let tasks = try SessionPlanner.make(pack: pack, events: [review("kana", .reading, ago: 90 * 86_400)],
            minutes: 20, now: now, newWordLimit: 1, newGrammarLimit: 0)
        XCTAssertEqual(Set(tasks.map(\.id)), Set(["recall:kana:meaning", "recall:kanji:reading", "recall:kanji:meaning"]))
    }

    func testDueSelectionKeepsMeaningAndRealDecodingButRetiresOldCopying() throws {
        let pack = try fixture([word("kana", "ある", "ある"), word("katakana", "カメラ", "かめら")])
        let history = [review("kana", .reading, ago: 90 * 86_400), review("kana", .meaning, ago: 90 * 86_400),
            review("katakana", .reading, ago: 90 * 86_400)]
        XCTAssertNoThrow(try ReviewScheduler().validateHistory(history))
        let due = Set(try ReviewScheduler().dueKeys(events: history, pack: pack, now: now))
        XCTAssertFalse(due.contains(ReviewKey(itemID: "kana", skill: .reading)))
        XCTAssertTrue(due.contains(ReviewKey(itemID: "kana", skill: .meaning)))
        XCTAssertTrue(due.contains(ReviewKey(itemID: "katakana", skill: .reading)))
    }

    func testSharedPronunciationDoesNotIntroduceAnUnseenSenseOutsideTheNewWordQuota() throws {
        let root = word("root", "分", "ぶん")
        var sense = word("sense", "分", "ぶん")
        sense["meaning"] = "A different meaning"
        sense["lexemeID"] = "root"; sense["readingOwnerID"] = "root"
        let pack = try fixture([root, sense])
        for history in [[review("root", .reading)], [review("sense", .reading)]] {
            let tasks = try SessionPlanner.make(pack: pack, events: history, minutes: 10, now: now,
                newWordLimit: 0, newGrammarLimit: 0)
            XCTAssertFalse(tasks.contains { $0.id == "recall:sense:meaning" })
            XCTAssertFalse(ReadingKnowledge(pack: pack, events: history, now: now).canApply("sense", .meaning))
        }
    }

    func testCheckpointRemovesCurrentCopyingWithoutChangingRetainedEntryIdentity() throws {
        let pack = try fixture()
        var checkpoint = SessionCheckpoint(tasks: [.recall(ReviewKey(itemID: "kana", skill: .reading)),
            .recall(ReviewKey(itemID: "kana", skill: .meaning))])
        let removed = checkpoint.entries[0].id, retained = checkpoint.entries[1].id
        checkpoint.questionIndex = 1
        checkpoint.assistedEntryIDs = [removed, retained]
        checkpoint = try ExchangeCoding.decoder().decode(SessionCheckpoint.self,
            from: ExchangeCoding.encoder().encode(checkpoint))
        checkpoint.removeUnavailableRecalls(pack: pack)
        XCTAssertEqual(checkpoint.entries.map(\.id), [retained])
        XCTAssertEqual(checkpoint.current?.id, retained)
        XCTAssertEqual(checkpoint.index, 0)
        XCTAssertNil(checkpoint.questionIndex)
        XCTAssertEqual(checkpoint.assistedEntryIDs, [retained])
        XCTAssertNoThrow(try checkpoint.validate())
        XCTAssertFalse(ReadingKnowledge(pack: pack, events: [], now: now).canApply("kana", .meaning))
    }

    func testCheckpointKeepsCompletedPrefixAndCurrentRuleQuestionAndHints() throws {
        let pack = try fixture()
        var checkpoint = SessionCheckpoint(tasks: [.recall(ReviewKey(itemID: "kana", skill: .reading)),
            .rule("some-rule"), .recall(ReviewKey(itemID: "kana", skill: .reading)),
            .recall(ReviewKey(itemID: "kanji", skill: .reading))])
        let before = checkpoint.entries.map(\.id)
        checkpoint.index = 1
        try checkpoint.selectRuleStudyMode(.learn, entryID: before[1])
        checkpoint.questionIndex = 2
        checkpoint.assistedEntryIDs.insert(before[2])
        checkpoint.removeUnavailableRecalls(pack: pack)
        XCTAssertEqual(checkpoint.entries.map(\.id), [before[0], before[1], before[3]])
        XCTAssertEqual(checkpoint.index, 1)
        XCTAssertEqual(checkpoint.current?.id, before[1])
        XCTAssertEqual(checkpoint.questionIndex, 2)
        XCTAssertEqual(checkpoint.ruleStudyMode(for: before[1]), .learn)
        XCTAssertEqual(checkpoint.assistedEntryIDs, [before[1]])
        XCTAssertNoThrow(try checkpoint.validate())
    }

    func testAdjectivePrerequisitesNeedHiraganaMeaningAndUnassistedDecodingWhereApplicable() throws {
        let pack = try Self.bundled.get()
        let rule = try XCTUnwrap(pack.learningRules?.first { $0.id == "ruleadjectiveforms" })
        XCTAssertTrue(rule.prerequisiteIDs.contains("v0174"))
        var history = [LearningEvent]()
        for id in rule.prerequisiteIDs {
            let item = try XCTUnwrap(pack.item(id))
            if id != "v0174" { history.append(review(id, .meaning)) }
            if item.requiresReadingRecall { history.append(review(item.readingOwnerID ?? id, .reading)) }
        }
        XCTAssertFalse(RuleKnowledge(pack: pack, events: history, now: now).ready(rule))
        XCTAssertFalse(RuleKnowledge(pack: pack, events: history + [review("v0174", .reading)], now: now).ready(rule))
        XCTAssertFalse(RuleKnowledge(pack: pack, events: history + [review("v0174", .meaning, assisted: true)], now: now).ready(rule))
        XCTAssertTrue(RuleKnowledge(pack: pack, events: history + [review("v0174", .meaning)], now: now).ready(rule))
        let kanji = try XCTUnwrap(rule.prerequisiteIDs.first { pack.item($0)?.requiresReadingRecall == true })
        let missingReading = (history + [review("v0174", .meaning)]).filter { !($0.targetID == kanji && $0.skill == .reading) }
        XCTAssertFalse(RuleKnowledge(pack: pack, events: missingReading, now: now).ready(rule))
    }

    func testRetiredCopyingKeepsEffortButSuppliesNoProgressCurveOrRecallRate() throws {
        let pack = try fixture()
        let old = review("kana", .reading, grade: 1, ago: 60)
        let first = try LearningStatistics.make(pack: pack, events: [old], now: now)
        XCTAssertEqual(first.reviewCount, 1)
        XCTAssertEqual(first.days.last?.reviews, 1)
        XCTAssertEqual(first.activeDays, 1)
        XCTAssertEqual(first.recallAttemptCount, 0)
        XCTAssertNil(first.recallRate)
        XCTAssertEqual(first.dueCount, 0)
        XCTAssertTrue(first.forecasts.allSatisfy { $0.points.isEmpty })
        let second = try LearningStatistics.make(pack: pack, events: [old, review("kana", .meaning)], now: now)
        XCTAssertEqual(second.reviewCount, 2)
        XCTAssertEqual(second.recallAttemptCount, 1)
        XCTAssertEqual(second.recallRate, 1)
        let level = try XCTUnwrap(second.levels.first { $0.id == "N5" })
        XCTAssertEqual(level.meaning.remembered, 1)
        XCTAssertEqual(level.reading.total, 1, "Only the kanji word has an independent reading task")
        XCTAssertEqual(level.reading.practiced, 0)
        XCTAssertEqual(level.linkedWords, 0)
        XCTAssertEqual(second.forecasts.first { $0.skill == .reading }?.cardCount, 0)
        XCTAssertFalse(ReadingKnowledge(pack: pack, events: [review("kana", .meaning)], now: now).canApply("kana", .reading))
    }

    func testLegacyCopyingEventsStillRoundTripAndMergeWithTheirExactIdentity() throws {
        let pack = try fixture(), old = review("kana", .reading)
        let archive = ExchangeArchive(events: [old], contentVersion: pack.version)
        let restored = try ExchangeArchive.decode(archive.encoded())
        XCTAssertEqual(restored.schemaVersion, 3)
        XCTAssertEqual(restored.events, [old])
        XCTAssertEqual(try EventMerge.merge([old], restored.events), [old])
        XCTAssertNoThrow(try ReviewScheduler().validateHistory(restored.events))
        XCTAssertTrue(try ReviewScheduler().dueKeys(events: restored.events, pack: pack,
            now: now.addingTimeInterval(90 * 86_400)).isEmpty)
    }
}
