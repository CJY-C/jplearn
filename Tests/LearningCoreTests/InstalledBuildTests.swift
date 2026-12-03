import XCTest
@testable import LearningCore

final class InstalledBuildTests: XCTestCase {
    func testInstalledVersionIncludesBuildNumberInsteadOfCourseVersion() {
        let release = InstalledBuild(info: ["CFBundleShortVersionString": "0.21.1", "CFBundleVersion": "34",
            "JPLearnBuildCommit": String(repeating: "a", count: 40)])
        XCTAssertEqual(release.displayName, "0.21.1（34）")
        XCTAssertEqual(release.shortRevision, "aaaaaaaa")
        XCTAssertNotEqual(release.displayName, "0.21.0")
    }
    func testMissingMetadataDoesNotPretendToBeTheNewestRelease() {
        let unknown = InstalledBuild(info: ["JPLearnBuildCommit": "$(GITHUB_SHA)"])
        XCTAssertEqual(unknown.displayName, "未知版本（未知构建）")
        XCTAssertNil(unknown.revision)
    }
}
