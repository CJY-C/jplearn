import Foundation

/// Route position tracks what has been practised, independently of today's due work.
/// It is never evidence of mastery and does not create lesson-completion events.
public struct LearningOverview {
    public let nextLessonID: String?
    public let practisedItemsInLesson: Int
    public let totalItemsInLesson: Int
    public let planDescription: String

    public init(pack: ContentPack, events: [LearningEvent], tasks: [SessionTask]) {
        let reviewed = Set(events.compactMap { event -> ReviewKey? in
            guard event.kind == .review, let skill = event.skill else { return nil }
            return ReviewKey(itemID: event.targetID, skill: skill)
        })
        let introduced = Set(pack.items.filter { item in
            !item.skills.isEmpty && item.skills.allSatisfy { reviewed.contains(ReviewKey(itemID: item.id, skill: $0)) }
        }.map(\.id))
        let completed = LearningSnapshot(events: events).completedLessons
        let read = Set(events.filter { $0.kind == .readingAttempt }.map(\.targetID))
        let next = pack.lessons.first { lesson in
            !completed.contains(lesson.id) &&
                (!Set(lesson.itemIDs).isSubset(of: introduced) || lesson.readingID.map { !read.contains($0) } == true)
        }
        nextLessonID = next?.id
        practisedItemsInLesson = next?.itemIDs.filter { introduced.contains($0) }.count ?? 0
        totalItemsInLesson = next?.itemIDs.count ?? 0

        let previouslySeen = Set(reviewed.map(\.itemID))
        var reviews = 0, supplements = 0, expressions = 0, readings = 0, rules = 0
        var newWords = Set<String>()
        for task in tasks {
            switch task {
            case .recall(let key):
                if reviewed.contains(key) { reviews += 1 }
                else if previouslySeen.contains(key.itemID) { supplements += 1 }
                else { newWords.insert(key.itemID) }
            case .exercise: expressions += 1
            case .reading: readings += 1
            case .rule: rules += 1
            }
        }
        var parts: [String] = []
        if reviews > 0 { parts.append("复习 \(reviews) 题") }
        if !newWords.isEmpty { parts.append("新词 \(newWords.count) 项") }
        if supplements > 0 { parts.append("补练 \(supplements) 题") }
        if expressions > 0 { parts.append("词句 \(expressions) 题") }
        if readings > 0 { parts.append("阅读 \(readings) 篇") }
        if rules > 0 { parts.append("规则 \(rules) 组") }
        planDescription = parts.isEmpty ? "当前没有待安排的练习，到期后再巩固。" : parts.joined(separator: " · ")
    }
}
