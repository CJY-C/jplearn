import XCTest
import UIKit

final class SmallScreenTests: XCTestCase {
    private var app: XCUIApplication!
    override func setUpWithError() throws {
        continueAfterFailure = false
    }
    @MainActor private func launch(knownVocabulary: Bool = false, exhausted: Bool = false, longReading: Bool = false, readingID: String? = nil, wordID: String? = nil, exerciseID: String? = nil, ruleSetID: String? = nil, largeText: Bool = false, annotationsEnabled: Bool = false, annotationSequence: Bool = false) {
        XCUIDevice.shared.orientation = .portrait
        app = XCUIApplication()
        if largeText { app.launchArguments += ["-UIPreferredContentSizeCategoryName", UIContentSizeCategory.extraExtraExtraLarge.rawValue] }
        app.launchEnvironment["JPLEARN_UI_TEST_SESSION"] = UUID().uuidString
        app.launchEnvironment["JPLEARN_UI_TEST_RESET_ANNOTATIONS"] = "1"
        app.launchEnvironment["JPLEARN_UI_TEST_ANNOTATIONS"] = annotationsEnabled ? "1" : "0"
        if annotationSequence { app.launchEnvironment["JPLEARN_UI_TEST_ANNOTATION_SEQUENCE"] = "1" }
        if knownVocabulary || exhausted || longReading || readingID != nil { app.launchEnvironment["JPLEARN_UI_TEST_KNOWN_VOCABULARY"] = "1" }
        if exhausted { app.launchEnvironment["JPLEARN_UI_TEST_EXHAUSTED"] = "1" }
        if longReading || readingID != nil { app.launchEnvironment["JPLEARN_UI_TEST_LONG_READING"] = "1" }
        if let readingID = readingID { app.launchEnvironment["JPLEARN_UI_TEST_READING_ID"] = readingID }
        if let wordID = wordID { app.launchEnvironment["JPLEARN_UI_TEST_WORD_ID"] = wordID }
        if let exerciseID = exerciseID { app.launchEnvironment["JPLEARN_UI_TEST_EXERCISE_ID"] = exerciseID }
        if let ruleSetID = ruleSetID { app.launchEnvironment["JPLEARN_UI_TEST_RULE_SET_ID"] = ruleSetID }
        app.launch()
        XCTAssertTrue(app.buttons["today.start"].waitForExistence(timeout: 10))
    }
    @MainActor private func visible(_ element: XCUIElement, file: StaticString = #filePath, line: UInt = #line) {
        let exists = element.waitForExistence(timeout: 5)
        if !exists { print(app.debugDescription); screenshot("SE3-MissingControl") }
        XCTAssertTrue(exists, file: file, line: line)
        XCTAssertTrue(element.isHittable, file: file, line: line)
        let contained = app.frame.insetBy(dx: -1, dy: -1).contains(element.frame)
        if !contained {
            print("Offscreen element: \(element.frame), application: \(app.frame)")
            screenshot("SE3-OffscreenControl")
        }
        XCTAssertTrue(contained, "Control is outside the SE3 screen", file: file, line: line)
    }
    @MainActor private func screenshot(_ name: String) {
        let attachment = XCTAttachment(screenshot: app.screenshot())
        attachment.name = name; attachment.lifetime = .keepAlways
        add(attachment)
    }
    @MainActor private func visibleChoices(file: StaticString = #filePath, line: UInt = #line) {
        var previous: CGRect?
        for index in 0...2 {
            let button = app.buttons["study.choice.\(index)"]
            visible(button, file: file, line: line)
            let frame = button.frame
            XCTAssertGreaterThanOrEqual(frame.height, 44, "Answer needs a full touch target", file: file, line: line)
            if let previous = previous {
                XCTAssertGreaterThanOrEqual(frame.minY, previous.maxY + 6,
                    "Adjacent answers must have a visible gap: \(previous), \(frame)", file: file, line: line)
            }
            for label in button.descendants(matching: .staticText).allElementsBoundByIndex {
                XCTAssertTrue(frame.insetBy(dx: -1, dy: -1).contains(label.frame),
                    "Answer label must fit its button: \(label.label)", file: file, line: line)
            }
            previous = frame
        }
    }
    @MainActor private func scrollWordNotes() {
        let origin = app.coordinate(withNormalizedOffset: .zero)
        let bottom = app.staticTexts["按刚才回想的表现选择"].frame.minY - 18
        let start = origin.withOffset(CGVector(dx: app.frame.midX, dy: bottom))
        let end = origin.withOffset(CGVector(dx: app.frame.midX, dy: 170))
        start.press(forDuration: 0.1, thenDragTo: end)
    }

