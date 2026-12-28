import DeckCore
import Dispatch
import Foundation

/// 사용자가 지켜보기로 한 폴더와 주소. 태블릿이 붙어 있는 동안에만 가끔 살핀다. 멈춘 공유 폴더에 물으면 오래 돌아오지 않으므로 하나씩 따로 묻고,
/// 돌아올 때까지 그 폴더에는 다시 묻지 않는다. 태블릿에는 이름과 상태만 간다. 모두 판단하는 줄에서만 부른다.
package final class Outposts {
    /// 폴더가 있는가, 그 디스크를 몇 % 썼는가. 오래 걸릴 수 있어 전용 스레드에서 부른다.
    package typealias Peek = (String) -> (there: Bool, used: Int?)
    /// 그 주소로 줄을 잇는다. 이어지기 전에 적은 것은 이어진 뒤에 나간다. 잇지 못하면 읽을 때 끊긴다. 집 안 장비는 스스로 만든 인증서를 쓰는 일이 많으므로 인증서는 보지 않는다.
    package typealias Dial = (_ loop: Loop, _ host: String, _ port: Int, _ secret: Bool) -> Cable

    private static let every: Int64 = 30_000, sluggish: Int64 = 3000, longest = 4096
    private static let slow = App.say("monitorSlow"), full = App.say("monitorFull")

    private final class Post {
        var what: Settings.Watched, state = "unknown", used: Int?, detail: Text?
        /// 마지막으로 물은 때와 답을 받은 때
        var at = Int64.min / 2, told: Int64?, asking = false
        init(_ what: Settings.Watched) { self.what = what }
    }
    private let loop: Loop, patience: Int, peek: Peek, dial: Dial, changed: () -> Void
    private var posts: [Post] = [], over = false

    /// changed는 하나를 다시 살폈거나 목록이 달라졌을 때 부른다.
    package init(_ loop: Loop, patience: Int = 8000, peek: @escaping Peek = Outposts.folder, dial: @escaping Dial, _ changed: @escaping () -> Void) {
        self.loop = loop; self.patience = patience; self.peek = peek; self.dial = dial; self.changed = changed
    }
    package func end() { over = true }

    /// 지켜볼 수 있는 웹 주소. http와 https만 받는다. 주소에 적은 암호는 받지 않는다. 창의 webAddress(contract/host-ui.ts)를 지나 온 것도 다시 본다.
    package static func address(_ text: String) -> URL? {
        guard text.utf16.count <= HostLimits.url, let u = URL(string: text), ["http", "https"].contains(u.scheme?.lowercased()), u.host?.isEmpty == false, u.user == nil, u.password == nil else { return nil }
        return u
    }

    /// 같은 곳이면 살피던 것을 이어 간다.
    package func set(_ list: [Settings.Watched]) {
        posts = list.map { w in
            guard let old = posts.first(where: { $0.what.id == w.id && $0.what.at == w.at && $0.what.kind == w.kind }) else { return Post(w) }
            old.what = w; return old
        }
        changed()
    }
    /// 마지막으로 살핀 상태. ageMs는 부른 순간의 값이고, 아직 답을 받지 못했으면 nil이다.
    package func list() -> [Node] {
        let now = Uptime.now()
        return posts.map { Node(id: $0.what.id, name: $0.what.name, state: $0.state, storage: $0.used, detail: $0.detail, ageMs: $0.told.map { now - $0 }) }
    }

    /// 살필 때가 된 것을 살핀다. 자주 불러도 된다.
    package func look() {
        let now = Uptime.now()
        for p in posts where !p.asking && now - p.at >= Outposts.every { p.asking = true; p.at = now; if p.what.kind == "web" { knock(p) } else { open(p) } }
    }
    /// 그대로여도 알린다. 언제 살핀 것인지가 새로워졌다.
    private func tell(_ p: Post, _ state: String, _ used: Int? = nil, _ detail: Text? = nil) {
        p.state = state; p.used = used; p.detail = detail; p.told = Uptime.now()
        if !over { changed() }
    }

    private func open(_ p: Post) {
        let began = Uptime.now(), at = p.what.at
        let late = loop.after(patience) { [weak self] in self?.tell(p, "down", nil, Outposts.slow) }
        Thread.detachNewThread { [weak self, loop, peek] in
            let (there, used) = peek(at)
            loop.post {
                late.cancel(); p.asking = false
                guard there else { self?.tell(p, "down"); return }
                let warn = used.map { $0 >= 95 } == true ? Outposts.full : Uptime.now() - began > Outposts.sluggish ? Outposts.slow : nil
                self?.tell(p, warn == nil ? "ok" : "warn", used, warn)
            }
        }
    }
    /// 살아 있는지만 본다. 다른 주소로 옮겨 가라는 답도 살아 있다는 뜻이라 따라가지 않는다. 무엇이 묻는지는 밝히지 않는다.
    private func knock(_ p: Post) {
        guard let u = Outposts.address(p.what.at), let c = URLComponents(url: u, resolvingAgainstBaseURL: false), let host = c.percentEncodedHost, !host.isEmpty else { p.asking = false; tell(p, "down"); return }
        let began = Uptime.now(), secret = c.scheme?.lowercased() == "https", port = c.port ?? (secret ? 443 : 80)
        let cable = dial(loop, host.trimmingCharacters(in: ["[", "]"]), port, secret)
        var got: [UInt8] = [], done = false, late: DispatchWorkItem?
        func end(_ state: String, _ detail: Text? = nil) { if done { return }; done = true; late?.cancel(); late = nil; cable.cut(); p.asking = false; tell(p, state, nil, detail) }
        late = loop.after(patience) { end("down", Outposts.slow) }
        func read() {
            cable.read { [loop] more in
                loop.now {
                    guard !done else { return }
                    guard let more else { return end("down", secret && got.isEmpty ? App.say("secureConnection") : nil) }
                    got += more
                    guard let line = got.firstIndex(of: 10) else { if got.count > Outposts.longest { end("down") } else { read() }; return }
                    guard let code = Outposts.code(got[..<line]) else { return end("down") }
                    if code >= 500 { return end("down", App.say("httpStatus").applying { $0.replacingOccurrences(of: "{code}", with: String(code)) }) }
                    let slow = Uptime.now() - began > Outposts.sluggish
                    end(slow ? "warn" : "ok", slow ? Outposts.slow : nil)
                }
            }
        }
        let path = (c.percentEncodedPath.isEmpty ? "/" : c.percentEncodedPath) + (c.percentEncodedQuery.map { "?" + $0 } ?? "")
        cable.write(Array("GET \(path) HTTP/1.1\r\nHost: \(host)\(c.port.map { ":\($0)" } ?? "")\r\nUser-Agent: Mozilla/5.0\r\nAccept: */*\r\nConnection: close\r\n\r\n".utf8)) { _ in }
        read()
    }
    /// 답의 첫 줄에 적힌 상태 번호. HTTP의 답이 아니면 nil
    package static func code(_ line: some Collection<UInt8>) -> Int? {
        let w = String(decoding: line, as: UTF8.self).split(separator: " ", omittingEmptySubsequences: false)
        guard w.count >= 2, w[0].hasPrefix("HTTP/1."), w[1].prefix(3).count == 3, let n = Int(w[1].prefix(3)), (100...599).contains(n) else { return nil }
        return n
    }

    package static func folder(_ at: String) -> (there: Bool, used: Int?) {
        var folder: ObjCBool = false
        guard FileManager.default.fileExists(atPath: at, isDirectory: &folder), folder.boolValue else { return (false, nil) }
        guard let a = try? FileManager.default.attributesOfFileSystem(forPath: at), let all = (a[.systemSize] as? NSNumber)?.doubleValue, let free = (a[.systemFreeSize] as? NSNumber)?.doubleValue, all > 0 else { return (true, nil) }
        return (true, Int((100 * (all - free) / all).rounded()))
    }
}
