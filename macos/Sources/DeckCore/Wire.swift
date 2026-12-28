import Foundation

// contract/protocol.ts의 메시지. 이름과 값은 그 파일이 기준이다. 뜻은 그쪽 주석을 본다.
// Int는 32비트에 드는 수, Int64는 시각과 번호처럼 끝없이 커지는 수다.

package enum Limits {
    package static let messageBytes = 65536
    package static let lease: Int64 = 900
    package static let epochs = 1_000_000_000
    package static let renew: Int64 = 250
    package static let beat: Int64 = 1000
    package static let silent: Int64 = 3000
    package static let pair: Int64 = 120_000
    package static let confirm: Int64 = 20_000
    package static let record: Int64 = 20_000
    package static let result: Int64 = 3000
    package static let actionsPerSecond = 40
    package static let results = 64
    package static let shortcuts = 200
    package static let helloBytes = 4096
    package static let hello: Int64 = 5000
    package static let strangers = 8
    package static let speaker: Int64 = 8000
    package static let settle: Int64 = 700
    package static let cal: Int64 = 900_000
    package static let windows = 32
}
/// 떨어져서 조종하는 앱의 모습에 쓰는 한계(LIVE_LIMITS)
package enum LiveLimits {
    package static let list = 100, name = 48, shot = 45_000
    /// 이보다 짧으면 아무것도 그려지지 않은 그림이다.
    package static let blank = 4400
    package static let shotHeight = 288, shotQuality = 60
}

// ── 상태 ──