    @MainActor private func scrollListTo(_ element: XCUIElement, towardTopWhenMissing: Bool = false) {
        let top = app.navigationBars.firstMatch.frame.maxY
        let tabBar = app.tabBars.firstMatch
        let bottom = tabBar.exists && tabBar.isHittable ? tabBar.frame.minY : app.frame.maxY - 12
        let viewport = CGRect(x: app.frame.minX, y: top, width: app.frame.width, height: bottom - top)
        for _ in 0..<12 {
            if element.exists && element.isHittable && viewport.contains(element.frame) { return }
            // List recycles distant cells, so a missing header has no usable frame.
            let above = element.exists ? element.frame.minY < viewport.minY : towardTopWhenMissing
            let start = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: above ? 0.48 : 0.76))
            let end = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: above ? 0.76 : 0.48))
            start.press(forDuration: 0.1, thenDragTo: end)
        }
    }

    @MainActor private func annotationValue(_ element: XCUIElement, equals value: String,
                                           file: StaticString = #filePath, line: UInt = #line) {
        let updated = XCTNSPredicateExpectation(predicate: NSPredicate(format: "value == %@", value), object: element)
        let result = XCTWaiter.wait(for: [updated], timeout: 5)
        if result != .completed {
            print(app.debugDescription)
            screenshot("SE3-Annotation-State-Not-Updated")
        }
        XCTAssertEqual(result, .completed, file: file, line: line)
    }

    @MainActor private func changeAnnotations(_ toggle: XCUIElement, to value: String,
                                             file: StaticString = #filePath, line: UInt = #line) {
        visible(toggle, file: file, line: line)
        if toggle.frame.width > 70 {
            print(app.debugDescription)
            screenshot("SE3-Annotation-Switch-Merged-With-Row")
        }
        XCTAssertLessThanOrEqual(toggle.frame.width, 70, "The touch target must be the switch itself", file: file, line: line)
        toggle.tap()
        annotationValue(toggle, equals: value, file: file, line: line)
    }

    @MainActor func testSettingsShowsInstalledAppVersionAndBuildNumberForUpdateVerification() {
        launch()
        app.buttons["设置"].tap()
        let installed = app.staticTexts["settings.installedVersion"]
        scrollListTo(installed)
        XCTAssertTrue(installed.waitForExistence(timeout: 5))
        XCTAssertNotNil(installed.label.range(of: "^日语拾阶 · [0-9]+\\.[0-9]+\\.[0-9]+（[0-9]+）$",
                                            options: .regularExpression))
        screenshot("SE3-Installed-Version-And-Build")
    }

    @MainActor func testRecallAndRatingControlsFitOnSE3() {
        launch(wordID: "v0001")
        XCTAssertEqual(app.frame.width, 375, accuracy: 1)
        XCTAssertEqual(app.frame.height, 667, accuracy: 1)
        visible(app.buttons["today.start"])
        screenshot("SE3-Today")
        app.buttons["today.start"].tap()
        visible(app.buttons["study.reveal"])
        annotationValue(app.staticTexts["study.wordReadingGuide"], equals: "注音已关闭")
        app.buttons["study.reveal"].tap()
        XCTAssertTrue(app.staticTexts["study.wordReadingGuide"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["study.readingContext"].exists)
        for rating in 1...4 { visible(app.buttons["study.grade.\(rating)"]) }
        screenshot("SE3-Recall")
    }

    @MainActor func testKatakanaWordAnnotationStartsOffAndTurningItOffKeepsAssistance() {
        launch(wordID: "vn5001")
        app.buttons["today.start"].tap()
        let toggle = app.switches["study.furigana"]
        visible(toggle)
        XCTAssertEqual(toggle.value as? String, "0")
        annotationValue(app.staticTexts["study.wordReadingGuide"], equals: "注音已关闭")
        toggle.tap()
        XCTAssertEqual(toggle.value as? String, "1")
        XCTAssertTrue(app.staticTexts["study.wordReadingGuide"].waitForExistence(timeout: 5))
        toggle.tap()
        XCTAssertEqual(toggle.value as? String, "0")
        app.buttons["study.reveal"].tap()
        visible(app.buttons["study.continue"])
        XCTAssertFalse(app.buttons["study.grade.3"].exists)
        screenshot("SE3-Katakana-Annotation-Manual")
    }

    @MainActor func testReadingKatakanaToggleAndAudioKeepAnswerButtonsFixed() {
        launch(readingID: "rn5001")
        app.buttons["today.start"].tap()
        let toggle = app.switches["study.readingFurigana"]
        visible(toggle)
        XCTAssertEqual(toggle.value as? String, "0")
        visible(app.buttons["study.readingAudio.play"])
        visible(app.buttons["study.readingAudio.slow"])
        XCTAssertTrue(app.buttons["study.readingAudio.stop"].exists)
        visibleChoices()
        let fixed = app.buttons["study.choice.0"].frame
        let sentence = app.staticTexts.matching(NSPredicate(format: "identifier BEGINSWITH %@", "study.readingSentence.")).firstMatch
        annotationValue(sentence, equals: "注音已关闭")
        changeAnnotations(toggle, to: "1")
        annotationValue(sentence, equals: "注音已开启")
        XCTAssertEqual(fixed, app.buttons["study.choice.0"].frame)
        changeAnnotations(toggle, to: "0")
        annotationValue(sentence, equals: "注音已关闭")
        visibleChoices()
        screenshot("SE3-Reading-Katakana-And-Audio")
    }

    @MainActor func testReadingFuriganaSwitchStartsOffAndDoesNotMoveAnswerButtons() {
        launch(readingID: "r025")
        app.buttons["today.start"].tap()
        let toggle = app.switches["study.readingFurigana"]
        visible(toggle)
        XCTAssertEqual(toggle.value as? String, "0")
        visibleChoices()
        let fixed = app.buttons["study.choice.0"].frame
        let sentence = app.staticTexts.matching(NSPredicate(format: "identifier BEGINSWITH %@", "study.readingSentence.")).firstMatch
        annotationValue(sentence, equals: "注音已关闭")
        changeAnnotations(toggle, to: "1")
        annotationValue(sentence, equals: "注音已开启")
        XCTAssertEqual(fixed, app.buttons["study.choice.0"].frame)
        screenshot("SE3-Reading-Furigana-On")
        changeAnnotations(toggle, to: "0")
        annotationValue(sentence, equals: "注音已关闭")
        visibleChoices()
        app.buttons["study.choice.0"].tap()
        app.buttons["study.continue"].tap()
        XCTAssertTrue(app.staticTexts["理解 2 / 2"].waitForExistence(timeout: 5))
        XCTAssertEqual(toggle.value as? String, "0")
        visibleChoices()
        screenshot("SE3-Reading-Furigana-Off")
    }

    @MainActor func testAnnotationsEnabledAfterFeedbackCountAsHelpForTheNextReadingQuestion() {
        launch(readingID: "r025")
        app.buttons["today.start"].tap()
        app.buttons["study.choice.0"].tap()
        let toggle = app.switches["study.readingFurigana"]
        toggle.tap()
        app.buttons["study.continue"].tap()
        XCTAssertTrue(app.staticTexts["理解 2 / 2"].waitForExistence(timeout: 5))
        annotationValue(toggle, equals: "0")
        XCTAssertTrue(app.staticTexts["辅助学习"].exists)
        visibleChoices()
    }

    @MainActor func testSentenceAnnotationsStartOffAndManualHelpKeepsChoicesFixed() {
        launch(exerciseID: "e001a")
        app.buttons["today.start"].tap()
        let sentence = app.staticTexts["study.sentence"]
        let toggle = app.switches["study.furigana"]
        visible(toggle)
        XCTAssertEqual(toggle.value as? String, "0")
        XCTAssertEqual(sentence.value as? String, "注音已关闭")
        visibleChoices()
        let fixed = app.buttons["study.choice.0"].frame
        toggle.tap()
        XCTAssertEqual(sentence.value as? String, "注音已开启")
        XCTAssertEqual(fixed, app.buttons["study.choice.0"].frame)
        toggle.tap()
        XCTAssertEqual(sentence.value as? String, "注音已关闭")
        XCTAssertTrue(app.staticTexts["辅助学习"].exists)
        screenshot("SE3-Sentence-Annotations-Off-After-Help")
    }

    @MainActor func testLookupAnnotationsDoNotRevealOrAssistANewPracticeCard() {
        launch(wordID: "vn5001", annotationsEnabled: true)
        app.buttons["today.start"].tap()
        let toggle = app.switches["study.furigana"]
        visible(toggle)
        XCTAssertEqual(toggle.value as? String, "0")
        annotationValue(app.staticTexts["study.wordReadingGuide"], equals: "注音已关闭")
        XCTAssertFalse(app.staticTexts["辅助学习"].exists)
        app.buttons["study.reveal"].tap()
        visible(app.buttons["study.grade.3"])
    }

    @MainActor func testTodayShowsLearningRouteAndPendingContentsBeforeStarting() {
        launch()
        let route = app.buttons["today.routeCard"]
        visible(route)
        XCTAssertTrue(route.label.contains("学习路线"))
        XCTAssertTrue(route.label.contains("新词"))
        screenshot("SE3-Today-Route-And-Plan")
    }

    @MainActor func testRecallWordWidthStaysStableThroughRevealAndAnnotationChanges() {
        launch(wordID: "v0001")
        app.buttons["today.start"].tap()
        let word = app.staticTexts["study.wordReadingGuide"]
        visible(word)
        annotationValue(word, equals: "注音已关闭")
        let width = word.frame.width
        screenshot("SE3-Word-Before-Reveal")
        changeAnnotations(app.switches["study.furigana"], to: "1")
        annotationValue(word, equals: "注音已开启")
        XCTAssertEqual(word.frame.width, width, accuracy: 1)
        app.buttons["study.reveal"].tap()
        XCTAssertEqual(word.frame.width, width, accuracy: 1)
        changeAnnotations(app.switches["study.furigana"], to: "0")
        XCTAssertEqual(word.frame.width, width, accuracy: 1)
        visible(app.buttons["study.continue"])
        screenshot("SE3-Word-After-Reveal")
    }

    @MainActor func testPracticeAnnotationsCloseOnRelaunchButRecordedHelpSurvives() {
        launch(wordID: "v0001")
        app.buttons["today.start"].tap()
        app.switches["study.furigana"].tap()
        app.buttons["study.close"].tap()
        app.buttons["设置"].tap()
        let setting = app.switches["settings.furigana"]
        scrollListTo(setting)
        XCTAssertEqual(setting.value as? String, "0")
        app.buttons["完成"].tap()
        app.terminate()
        app.launchEnvironment.removeValue(forKey: "JPLEARN_UI_TEST_RESET_ANNOTATIONS")
        app.launch()
        XCTAssertTrue(app.buttons["today.start"].waitForExistence(timeout: 10))
        app.buttons["today.start"].tap()
        let toggle = app.switches["study.furigana"]
        visible(toggle)
        XCTAssertEqual(toggle.value as? String, "0")
        app.buttons["study.reveal"].tap()
        visible(app.buttons["study.continue"])
        XCTAssertFalse(app.buttons["study.grade.3"].exists)
        screenshot("SE3-Practice-Annotations-Closed-On-Relaunch")
    }

    @MainActor func testManualAnnotationsResetBetweenWordAndSentenceQuestions() {
        launch(annotationsEnabled: true, annotationSequence: true)
        app.buttons["today.start"].tap()
        let toggle = app.switches["study.furigana"]
        visible(toggle)
        XCTAssertEqual(toggle.value as? String, "0")
        changeAnnotations(toggle, to: "1")
        visible(app.staticTexts["辅助学习"])
        app.buttons["study.reveal"].tap()
        visible(app.buttons["study.continue"])
        XCTAssertFalse(app.buttons["study.grade.3"].exists)
        app.buttons["study.continue"].tap()
        XCTAssertTrue(app.buttons["study.reveal"].waitForExistence(timeout: 5))
        annotationValue(toggle, equals: "0")
        XCTAssertFalse(app.staticTexts["辅助学习"].exists)
        annotationValue(app.staticTexts["study.wordReadingGuide"], equals: "注音已关闭")
        changeAnnotations(toggle, to: "1")
        visible(app.staticTexts["辅助学习"])
        app.buttons["study.reveal"].tap()
        visible(app.buttons["study.continue"])
        XCTAssertFalse(app.buttons["study.grade.3"].exists)
        app.buttons["study.continue"].tap()
        XCTAssertTrue(app.staticTexts["study.sentence"].waitForExistence(timeout: 5))
        annotationValue(toggle, equals: "0")
        annotationValue(app.staticTexts["study.sentence"], equals: "注音已关闭")
        changeAnnotations(toggle, to: "1")
        app.buttons["study.choice.0"].tap()
        annotationValue(toggle, equals: "1")
        app.buttons["study.continue"].tap()
        annotationValue(toggle, equals: "0")
        annotationValue(app.staticTexts["study.sentence"], equals: "注音已关闭")
        XCTAssertFalse(app.staticTexts["辅助学习"].exists)
        visibleChoices()
        screenshot("SE3-Practice-Annotations-Reset-Between-Cards")
    }

    @MainActor func testManualAnnotationsResetForTheNextQuestionOfTheSameReading() {
        launch(readingID: "r025")
        app.buttons["today.start"].tap()
        let toggle = app.switches["study.readingFurigana"]
        let body = app.staticTexts.matching(NSPredicate(format: "identifier BEGINSWITH %@", "study.readingSentence.")).firstMatch
        annotationValue(body, equals: "注音已关闭")
        annotationValue(toggle, equals: "0")
        changeAnnotations(toggle, to: "1")
        annotationValue(body, equals: "注音已开启")
        XCTAssertTrue(app.staticTexts["辅助学习"].exists)
        app.buttons["study.choice.0"].tap()
        app.buttons["study.continue"].tap()
        XCTAssertTrue(app.staticTexts["理解 2 / 2"].waitForExistence(timeout: 5))
        annotationValue(toggle, equals: "0")
        annotationValue(body, equals: "注音已关闭")
        XCTAssertTrue(app.staticTexts["辅助学习"].exists)
        changeAnnotations(toggle, to: "1")
        annotationValue(body, equals: "注音已开启")
        changeAnnotations(toggle, to: "0")
        annotationValue(body, equals: "注音已关闭")
        visibleChoices()
        screenshot("SE3-Reading-Annotations-Reset-For-Next-Question")
    }

    @MainActor func testLibraryWordAndExamplesShareOneDefaultOffAnnotationSwitch() {
        launch()
        app.tabBars.buttons["资料"].tap()
        let search = app.searchFields.firstMatch
        visible(search)
        search.tap(); search.typeText("カメラ\n")
        let camera = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "カメラ")).firstMatch
        visible(camera); camera.tap()
        let toggle = app.switches["library.itemFurigana"]
        visible(toggle)
        XCTAssertEqual(toggle.value as? String, "0")
        XCTAssertFalse(app.staticTexts["library.itemReading"].exists)
        let example = app.staticTexts["sentence.svn5001a.text"]
        scrollListTo(example)
        XCTAssertEqual(example.value as? String, "注音已关闭")
        scrollListTo(toggle, towardTopWhenMissing: true)
        changeAnnotations(toggle, to: "1")
        XCTAssertTrue(app.staticTexts["library.itemReading"].exists)
        scrollListTo(example)
        annotationValue(example, equals: "注音已开启")
        screenshot("SE3-Library-And-Example-Global-Annotations")
    }

    @MainActor func testCourseExamplesAndReadingPreviewShareTheSameAnnotationChoice() {
        launch()
        app.tabBars.buttons["课程"].tap()
        let lesson = app.buttons["course.lesson.l002"]
        scrollListTo(lesson); visible(lesson); lesson.tap()
        let control = app.switches.matching(NSPredicate(format: "identifier BEGINSWITH %@", "sentence.")).firstMatch
        scrollListTo(control); visible(control)
        XCTAssertEqual(control.value as? String, "0")
        control.tap()
        let preview = app.buttons["lesson.l002.reading"]
        scrollListTo(preview); visible(preview); preview.tap()
        let toggle = app.switches["reading.previewFurigana"]
        scrollListTo(toggle); visible(toggle)
        XCTAssertEqual(toggle.value as? String, "1")
        changeAnnotations(toggle, to: "0")
        let sentence = app.staticTexts["sentence.s041.text"]
        scrollListTo(sentence)
        annotationValue(sentence, equals: "注音已关闭")
        screenshot("SE3-Reading-Preview-Global-Annotations")
    }

    @MainActor func testAccentReferenceAppearsOnlyAfterRecallAndKeepsRatingsVisible() {
        launch(wordID: "v0083")
        app.buttons["today.start"].tap()
        let reference = app.descendants(matching: .any).matching(identifier: "word.pitchAccent").firstMatch
        XCTAssertFalse(reference.exists)
        visible(app.buttons["study.reveal"])
        app.buttons["study.reveal"].tap()
        XCTAssertTrue(reference.waitForExistence(timeout: 5))
        for rating in 1...4 { visible(app.buttons["study.grade.\(rating)"]) }
        screenshot("SE3-Pitch-Reference-After-Recall")
    }

    @MainActor func testStatisticsShowsEmptyHistoryAndSeparateProgressOnSE3() {
        launch()
        visible(app.buttons["today.statistics"])
        visible(app.buttons["today.start"])
        app.buttons["today.statistics"].tap()
        let overview = app.descendants(matching: .any).matching(identifier: "statistics.overview").firstMatch
        XCTAssertTrue(overview.waitForExistence(timeout: 15))
        XCTAssertTrue(app.staticTexts["单日最高 00:00"].exists)
        screenshot("SE3-Statistics-Overview")
        let level = app.descendants(matching: .any).matching(identifier: "statistics.level.N5").firstMatch
        scrollListTo(level)
        visible(level)
        level.tap()
        for ability in ["meaning", "reading"] {
            let row = app.descendants(matching: .any).matching(identifier: "statistics.progress.N5.\(ability)").firstMatch
            scrollListTo(row)
            visible(row)
            XCTAssertTrue(row.label.contains("练过 0 项"))
        }
        scrollListTo(app.segmentedControls["statistics.skill"])
        visible(app.segmentedControls["statistics.skill"])
        XCTAssertTrue(app.staticTexts["statistics.emptyForecast"].waitForExistence(timeout: 5))
        screenshot("SE3-Statistics-Empty-Forecast")
    }

    @MainActor func testStatisticsForecastUsesExistingHistoryOnSE3() {
        launch(knownVocabulary: true, largeText: true)
        app.buttons["today.statistics"].tap()
        XCTAssertTrue(app.descendants(matching: .any).matching(identifier: "statistics.overview").firstMatch.waitForExistence(timeout: 20))
        let chart = app.descendants(matching: .any).matching(identifier: "statistics.retentionChart").firstMatch
        // A partially visible chart is already hittable. Scroll until its entire
        // frame fits the list viewport before checking the SE3 screen bounds.
        scrollListTo(chart)
        XCTAssertTrue(chart.waitForExistence(timeout: 5))
        visible(chart)
        XCTAssertTrue((chart.value as? String)?.contains("30 天") == true)
        screenshot("SE3-Statistics-Retention")
    }

    @MainActor func testAnotherWordMeaningShowsContextAboveFixedRatings() {
        launch(wordID: "vn4960", largeText: true)
        app.buttons["today.start"].tap()
        visible(app.buttons["study.reveal"])
        let context = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH %@", "森を抜けると")).firstMatch
        XCTAssertTrue(context.waitForExistence(timeout: 5))
        XCTAssertFalse(app.staticTexts["穿过；通过（空间通行）"].exists)
        screenshot("SE3-WordSense-Context-LargeText")
        app.buttons["study.reveal"].tap()
        for rating in 1...4 { visible(app.buttons["study.grade.\(rating)"]) }
        let fixed = app.buttons["study.grade.3"].frame
        XCTAssertTrue(app.scrollViews["study.textScroll"].exists)
        scrollWordNotes()
        XCTAssertEqual(fixed, app.buttons["study.grade.3"].frame)
        for rating in 1...4 { visible(app.buttons["study.grade.\(rating)"]) }
        screenshot("SE3-WordSense-Answer-LargeText")
        app.buttons["study.grade.3"].tap()
        XCTAssertTrue(app.buttons["study.finish"].waitForExistence(timeout: 5))
    }

    @MainActor func testKeyboardLeavesTheAnswerActionVisible() {
        launch(wordID: "v0001")
        app.buttons["today.start"].tap()
        let field = app.textFields["study.kanaInput"]
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        field.tap(); field.typeText("a")
        visible(app.buttons["study.reveal"])
        screenshot("SE3-Keyboard")
        app.buttons["study.reveal"].tap()
        visible(app.buttons["study.continue"])
    }

    @MainActor func testExpandedWordNotesKeepRatingsVisibleOnSE3() {
        launch(wordID: "vn5546")
        app.buttons["today.start"].tap()
        visible(app.buttons["study.reveal"])
        app.buttons["study.reveal"].tap()
        for rating in 1...4 { visible(app.buttons["study.grade.\(rating)"]) }
        let fixed = app.buttons["study.grade.3"].frame
        let scroll = app.scrollViews["study.textScroll"]
        XCTAssertTrue(scroll.waitForExistence(timeout: 5))
        let note = app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", "小动物常用匹")).firstMatch
        XCTAssertTrue(note.exists)
        scrollWordNotes()
        visible(note)
        XCTAssertLessThanOrEqual(note.frame.maxY, app.staticTexts["按刚才回想的表现选择"].frame.minY)
        XCTAssertEqual(fixed, app.buttons["study.grade.3"].frame)
        visible(app.buttons["study.grade.3"])
        screenshot("SE3-ExpandedWord-Notes")
        app.buttons["study.grade.3"].tap()
        XCTAssertTrue(app.buttons["study.finish"].waitForExistence(timeout: 5))
    }

    @MainActor func testLargeWordNotesScrollAboveFixedRatingsOnSE3() {
        launch(wordID: "vn5546", largeText: true)
        app.buttons["today.start"].tap()
        app.buttons["study.reveal"].tap()
        for rating in 1...4 { visible(app.buttons["study.grade.\(rating)"]) }
        let fixed = app.buttons["study.grade.3"].frame
        let scroll = app.scrollViews["study.textScroll"]
        XCTAssertTrue(scroll.waitForExistence(timeout: 5))
        let note = app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", "小动物常用匹")).firstMatch
        let originalY = note.frame.minY
        scrollWordNotes()
        XCTAssertLessThan(note.frame.minY, originalY - 5)
        XCTAssertEqual(fixed, app.buttons["study.grade.3"].frame)
        for rating in 1...4 { visible(app.buttons["study.grade.\(rating)"]) }
        screenshot("SE3-ExpandedWord-LargeText")
    }

    @MainActor func testLongN4GrammarHintScrollsAboveFixedChoicesOnSE3() {
        launch(exerciseID: "egn426g", largeText: true)
        app.buttons["today.start"].tap()
        visible(app.buttons["study.hintButton"])
        let fixed = app.buttons["study.choice.0"].frame
        app.buttons["study.hintButton"].tap()
        let hint = app.staticTexts["study.hint"]
        XCTAssertTrue(hint.waitForExistence(timeout: 5))
        let originalY = hint.frame.minY
        let origin = app.coordinate(withNormalizedOffset: .zero)
        let start = origin.withOffset(CGVector(dx: app.frame.midX, dy: fixed.minY - 18))
        let end = origin.withOffset(CGVector(dx: app.frame.midX, dy: 170))
        start.press(forDuration: 0.1, thenDragTo: end)
        XCTAssertLessThan(hint.frame.minY, originalY - 5)
        XCTAssertEqual(fixed, app.buttons["study.choice.0"].frame)
        visibleChoices()
        screenshot("SE3-N4-Grammar-Hint-LargeText")
        app.buttons["study.choice.0"].tap()
        visible(app.buttons["study.continue"])
    }

    @MainActor func testLongN4SentenceScrollsBeforeHintAboveFixedChoices() {
        launch(exerciseID: "egn470e", largeText: true)
        app.buttons["today.start"].tap()
        let scroll = app.scrollViews["study.textScroll"]
        XCTAssertTrue(scroll.waitForExistence(timeout: 5))
        visibleChoices()
        let fixed = app.buttons["study.choice.0"].frame
        let sentence = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH %@", "眠れなくて困りましたが")).firstMatch
        XCTAssertTrue(sentence.waitForExistence(timeout: 5))
        let originalY = sentence.frame.minY
        let origin = app.coordinate(withNormalizedOffset: .zero)
        let start = origin.withOffset(CGVector(dx: app.frame.midX, dy: fixed.minY - 18))
        let end = origin.withOffset(CGVector(dx: app.frame.midX, dy: 170))
        start.press(forDuration: 0.1, thenDragTo: end)
        XCTAssertLessThan(sentence.frame.minY, originalY - 5)
        XCTAssertEqual(fixed, app.buttons["study.choice.0"].frame)
        visible(app.buttons["study.hintButton"])
        visibleChoices()
        screenshot("SE3-N4-LongSentence-LargeText")
        app.buttons["study.choice.0"].tap()
        visible(app.buttons["study.continue"])
    }

    @MainActor func testNewN4NoticeKeepsQuantityAndDeadlineQuestionsVisible() {
        launch(readingID: "rn4120", largeText: true)
        app.buttons["today.start"].tap()
        XCTAssertTrue(app.staticTexts["study.readingCoverage"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["study.readingCoverage"].label.contains("100%"))
        for index in 1...2 {
            XCTAssertTrue(app.staticTexts["理解 \(index) / 2"].waitForExistence(timeout: 5))
            visibleChoices()
            screenshot("SE3-N4-Notice-LargeText-Question\(index)")
            app.buttons["study.choice.0"].tap()
            visible(app.buttons["study.continue"])
            app.buttons["study.continue"].tap()
        }
        XCTAssertTrue(app.buttons["study.finish"].waitForExistence(timeout: 5))
    }

    @MainActor func testN4VoiceReadingKeepsBothQuestionActionsVisible() {
        launch(readingID: "rn4020")
        app.buttons["today.start"].tap()
        for index in 1...2 {
            XCTAssertTrue(app.staticTexts["理解 \(index) / 2"].waitForExistence(timeout: 5))
            visibleChoices()
            screenshot("SE3-N4-Voice-Question\(index)")
            app.buttons["study.choice.0"].tap()
            visible(app.buttons["study.continue"])
            app.buttons["study.continue"].tap()
        }
        XCTAssertTrue(app.buttons["study.finish"].waitForExistence(timeout: 5))
    }

    @MainActor func testLargeReadingFeedbackScrollsAboveFixedContinue() {
        launch(readingID: "rn4204", largeText: true)
        app.buttons["today.start"].tap()
        for index in 1...2 {
            XCTAssertTrue(app.staticTexts["理解 \(index) / 2"].waitForExistence(timeout: 5))
            visibleChoices()
            // Both questions have their correct answer at index 2; exercise the
            // longer wrong-answer feedback, including its explicit correction.
            app.buttons["study.choice.0"].tap()
            visible(app.buttons["study.continue"])
            XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH %@", "正确答案：")).firstMatch.exists)
            let fixed = app.buttons["study.continue"].frame
            let feedback = app.scrollViews["study.readingScroll"].staticTexts["study.feedbackExplanation"]
            XCTAssertTrue(feedback.waitForExistence(timeout: 5), "Reading feedback belongs in the upper scroll area")
            let originalY = feedback.frame.minY
            let origin = app.coordinate(withNormalizedOffset: .zero)
            let top = app.staticTexts["study.readingCoverage"].frame.maxY + 20
            let bottom = fixed.minY - 20
            let start = origin.withOffset(CGVector(dx: app.frame.midX, dy: top))
            let end = origin.withOffset(CGVector(dx: app.frame.midX, dy: bottom))
            start.press(forDuration: 0.1, thenDragTo: end)
            XCTAssertGreaterThan(feedback.frame.minY, originalY + 5)
            XCTAssertEqual(fixed, app.buttons["study.continue"].frame)
            end.press(forDuration: 0.1, thenDragTo: start)
            // Opposite drags do not necessarily undo the same scroll offset:
            // deceleration and edge clamping depend on the current question.
            // Reveal the complete explanation using its actual position while
            // keeping every gesture inside the upper reading area.
            let scroll = app.scrollViews["study.readingScroll"]
            // The accessibility frame can extend beneath safeAreaInset. Clip
            // it to the visible content region so a drag never hits Continue.
            let contentTop = app.staticTexts["study.readingCoverage"].frame.maxY + 4
            let viewport = scroll.frame.intersection(CGRect(
                x: app.frame.minX, y: contentTop, width: app.frame.width,
                height: fixed.minY - 12 - contentTop))
            XCTAssertGreaterThan(viewport.height, 0)
            for _ in 0..<4 {
                let bounds = viewport
                if bounds.insetBy(dx: -1, dy: -1).contains(feedback.frame) { break }
                let needsUp = feedback.frame.maxY > bounds.maxY
                let overflow = needsUp ? feedback.frame.maxY - bounds.maxY : bounds.minY - feedback.frame.minY
                let distance = min(max(overflow + 12, 24), min(bounds.height / 2, 180))
                let fromY = needsUp ? bounds.maxY - 24 : bounds.minY + 24
                let toY = needsUp ? fromY - distance : fromY + distance
                origin.withOffset(CGVector(dx: bounds.midX, dy: fromY))
                    .press(forDuration: 0.1, thenDragTo: origin.withOffset(CGVector(dx: bounds.midX, dy: toY)),
                           withVelocity: .slow, thenHoldForDuration: 0.2)
                XCTAssertEqual(fixed, app.buttons["study.continue"].frame)
            }
            visible(feedback)
            XCTAssertTrue(viewport.insetBy(dx: -1, dy: -1).contains(feedback.frame),
                          "The complete explanation must return inside the upper reading area")
            visible(app.buttons["study.continue"])
            screenshot("SE3-N4-ReadingFeedback-LargeText-Question\(index)")
            app.buttons["study.continue"].tap()
        }
        XCTAssertTrue(app.buttons["study.finish"].waitForExistence(timeout: 5))
    }

    @MainActor func testGrammarAndReadingKeepActionsVisible() {
        launch(knownVocabulary: true)
        app.buttons["today.start"].tap()
        var checkedGrammar = false
        for _ in 0..<40 {
            if app.scrollViews["study.readingScroll"].exists {
                visibleChoices()
                screenshot("SE3-Reading")
                XCTAssertTrue(app.staticTexts["study.readingCoverage"].exists)
                let before = app.buttons["study.choice.0"].frame
                app.scrollViews["study.readingScroll"].swipeUp()
                XCTAssertEqual(app.buttons["study.choice.0"].frame, before)
                app.buttons["study.choice.0"].tap()
                visible(app.buttons["study.continue"])
                screenshot("SE3-Reading-Feedback")
                XCTAssertTrue(checkedGrammar)
                return
            }
            if app.buttons["study.reveal"].exists { app.buttons["study.reveal"].tap() }
            else if app.buttons["rule.practice"].exists { app.buttons["rule.practice"].tap() }
            else if app.buttons["study.grade.3"].exists { app.buttons["study.grade.3"].tap() }
            else if app.buttons["study.continue"].exists { app.buttons["study.continue"].tap() }
            else if app.buttons["study.choice.0"].exists {
                visibleChoices()
                screenshot("SE3-Grammar")
                checkedGrammar = true
                app.buttons["study.choice.0"].tap()
                visible(app.buttons["study.continue"])
            }
        }
        XCTFail("Reading task did not appear")
    }

    @MainActor func testExhaustedPlanDoesNotStartAnotherLibraryLoop() {
        launch(exhausted: true)
        XCTAssertFalse(app.buttons["today.start"].isEnabled)
        XCTAssertTrue(app.buttons["today.start"].label.contains("今日安排已完成"))
        XCTAssertFalse(app.scrollViews["study.readingScroll"].exists)
        screenshot("SE3-CompletedPlan")
    }

    @MainActor func testTwoQuestionReadingStaysOnTheSamePage() {
        launch(readingID: "r025")
        app.buttons["today.start"].tap()
        XCTAssertTrue(app.staticTexts["理解 1 / 2"].waitForExistence(timeout: 5))
        app.buttons["study.choice.0"].tap()
        visible(app.buttons["study.continue"])
        app.buttons["study.continue"].tap()
        XCTAssertTrue(app.staticTexts["理解 2 / 2"].waitForExistence(timeout: 5))
        visible(app.buttons["study.choice.0"])
        screenshot("SE3-Reading-SecondQuestion")
        app.buttons["study.choice.0"].tap()
        app.buttons["study.continue"].tap()
        XCTAssertTrue(app.buttons["study.finish"].waitForExistence(timeout: 5))
    }

    @MainActor func testIntroDiagnosticFitsOnSE3() {
        launch()
        app.tabBars.buttons["课程"].tap()
        app.buttons["平假名清音"].tap()
        visible(app.buttons["intro.start"])
        screenshot("SE3-Intro")
        app.buttons["intro.start"].tap()
        for answer in [0, 1, 2, 0, 1] {
            visible(app.buttons["study.choice.\(answer)"])
            app.buttons["study.choice.\(answer)"].tap()
            app.buttons["study.continue"].tap()
        }
        XCTAssertTrue(app.staticTexts["这一项可以跳过"].waitForExistence(timeout: 5))
    }

    @MainActor func testNewN5NoticeKeepsBothQuestionActionsVisible() {
        launch(readingID: "rn5053")
        app.buttons["today.start"].tap()
        for index in 1...2 {
            XCTAssertTrue(app.staticTexts["理解 \(index) / 2"].waitForExistence(timeout: 5))
            visibleChoices()
            screenshot("SE3-N5-Notice-Question\(index)")
            app.buttons["study.choice.0"].tap()
            visible(app.buttons["study.continue"])
            app.buttons["study.continue"].tap()
        }
        XCTAssertTrue(app.buttons["study.finish"].waitForExistence(timeout: 5))
    }

    @MainActor func testLongReadingKeepsCoverageAndAnswerControlsVisible() {
        launch(longReading: true)
        app.buttons["today.start"].tap()
        let scroll = app.scrollViews["study.readingScroll"]
        XCTAssertTrue(scroll.waitForExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["study.readingCoverage"].label.contains("100%"))
        visibleChoices()
        let fixed = app.buttons["study.choice.0"].frame
        let firstLine = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH %@", "昨日、友達に借りた物語")).firstMatch
        XCTAssertTrue(firstLine.exists)
        let originalY = firstLine.frame.minY
        // safeAreaInset may leave the underlying scroll view's frame extending behind the footer.
        // Start the gesture inside the visible text area, above the fixed question.
        let top = app.staticTexts["study.readingCoverage"].frame.maxY + 12
        let bottom = app.staticTexts["第二次阅读帮助说话者发现了什么？"].frame.minY - 18
        let origin = app.coordinate(withNormalizedOffset: .zero)
        let start = origin.withOffset(CGVector(dx: app.frame.midX, dy: bottom))
        let end = origin.withOffset(CGVector(dx: app.frame.midX, dy: top))
        start.press(forDuration: 0.1, thenDragTo: end)
        screenshot("SE3-LongReading-Scrolled")
        XCTAssertLessThan(firstLine.frame.minY, originalY - 20, "Long reading text must actually move")
        XCTAssertEqual(fixed, app.buttons["study.choice.0"].frame)
        screenshot("SE3-LongReading")
        app.buttons["study.choice.0"].tap()
        visible(app.buttons["study.continue"])
        screenshot("SE3-LongReading-Feedback")
        app.buttons["study.continue"].tap()
        XCTAssertTrue(app.buttons["study.finish"].waitForExistence(timeout: 5))
    }

    @MainActor func testPauseStopsTheVisibleTimer() {
        launch()
        app.buttons["today.start"].tap()
        XCTAssertTrue(app.buttons["study.pause"].waitForExistence(timeout: 5))
        Thread.sleep(forTimeInterval: 1.5)
        app.buttons["study.pause"].tap()
        XCTAssertTrue(app.buttons["study.resume"].waitForExistence(timeout: 5))
        let timer = app.descendants(matching: .any).matching(identifier: "study.timer").firstMatch
        let paused = timer.label
        Thread.sleep(forTimeInterval: 1.5)
        XCTAssertEqual(timer.label, paused)
        app.buttons["study.resume"].tap()
        let changed = XCTNSPredicateExpectation(predicate: NSPredicate(format: "label != %@", paused), object: timer)
        XCTAssertEqual(XCTWaiter.wait(for: [changed], timeout: 5), .completed)
    }

    @MainActor func testRuleQuestionsKeepAnswersFixedAndFinishWithoutPagingOnSE3() {
        launch(ruleSetID: "rulemonths1")
        app.buttons["today.start"].tap()
        visible(app.buttons["rule.practice"])
        XCTAssertFalse(app.staticTexts["月份：数字＋がつ"].exists)
        XCTAssertFalse(app.staticTexts["四月しがつ；七月しちがつ；九月くがつ。"].exists,
            "The explanation must not reveal the exception answers before diagnosis")
        app.buttons["rule.practice"].tap()
        for _ in 0..<4 {
            visibleChoices()
            let fixed = app.buttons["study.choice.0"].frame
            app.scrollViews["study.textScroll"].swipeUp()
            XCTAssertEqual(fixed, app.buttons["study.choice.0"].frame)
            app.buttons["study.choice.0"].tap()
            visible(app.buttons["study.continue"])
            app.buttons["study.continue"].tap()
        }
        visible(app.buttons["study.finish"])
        screenshot("SE3-Rule-Complete")
    }

    @MainActor func testManualRuleDiagnosisSkipsExplanationWithoutPrerequisiteCards() {
        launch()
        app.tabBars.buttons["课程"].tap()
        let month = app.buttons["course.rule.rulemonth"]
        scrollListTo(month)
        visible(month)
        month.tap()
        visible(app.buttons["rule.start"])
        visible(app.buttons["rule.learn"])
        XCTAssertFalse(app.staticTexts["四月しがつ；七月しちがつ；九月くがつ。"].exists)
        app.buttons["rule.start"].tap()
        visibleChoices()
        XCTAssertFalse(app.buttons["rule.practice"].exists, "Manual diagnosis opens the first question directly")
        XCTAssertFalse(app.staticTexts["四月しがつ；七月しちがつ；九月くがつ。"].exists)
        visible(app.buttons["rule.hint"])
        app.buttons["rule.hint"].tap()
        XCTAssertTrue(app.staticTexts["四月しがつ；七月しちがつ；九月くがつ。"].exists)
        visibleChoices()
        screenshot("SE3-Rule-Manual-Diagnosis")
    }

    @MainActor func testLongDateRuleScrollsAbovePracticeButtonAtLargeTextSize() {
        launch(ruleSetID: "ruledates1", largeText: true)
        app.buttons["today.start"].tap()
        visible(app.buttons["rule.learn"])
        app.buttons["rule.learn"].tap()
        let action = app.buttons["rule.practice"]
        visible(action)
        let fixed = action.frame
        app.scrollViews["study.textScroll"].swipeUp()
        XCTAssertEqual(fixed, action.frame)
        visible(action)
        action.tap()
        visibleChoices()
        screenshot("SE3-Date-Rule-LargeText")
    }
}
