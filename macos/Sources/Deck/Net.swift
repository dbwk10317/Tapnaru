import DeckCore
import DeckHost
import dnssd
import Foundation
import Network
import SystemConfiguration

/// 네트워크의 줄 하나. 받는 것도 거는 것도 판단하는 줄(queue)에서 알린다.
final class Wire: Cable {
    private let line: NWConnection, queue: DispatchQueue
    private var asked: (([UInt8]?) -> Void)?, over = false

    init(_ line: NWConnection, _ queue: DispatchQueue) {
        self.line = line; self.queue = queue
        // 거는 줄은 상대가 없으면 실패하지 않고 길이 바뀌기를 기다린다. 기다리지 않고 끊긴 것으로 본다.
        line.stateUpdateHandler = { [weak self] s in switch s { case .failed, .cancelled, .waiting: self?.fall(); default: break } }
        line.start(queue: queue)
    }
    private func fall() { over = true; let got = asked; asked = nil; got?(nil) }

    func read(_ got: @escaping ([UInt8]?) -> Void) {
        if over { return queue.async { got(nil) } }
        asked = got
        line.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] data, _, last, error in
            guard let self, let got = asked else { return }
            asked = nil; if last || error != nil { over = true }
            if let data, !data.isEmpty { got(Array(data)) } else { over = true; got(nil) }
        }
    }
    func write(_ bytes: [UInt8], _ sent: @escaping (Bool) -> Void) { line.send(content: Data(bytes), completion: .contentProcessed { sent($0 == nil) }) }
    func finish() { line.send(content: nil, contentContext: .finalMessage, isComplete: true, completion: .contentProcessed { _ in }) }
    func cut() { over = true; asked = nil; line.stateUpdateHandler = nil; line.forceCancel() }
    var here: String? {
        guard case let .hostPort(host, _)? = line.currentPath?.localEndpoint, case let .ipv4(a) = host else { return nil }
        return a.rawValue.map { "\($0)" }.joined(separator: ".")
    }

    /// 지켜보는 주소나 이 컴퓨터의 OBS로 거는 줄. 집 안 장비는 스스로 만든 인증서를 쓰는 일이 많으므로 인증서는 보지 않는다.
    static func dial(_ loop: Loop, _ host: String, _ port: Int, _ secret: Bool) -> Cable {
        let tcp = NWProtocolTCP.Options(), tls = secret ? NWProtocolTLS.Options() : nil; tcp.connectionTimeout = 10; tcp.noDelay = true
        if let tls { sec_protocol_options_set_verify_block(tls.securityProtocolOptions, { _, _, ok in ok(true) }, loop.queue) }
        return Wire(NWConnection(host: NWEndpoint.Host(host), port: at(port), using: NWParameters(tls: tls, tcp: tcp)), loop.queue)
    }
    static func at(_ port: Int) -> NWEndpoint.Port { UInt16(exactly: port).flatMap(NWEndpoint.Port.init(rawValue:)) ?? .any }
}

/// 태블릿이 들어오는 문. 이 컴퓨터의 인증서로 암호를 맞추고, 같은 네트워크에 이름을 알린다.
final class Way: Doorway {
    /// 이름을 알리지 못했을 때 다시 해 보기까지(ms). 로컬 네트워크를 허용하지 않았으면 허용할 때까지 되풀이한다.
    private static let again = 15_000

    private let identity: sec_identity_t
    // 판단하는 줄만 만진다.
    private var queue = DispatchQueue.main, herald: Herald?, sign: Sign?, late: DispatchWorkItem?

    init(_ identity: sec_identity_t) { self.identity = identity }