package struct HostCard: Equatable, Sendable, Jsonable {
    package let id: String, name: String, os: String, form: String, version: String
    package init(id: String, name: String, os: String, form: String, version: String) { self.id = id; self.name = name; self.os = os; self.form = form; self.version = version }
    package var json: Json { .object(["id": id, "name": name, "os": os, "form": form, "version": version]) }
}
package struct Usb: Equatable, Sendable, Jsonable {
    package let cal: String?, gen: Int64, hub: String, keyboard: String
    package var json: Json { .object(["cal": cal, "gen": gen, "hub": hub, "keyboard": keyboard]) }
}
package struct Focus: Equatable, Sendable, Jsonable {
    package struct App: Equatable, Sendable, Jsonable {
        package let ref: String, name: String, pack: String?, state: String
        package init(ref: String, name: String, pack: String?, state: String) { self.ref = ref; self.name = name; self.pack = pack; self.state = state }
        package var json: Json { .object(["ref": ref, "name": name, "pack": pack, "state": state]) }
    }
    package let epoch: Int64, window: Int64, app: App?, link: String, mode: String?, modeEpoch: Int64, map: Int
    package init(epoch: Int64, window: Int64, app: App?, link: String, mode: String?, modeEpoch: Int64, map: Int) { self.epoch = epoch; self.window = window; self.app = app; self.link = link; self.mode = mode; self.modeEpoch = modeEpoch; self.map = map }
    package var json: Json { .object(["epoch": epoch, "window": window, "app": app, "link": link, "mode": mode, "modeEpoch": modeEpoch, "map": map]) }
}
package struct Input: Equatable, Sendable, Jsonable {
    package let text: Bool, ime: Bool, lock: String?
    package init(text: Bool, ime: Bool, lock: String?) { self.text = text; self.ime = ime; self.lock = lock }
    package var json: Json { .object(["text": text, "ime": ime, "lock": lock]) }
}
package struct MapItem: Equatable, Sendable, Jsonable {
    package var chord: String?; package var via: String; package var code: String? = nil, label: String? = nil
    package var json: Json { .object(["chord": chord, "via": via, "code": code, "label": label]) }
}
package struct AudioReport: Equatable, Sendable, Jsonable {
    package struct Endpoint: Equatable, Sendable, Jsonable {
        package let ref: String, gen: Int64, name: String, kind: String; package var shared: Bool; package let volume: Int?, muted: Bool?, canVolume: Bool, canMute: Bool
        package init(ref: String, gen: Int64, name: String, kind: String, shared: Bool, volume: Int?, muted: Bool?, canVolume: Bool, canMute: Bool) {
            self.ref = ref; self.gen = gen; self.name = name; self.kind = kind; self.shared = shared; self.volume = volume; self.muted = muted; self.canVolume = canVolume; self.canMute = canMute
        }
        package var json: Json { .object(["ref": ref, "gen": gen, "name": name, "kind": kind, "shared": shared, "volume": volume, "muted": muted, "canVolume": canVolume, "canMute": canMute]) }
    }
    package struct Choice: Equatable, Sendable, Jsonable {
        package let ref: String, name: String, kind: String
        package init(ref: String, name: String, kind: String) { self.ref = ref; self.name = name; self.kind = kind }
        package var json: Json { .object(["ref": ref, "name": name, "kind": kind]) }
    }
    package struct Microphone: Equatable, Sendable, Jsonable {
        package let ref: String, gen: Int64, name: String, live: Bool?, canMute: Bool
        package init(ref: String, gen: Int64, name: String, live: Bool?, canMute: Bool) { self.ref = ref; self.gen = gen; self.name = name; self.live = live; self.canMute = canMute }
        package var json: Json { .object(["ref": ref, "gen": gen, "name": name, "live": live, "canMute": canMute]) }
    }
    package var output: Endpoint?, speaker: String, choices: [Choice], switchable: Bool, mic: Microphone?
    package init(output: Endpoint?, speaker: String, choices: [Choice], switchable: Bool, mic: Microphone?) { self.output = output; self.speaker = speaker; self.choices = choices; self.switchable = switchable; self.mic = mic }
    package var json: Json { .object(["output": output, "speaker": speaker, "choices": choices, "switchable": switchable, "mic": mic]) }
}
package struct Metrics: Equatable, Sendable, Jsonable {
    package var cpu: Int?, gpu: Int?, ram: [Double]?, vram: [Double]?, temp: Int?, disk: Int?
    package init(cpu: Int? = nil, gpu: Int? = nil, ram: [Double]? = nil, vram: [Double]? = nil, temp: Int? = nil, disk: Int? = nil) { self.cpu = cpu; self.gpu = gpu; self.ram = ram; self.vram = vram; self.temp = temp; self.disk = disk }
    package var json: Json { .object(["cpu": cpu, "gpu": gpu, "ram": ram, "vram": vram, "temp": temp, "disk": disk]) }
}
package struct Job: Equatable, Sendable, Jsonable {
    package let id: String, app: String, kind: String, state: String, done: Int?, total: Int?, unit: String, elapsedMs: Int64?; package var ageMs: Int64
    package init(id: String, app: String, kind: String, state: String, done: Int?, total: Int?, unit: String, elapsedMs: Int64?, ageMs: Int64) {
        self.id = id; self.app = app; self.kind = kind; self.state = state; self.done = done; self.total = total; self.unit = unit; self.elapsedMs = elapsedMs; self.ageMs = ageMs
    }
    package var json: Json { .object(["id": id, "app": app, "kind": kind, "state": state, "done": done, "total": total, "unit": unit, "elapsedMs": elapsedMs, "ageMs": ageMs]) }
}
package struct Node: Equatable, Sendable, Jsonable {
    package let id: String, name: String, state: String, storage: Int?, detail: Text?; package var ageMs: Int64?
    package init(id: String, name: String, state: String, storage: Int?, detail: Text?, ageMs: Int64?) { self.id = id; self.name = name; self.state = state; self.storage = storage; self.detail = detail; self.ageMs = ageMs }
    package var json: Json { .object(["id": id, "name": name, "state": state, "storage": storage, "detail": detail, "ageMs": ageMs]) }
}
package struct App: Equatable, Sendable, Jsonable {
    package let ref: String, name: String, pack: String?, icon: Bool, state: String, running: Bool, link: String?
    package var json: Json { .object(["ref": ref, "name": name, "pack": pack, "icon": icon, "state": state, "running": running, "link": link]) }
}
/// 떨어져서 조종하는 앱(OBS)의 지금 모습. items에 적지 않은 동작은 할 수 있다.
package struct Live: Equatable, Sendable, Jsonable {
    /// on은 켜져 있는가, code는 지금 할 수 없는 까닭
    package struct Item: Equatable, Sendable, Jsonable {
        package let on: Bool?, code: String?
        package init(_ on: Bool?, _ code: String? = nil) { self.on = on; self.code = code }
        package var json: Json { .object(["on": on, "code": code]) }
    }
    /// 고를 것(장면) 하나
    package struct Choice: Equatable, Sendable, Jsonable {
        package let ref: String, name: String
        package init(ref: String, name: String) { self.ref = ref; self.name = name }
        package var json: Json { .object(["ref": ref, "name": name]) }
    }
    /// link는 none(켜지 않았다), on(이어졌다), lost(이어지지 않았다)
    package let pack: String, link: String, code: String?, items: Ordered<Item>, list: [Choice], now: String?, next: String?
    package init(pack: String, link: String, code: String?, items: Ordered<Item> = [:], list: [Choice] = [], now: String? = nil, next: String? = nil) {
        self.pack = pack; self.link = link; self.code = code; self.items = items; self.list = list; self.now = now; self.next = next
    }
    package var json: Json { .object(["t": "live", "pack": pack, "link": link, "code": code, "items": items, "list": list, "now": now, "next": next]) }
}
package struct CalCount: Equatable, Sendable, Jsonable {
    package let hub: Int, keyboard: Int, mouse: Int, speaker: Int, other: Int
    package var json: Json { .object(["hub": hub, "keyboard": keyboard, "mouse": mouse, "speaker": speaker, "other": other]) }
}
package struct CalReport: Equatable, Sendable {
    package let run: String, leg: Int, settled: Bool, gained: CalCount, lost: CalCount, hub: Bool?, keyboard: Bool?, speaker: Bool?, tablet: Bool?
}
package struct ActionResult: Equatable, Sendable {
    package let id: Int, state: String, code: String?; package var key: String? = nil
}
/// 이 컴퓨터의 상태 가운데 태블릿에 알리는 구획. nil이면 앞에 보낸 것과 같다.
package struct Context: Equatable, Sendable {
    package var seq: Int64 = 0; package var full: Bool; package var probe: String? = nil, usb: Usb? = nil, screen: String? = nil, paused: Bool? = nil, focus: Focus? = nil, input: Input? = nil, audio: AudioReport? = nil
}

