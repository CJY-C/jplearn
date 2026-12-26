import XCTest
@testable import JPLearn

final class StudyWindowLayoutTests: XCTestCase {
    private func layout(_ width: CGFloat, _ height: CGFloat, large: Bool = false) -> StudyWindowLayout {
        StudyWindowLayout(size: CGSize(width: width, height: height), accessibilityText: large)
    }

    func testSEAndSplitWindowsKeepPassageAboveAnswers() {
        for width: CGFloat in [320, 375, 390, 507, 640, 744, 768, 819] {
            let result = layout(width, 550)
            XCTAssertNil(result.answerWidth)
            XCTAssertNil(result.stackedAnswerLimit)
            XCTAssertFalse(result.scrollHeader)
        }
    }

    func testLandscapeAndWidePortraitLeaveRoomForBothColumns() throws {
        for width: CGFloat in [820, 834, 1024, 1180, 1194, 1366, 1600] {
            let result = layout(width, 640)
            let panel = try XCTUnwrap(result.answerWidth)
            XCTAssertGreaterThanOrEqual(panel, 320)
            XCTAssertLessThanOrEqual(panel, 420)
            XCTAssertGreaterThanOrEqual(min(StudyWindowLayout.spreadWidth, width) - panel - 1, 490)
            XCTAssertNil(result.stackedAnswerLimit)
        }
    }

    func testShortAndAccessibilityWindowsLeaveUsablePassageSpace() throws {
        for (width, height, large) in [(540, 360, false), (1024, 390, false), (1366, 800, true)] {
            let result = layout(CGFloat(width), CGFloat(height), large: large)
            XCTAssertNil(result.answerWidth)
            XCTAssertTrue(result.scrollHeader)
            let limit = try XCTUnwrap(result.stackedAnswerLimit)
            XCTAssertGreaterThan(limit, 160)
            XCTAssertLessThan(limit, CGFloat(height) * 0.55)
        }
        XCTAssertTrue(layout(920, 440).scrollHeader)
        XCTAssertNotNil(layout(920, 440).answerWidth)
    }
}