    func listen(_ loop: Loop, _ port: Int, _ met: @escaping (Cable) -> Void, _ told: @escaping (Listening) -> Void) -> () -> Void {
        queue = loop.queue                                                                       // 이름도 이 줄에서 알린다. 문을 연 뒤에만 알리므로 여기서 받아 둔다.
        if Way.taken(port) { loop.after(0) { told(.shut) }; return {} }
        return Way.open(loop, secret, Wire.at(port), met, away: { told(.away) }) { told($0 == nil ? .shut : .open) }
    }
    /// 이 포트에서 이미 듣고 있는 것이 있는가. 같은 포트를 함께 쓰게 해 두므로(secret), 그것도 그렇게 해 두었으면 맥은 둘 다 열어 주고 태블릿은 엉뚱한 곳에 이어진다.
    /// 이 컴퓨터 안에서는 곧바로 답이 온다. 답이 없으면 듣기만 하고 받지 못하는 것이 있는 것이다.
    private static func taken(_ port: Int) -> Bool {
        let line = socket(AF_INET, SOCK_STREAM, 0); guard line >= 0 else { return false }
        defer { close(line) }
        var at = sockaddr_in(), why: Int32 = 0, size = socklen_t(MemoryLayout<Int32>.size), wait = pollfd(fd: line, events: Int16(POLLOUT), revents: 0)
        at.sin_family = sa_family_t(AF_INET); at.sin_port = in_port_t(truncatingIfNeeded: port).bigEndian; at.sin_addr.s_addr = inet_addr("127.0.0.1")
        guard fcntl(line, F_SETFL, O_NONBLOCK) == 0 else { return false }
        if withUnsafePointer(to: &at, { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(line, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }) == 0 { return true }
        guard errno == EINPROGRESS else { return false }
        if poll(&wait, 1, 200) == 0 { return true }
        return getsockopt(line, SOL_SOCKET, SO_ERROR, &why, &size) == 0 && why == 0
    }
    /// 이 컴퓨터의 신원으로 암호를 맞추는 문의 조건
    var secret: NWParameters {
        let tls = NWProtocolTLS.Options(), tcp = NWProtocolTCP.Options(); tcp.noDelay = true
        sec_protocol_options_set_local_identity(tls.securityProtocolOptions, identity)
        sec_protocol_options_set_min_tls_protocol_version(tls.securityProtocolOptions, .TLSv12)
        let p = NWParameters(tls: tls, tcp: tcp)
        // 다시 켰을 때 앞서 이어져 있던 줄의 흔적이 남아 있어도 같은 포트를 연다.
        p.allowLocalEndpointReuse = true; p.serviceClass = .responsiveData
        (p.defaultProtocolStack.internetProtocol as? NWProtocolIP.Options)?.version = .v4
        return p
    }
    /// told에는 듣기 시작한 포트를 알린다. 열지 못했거나 멈췄으면 nil. away는 네트워크가 없어 기다릴 때 부르고, 이어지면 told가 온다. 돌려준 것을 부르면 그만 듣고, 그 뒤에는 알리지 않는다.
    static func open(_ loop: Loop, _ p: NWParameters, _ port: NWEndpoint.Port?, _ met: @escaping (Cable) -> Void, away: @escaping () -> Void = {}, _ told: @escaping (Int?) -> Void) -> () -> Void {
        guard let l = try? port.map({ try NWListener(using: p, on: $0) }) ?? NWListener(using: p) else { loop.after(0) { told(nil) }; return {} }
        final class Shut { var done = false }; let shut = Shut()
        l.stateUpdateHandler = { [weak l] s in
            if shut.done { return }
            loop.now {
                switch s {
                case .ready: told((l?.port ?? port).flatMap { $0.rawValue == 0 ? nil : Int($0.rawValue) })
                case .failed: told(nil)
                // 포트 번호를 알아도 아직 듣지 못한다. 듣는다고 하면 태블릿에 닿지 않는 주소를 알려 주게 된다.
                case let .waiting(e): if case .posix(.EADDRINUSE) = e { told(nil) } else { away() }
                default: break
                }
            }
        }
        l.newConnectionHandler = { c in if shut.done { c.cancel() } else { loop.now { met(Wire(c, loop.queue)) } } }
        l.start(queue: loop.queue)
        return { shut.done = true; l.cancel() }
    }

    // ── 이름을 알린다 ──

    func announce(_ sign: Sign?) {
        late?.cancel(); late = nil; herald?.end(); herald = nil; self.sign = sign
        guard let sign else { return }
        herald = Herald(sign.id, Sign.service, sign.port, sign.text, queue) { [weak self] error in if error != kDNSServiceErr_NoError { self?.retry() } }
    }
    private func retry() {
        late?.cancel(); let w = DispatchWorkItem { [weak self] in if let self { announce(sign) } }
        late = w; queue.asyncAfter(deadline: .now() + .milliseconds(Way.again), execute: w)
    }

    // ── 앱 안의 모듈이 붙는 통로 ──

    /// 이 컴퓨터 안에서만 열린다. 포트는 맥이 고른다. 멈추면 다시 연다.
    static func inside(_ loop: Loop, _ met: @escaping (Cable) -> Void, _ opened: @escaping (Int) -> Void) {
        let tcp = NWProtocolTCP.Options(); tcp.noDelay = true
        let p = NWParameters(tls: nil, tcp: tcp); p.requiredLocalEndpoint = .hostPort(host: .ipv4(.loopback), port: .any)
        var shut: (() -> Void)?
        shut = open(loop, p, nil, met) { port in
            if let port { return opened(port) }
            shut?(); shut = nil; loop.after(3000) { inside(loop, met, opened) }
        }
    }
}

/// 같은 네트워크에 알리는 이름 하나(mDNS). 만들고 끝내는 것도 알리는 것도 queue에서 한다.
final class Herald {
    private var service: DNSServiceRef?
    private let heard: (DNSServiceErrorType) -> Void

