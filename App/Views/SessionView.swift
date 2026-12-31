import SwiftUI
import LearningCore

struct SessionView: View {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var clock: StudyClock
    @Environment(\.dismiss) private var dismiss
    @AppStorage("dailyMinutes") private var minutes = 20
    @State private var annotations = QuestionAnnotations()
    private var studiedToday: TimeInterval { StudyTime.today(events: model.events, live: clock.pendingInterval) }
    private var goalReached: Bool { studiedToday >= Double(minutes * 60) }
    private var moreAvailable: Bool { ((try? model.plannedTasks(minutes: minutes).isEmpty) == false) }

    var body: some View {
        VStack(spacing: 0) {
            if let checkpoint = model.checkpoint, let entry = checkpoint.current {
                sessionHeader(checkpoint)
                    .frame(maxWidth: StudyWindowLayout.spreadWidth)
                ZStack {
                    taskView(entry).id(entry.id)
                        .opacity(clock.isManuallyPaused ? 0.12 : 1)
                        .allowsHitTesting(!clock.isManuallyPaused)
                        .accessibilityHidden(clock.isManuallyPaused)
                    if clock.isManuallyPaused { pausedView }
                }.frame(maxWidth: .infinity, maxHeight: .infinity)
            } else { completionView }
        }
        .background(Color(UIColor.systemBackground))
        .navigationTitle("学习").navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .navigationBarLeading) {
                Button { leave() } label: { Image(systemName: "xmark") }
                    .accessibilityLabel("保存并离开").accessibilityIdentifier("study.close")
            }
            ToolbarItem(placement: .navigationBarTrailing) {
                Menu {
                    Button("结束本次安排") { model.perform { try model.finishSession(); dismiss() } }
                } label: { Image(systemName: "ellipsis") }.accessibilityLabel("学习选项")
            }
        }
        .alert("操作未完成", isPresented: Binding(get: { model.errorMessage != nil }, set: { if !$0 { model.errorMessage = nil } })) {
            Button("好", role: .cancel) { model.errorMessage = nil }
        } message: { Text(model.errorMessage ?? "") }
        .onAppear { model.perform { try model.updateStudyTiming() } }
        .onChange(of: model.checkpoint?.id) { _ in model.perform { try model.updateStudyTiming() } }
        .onChange(of: model.checkpoint?.current == nil) { _ in model.perform { try model.updateStudyTiming() } }
        .onDisappear {
            model.perform { try clock.setVisible(false) }
            model.speech.stop()
        }
    }

    private func sessionHeader(_ checkpoint: SessionCheckpoint) -> some View {
        VStack(spacing: 6) {
            HStack(spacing: 12) {
                Text("\(checkpoint.index + 1) / \(checkpoint.entries.count)")
                    .font(.subheadline).foregroundColor(.secondary)
                Spacer()
                Label(StudyTime.clock(clock.elapsedSeconds), systemImage: "timer")
                    .font(.subheadline.monospacedDigit())
                    .accessibilityLabel("本轮学习 \(StudyTime.clock(clock.elapsedSeconds))")
                    .accessibilityIdentifier("study.timer")
                Button {
                    model.perform {
                        if clock.isManuallyPaused { try clock.resume() }
                        else { try clock.pause(); model.speech.stop() }
                    }
                } label: { Image(systemName: clock.isManuallyPaused ? "play.fill" : "pause.fill").frame(width: 44, height: 44) }
                    .accessibilityLabel(clock.isManuallyPaused ? "继续计时" : "暂停学习")
                    .accessibilityIdentifier("study.pause")
            }
            ProgressView(value: min(studiedToday, Double(minutes * 60)), total: Double(minutes * 60))
                .accessibilityLabel("今日学习时间进度")
            if goalReached {
                Text("今日时间目标已完成，可以继续学习或结束。").font(.caption).foregroundColor(.accentColor)
            }
        }.padding(.horizontal, 18).padding(.bottom, 8)
    }

    private var pausedView: some View {
        VStack(spacing: 18) {
            Image(systemName: "pause.circle").font(.system(size: 40, weight: .light)).foregroundColor(.accentColor)
            Text("已暂停").font(.title2.weight(.semibold))
            Text("休息一下，学习进度已保存。").font(.subheadline).foregroundColor(.secondary)
            Button("继续学习") { model.perform { try clock.resume() } }
                .buttonStyle(StudyPrimaryButtonStyle()).accessibilityIdentifier("study.resume")
        }.padding(28).frame(maxWidth: 340)
    }

    private var completionView: some View {
        VStack(spacing: 18) {
            Spacer()
            Image(systemName: "checkmark.circle").font(.system(size: 48, weight: .light)).foregroundColor(.accentColor)
            Text(goalReached ? "今日目标已完成" : "本轮练习完成").font(.title2.weight(.semibold))
            Text("本轮 \(StudyTime.clock(clock.elapsedSeconds)) · 今日 \(StudyTime.clock(studiedToday))")
                .font(.subheadline.monospacedDigit()).foregroundColor(.secondary)
            Text(goalReached ? "按自己的节奏，继续阅读。" : (moreAvailable ? "距离今天的目标还需 \(StudyTime.clock(Double(minutes * 60) - studiedToday))。" : "今日可安排的内容已完成，无需重复凑满时间。"))
                .font(.subheadline).foregroundColor(.secondary)
            Spacer()
            if !goalReached && moreAvailable {
                Button("继续下一轮") {
                    model.perform { try model.finishSession(); try model.startToday(minutes: minutes) }
                }.buttonStyle(StudyPrimaryButtonStyle())
                    .accessibilityIdentifier("study.nextRound")
            }
            Button(goalReached ? "完成学习" : "先到这里") {
                model.perform { try model.finishSession(); dismiss() }
            }.buttonStyle(StudyQuietButtonStyle())
                .accessibilityIdentifier("study.finish")
        }.padding(24).frame(maxWidth: StudyWindowLayout.cardWidth)
    }

    @ViewBuilder private func taskView(_ entry: SessionEntry) -> some View {
        let assisted = model.checkpoint?.assistedEntryIDs.contains(entry.id) ?? false
        switch entry.task {
        case .recall(let key):
            if let item = model.pack.item(key.itemID) {
                RecallCard(item: item, skill: key.skill, showAnnotations: annotationBinding(for: entry),
                           previouslyAssisted: assisted, onAssistance: { assist(entry) }) {
                    answer(entry, $0, $1)
                }
            } else { missing }
        case .exercise(let id):
            if let exercise = model.pack.exercise(id), let sentence = model.pack.sentence(exercise.sentenceID) {
                StructureCard(exercise: exercise, sentence: sentence, showAnnotations: annotationBinding(for: entry),
                              previouslyAssisted: assisted,
                              onAssistance: { assist(entry) }, onSelection: { record(entry, $0, $1) }) {
                    answer(entry, $0, $1)
                }
            } else { missing }
        case .reading(let id):
            if let reading = model.pack.readings.first(where: { $0.id == id }) {
                ReadingCard(reading: reading, entryID: entry.id, annotations: annotationBinding(for: entry),
                            previouslyAssisted: assisted)
                    .equatable()
                    // Reset the answer for each question, even when the passage stays on screen.
                    // The checkpoint retains passage-wide assistance across questions.
                    .id(PracticeQuestionID(entryID: entry.id,
                                          questionIndex: model.checkpoint?.questionIndex ?? 0))
            } else { missing }
        case .rule(let id):
            if let rule = model.pack.rule(forSet: id), let set = rule.practiceSets.first(where: { $0.id == id }) {
                RulePracticeCard(rule: rule, practiceSet: set, entryID: entry.id)
            } else { missing }
        }
    }
    private var currentPracticeQuestion: PracticeQuestionID? {
        guard let checkpoint = model.checkpoint, let entry = checkpoint.current else { return nil }
        return PracticeQuestionID(entryID: entry.id, questionIndex: checkpoint.questionIndex ?? 0)
    }
    private func annotationBinding(for entry: SessionEntry) -> Binding<Bool> {
        let question = PracticeQuestionID(entryID: entry.id, questionIndex: model.checkpoint?.questionIndex ?? 0)
        // Read State while building the card so SwiftUI tracks the visible value.
        // Both closures belong to this rendered question, even after advancing.
        let visible = annotations.isVisible(for: question)
        return Binding(get: { visible }, set: { visible in
            annotations.setVisible(visible, for: question, currentQuestion: currentPracticeQuestion)
        })
    }
    private func leave() {
        model.perform { try clock.setVisible(false); model.speech.stop(); dismiss() }
    }
    private func answer(_ entry: SessionEntry, _ rating: Int, _ assisted: Bool) {
        model.speech.stop()
        model.perform { try model.answer(entryID: entry.id, rating: rating, assisted: assisted) }
    }
    private func assist(_ entry: SessionEntry) { model.perform { try model.markAssisted(entryID: entry.id) } }
    private func record(_ entry: SessionEntry, _ rating: Int, _ assisted: Bool) {
        model.perform { try model.recordAnswer(entryID: entry.id, rating: rating, assisted: assisted) }
    }
    private var missing: some View {
        VStack(spacing: 16) {
            Text("这项内容暂时不可用，请更新课程。")
            Button("结束本次安排") { model.perform { try model.finishSession(); dismiss() } }
                .buttonStyle(StudyPrimaryButtonStyle())
        }.padding(24)
    }
}

