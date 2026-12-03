import Foundation

public struct InstalledBuild: Equatable {
    public let version: String
    public let number: String
    public let revision: String?
    public init(info: [String: Any]) {
        version = info["CFBundleShortVersionString"] as? String ?? "未知版本"
        number = info["CFBundleVersion"] as? String ?? "未知构建"
        let candidate = info["JPLearnBuildCommit"] as? String ?? ""
        revision = candidate.range(of: "^[a-f0-9]{40}$", options: .regularExpression) != nil ? candidate : nil
    }
    public var displayName: String { version + "（" + number + "）" }
    public var shortRevision: String? { revision.map { String($0.prefix(8)) } }
}
