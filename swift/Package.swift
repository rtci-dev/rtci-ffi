// swift-tools-version: 5.9
// Copyright 2026 Brainwires. MIT OR Apache-2.0.

import PackageDescription

let package = Package(
    name: "RtciFFI",
    platforms: [
        .macOS(.v13),
        .iOS(.v16),
    ],
    products: [
        .library(
            name: "RtciFFI",
            targets: ["RtciFFI"]
        ),
    ],
    targets: [
        .target(
            name: "RtciFFI",
            path: "Sources/RtciFFI"
        ),
        .executableTarget(
            name: "RtciFFISmoke",
            dependencies: ["RtciFFI"],
            path: "Sources/RtciFFISmoke"
        ),
        .testTarget(
            name: "RtciFFITests",
            dependencies: ["RtciFFI"],
            path: "Tests/RtciFFITests"
        ),
    ]
)