// ── 태블릿에 보내는 말 ──

package enum FromHost: Jsonable {
    case challenge(v: [Int], host: String, nonce: String), reject(code: String), pairCommit(String), pairReveal(nonce: String), paired
    case welcome(session: String, role: String, epoch: Int, host: HostCard, addresses: [String], features: [String])
    case context(Context), map(ref: String?, rev: Int, items: Ordered<MapItem>), metrics(Metrics?), info(jobs: [Job], nodes: [Node]), agents([Agent])
    case apps(rev: Int, part: Int, parts: Int, items: [App]), icon(ref: String, png: String?), live(Live), shot(pack: String, ref: String, jpg: String?)
    case leaseConfirm(epoch: Int, key: String, ms: Int64), leaseChallenge(epoch: Int, nonce: String), leaseRefused(epoch: Int, code: String), leaseEnded(epoch: Int, code: String)
    case result(ActionResult), recordState(req: Int, state: String, chord: String? = nil, action: String? = nil, code: String? = nil)
    case calReport(CalReport), activity, beat, bye(code: String)

    package var json: Json {
        switch self {
        case let .challenge(v, host, nonce): .object(["t": "challenge", "v": v, "host": host, "nonce": nonce])
        case let .reject(code): .object(["t": "reject", "code": code])
        case let .pairCommit(commit): .object(["t": "pair.commit", "commit": commit])
        case let .pairReveal(nonce): .object(["t": "pair.reveal", "nonce": nonce])
        case .paired: .object(["t": "paired"])
        case let .welcome(session, role, epoch, host, addresses, features): .object(["t": "welcome", "session": session, "role": role, "epoch": epoch, "host": host, "addresses": addresses, "features": features])
        case let .context(c): .object(["t": "context", "seq": c.seq, "full": c.full, "probe": c.probe, "usb": c.usb, "screen": c.screen, "paused": c.paused, "focus": c.focus, "input": c.input, "audio": c.audio])
        case let .map(ref, rev, items): .object(["t": "map", "ref": ref, "rev": rev, "items": items])
        case let .metrics(m): .object(["t": "info", "metrics": m])
        case let .info(jobs, nodes): .object(["t": "info", "jobs": jobs, "nodes": nodes])
        case let .agents(list): .object(["t": "info", "agents": list])
        case let .apps(rev, part, parts, items): .object(["t": "apps", "rev": rev, "part": part, "parts": parts, "items": items])
        case let .icon(ref, png): .object(["t": "icon", "ref": ref, "png": png])
        case let .live(l): l.json
        case let .shot(pack, ref, jpg): .object(["t": "shot", "pack": pack, "ref": ref, "jpg": jpg])
        case let .leaseConfirm(epoch, key, ms): .object(["t": "lease.confirm", "epoch": epoch, "key": key, "ms": ms])
        case let .leaseChallenge(epoch, nonce): .object(["t": "lease.challenge", "epoch": epoch, "nonce": nonce])
        case let .leaseRefused(epoch, code): .object(["t": "lease.refused", "epoch": epoch, "code": code])
        case let .leaseEnded(epoch, code): .object(["t": "lease.ended", "epoch": epoch, "code": code])
        case let .result(r): .object(["t": "result", "id": r.id, "state": r.state, "code": r.code, "key": r.key])
        case let .recordState(req, state, chord, action, code): .object(["t": "record.state", "req": req, "state": state, "chord": chord, "action": action, "code": code])
        case let .calReport(r): .object(["t": "cal.report", "run": r.run, "leg": r.leg, "settled": r.settled, "gained": r.gained, "lost": r.lost, "hub": r.hub, "keyboard": r.keyboard, "speaker": r.speaker, "tablet": r.tablet])
        case .activity: .object(["t": "activity"])
        case .beat: .object(["t": "beat"])
        case let .bye(code): .object(["t": "bye", "code": code])
        }
    }
}

