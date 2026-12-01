import SwiftUI
import LearningCore

struct AssistanceLabel: View {
    var body: some View {
        Text("辅助学习").font(.caption).foregroundColor(.secondary)
    }
}

struct KatakanaReadingControl: View {
    @Binding var isOn: Bool
    var identifier = "study.katakanaFurigana"
    var onEnable: () -> Void = {}

    var body: some View {
        HStack(spacing: 6) {
            Text("片假名注音").font(.caption).foregroundColor(.secondary).accessibilityHidden(true)
            Toggle("片假名注音", isOn: $isOn)
                .labelsHidden().tint(.accentColor).fixedSize().frame(minHeight: 44)
                .accessibilityIdentifier(identifier)
                .onChange(of: isOn) { if $0 { onEnable() } }
        }.fixedSize(horizontal: true, vertical: false)
    }
}

@MainActor struct SpeechControls: View {
    @ObservedObject var speech: SpeechService
    let title: String
    let sourceID: String
    let identifier: String
    var compact = false
    var onPlay: () -> Void = {}
    let text: () throws -> String
    @AppStorage("voiceID") private var voiceID = ""
    @State private var failure: String?

    var body: some View {
        HStack(spacing: 8) {
            if compact {
                Button { play(slow: false) } label: { Image(systemName: "speaker.wave.2") }
                    .buttonStyle(StudyIconButtonStyle()).accessibilityLabel(title)
                    .accessibilityIdentifier(identifier + ".play")
                Menu {
                    Button("慢速" + title) { play(slow: true) }
                    Button("停止朗读") { speech.stop() }.disabled(!speech.isSpeaking)
                } label: { Image(systemName: "ellipsis") }
                    .buttonStyle(StudyIconButtonStyle()).accessibilityLabel("朗读选项")
                    .accessibilityIdentifier(identifier + ".options")
            } else {
                Button { play(slow: false) } label: { Label(title, systemImage: "speaker.wave.2") }
                    .buttonStyle(StudyQuietButtonStyle()).accessibilityIdentifier(identifier + ".play")
                Button { play(slow: true) } label: { Image(systemName: "tortoise") }
                    .buttonStyle(StudyIconButtonStyle()).accessibilityLabel("慢速" + title)
                    .accessibilityIdentifier(identifier + ".slow")
                Button { speech.stop() } label: { Image(systemName: "stop.fill") }
                    .buttonStyle(StudyIconButtonStyle()).accessibilityLabel("停止朗读")
                    .accessibilityIdentifier(identifier + ".stop").disabled(!speech.isSpeaking)
                    .opacity(speech.isSpeaking ? 1 : 0.4)
            }
        }
        .alert("暂时无法朗读", isPresented: Binding(get: { failure != nil }, set: { if !$0 { failure = nil } })) {
            Button("好", role: .cancel) { failure = nil }
        } message: { Text(failure ?? "") }
    }

    private func play(slow: Bool) {
        do {
            let body = try text()
            guard !body.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
            try speech.speak(body, slow: slow, voiceID: voiceID, sourceID: sourceID)
            onPlay()
        } catch { failure = error.localizedDescription }
    }
}