private struct RecallCard: View {
    @EnvironmentObject private var model: AppModel
    let item: KnowledgeItem
    let skill: Skill
    @Binding var showAnnotations: Bool
    let previouslyAssisted: Bool
    let onAssistance: () -> Void
    let onAnswer: (Int, Bool) -> Void
    @AppStorage("showRomaji") private var showRomaji = false
    @AppStorage("voiceID") private var voiceID = ""
    @State private var answer = ""
    @State private var revealed = false
    @State private var assisted = false
    @State private var typedCorrect: Bool?
    @FocusState private var typing: Bool
    private var needsAgain: Bool { assisted || previouslyAssisted || typedCorrect == false }
    private var senseContext: AnnotatedSentence? {
        guard skill == .meaning, model.pack.hasSenseVariants(item),
              let id = item.exampleSentenceIDs?.first else { return nil }
        return model.pack.sentence(id)
    }
    private var readingContext: AnnotatedSentence? {
        guard revealed, senseContext == nil, let id = item.exampleSentenceIDs?.first else { return nil }
        return model.pack.sentence(id)
    }
    private var wordSegments: [RubySegment] {
        ReadingAnnotations.wordSegments(item)
    }
    private var hasAnnotations: Bool {
        ReadingAnnotations.hasReadings(in: wordSegments) ||
            ReadingAnnotations.hasReadings(in: (senseContext ?? readingContext)?.segments ?? [])
    }