    /// heard에는 알렸으면 0, 알리지 못했으면 까닭을 준다. 부른 자리에서 곧바로 부르지 않는다. 뒤늦게 다시 올 수도 있다.
    init(_ name: String, _ type: String, _ port: Int, _ text: [UInt8], _ queue: DispatchQueue, _ heard: @escaping (DNSServiceErrorType) -> Void) {
        self.heard = heard
        // 이름이 겹치면 맥이 뒤에 수를 붙인다. 그러면 태블릿이 알아보지 못하므로 붙이지 못하게 한다.
        var ok = DNSServiceRegister(&service, DNSServiceFlags(kDNSServiceFlagsNoAutoRename), 0, name, type, nil, nil, UInt16(truncatingIfNeeded: port).bigEndian, UInt16(text.count), text, { _, _, error, _, _, _, me in
            Unmanaged<Herald>.fromOpaque(me!).takeUnretainedValue().heard(error)
        }, Unmanaged.passUnretained(self).toOpaque())
        if ok == kDNSServiceErr_NoError, let service { ok = DNSServiceSetDispatchQueue(service, queue) }
        if case let why = ok, why != kDNSServiceErr_NoError { queue.async { heard(why) } }
    }
    func end() { if let s = service { service = nil; DNSServiceRefDeallocate(s) } }
}

/// 이 컴퓨터의 네트워크 장치와 주소. 맥의 네트워크 설정이 적어 둔 것을 읽고, 달라지면 알린다.
final class Cards {
    private static let record = "State:/Network/Service/[^/]+/IPv4"
    private let queue = DispatchQueue(label: "네트워크", qos: .utility)
    private var store: SCDynamicStore?, told: ([Lan.Card]) -> Void = { _ in }

    /// 한 번 부른다. told는 뒤에서 부른다.
    func begin(_ told: @escaping ([Lan.Card]) -> Void) {
        self.told = told
        var me = SCDynamicStoreContext(); me.info = Unmanaged.passUnretained(self).toOpaque()
        store = SCDynamicStoreCreate(nil, cf("Deck"), { _, _, me in Unmanaged<Cards>.fromOpaque(me!).takeUnretainedValue().read() }, &me)
        if let store { SCDynamicStoreSetNotificationKeys(store, nil, cf([Cards.record])); SCDynamicStoreSetDispatchQueue(store, queue) }
        look()
    }
    /// 돌아온 뒤에는 알리지 않는다. 맥의 알림은 이 물건을 붙잡지 않으므로 없어지기 전에 끊어야 한다.
    func end() { queue.sync { if let store { SCDynamicStoreSetDispatchQueue(store, nil) }; store = nil; told = { _ in } } }
    /// 다시 읽는다. 알림이 빠졌을 때를 위해 깨어났을 때와 가끔 부른다.
    func look() { queue.async { [weak self] in self?.read() } }
    private func read() {
        let kinds = adapters()
        told(services(store, Cards.record).map { s in
            let kind = (s["InterfaceName"] as? String).flatMap { kinds[$0] }
            return Lan.Card(real: kind == "Ethernet" || kind == "IEEE80211", way: s["Router"] is String, at: s["Addresses"] as? [String] ?? [])
        })
    }
}
