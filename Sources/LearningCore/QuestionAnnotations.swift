import Foundation

/// A practice hint belongs to one question and is never a saved display preference.
public struct PracticeQuestionID: Hashable {
    public let entryID: UUID
    public let questionIndex: Int

    public init(entryID: UUID, questionIndex: Int = 0) {
        self.entryID = entryID
        self.questionIndex = questionIndex
    }
}

public struct QuestionAnnotations {
    private var visibleQuestion: PracticeQuestionID?

    public init() {}

    public func isVisible(for question: PracticeQuestionID) -> Bool {
        visibleQuestion == question
    }

    public mutating func setVisible(_ visible: Bool, for question: PracticeQuestionID) {
        visibleQuestion = visible ? question : nil
    }

    /// Ignore callbacks from a control that still belongs to an earlier question.
    public mutating func setVisible(_ visible: Bool, for question: PracticeQuestionID,
                                    currentQuestion: PracticeQuestionID?) {
        guard question == currentQuestion else { return }
        setVisible(visible, for: question)
    }
}