// ── 태블릿이 하는 말 ──

package enum ToHost: Equatable, Sendable {
    package struct Hello: Equatable, Sendable { package let v: [Int], tablet: String, name: String, app: String, proof: String }
    package struct Pair: Equatable, Sendable { package let v: [Int], tablet: String, name: String, app: String, key: String, proof: String, token: String? }
    package struct Args: Equatable, Sendable, Jsonable, Parsable {
        package let ref: String?, gen: Int64?, value: Int?, on: Bool?
        package init(ref: String? = nil, gen: Int64? = nil, value: Int? = nil, on: Bool? = nil) { self.ref = ref; self.gen = gen; self.value = value; self.on = on }
        package init(json j: Json) throws { ref = try j.may("ref"); gen = try j.may("gen"); value = try j.may("value"); on = try j.may("on") }
        package var json: Json { .object(["ref": ref, "gen": gen, "value": value, "on": on]) }
    }
    package struct Action: Equatable, Sendable { package let id: Int, epoch: Int, nonce: String, name: String, focus: Int64?, mode: Int64?, map: Int?, args: Args? }
    package struct Proposal: Equatable, Sendable, Parsable {
        package let name: String, chord: String, label: String, pack: String?, ref: String?
        package init(json j: Json) throws { name = try j.need("action"); chord = try j.need("chord"); label = try j.need("label"); pack = try j.may("pack"); ref = try j.may("ref") }
    }
    case hello(Hello), pair(Pair), pairNonce(String), pairAccept, resync, probe(String), want(metrics: Bool, activity: Bool, skin: String?, dark: Bool?), beat
    case leaseRequest(epoch: Int, basis: String), leaseAnswer(epoch: Int, nonce: String), leaseRelease(epoch: Int), action(Action)
    case appSet(ref: String, state: String), iconGet(String), shotGet(pack: String, ref: String), record(req: Int, label: String, ref: String?), recordCancel(Int), shortcutPropose([Proposal])
    case calBegin(run: String), calMark(run: String, leg: Int), calEnd(run: String, accept: Bool, basis: String)
}

