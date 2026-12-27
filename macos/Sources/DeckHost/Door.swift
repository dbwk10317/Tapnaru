import DeckCore
import Dispatch
import Foundation

/// 문을 여닫는 일 가운데 맥이 하는 것. 부르는 것도 알리는 것도 판단하는 줄(loop)에서만 하고, 부른 자리에서 곧바로 알리지 않는다.
package protocol Doorway: AnyObject {
    /// 이 포트에서 듣는다. met은 새 연결이고, told에는 문이 어떻게 됐는지 알린다. 돌려준 것을 부르면 그만 듣고, 그 뒤에는 알리지 않는다.
    func listen(_ loop: Loop, _ port: Int, _ met: @escaping (Cable) -> Void, _ told: @escaping (Listening) -> Void) -> () -> Void
    /// 같은 네트워크에 알린다(mDNS). 앞에 알린 것은 거둔다. nil이면 거두기만 한다. 알리지 못해도 QR에 적힌 주소로는 들어올 수 있다.
    func announce(_ sign: Sign?)
}

/// 문의 상태. open은 듣기 시작했다, away는 네트워크가 없어 기다린다(이어지면 open이 온다), shut은 열지 못했거나 듣던 것이 멈췄다.
package enum Listening { case open, away, shut }

/// 같은 네트워크의 태블릿이 보는 것. 서비스의 이름은 이 컴퓨터의 이름표이고, 사람이 보는 이름은 글에 적는다.
package struct Sign: Equatable {
    package static let service = "_deckhost._tcp"
    package let id: String, name: String, port: Int
    package init(id: String, name: String, port: Int) { self.id = id; self.name = name; self.port = port }
    /// TXT 기록. 칸마다 길이 한 바이트와 글자가 이어진다.
    package var text: [UInt8] { ["v=1", "h=" + id, "n=" + HostWire.tidy(name, HostLimits.name), "o=macos"].flatMap { [UInt8($0.utf8.count)] + Array($0.utf8) } }
}

/// 태블릿이 들어오는 문. 정해 둔 포트 가운데 비어 있는 것에서 듣고, 태블릿이 찾을 수 있게 이름을 알린다. 이미 이어진 태블릿은 문을 다시 열어도 끊지 않는다.
/// 맥의 방화벽이 막는지는 알 방법이 없다. 따로 적지 않은 것은 어느 스레드에서나 부른다.
package final class Door {
    package struct Pace {
        /// 포트 하나가 열리기를 기다리는 시간
        package var patience = 2000
        /// 모두 막혀 있을 때, 듣던 것이 멈췄을 때 다시 해 보기까지
        package var full = 3000, fallen = 300
        package init() {}
    }
    private let loop: Loop, way: Doorway, lan: Lan, setup: Setup, pace: Pace, met: (Cable) -> Void, changed: () -> Void
    // 판단하는 줄만 만진다.
    private var used = 0, open = false, over = false, shut: (() -> Void)?, turn = 0, late: DispatchWorkItem?
    private let lock = NSLock(); private var busy = false

    /// 정해 둔 포트를 모두 다른 프로그램이 쓰고 있다.
    package var full: Bool { lock.lock(); defer { lock.unlock() }; return busy }

    /// met은 새 연결을 받는다. changed는 full이 달라졌을 때 판단하는 줄에서 부른다.
    package init(_ loop: Loop, _ way: Doorway, _ lan: Lan, _ setup: Setup, _ pace: Pace = Pace(), met: @escaping (Cable) -> Void, _ changed: @escaping () -> Void) {
        self.loop = loop; self.way = way; self.lan = lan; self.setup = setup; self.pace = pace; self.met = met; self.changed = changed
        loop.post { [weak self] in self?.look() }
    }
    /// 듣기를 그만두고 알린 것을 거둔다. 이미 이어진 줄은 그대로다.
    package func end() { loop.queue.sync { over = true; close(); way.announce(nil) } }
    /// 이름이 달라졌으면 다시 알린다.
    package func tell() { loop.post { [weak self] in self?.announce() } }

    private func announce() { if !over { let s = setup.now; way.announce(open ? Sign(id: s.id, name: s.name, port: used) : nil) } }
    private func close() { turn += 1; late?.cancel(); late = nil; open = false; let s = shut; shut = nil; s?() }
    private func full(_ on: Bool) { lock.lock(); let same = busy == on; busy = on; lock.unlock(); if !same { changed() } }

    /// 쓰던 포트를 먼저 연다. 태블릿이 기억하는 주소가 그대로 맞는다.
    private func look() { if !over { attempt((used > 0 ? [used] : []) + App.ports.filter { $0 != used }) } }
    private func attempt(_ ports: [Int]) {
        guard let port = ports.first else { full(true); loop.after(pace.full) { [weak self] in self?.look() }; return }
        close(); let mine = turn, next = { [weak self] in if let self, turn == mine { close(); attempt(Array(ports.dropFirst())) } }; var stood = false
        late = loop.after(pace.patience, next)
        shut = way.listen(loop, port, met) { [weak self] how in
            guard let self, turn == mine else { return }
            switch how {
            case .open: stood = true; late?.cancel(); late = nil; open = true; used = port; lan.opened(port); full(false); announce()
            // 포트 탓이 아니다. 다른 포트로 옮기면 태블릿이 기억하는 주소가 틀리게 된다. 열어 둔 채로 기다린다.
            case .away: stood = true; open = false; lan.opened(0, away: true); full(false); announce(); wait()
            case .shut: if stood { close(); lan.opened(0); announce(); loop.after(pace.fallen) { [weak self] in self?.look() } } else { next() }
            }
        }
    }
    /// 네트워크가 이어지면 문은 스스로 열린다. 이어졌는데도 그대로면 새로 연다.
    private func wait() { late?.cancel(); late = loop.after(pace.full) { [weak self] in if let self { if lan.home { look() } else { wait() } } } }
}