    var body: some View {
        StudyCardLayout(scrolling: true) { compact in
            VStack(alignment: .leading, spacing: compact ? 10 : 16) {
                HStack {
                    Text(skill.title).font(.caption.weight(.medium)).foregroundColor(.secondary)
                    if assisted || previouslyAssisted { AssistanceLabel() }
                    Spacer()
                    if hasAnnotations && !typing {
                        ReadingAnnotationControl(isOn: $showAnnotations)
                    }
                    Text(item.level).font(.caption).foregroundColor(.secondary)
                }
                // Keep the same renderer and font when revealing or toggling a hint.
                // The available height changes with the bottom answer controls.
                RubyText(segments: wordSegments, showReading: showAnnotations || (revealed && skill == .reading),
                         pointSize: 42)
                    .accessibilityIdentifier("study.wordReadingGuide")
                if skill == .reading && !revealed, let cue = item.readingCue {
                    Text(cue).font(.subheadline).foregroundColor(.secondary)
                }
                if (skill == .meaning || revealed) && (showAnnotations || revealed) {
                    HStack(spacing: 8) {
                        VStack(alignment: .leading, spacing: 3) {
                            if showAnnotations || (revealed && skill == .reading) {
                                Text(item.reading).font(.title3).foregroundColor(.secondary)
                                if revealed, let alternatives = item.acceptedReadings, !alternatives.isEmpty {
                                    Text("也读作：" + alternatives.joined(separator: "、")).font(.caption).foregroundColor(.secondary)
                                }
                                if revealed && showRomaji && !item.romaji.isEmpty { Text(item.romaji).font(.caption).foregroundColor(.secondary) }
                            }
                        }
                        Spacer()
                        if revealed { speechButton(slow: false); speechButton(slow: true) }
                    }
                }
                if let context = senseContext {
                    RubyText(segments: context.segments, showReading: showAnnotations)
                        .accessibilityIdentifier("study.senseContext")
                        .accessibilityHint("根据例句回想这个用法的词义")
                    SpeechControls(speech: model.speech, title: "朗读例句", sourceID: "sentence:" + context.id,
                        identifier: "study.exampleAudio", onPlay: {
                            if !revealed { onAssistance(); assisted = true }
                        }) { SpeechText.sentence(context) }
                    if revealed { Text(context.translation).font(.callout).foregroundColor(.secondary) }
                }
                if revealed {
                    Divider().padding(.vertical, 2)
                    if showAnnotations || skill == .reading, let accents = item.pitchAccents, !accents.isEmpty {
                        PitchAccentView(accents: accents)
                    }
                    Text(item.meaning).font(.title3.weight(.semibold)).fixedSize(horizontal: false, vertical: true)
                    Text(item.explanation).font(.callout).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true)
                    if let correct = typedCorrect {
                        Label(correct ? "假名读音正确" : "再看一次，下次继续", systemImage: correct ? "checkmark.circle" : "arrow.counterclockwise")
                            .font(.caption).foregroundColor(.accentColor)
                    }
                    if let context = readingContext {
                        Text(skill == .reading ? "放回句子里认读" : "放回句子里理解").font(.caption.weight(.medium)).foregroundColor(.secondary)
                        RubyText(segments: context.segments, showReading: showAnnotations, emphasizedItemID: item.id)
                            .accessibilityIdentifier("study.readingContext")
                        SpeechControls(speech: model.speech, title: "朗读例句", sourceID: "sentence:" + context.id,
                            identifier: "study.exampleAudio") { SpeechText.sentence(context) }
                        Text(context.translation).font(.callout).foregroundColor(.secondary)
                    }
                } else {
                    Text(skill == .reading ? "这个词怎么读？" : (senseContext == nil ? "这个词是什么意思？" : "句中这个词是什么意思？")).font(.headline)
                    if skill == .reading {
                        TextField("输入假名（可选）", text: $answer)
                            .padding(12).background(Color(UIColor.secondarySystemBackground))
                            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                            .textInputAutocapitalization(.never).disableAutocorrection(true)
                            .focused($typing).submitLabel(.done).onSubmit { reveal() }
                            .accessibilityIdentifier("study.kanaInput")
                    }
                    if !typing {
                        Button("需要一点提示") { onAssistance(); assisted = true; reveal(checkTyped: false) }
                            .buttonStyle(StudyQuietButtonStyle())
                    }
                }
                Spacer(minLength: 0)
            }
        } actions: {
            if !revealed {
                Button(answer.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "显示答案" : "检查答案") { reveal() }
                    .buttonStyle(StudyPrimaryButtonStyle()).accessibilityIdentifier("study.reveal")
            } else if needsAgain {
                VStack(spacing: 8) {
                    Text(assisted || previouslyAssisted ? "本轮用了辅助，之后再独立回想" : "这项会安排再次练习")
                        .font(.caption).foregroundColor(.secondary)
                    Button("继续") { onAnswer(1, assisted || previouslyAssisted) }
                        .buttonStyle(StudyPrimaryButtonStyle()).accessibilityIdentifier("study.continue")
                }
            } else {
                VStack(spacing: 8) {
                    Text("按刚才回想的表现选择").font(.caption).foregroundColor(.secondary)
                    HStack(spacing: 8) {
                        grade("忘记", 1); grade("费力", 2); grade("记得", 3); grade("熟悉", 4)
                    }
                }
            }
        }
        .onAppear { recordAnnotationHelp(showAnnotations) }
        .onChange(of: showAnnotations) { recordAnnotationHelp($0) }
    }
    private func recordAnnotationHelp(_ visible: Bool) {
        // onChange can retain the previous rendered Binding. Use the supplied
        // value so opening the switch always records help before revealing.
        if visible && hasAnnotations && !revealed {
            onAssistance(); assisted = true
        }
    }
    private func reveal(checkTyped: Bool = true) {
        typing = false
        if checkTyped && skill == .reading && !answer.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            typedCorrect = AnswerChecker.matches(answer, reading: item.reading, alternatives: item.acceptedReadings ?? [])
            if typedCorrect == false { onAssistance() }
        }
        revealed = true
    }
    private func grade(_ label: String, _ rating: Int) -> some View {
        Button { onAnswer(rating, false) } label: {
            Text(label).font(.subheadline.weight(.medium)).frame(maxWidth: .infinity, minHeight: 50)
                .foregroundColor(rating == 3 ? .accentColor : .primary)
                .background(rating == 3 ? Color.accentColor.opacity(0.11) : Color(UIColor.secondarySystemBackground))
                .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                .contentShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        }
            .buttonStyle(StudyPressFeedbackStyle()).accessibilityIdentifier("study.grade.\(rating)")
            .accessibilityLabel(rating == 2 ? "已经想起，但比较费力" : label)
    }
    private func speechButton(slow: Bool) -> some View {
        Button { model.perform { try model.speech.speak(item.reading, slow: slow, voiceID: voiceID) } } label: {
            Image(systemName: slow ? "tortoise" : "speaker.wave.2")
        }.buttonStyle(StudyIconButtonStyle()).accessibilityLabel(slow ? "慢速朗读" : "朗读")
    }
}