/// 컴퓨터 쪽의 읽고 쓰기
package enum HostWire {
    /// 형식이 다르면 던진다. 그 연결을 끊는다. 모르는 종류면 nil이고 무시한다.
    package static func read(_ text: String, limit: Int) throws -> ToHost? {
        guard text.utf8.count <= limit else { throw Malformed() }
        let j = try Json.parse(text)
        switch j["t"] {
        case nil, .list, .map: throw Malformed()
        case .text(let t): return try read(t, j)
        default: return nil
        }
    }
    private static func read(_ t: String, _ j: Json) throws -> ToHost? {
        switch t {
        case "hello": .hello(.init(v: try j.need("v"), tablet: try j.need("tablet"), name: try j.need("name"), app: try j.need("app"), proof: try j.need("proof")))
        case "pair": .pair(.init(v: try j.need("v"), tablet: try j.need("tablet"), name: try j.need("name"), app: try j.need("app"), key: try j.need("key"), proof: try j.need("proof"), token: try j.may("token")))
        case "pair.nonce": .pairNonce(try j.need("nonce"))
        case "pair.accept": .pairAccept
        case "resync": .resync
        case "probe": .probe(try j.need("id"))
        case "want": .want(metrics: try j.need("metrics"), activity: try j.need("activity"), skin: try j.may("skin"), dark: try j.may("dark"))
        case "beat": .beat
        case "lease.request": .leaseRequest(epoch: try j.need("epoch"), basis: try j.need("basis"))
        case "lease.answer": .leaseAnswer(epoch: try j.need("epoch"), nonce: try j.need("nonce"))
        case "lease.release": .leaseRelease(epoch: try j.need("epoch"))
        case "action": .action(.init(id: try j.need("id"), epoch: try j.need("epoch"), nonce: try j.need("nonce"), name: try j.need("action"), focus: try j.may("focus"), mode: try j.may("mode"), map: try j.may("map"), args: try j.may("args")))
        case "app.set": .appSet(ref: try j.need("ref"), state: try j.need("state"))
        case "icon.get": .iconGet(try j.need("ref"))
        case "shot.get": .shotGet(pack: try j.need("pack"), ref: try j.need("ref"))
        case "record": .record(req: try j.need("req"), label: try j.need("label"), ref: try j.may("ref"))
        case "record.cancel": .recordCancel(try j.need("req"))
        case "shortcut.propose": .shortcutPropose(try j.need("items"))
        case "cal.begin": .calBegin(run: try j.need("run"))
        case "cal.mark": .calMark(run: try j.need("run"), leg: try j.need("leg"))
        case "cal.end": .calEnd(run: try j.need("run"), accept: try j.need("accept"), basis: try j.need("basis"))
        default: nil
        }
    }

    /// 화면에 그대로 나가는 이름. 제어 문자와 글의 방향을 뒤집는 문자를 빼고 UTF-16으로 max자까지. 이모지를 반으로 자르지 않는다. 태블릿과 같은 규칙이다.
    package static func tidy(_ text: String, _ max: Int) -> String {
        func blank(_ c: Unicode.Scalar) -> Bool { c.properties.isWhitespace }
        func trim(_ s: ArraySlice<Unicode.Scalar>) -> ArraySlice<Unicode.Scalar> {
            guard let a = s.firstIndex(where: { !blank($0) }), let b = s.lastIndex(where: { !blank($0) }) else { return [] }
            return s[a...b]
        }
        let kept = Array(text.unicodeScalars).filter { $0.properties.generalCategory != .control && !("\u{202A}"..."\u{202E}").contains($0) && !("\u{2066}"..."\u{2069}").contains($0) }
        var s = trim(kept[...]), width = 0
        if let cut = s.firstIndex(where: { width += UTF16.width($0); return width > max }) { s = trim(s[..<cut]) }
        var out = String.UnicodeScalarView(); out.append(contentsOf: s)
        return String(out)
    }
}
