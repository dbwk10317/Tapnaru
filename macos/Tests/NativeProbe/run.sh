#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
package=$(cd "$here/../.." && pwd -P)
swift build --product Trial --package-path "$package"
bin=$(swift build --product Trial --package-path "$package" --show-bin-path)
# Command Line Tools 6.4.4의 SwiftPM 객체를 재사용한다. 배포 앱 main.swift는 포함하지 않는다.
swiftc -swift-version 5 -package-name macos -I "$bin" \
  "$here/main.swift" "$package/Sources/Deck/Window.swift" "$package/Sources/Deck/Bridge.swift" \
  "$bin/DeckCore.o" "$bin/DeckHost.o" -o "$package/.build/NativeProbe"
"$package/.build/NativeProbe"
