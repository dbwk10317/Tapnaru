import AudioToolbox
import CoreAudio
import DeckHost
import Foundation

/// 맥의 소리 장치. 묻는 일이 가끔 오래 걸려서(막 이어진 블루투스 이어폰) 전용 줄이 맡는다. 알림은 다시 볼 때를 알려 줄 뿐이고 값은 언제나 새로 읽는다.
final class Speaker {
    /// 붙은 장치 하나. number는 맥이 붙일 때마다 새로 매기는 번호
    private struct Device { let number: AudioObjectID, uid: String, about: Sounds.Device }
    private static let system = AudioObjectID(kAudioObjectSystemObject)
    /// 마이크를 끌 수 없는 장치는 입력 음량을 0으로 한다. 되돌릴 음량을 모를 때 쓰는 값
    private static let usual: Float32 = 0.7

    private let queue = DispatchQueue(label: "소리", qos: .userInitiated), pending = Flag()
    private var told: (Sounds.Fact) -> Void = { _ in }, over = false
    private var known: [String: AudioObjectID] = [:], output: String?, mic: String?
    /// 알림을 듣고 있는 장치와 듣는 말, 끄기 전의 입력 음량
    private var heard: [AudioObjectID: [AudioObjectPropertyAddress]] = [:], before: [String: Float32] = [:]
    private lazy var ear: AudioObjectPropertyListenerBlock = { [weak self] _, _ in self?.soon() }

    /// 듣기 시작한다. told는 전용 줄에서 부른다.
    func begin(_ told: @escaping (Sounds.Fact) -> Void) {
        queue.async { [self] in
            self.told = told
            for s in [kAudioHardwarePropertyDevices, kAudioHardwarePropertyDefaultOutputDevice, kAudioHardwarePropertyDefaultInputDevice, kAudioHardwarePropertyServiceRestarted] { hear(Speaker.system, s, kAudioObjectPropertyScopeGlobal) }
            read()
        }
    }
    func end() { queue.async { [self] in over = true; for (id, all) in heard { for var a in all { AudioObjectRemovePropertyListenerBlock(id, &a, queue, ear) } }; heard = [:] } }

    /// 한꺼번에 몰려오는 알림은 한 번만 읽는다.
    private func soon() { if pending.raise() { queue.async { [self] in _ = pending.take(); if !over { read() } } } }
    private func hear(_ id: AudioObjectID, _ what: AudioObjectPropertySelector, _ scope: AudioObjectPropertyScope) {
        var a = AudioObjectPropertyAddress(mSelector: what, mScope: scope, mElement: kAudioObjectPropertyElementWildcard)
        if AudioObjectAddPropertyListenerBlock(id, &a, queue, ear) == noErr { heard[id, default: []].append(a) }
    }

    // ── 읽기 ──

    private func address(_ what: AudioObjectPropertySelector, _ scope: AudioObjectPropertyScope, _ element: AudioObjectPropertyElement) -> AudioObjectPropertyAddress { AudioObjectPropertyAddress(mSelector: what, mScope: scope, mElement: element) }
    /// 값 하나. 그런 값이 없거나 읽지 못하면 nil. zero는 값의 형식을 정한다.
    private func get<T>(_ id: AudioObjectID, _ what: AudioObjectPropertySelector, _ zero: T, _ scope: AudioObjectPropertyScope = kAudioObjectPropertyScopeGlobal, _ element: AudioObjectPropertyElement = kAudioObjectPropertyElementMain) -> T? {
        var a = address(what, scope, element), v = zero, n = UInt32(MemoryLayout<T>.size)
        guard AudioObjectHasProperty(id, &a) else { return nil }
        return withUnsafeMutableBytes(of: &v) { b in b.baseAddress.map { AudioObjectGetPropertyData(id, &a, 0, nil, &n, $0) == noErr } ?? false } ? v : nil
    }
    private func list(_ id: AudioObjectID, _ what: AudioObjectPropertySelector, _ scope: AudioObjectPropertyScope = kAudioObjectPropertyScopeGlobal) -> [AudioObjectID] {
        var a = address(what, scope, kAudioObjectPropertyElementMain), n: UInt32 = 0
        guard AudioObjectGetPropertyDataSize(id, &a, 0, nil, &n) == noErr, n > 0 else { return [] }
        var all = [AudioObjectID](repeating: 0, count: Int(n) / MemoryLayout<AudioObjectID>.size)
        guard AudioObjectGetPropertyData(id, &a, 0, nil, &n, &all) == noErr else { return [] }
        return Array(all.prefix(Int(n) / MemoryLayout<AudioObjectID>.size))
    }
    private func text(_ id: AudioObjectID, _ what: AudioObjectPropertySelector) -> String? {
        (get(id, what, nil as Unmanaged<CFString>?) ?? nil).flatMap { ($0.takeRetainedValue() as AnyObject) as? String }
    }
    private func can(_ id: AudioObjectID, _ a: AudioObjectPropertyAddress) -> Bool { var a = a, on = DarwinBoolean(false); return AudioObjectHasProperty(id, &a) && AudioObjectIsPropertySettable(id, &a, &on) == noErr && on.boolValue }

