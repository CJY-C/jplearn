import XCTest
import UIKit

final class TabletLayoutTests: XCTestCase {
    @MainActor func testWideReadingKeepsItsQuestionAndHelpAcrossRotation() throws {
        try XCTSkipUnless(UIDevice.current.userInterfaceIdiom == .pad, "Requires an iPad destination")
        continueAfterFailure = false
        let device = XCUIDevice.shared
        let originalOrientation = device.orientation
        defer { device.orientation = originalOrientation }
        device.orientation = .landscapeLeft
        let app = XCUIApplication()
        app.launchEnvironment["JPLEARN_UI_TEST_SESSION"] = UUID().uuidString
        app.launchEnvironment["JPLEARN_UI_TEST_RESET_ANNOTATIONS"] = "1"
        app.launchEnvironment["JPLEARN_UI_TEST_KNOWN_VOCABULARY"] = "1"
        app.launchEnvironment["JPLEARN_UI_TEST_LONG_READING"] = "1"
        app.launchEnvironment["JPLEARN_UI_TEST_READING_ID"] = "r025"
        app.launch()
        let start = app.buttons["today.start"]
        XCTAssertTrue(start.waitForExistence(timeout: 15))
        XCTAssertLessThanOrEqual(start.frame.width, 680)
        start.tap()
        let passage = app.scrollViews["study.readingScroll"]
        let panel = app.scrollViews["study.questionScroll"]
        XCTAssertTrue(panel.waitForExistence(timeout: 10))
        XCTAssertTrue(passage.exists)
        XCTAssertLessThanOrEqual(passage.frame.maxX, panel.frame.minX + 1)
        let toggle = app.switches["study.readingFurigana"]
        XCTAssertEqual(toggle.value as? String, "0")
        toggle.tap()
        let choice = app.buttons["study.choice.0"]
        XCTAssertTrue(choice.isHittable)
        let answerFrame = choice.frame
        passage.swipeUp()
        XCTAssertEqual(choice.frame.minY, answerFrame.minY, accuracy: 2)
        device.orientation = .portrait
        XCTAssertTrue(app.staticTexts["理解 1 / 2"].waitForExistence(timeout: 5))
        XCTAssertEqual(toggle.value as? String, "1")
        XCTAssertTrue(choice.isHittable)
        choice.tap()
        let next = app.buttons["study.continue"]
        XCTAssertTrue(next.waitForExistence(timeout: 5))
        device.orientation = .landscapeRight
        XCTAssertTrue(panel.waitForExistence(timeout: 5))
        XCTAssertTrue(next.isHittable)
        next.tap()
        XCTAssertTrue(app.staticTexts["理解 2 / 2"].waitForExistence(timeout: 5))
        XCTAssertEqual(toggle.value as? String, "0")
        XCTAssertTrue(app.staticTexts["辅助学习"].exists)
    }
}