private struct StructureCard: View {
    @EnvironmentObject private var model: AppModel
    let exercise: Exercise
    let sentence: AnnotatedSentence
    @Binding var showAnnotations: Bool
    let previouslyAssisted: Bool
    let onAssistance: () -> Void
    let onSelection: (Int, Bool) -> Void
    let onAnswer: (Int, Bool) -> Void
    @State private var assisted = false
    @State private var showHint = false
    @State private var selected: KnowledgeItem?
    @State private var choice: Int?
    private var usedHelp: Bool { assisted || previouslyAssisted }

    var body: some View {
        // Examples can also overflow at large text sizes before a hint is opened.
        // Short examples fit without a gesture; only the upper area can scroll.
        StudyCardLayout(scrolling: true) { compact in
            VStack(alignment: .leading, spacing: compact ? 10 : 16) {
                HStack {
                    Text(exercise.transfer ? "换个句子试试" : "读懂句子").font(.caption.weight(.medium)).foregroundColor(.secondary)
                    if usedHelp { AssistanceLabel() }
                    Spacer()
                    if ReadingAnnotations.hasReadings(in: sentence.segments) {
                        ReadingAnnotationControl(isOn: $showAnnotations)
                    }
                }
                RubyText(segments: sentence.segments, showReading: showAnnotations) { lookup($0) }
                    .accessibilityIdentifier("study.sentence")
                Text(exercise.prompt).font(.headline).fixedSize(horizontal: false, vertical: true)
                HStack {
                    LookupMenu(sentenceIDs: [sentence.id]) { lookup($0) }
                    Spacer()
                    SpeechControls(speech: model.speech, title: "朗读例句", sourceID: "sentence:" + sentence.id,
                        identifier: "study.sentenceAudio", compact: true, onPlay: {
                            if choice == nil { onAssistance(); assisted = true }
                        }) { SpeechText.sentence(sentence) }
                    if choice == nil {
                        Button("提示") { onAssistance(); showHint = true; assisted = true }
                            .buttonStyle(StudyQuietButtonStyle())
                            .accessibilityIdentifier("study.hintButton")
                    }
                }
                if showHint && choice == nil {
                    Text(exercise.hint).font(.callout).foregroundColor(.secondary)
                        .fixedSize(horizontal: false, vertical: true).accessibilityIdentifier("study.hint")
                }
                if let choice = choice {
                    AnswerFeedback(correct: choice == exercise.answerIndex,
                                   answer: exercise.choices[exercise.answerIndex],
                                   explanation: sentence.translation + "\n" + exercise.explanation)
                }
                Spacer(minLength: 0)
            }
        } actions: {
            if let choice = choice {
                Button("继续") { onAnswer(choice == exercise.answerIndex && !usedHelp ? 3 : 1, usedHelp) }
                    .buttonStyle(StudyPrimaryButtonStyle()).accessibilityIdentifier("study.continue")
            } else {
                ChoiceAnswers(choices: exercise.choices) { index in
                    choice = index
                    onSelection(index == exercise.answerIndex && !usedHelp ? 3 : 1, usedHelp)
                }
            }
        }
        .sheet(item: $selected) { item in NavigationView { ItemDetailView(item: item) }.navigationViewStyle(.stack) }
        .onAppear { recordAnnotationHelp(showAnnotations) }
        .onChange(of: showAnnotations) { recordAnnotationHelp($0) }
    }
    private func recordAnnotationHelp(_ visible: Bool) {
        if visible && ReadingAnnotations.hasReadings(in: sentence.segments) && choice == nil {
            onAssistance(); assisted = true
        }
    }
    private func lookup(_ id: String) {
        if choice == nil { onAssistance(); assisted = true }
        selected = model.pack.item(id)
    }
}

