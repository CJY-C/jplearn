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

    func makeUIView(context: Context) -> ReadingAnnotationSwitchHost {
        let host = ReadingAnnotationSwitchHost(frame: .zero)
        let control = host.control
        control.onTintColor = UIColor(named: "AccentColor") ?? .systemTeal
        control.accessibilityLabel = "显示假名注音"
        control.addTarget(context.coordinator, action: #selector(Coordinator.changed(_:)), for: .valueChanged)
        return host
    }

    func updateUIView(_ host: ReadingAnnotationSwitchHost, context: Context) {
        let control = host.control
        context.coordinator.isOn = $isOn
        if control.accessibilityIdentifier != identifier { control.accessibilityIdentifier = identifier }
        if control.isEnabled != context.environment.isEnabled {
            control.isEnabled = context.environment.isEnabled
        }
        // A study timer tick may redraw the card between touch-down and valueChanged.
        // UIKit owns the thumb until the gesture finishes.
        if !control.isTracking && control.isOn != isOn {
            control.setOn(isOn, animated: false)
        }
    }

    final class Coordinator: NSObject {
        var isOn: Binding<Bool>
        init(isOn: Binding<Bool>) { self.isOn = isOn }
        @MainActor @objc func changed(_ control: UISwitch) { isOn.wrappedValue = control.isOn }
    }
}

private final class ReadingAnnotationSwitchHost: UIView {
    let control = UISwitch()

    override init(frame: CGRect) {
        super.init(frame: frame)
        configure()
    }

    required init?(coder: NSCoder) {
        super.init(coder: coder)
        configure()
    }

    private func configure() {
        addSubview(control)
        isAccessibilityElement = false
        accessibilityElements = [control]
        setContentHuggingPriority(.required, for: .horizontal)
    }

    override var intrinsicContentSize: CGSize {
        CGSize(width: control.intrinsicContentSize.width, height: 44)
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        let size = control.intrinsicContentSize
        control.frame = CGRect(x: (bounds.width - size.width) / 2,
                               y: (bounds.height - size.height) / 2,
                               width: size.width, height: size.height)
        // UIKit derives this child control's accessibility frame from its
        // native view hierarchy, including the current scroll position.
        #if DEBUG
        if UUID(uuidString: ProcessInfo.processInfo.environment["JPLEARN_UI_TEST_SESSION"] ?? "") != nil {
            print("Annotation switch layout: \(control.accessibilityIdentifier ?? "unset") host=\(bounds) switch=\(control.frame) screen=\(control.accessibilityFrame)")
        }
        #endif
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