    private func device(_ id: AudioObjectID, _ scope: AudioObjectPropertyScope) -> Device? {
        guard let uid = text(id, kAudioDevicePropertyDeviceUID), let name = text(id, kAudioObjectPropertyName) else { return nil }
        let streams = list(id, kAudioDevicePropertyStreams, scope), none = UInt32(0)
        let way = get(id, kAudioDevicePropertyTransportType, none) ?? 0, end = streams.first.flatMap { get($0, kAudioStreamPropertyTerminalType, none) } ?? 0, source = get(id, kAudioDevicePropertyDataSource, none, scope) ?? 0
        guard !streams.isEmpty else { return nil }
        let kind = source == Speaker.code("hdpn") || end == kAudioStreamTerminalTypeHeadphones ? "headphones"
            : way == kAudioDeviceTransportTypeHDMI || way == kAudioDeviceTransportTypeDisplayPort || end == kAudioStreamTerminalTypeHDMI || end == kAudioStreamTerminalTypeDisplayPort ? "display"
            : way == kAudioDeviceTransportTypeAggregate || way == kAudioDeviceTransportTypeVirtual || way == kAudioDeviceTransportTypeAirPlay ? "other" : "speaker"
        // 이름이 같은 장치가 둘이면 만든 회사까지 적는다.
        return Device(number: id, uid: uid, about: Sounds.Device(id: uid, name: name, full: [name, text(id, kAudioObjectPropertyManufacturer)].compactMap { $0 }.joined(separator: " · "), kind: kind, usb: way == kAudioDeviceTransportTypeUSB))
    }
    private static func code(_ four: String) -> UInt32 { four.utf8.reduce(0) { $0 << 8 | UInt32($1) } }

    /// 음량이 있는 자리. 장치 전체의 것이 없으면 왼쪽과 오른쪽을 따로 다룬다.
    private func dials(_ id: AudioObjectID, _ scope: AudioObjectPropertyScope) -> [AudioObjectPropertyAddress] {
        for a in [address(kAudioHardwareServiceDeviceProperty_VirtualMainVolume, scope, kAudioObjectPropertyElementMain), address(kAudioDevicePropertyVolumeScalar, scope, kAudioObjectPropertyElementMain)] { var b = a; if AudioObjectHasProperty(id, &b) { return [a] } }
        return [1, 2].map { address(kAudioDevicePropertyVolumeScalar, scope, $0) }.filter { var b = $0; return AudioObjectHasProperty(id, &b) }
    }
    private func volume(_ id: AudioObjectID, _ scope: AudioObjectPropertyScope) -> Float32? { dials(id, scope).compactMap { get(id, $0.mSelector, Float32(0), scope, $0.mElement) }.max() }
    private func muted(_ id: AudioObjectID, _ scope: AudioObjectPropertyScope) -> Bool? { get(id, kAudioDevicePropertyMute, UInt32(0), scope).map { $0 != 0 } }
    private func level(_ d: Device, _ scope: AudioObjectPropertyScope) -> Sounds.Level {
        let v = volume(d.number, scope), dial = dials(d.number, scope).contains { can(d.number, $0) }, off = muted(d.number, scope), mute = can(d.number, address(kAudioDevicePropertyMute, scope, kAudioObjectPropertyElementMain))
        if scope == kAudioObjectPropertyScopeOutput { return Sounds.Level(volume: v.map(Double.init), muted: off, canVolume: dial, canMute: mute) }
        // 마이크: 끄는 단추가 없으면 음량이 0인 것을 꺼진 것으로 본다.
        return Sounds.Level(volume: v.map(Double.init), muted: off == true ? true : v.map { $0 == 0 } ?? off, canVolume: dial, canMute: mute || dial)
    }

