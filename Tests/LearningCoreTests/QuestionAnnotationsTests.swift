import XCTest
@testable import LearningCore

final class QuestionAnnotationsTests: XCTestCase {
    func testNewPracticeQuestionsAlwaysStartWithoutAnnotations() {
        let state = QuestionAnnotations()
        XCTAssertFalse(state.isVisible(for: PracticeQuestionID(entryID: UUID())))
    }

    func testAnEnabledWordDoesNotEnableTheNextSessionEntry() {
        var state = QuestionAnnotations()
        let first = PracticeQuestionID(entryID: UUID())
        let next = PracticeQuestionID(entryID: UUID())
        state.setVisible(true, for: first)
        XCTAssertTrue(state.isVisible(for: first))
        XCTAssertFalse(state.isVisible(for: next))
    }

    func testAReadingPassagesNextQuestionIsOffBeforeAnyViewLifecycleCallback() {
        var state = QuestionAnnotations()
        let entry = UUID()
        let first = PracticeQuestionID(entryID: entry)
        let next = PracticeQuestionID(entryID: entry, questionIndex: 1)
        state.setVisible(true, for: first)
        XCTAssertFalse(state.isVisible(for: next))
        state.setVisible(true, for: next)
        XCTAssertTrue(state.isVisible(for: next))
        XCTAssertFalse(state.isVisible(for: first))
    }

    func testCurrentQuestionKeepsItsManualChoiceUntilClosedOrANewPracticeViewStarts() {
        var state = QuestionAnnotations()
        let question = PracticeQuestionID(entryID: UUID())
        state.setVisible(true, for: question)
        XCTAssertTrue(state.isVisible(for: question))
        state.setVisible(false, for: question)
        XCTAssertFalse(state.isVisible(for: question))
        state.setVisible(true, for: question)
        XCTAssertFalse(QuestionAnnotations().isVisible(for: question))
    }
}
