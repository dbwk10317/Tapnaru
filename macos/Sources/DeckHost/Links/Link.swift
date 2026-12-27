import DeckCore
import Dispatch
import Foundation

/// 앱 안의 모듈이나 앱의 스크립트 통로와 이어진 줄. 따로 적지 않은 것은 판단하는 줄에서만 부른다.
package protocol Link: AnyObject {
    /// 앱의 팩 이름
    var pack: String { get }
    /// 창에 보일 상태
    var card: LinkCard { get }
    /// 켜져 있는 앱 가운데 하나라도 이어져 있다.
    var up: Bool { get }
    var jobs: [Job] { get }
    /// 앱의 키 설정에서 읽은 것. 동작 → 단축키. 지웠으면 nil
    var keys: [String: String?] { get }

    func begin(_ ears: Ears)
    func end()
    /// 이 프로세스의 앱과 이어진 상태와 그 앱의 모드. on(이어져 있다), lost(방금 끊겨서 다시 이어지기를 기다린다), none.
    /// lost인 동안에는 모드에 기대는 동작이 잠긴다. 곧 이어지지 않으면 none이 되어 단축키로 보낸다.
    func of(_ process: Int32) -> (state: String, mode: String?)
    /// 앱 안에서 바로 실행한다. 결과는 한 번 알린다. state가 key면 앱이 지금은 단축키로 받겠다고 한 것이다.
    func run(_ process: Int32, _ action: String, _ done: @escaping (Done) -> Void)
    /// 한 차례의 일이 끝날 때마다 부른다. 태블릿이 붙어 있는가, 지금 앞에 있는 창은 무엇인가
    func watch(_ connected: Bool, _ ahead: Ahead?)
    /// 깔린 앱이 달라졌을 수 있다. 뒤에서 살피고 곧바로 돌아온다.
    func look()
    /// 사용자가 카드의 단추(LinkCard.action)를 눌렀다. 뒤에서 하고 곧바로 돌아온다.
    func act(_ action: String)
}

/// 다른 앱을 쓰는 동안에도 부릴 수 있는 앱과 이어진 줄. 모두 판단하는 줄에서만 부른다.
package protocol LiveLink: Link {
    /// 지금 태블릿에 보일 모습
    var now: Live { get }
    /// 팩 안의 동작 하나. args.on은 바라는 상태다. 결과는 한 번 알린다. 부르는 동안에 알릴 수도 있다.
    func press(_ name: String, _ args: ToHost.Args, _ done: @escaping (Done) -> Void)
    /// 고를 것(장면) 하나의 지금 모습. base64 JPEG를 한 번 알린다. 찍을 수 없으면 nil
    func shot(_ item: String, _ done: @escaping (String?) -> Void)
}

/// 지금 앞에 있는 창. key는 창마다 다르고, app은 앱의 이름표(번들 ID)다. frame은 부를 때마다 창의 자리를 새로 잰다.
package struct Ahead {
    package let process: Int32, app: String, key: AnyHashable, frame: () -> Frame?
    package init(process: Int32, app: String, key: AnyHashable, frame: @escaping () -> Frame?) { self.process = process; self.app = app; self.key = key; self.frame = frame }
}
/// 앞에 있는 창이 앱의 어느 창인지 가리키는 값. 왼쪽과 크기가 같은 창이 여럿이면 위에서 몇 번째인지로 가린다.
/// child는 다른 창에 딸린 창인가(모르면 nil), nth는 왼쪽과 크기가 같은 same개 가운데 위에서 몇 번째(0부터). 똑같은 자리에 겹쳐 있어 가릴 수 없으면 nil
package struct Frame: Equatable {
    package let x: Int, width: Int, height: Int, child: Bool?, nth: Int?, same: Int
    package init(x: Int, width: Int, height: Int, child: Bool?, nth: Int?, same: Int) { self.x = x; self.width = width; self.height = height; self.child = child; self.nth = nth; self.same = same }
}

/// 연동이 달라진 것을 알리는 곳. 판단하는 줄에서 부른다.
package struct Ears {
    package let loop: Loop
    /// 이어지거나 끊겼다. 모드가 바뀌었다.
    package let linked: () -> Void
    /// 앱이 하는 일이 달라졌다.
    package let jobs: () -> Void
    /// 앱의 키 설정이 달라졌다.
    package let keys: () -> Void
    /// 창에 보일 상태가 달라졌다.
    package let card: () -> Void
    /// 떨어져서 조종하는 앱의 모습(LiveLink.now)이 달라졌다.
    package let live: (Live) -> Void
    package init(loop: Loop, linked: @escaping () -> Void = {}, jobs: @escaping () -> Void = {}, keys: @escaping () -> Void = {}, card: @escaping () -> Void = {}, live: @escaping (Live) -> Void = { _ in }) {
        self.loop = loop; self.linked = linked; self.jobs = jobs; self.keys = keys; self.card = card; self.live = live
    }
    /// 나중에 한다. 1 ms 미만의 끝수가 있으므로, 깨었을 때 시계(Uptime)로는 적어도 ms가 지나 있게 한다.
    package func after(_ ms: Int64, _ work: @escaping () -> Void) { loop.after(Int(ms) + 1, work) }
}

/// 창에 보일 연동의 상태(contract/host-ui.ts의 AppLink)
package struct LinkCard: Equatable {
    package var id: String, name: String
    /// not_found, not_installed, installed, connected, outdated, failed, off
    package let state: String
    package let version: String?, appVersion: String?
    /// 지금 하고 있는 일이나 사용자가 직접 해야 하는 일
    package let steps: Text?
    /// 지금 누를 수 있는 단추. install, update, remove, enable, disable, cancel. 없으면 nil
    package let action: String?
    package init(_ id: String, _ name: String, _ state: String, version: String? = nil, appVersion: String? = nil, steps: Text? = nil, action: String? = nil) {
        self.id = id; self.name = name; self.state = state; self.version = version; self.appVersion = appVersion; self.steps = steps; self.action = action
    }
    /// 태블릿에 알릴 말(contract/protocol.ts의 Apps). 사용자가 이 컴퓨터에서 할 일이 남아 있으면 저절로 이어지지 않는다.
    package func told(_ up: Bool) -> String? {
        if up { return "on" }
        return switch state { case "not_found": nil; case "not_installed": "setup"; case "installed", "outdated", "connected": steps == nil ? "wait" : "off"; default: "off" }
    }
}

/// 절전 시간까지 흐르는 단조 시계(ms)
package enum Uptime {
    package static func now() -> Int64 {
#if canImport(Darwin)
        Int64(clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW) / 1_000_000)
#else
        Int64(DispatchTime.now().uptimeNanoseconds / 1_000_000)
#endif
    }
}

/// 앱의 판. 5.3.1처럼 점으로 나눈 수
package struct Version: Comparable, CustomStringConvertible {
    package let parts: [Int]
    /// 수가 아닌 것이 섞여 있으면 nil
    package init?(_ text: String) {
        let all = text.split(separator: ".", omittingEmptySubsequences: false).map { Int($0) }
        guard (1...4).contains(all.count), all.allSatisfy({ $0.map { (0...999_999).contains($0) } ?? false }) else { return nil }
        parts = all.map { $0! }
    }
    package var description: String { parts.map(String.init).joined(separator: ".") }
    private func at(_ i: Int) -> Int { i < parts.count ? parts[i] : 0 }
    package static func == (a: Version, b: Version) -> Bool { !(a < b) && !(b < a) }
    package static func < (a: Version, b: Version) -> Bool { for i in 0..<4 where a.at(i) != b.at(i) { return a.at(i) < b.at(i) }; return false }
}
