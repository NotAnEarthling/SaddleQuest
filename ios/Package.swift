// swift-tools-version: 6.0
//
// SaddleQuest für iOS: eine kleine Hülle um https://saddlequest.de plus ein
// Home-Bildschirm-Widget (Figur + Quests). Gebaut ohne Mac mit xtool
// (https://github.com/xtool-org/xtool), siehe README.md.
//
// xtool erwartet App und Erweiterung als `.library`-Produkte; welches davon die
// App und welches das Widget ist, steht in xtool.yml.

import PackageDescription

let package = Package(
    name: "SaddleQuest",
    platforms: [.iOS(.v17)],
    products: [
        .library(name: "SaddleQuest", targets: ["SaddleQuest"]),
        .library(name: "SaddleQuestWidget", targets: ["SaddleQuestWidget"]),
    ],
    targets: [
        // Gemeinsamer Code: Login-Ablage im gemeinsamen Schlüsselbund + API-Abruf.
        .target(name: "SaddleQuestShared"),
        .target(name: "SaddleQuest", dependencies: ["SaddleQuestShared"]),
        .target(name: "SaddleQuestWidget", dependencies: ["SaddleQuestShared"]),
    ],
    // Swift-5-Modus: erspart die strikte Concurrency-Prüfung von Swift 6 für
    // diesen ersten Versuch (WebKit-/WidgetKit-Callbacks sind noch nicht überall
    // sauber annotiert).
    swiftLanguageModes: [.v5]
)