private struct ReadingCard: View, Equatable {
    @EnvironmentObject private var model: AppModel
    let reading: ReadingPassage
    let entryID: UUID
    // SessionView captures a per-question value and guards writes from old switches.
    let annotations: Binding<Bool>
    private var showAnnotations: Bool { annotations.wrappedValue }
    let previouslyAssisted: Bool
    @State private var assisted = false
    @State private var selected: KnowledgeItem?
    @State private var choice: Int?
    // The enclosing session observes every timer tick. Only actual changes to
    // this question should update its controls. Local state and AppModel
    // observations remain active inside the card.
    static func == (lhs: ReadingCard, rhs: ReadingCard) -> Bool {
        lhs.entryID == rhs.entryID && lhs.reading.id == rhs.reading.id &&
            lhs.previouslyAssisted == rhs.previouslyAssisted && lhs.showAnnotations == rhs.showAnnotations
    }

    private func recordHelp() {
        model.perform { try model.markAssisted(entryID: entryID) }
        assisted = true
    }

    private var usedHelp: Bool { assisted || previouslyAssisted }
    private var hasAnnotations: Bool {
        reading.sentenceIDs.compactMap { model.pack.sentence($0) }.contains {
            ReadingAnnotations.hasReadings(in: $0.segments)
        }
    }
    private var index: Int { model.checkpoint?.questionIndex ?? 0 }
    private var question: ReadingQuestion { reading.allQuestions[min(index, reading.allQuestions.count - 1)] }

