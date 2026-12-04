import Foundation

public enum ReadingAnnotations {
    // A separate key keeps the old, default-on lookup preference from enabling
    // annotations when an existing installation first receives this behavior.
    public static let preferenceKey = "showReadingAnnotations"

    public static func isEnabled(in defaults: UserDefaults) -> Bool {
        defaults.bool(forKey: preferenceKey)
    }

    public static func hasReadings(in segments: [RubySegment]) -> Bool {
        segments.contains { $0.reading?.isEmpty == false }
    }

    public static func isVisible(_ segment: RubySegment, showAnnotations: Bool = false) -> Bool {
        showAnnotations && segment.reading?.isEmpty == false
    }

    public static func wordSegments(_ item: KnowledgeItem) -> [RubySegment] {
        if isKatakana(item.text) {
            return [RubySegment(text: item.text, reading: item.reading, itemID: item.id)]
        }
        return WordReadingGuide.segments(text: item.text, reading: item.reading, itemID: item.id)
    }

    public static func isKatakana(_ text: String) -> Bool {
        func letter(_ value: UInt32) -> Bool {
            (0x30A1...0x30FA).contains(value) || (0x31F0...0x31FF).contains(value)
        }
        let source = text.unicodeScalars
        guard source.contains(where: { letter($0.value) || (0xFF66...0xFF9D).contains($0.value) }) else { return false }
        let hasHalfWidth = source.contains { (0xFF61...0xFF9F).contains($0.value) }
        let fullWidth = hasHalfWidth ? (text.applyingTransform(.fullwidthToHalfwidth, reverse: true) ?? text) : text
        let scalars = fullWidth.precomposedStringWithCanonicalMapping.unicodeScalars
        return scalars.contains { letter($0.value) } && scalars.allSatisfy {
            letter($0.value) || [0x30FB, 0x30FC, 0x30FD, 0x30FE].contains($0.value)
        }
    }

}
