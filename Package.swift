// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "TokiGraph", platforms: [.macOS(.v14)],
    products: [
        .library(name: "TokiGraph", targets: ["TokiGraph"]),
        .executable(name: "tokigraph", targets: ["TokiGraphCLI"])
    ],
    targets: [
        .target(name: "TokiGraph"),
        .executableTarget(name: "TokiGraphCLI", dependencies: ["TokiGraph"]),
        .testTarget(name: "TokiGraphTests", dependencies: ["TokiGraph"])
    ]
)
