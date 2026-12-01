import XCTest
@testable import LearningCore

final class SpeechTextTests: XCTestCase {
    private func sentence(_ id: String, text: String, checked: String? = nil) -> AnnotatedSentence {
        AnnotatedSentence(id: id, segments: [RubySegment(text: text, reading: "annotated-kana", itemID: nil)],
            translation: "不能朗读的中文翻译", explanation: "不能朗读的中文解析", speechText: checked)
    }

    private func pack(_ sentences: [AnnotatedSentence]) throws -> ContentPack {
        let encoded = try JSONEncoder().encode(sentences)
        let body: [String: Any] = ["schemaVersion": 2, "id": "speech-test", "version": "test", "title": "Test",
            "notice": "", "references": [], "stages": [], "items": [],
            "sentences": try JSONSerialization.jsonObject(with: encoded), "exercises": [], "lessons": [], "readings": []]
        return try JSONDecoder().decode(ContentPack.self, from: JSONSerialization.data(withJSONObject: body))
    }

    private func passage(_ ids: [String]) -> ReadingPassage {
        ReadingPassage(id: "reading", title: "不可代替正文的标题", genre: "Test", level: "N5", sentenceIDs: ids,
            question: "不能朗读的问题", choices: ["不能朗读的答案", "干扰项"], answerIndex: 0,
            explanation: "不能朗读的解析", vocabulary: nil, grammarIDs: nil)
    }

    func testSentencePlaybackUsesJapaneseBodyWithoutRubyOrChinese() {
        let block = sentence("s1", text: "カメラを持ってきました。")
        XCTAssertEqual(SpeechText.sentence(block), "カメラを持ってきました。")
    }

    func testCheckedSpeechOverrideIsPreservedAndAnEmptyOverrideFallsBackToTheBody() {
        XCTAssertEqual(SpeechText.sentence(sentence("s1", text: "六月一日", checked: "ろくがつついたち")), "ろくがつついたち")
        XCTAssertEqual(SpeechText.sentence(sentence("s2", text: "写真を見ました。", checked: " \n ")), "写真を見ました。")
    }

    func testFullPassageReadsEveryJapaneseBlockInAuthorOrder() throws {
        let first = sentence("z", text: "最初の文です。")
        let last = sentence("a", text: "最後は一日です。", checked: "最後はついたちです。")
        let content = try pack([last, first])
        let spoken = try SpeechText.reading(passage(["z", "a"]), pack: content)
        XCTAssertEqual(spoken, "最初の文です。\n最後はついたちです。")
        XCTAssertFalse(spoken.contains("不能朗读"))
        XCTAssertFalse(spoken.contains("annotated-kana"))
        XCTAssertFalse(spoken.contains("标题"))
    }

    func testMissingBodyFailsInsteadOfSilentlyReadingOnlyPartOfTheArticle() throws {
        let content = try pack([sentence("s1", text: "残っている文です。")])
        XCTAssertThrowsError(try SpeechText.reading(passage(["s1", "missing"]), pack: content))
        XCTAssertThrowsError(try SpeechText.reading(passage([]), pack: content))
    }
}