    @Environment(\.sizeCategory) private var sizeCategory

    var body: some View {
        // Read the answer before the nested layout closures. The passage, fixed
        // actions and wide column must all render the same selection.
        let selection = choice
        GeometryReader { geometry in
            let layout = StudyWindowLayout(size: geometry.size, accessibilityText: sizeCategory.isAccessibilityCategory)
            HStack(alignment: .top, spacing: 0) {
                passage(layout, showAnnotations: showAnnotations, choice: selection)
                    .safeAreaInset(edge: .bottom, spacing: 0) {
                        if layout.answerWidth == nil {
                            stackedActions(limit: layout.stackedAnswerLimit, answered: selection != nil)
                        }
                    }
                if let width = layout.answerWidth {
                    Divider()
                    questionColumn(choice: selection).frame(width: width)
                }
            }
            .frame(maxWidth: layout.answerWidth == nil ? StudyWindowLayout.readingWidth : StudyWindowLayout.spreadWidth)
            .frame(maxWidth: .infinity)
        }
        .sheet(item: $selected) { item in NavigationView { ItemDetailView(item: item) }.navigationViewStyle(.stack) }
        .onAppear { recordAnnotationHelp(showAnnotations) }
        .onChange(of: showAnnotations) { recordAnnotationHelp($0) }
        .onDisappear { model.speech.stop() }
    }

