// swift-tools-version: 5.9
import PackageDescription

// 맥 프로그램. 묶고 서명하고 설치하는 것은 build.sh가 한다. 언어의 규칙은 5판에 맞추었고, 컴파일러는 6.0 이상을 쓴다.
let package = Package(
    name: "deck",
    platforms: [.macOS(.v14)],
    targets: [
        // 판단. 태블릿의 요청을 받아들일지 정하고 화면에 보일 것을 만든다. 운영체제를 모른다.
        .target(name: "DeckCore"),
        // 파일, 소켓, 연동, 창 사이의 일. 맥의 기능은 Mac, Doorway, Shell 같은 약속으로만 만난다.
        .target(name: "DeckHost", dependencies: ["DeckCore"]),
        // 그 약속을 맥의 기능으로 채운다.
        .executableTarget(name: "Deck", dependencies: ["DeckCore", "DeckHost"]),
        // 앞의 둘을 시험한다. 다른 언어로 만든 것과 같은 자료(contract/vectors)를 쓴다.
        .executableTarget(name: "Trial", dependencies: ["DeckCore", "DeckHost"], path: "Tests/Trial"),
    ]
)
