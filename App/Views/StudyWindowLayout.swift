import Foundation

/// Use the available session size after navigation and the study timer.
/// A floating iPad window can be much narrower than the physical screen.
struct StudyWindowLayout {
    static let cardWidth: CGFloat = 680
    static let listWidth: CGFloat = 820
    static let readingWidth: CGFloat = 740
    static let spreadWidth: CGFloat = 1180

    let answerWidth: CGFloat?
    let stackedAnswerLimit: CGFloat?
    let scrollHeader: Bool

    init(size: CGSize, accessibilityText: Bool) {
        let width = min(size.width, Self.spreadWidth)
        if width >= 820 && size.height >= 400 && !accessibilityText {
            answerWidth = min(420, max(320, (width * 0.38).rounded()))
            stackedAnswerLimit = nil
            scrollHeader = size.height < 500
        } else {
            answerWidth = nil
            scrollHeader = size.height < 500 || accessibilityText
            // Keep the passage reachable in a short window or at very large text sizes.
            stackedAnswerLimit = scrollHeader ? max(0, floor(size.height * 0.54)) : nil
        }
    }
}