    private func passageHeader(_ readiness: ReadingReadiness) -> some View {
        VStack(spacing: 0) {
            HStack {
                Text(reading.title).font(.headline)
                Spacer()
                LookupMenu(sentenceIDs: reading.sentenceIDs) { lookup($0) }
            }.padding(.horizontal, 18).padding(.bottom, 8)
            HStack {
                if hasAnnotations { ReadingAnnotationControl(isOn: annotations, identifier: "study.readingFurigana") }
                Spacer()
            }.frame(minHeight: 44).padding(.horizontal, 18).padding(.bottom, 4)
            Text("实词覆盖 \(readiness.percentage)% · 待学 \(readiness.unfamiliarWords.count) 词")
                .font(.caption).foregroundColor(.secondary)
                .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 18).padding(.bottom, 4)
                .accessibilityIdentifier("study.readingCoverage")
            if readiness.inferredOccurrences > 0 {
                Text("含 \(readiness.inferredOccurrences) 处经规则验证可推导的表达")
                    .font(.caption).foregroundColor(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 18).padding(.bottom, 4)
            }
        }
    }

    private func passage(_ layout: StudyWindowLayout, showAnnotations: Bool, choice: Int?) -> some View {
        let readiness = ReadingReadiness.assess(reading, pack: model.pack, knowledge: model.readingKnowledge)
        return VStack(spacing: 0) {
            if !layout.scrollHeader { passageHeader(readiness) }
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 12) {
                        if layout.scrollHeader { passageHeader(readiness) }
                        HStack {
                            SpeechControls(speech: model.speech, title: "朗读全文", sourceID: "reading:" + reading.id,
                                identifier: "study.readingAudio", onPlay: {
                                    if choice == nil { recordHelp() }
                                }) { try SpeechText.reading(reading, pack: model.pack) }
                            if usedHelp { AssistanceLabel() }
                        }
                        if !readiness.missingRuleIDs.isEmpty {
                            Text("需复测规则或特殊读法：" + readiness.missingRuleIDs.compactMap { id in
                                model.pack.learningRules?.first { $0.id == id }?.title
                            }.joined(separator: "、"))
                                .font(.caption).foregroundColor(.secondary)
                        }
                        ForEach(reading.sentenceIDs.compactMap { model.pack.sentence($0) }) { sentence in
                            RubyText(segments: sentence.segments, showReading: showAnnotations) { lookup($0) }
                                .accessibilityIdentifier("study.readingSentence.\(sentence.id)")
                                .background(choice != nil && reading.questions != nil && question.evidenceSentenceIDs.contains(sentence.id)
                                    ? Color.accentColor.opacity(0.08) : Color.clear)
                        }
                        if layout.answerWidth == nil, let choice = choice {
                            feedback(choice).padding(.top, 8).id("reading.feedback")
                        }
                    }
                    .padding(.horizontal, 18).padding(.vertical, 8)
                }.frame(maxWidth: .infinity, maxHeight: .infinity)
                    .accessibilityIdentifier("study.readingScroll")
                    .onChange(of: layout.answerWidth == nil ? choice : nil) { answer in
                        guard answer != nil else { return }
                        // Wait for the feedback target and the smaller Continue
                        // inset to be laid out before positioning the passage.
                        DispatchQueue.main.async {
                            proxy.scrollTo("reading.feedback", anchor: .top)
                        }
                    }
            }
        }
    }

    private func questionColumn(choice: Int?) -> some View {
        VStack(spacing: 0) {
            ScrollView {
                Group {
                    if let choice = choice { feedback(choice) }
                    else { answerChoices }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(20)
            }
            .accessibilityIdentifier("study.questionScroll")
            if choice != nil {
                continueButton.padding(18)
            }
        }
    }

    private var prompt: some View {
        VStack(alignment: .leading, spacing: 12) {
            if reading.allQuestions.count > 1 {
                Text("理解 \(index + 1) / \(reading.allQuestions.count)").font(.caption).foregroundColor(.secondary)
            }
            Text(question.prompt).font(.headline).fixedSize(horizontal: false, vertical: true)
        }
    }

    private func feedback(_ selected: Int) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            prompt
            AnswerFeedback(correct: selected == question.answerIndex,
                           answer: question.choices[question.answerIndex], explanation: question.explanation)
        }
    }

    private var continueButton: some View {
        Button("继续") { model.perform { try model.advanceReadingQuestion(entryID: entryID, questionID: question.id) } }
            .buttonStyle(StudyPrimaryButtonStyle()).accessibilityIdentifier("study.continue")
    }

    private var answerChoices: some View {
        VStack(alignment: .leading, spacing: 12) {
            prompt
            ChoiceAnswers(choices: question.choices) { selection in
                model.perform { try model.recordReadingSelection(entryID: entryID, questionID: question.id, selection: selection, assisted: usedHelp) }
                if model.errorMessage == nil { choice = selection }
            }
        }.fixedSize(horizontal: false, vertical: true)
    }

    private func stackedActions(limit: CGFloat?, answered: Bool) -> some View {
        VStack(spacing: 0) {
            Divider().opacity(0.55)
            if answered {
                continueButton.padding(.horizontal, 18).padding(.vertical, 12)
            } else if let limit = limit {
                ScrollView { answerChoices.padding(.horizontal, 18).padding(.vertical, 12) }
                    .frame(height: limit)
                    .accessibilityIdentifier("study.questionScroll")
            } else {
                answerChoices.padding(.horizontal, 18).padding(.vertical, 12)
            }
        }.background(Color(UIColor.systemBackground))
    }

    private func recordAnnotationHelp(_ visible: Bool) {
        // Reading the annotated passage during feedback can help later questions.
        // Preserve that help without rewriting an answer already submitted.
        if visible && hasAnnotations { recordHelp() }
    }
    private func lookup(_ id: String) {
        if choice == nil { recordHelp() }
        selected = model.pack.item(id)
    }
}

