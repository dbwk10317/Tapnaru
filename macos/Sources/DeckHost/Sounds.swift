import DeckCore

/// 맥의 소리 장치를 태블릿에 보일 모습으로 바꾼다. 장치의 이름표(UID)는 밖으로 나가지 않고, 별칭과 세대 번호로 가리킨다.
/// 화면에서 보던 장치가 그사이 바뀌었으면 옛 손잡이로는 아무것도 바꾸지 못한다.
package struct Sounds {
    /// 장치 하나. name은 짧은 이름, full은 하는 일까지 적은 이름이다. 짧은 이름이 겹칠 때만 full을 쓴다. usb면 USB로 이어져 있다.
    package struct Device: Equatable {
        package let id: String, name: String, full: String, kind: String, usb: Bool
        package init(id: String, name: String, full: String = "", kind: String, usb: Bool) { self.id = id; self.name = name; self.full = full; self.kind = kind; self.usb = usb }
    }
    /// 장치 하나의 음량. 읽을 수 없으면 nil
    package struct Level: Equatable {
        package let volume: Double?, muted: Bool?, canVolume: Bool, canMute: Bool
        package init(volume: Double? = nil, muted: Bool? = nil, canVolume: Bool = false, canMute: Bool = false) { self.volume = volume; self.muted = muted; self.canVolume = canVolume; self.canMute = canMute }
    }
    /// 맥에 물은 그대로. output과 mic는 지금 쓰는 장치의 id, moved는 앞서 물은 뒤에 붙거나 떨어지거나 기본이 된 장치
    package struct Fact {
        package let outputs: [Device], output: String?, sound: Level, mic: Device?, voice: Level, moved: Set<String>
        package init(outputs: [Device] = [], output: String? = nil, sound: Level = Level(), mic: Device? = nil, voice: Level = Level(), moved: Set<String> = []) { self.outputs = outputs; self.output = output; self.sound = sound; self.mic = mic; self.voice = voice; self.moved = moved }
    }
    /// 지금의 소리
    package struct Now: Equatable {
        package let report: AudioReport, output: Ports.Voice?, outputs: [Ports.Voice], voices: [Ports.Voice]
        package static let none = Now(report: AudioReport(output: nil, speaker: "none", choices: [], switchable: false, mic: nil), output: nil, outputs: [], voices: [])
    }

    private var known: [String: (ref: String, gen: Int64)] = [:], output: String?, mic: String?
    package init() {}

    package mutating func read(_ f: Fact) -> Now {
        for id in f.moved { known[id]?.gen += 1 }
        func name(_ d: Device) -> String { HostWire.tidy(f.outputs.filter { $0.name == d.name }.count > 1 && !d.full.isEmpty ? d.full : d.name, 40) }
        let choices = f.outputs.map { AudioReport.Choice(ref: handle($0.id, "o").ref, name: name($0), kind: $0.kind) }
        let now = f.output.flatMap { id in f.outputs.first { $0.id == id } }
        let k = now.map { used($0.id, "o", output, f.moved) }, v = f.mic.map { used($0.id, "i", mic, f.moved) }
        output = now?.id; mic = f.mic?.id
        let o = now.map { d in
            AudioReport.Endpoint(ref: k!.ref, gen: k!.gen, name: name(d), kind: d.kind, shared: false, volume: f.sound.volume.map { Int((min(max($0, 0), 1) * 100).rounded()) }, muted: f.sound.muted, canVolume: f.sound.canVolume, canMute: f.sound.canMute)
        }
        let m = f.mic.map { d in AudioReport.Microphone(ref: v!.ref, gen: v!.gen, name: HostWire.tidy(d.name, 40), live: f.voice.muted.map { !$0 }, canMute: f.voice.canMute) }
        func voice(_ d: Device, _ plays: Bool) -> Ports.Voice? { d.usb ? Ports.Voice(id: d.id, name: d.name, plays: plays) : nil }
        let outputs = f.outputs.compactMap { voice($0, true) }
        return Now(report: AudioReport(output: o, speaker: "none", choices: choices, switchable: false, mic: m), output: now.flatMap { voice($0, true) }, outputs: outputs, voices: outputs + [f.mic.flatMap { voice($0, false) }].compactMap { $0 })
    }
    /// 태블릿이 보던 손잡이가 지금 쓰는 장치의 것인가. 맞으면 그 장치의 id
    package func device(_ name: String, _ a: ToHost.Args) -> String? {
        guard let id = name == "host.mic" ? mic : output, let k = known[id], k.ref == a.ref, k.gen == a.gen else { return nil }
        return id
    }

    private mutating func handle(_ id: String, _ prefix: String) -> (ref: String, gen: Int64) {
        if let k = known[id] { return k }
        let k = (ref: "\(prefix)\(known.count + 1)", gen: Int64(1)); known[id] = k; return k
    }
    /// 지금 쓰는 장치. 알림 없이 다른 장치로 바뀌었어도 옛 손잡이를 끊는다.
    private mutating func used(_ id: String, _ prefix: String, _ before: String?, _ moved: Set<String>) -> (ref: String, gen: Int64) {
        var k = handle(id, prefix)
        if let before, before != id, !moved.contains(id) { k.gen += 1; known[id] = k }
        return k
    }
}
