import Foundation

public enum SpeechText {
    public static func sentence(_ sentence: AnnotatedSentence) -> String {
        if let checked = sentence.speechText, !checked.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            return checked
        }
        return sentence.text
    }

    /// Only the Japanese body, in authored order. Questions, ruby and Chinese
    /// translations are not extra spoken content. Missing blocks never drop silently.
    public static func reading(_ reading: ReadingPassage, pack: ContentPack) throws -> String {
        guard !reading.sentenceIDs.isEmpty else { throw LearningError.invalid("这篇阅读暂时没有正文。") }
        return try reading.sentenceIDs.map { id in
            guard let block = pack.sentence(id) else { throw LearningError.invalid("阅读正文不完整，请更新课程。") }
            return sentence(block)
        }.joined(separator: "\n")
    }
}