private struct LookupMenu: View {
    @EnvironmentObject private var model: AppModel
    let sentenceIDs: [String]
    let onLookup: (String) -> Void
    private var ids: [String] {
        Array(Set(sentenceIDs.compactMap { model.pack.sentence($0) }.flatMap { $0.segments.compactMap(\.itemID) })).sorted()
    }
    var body: some View {
        Menu {
            ForEach(ids, id: \.self) { id in
                if let item = model.pack.item(id) { Button(item.text) { onLookup(id) } }
            }
        } label: { Label("词语", systemImage: "text.book.closed") }
            .buttonStyle(StudyQuietButtonStyle()).accessibilityLabel("查看词语")
    }
}

struct ChoiceAnswers: View {
    let choices: [String]
    let onSelect: (Int) -> Void
    var body: some View {
        VStack(spacing: 8) {
            ForEach(choices.indices, id: \.self) { index in
                Button { onSelect(index) } label: {
                    HStack(spacing: 12) {
                        Text(String(UnicodeScalar(65 + index)!)).font(.caption.weight(.medium))
                            .foregroundColor(.secondary).frame(width: 23, height: 23)
                            .background(Color(UIColor.systemBackground)).clipShape(Circle())
                        Text(choices[index]).font(.subheadline.weight(.medium)).multilineTextAlignment(.leading)
                            .fixedSize(horizontal: false, vertical: true)
                        Spacer(minLength: 0)
                    }.padding(.horizontal, 12).padding(.vertical, 11).frame(maxWidth: .infinity, minHeight: 46, alignment: .leading)
                        .background(Color(UIColor.secondarySystemBackground))
                        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                }.buttonStyle(StudyPressFeedbackStyle()).accessibilityIdentifier("study.choice.\(index)")
            }
        }
        // Text inside a button can retain its height while the surrounding stack is
        // compressed. Preserve the complete stack so adjacent answer labels cannot overlap.
        .fixedSize(horizontal: false, vertical: true)
    }
}

struct AnswerFeedback: View {
    let correct: Bool
    let answer: String
    let explanation: String
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Label(correct ? "理解正确" : "一起看一下", systemImage: correct ? "checkmark.circle.fill" : "arrow.counterclockwise")
                .font(.subheadline.weight(.semibold)).foregroundColor(.accentColor)
            if !correct { Text("正确答案：\(answer)").font(.subheadline.weight(.medium)) }
            Text(explanation).font(.callout).foregroundColor(.secondary).fixedSize(horizontal: false, vertical: true)
                .accessibilityIdentifier("study.feedbackExplanation")
        }.frame(maxWidth: .infinity, alignment: .leading)
    }
}