    private func read() {
        let all = list(Speaker.system, kAudioHardwarePropertyDevices).filter { get($0, kAudioDevicePropertyIsHidden, UInt32(0)) ?? 0 == 0 }
        func fit(_ id: AudioObjectID, _ scope: AudioObjectPropertyScope) -> Bool { get(id, kAudioDevicePropertyDeviceCanBeDefaultDevice, UInt32(0), scope) ?? 0 != 0 }
        func now(_ what: AudioObjectPropertySelector) -> AudioObjectID? { get(Speaker.system, what, AudioObjectID(0)).flatMap { $0 == 0 ? nil : $0 } }
        var outputs = all.filter { fit($0, kAudioObjectPropertyScopeOutput) }.compactMap { device($0, kAudioObjectPropertyScopeOutput) }
        let o = now(kAudioHardwarePropertyDefaultOutputDevice).flatMap { id in outputs.first { $0.number == id } ?? device(id, kAudioObjectPropertyScopeOutput) }, i = now(kAudioHardwarePropertyDefaultInputDevice).flatMap { device($0, kAudioObjectPropertyScopeInput) }
        if let o, !outputs.contains(where: { $0.uid == o.uid }) { outputs.append(o) }
        // 붙거나 떨어지거나 기본이 된 장치. 같은 장치라도 다시 붙으면 번호가 바뀐다.
        let next = Dictionary((outputs + [i].compactMap { $0 }).map { ($0.uid, $0.number) }) { a, _ in a }
        var moved = Set(Set(next.keys).union(known.keys).filter { next[$0] != known[$0] }); for (was, is_) in [(output, o?.uid), (mic, i?.uid)] where was != is_ { moved.formUnion([was, is_].compactMap { $0 }) }
        known = next; output = o?.uid; mic = i?.uid
        follow([(o?.number, kAudioObjectPropertyScopeOutput), (i?.number, kAudioObjectPropertyScopeInput)])
        told(Sounds.Fact(outputs: outputs.map(\.about), output: o?.uid, sound: o.map { level($0, kAudioObjectPropertyScopeOutput) } ?? Sounds.Level(), mic: i?.about, voice: i.map { level($0, kAudioObjectPropertyScopeInput) } ?? Sounds.Level(), moved: moved))
    }
    /// 쓰는 장치의 음량과 음소거를 듣는다.
    private func follow(_ used: [(AudioObjectID?, AudioObjectPropertyScope)]) {
        let want = Set(used.compactMap(\.0))
        for (id, all) in heard where id != Speaker.system && !want.contains(id) { for var a in all { AudioObjectRemovePropertyListenerBlock(id, &a, queue, ear) }; heard[id] = nil }
        for id in want where heard[id] == nil { for (n, scope) in used where n == id { for s in [kAudioHardwareServiceDeviceProperty_VirtualMainVolume, kAudioDevicePropertyVolumeScalar, kAudioDevicePropertyMute, kAudioDevicePropertyDataSource] { hear(id, s, scope) } } }
    }

    // ── 바꾸기 ──

    private func put<T>(_ id: AudioObjectID, _ a: AudioObjectPropertyAddress, _ v: T) -> Bool {
        var a = a; return withUnsafeBytes(of: v) { b in b.baseAddress.map { AudioObjectSetPropertyData(id, &a, 0, nil, UInt32(b.count), $0) == noErr } ?? false }
    }
    /// uid의 장치를 지금도 쓰고 있을 때만 바꾼다.
    func set(_ name: String, _ uid: String, _ value: Int?, _ on: Bool?, _ done: @escaping (Bool) -> Void) {
        queue.async { [self] in
            let voice = name == "host.mic", scope = voice ? kAudioObjectPropertyScopeInput : kAudioObjectPropertyScopeOutput
            guard !over, let id = get(Speaker.system, voice ? kAudioHardwarePropertyDefaultInputDevice : kAudioHardwarePropertyDefaultOutputDevice, AudioObjectID(0)), id != 0, text(id, kAudioDevicePropertyDeviceUID) == uid else { return done(false) }
            func turn(_ v: Float32) -> Bool { let all = dials(id, scope).filter { can(id, $0) }; return !all.isEmpty && all.reduce(true) { put(id, $1, v) && $0 } }
            let mute = address(kAudioDevicePropertyMute, scope, kAudioObjectPropertyElementMain); var ok = false
            switch name {
            case "host.volume": if let value { ok = turn(Float32(min(max(value, 0), 100)) / 100) }
            case "host.mute": if let on { ok = put(id, mute, UInt32(on ? 1 : 0)) }
            case "host.mic":
                guard let on else { break }                                                      // on이면 소리가 들어간다.
                if can(id, mute) { ok = put(id, mute, UInt32(on ? 0 : 1)) }
                if !can(id, mute) || on && volume(id, scope) == 0 {
                    if !on, let v = volume(id, scope), v > 0 { before[uid] = v }
                    ok = turn(on ? before[uid] ?? Speaker.usual : 0)
                }
            default: break
            }
            read(); done(ok)
        }
    }
}
