import SwiftUI
import UIKit
import LearningCore

struct AssistanceLabel: View {
    var body: some View {
        Text("辅助学习").font(.caption).foregroundColor(.secondary)
    }
}

struct ReadingAnnotationControl: View {
    @Binding var isOn: Bool
    var identifier = "study.furigana"

    var body: some View {
        HStack(spacing: 6) {
            Text("注音").font(.caption).foregroundColor(.secondary).accessibilityHidden(true)
            ReadingAnnotationSwitch(isOn: $isOn, identifier: identifier)
                .frame(width: 51, height: 44)
        }
        .fixedSize(horizontal: true, vertical: false)
        // Keep the native switch as a child instead of promoting it to the
        // accessibility element of a full-width List row.
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier(identifier + ".container")
    }
}

private struct ReadingAnnotationSwitch: UIViewRepresentable {
    @Binding var isOn: Bool
    let identifier: String

    func makeCoordinator() -> Coordinator { Coordinator(isOn: $isOn) }

    func makeUIView(context: Context) -> UISwitch {
        let control = UISwitch()
        control.onTintColor = UIColor(named: "AccentColor") ?? .systemTeal
        control.accessibilityLabel = "显示假名注音"
        control.addTarget(context.coordinator, action: #selector(Coordinator.changed(_:)), for: .valueChanged)
        return control
    }

    func updateUIView(_ control: UISwitch, context: Context) {
        context.coordinator.isOn = $isOn
        control.accessibilityIdentifier = identifier
        control.isEnabled = context.environment.isEnabled
        if control.isOn != isOn { control.setOn(isOn, animated: false) }
    }

    final class Coordinator: NSObject {
        var isOn: Binding<Bool>
        init(isOn: Binding<Bool>) { self.isOn = isOn }
        @MainActor @objc func changed(_ control: UISwitch) { isOn.wrappedValue = control.isOn }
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
