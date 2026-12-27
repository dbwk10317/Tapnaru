/// 등록 QR. 바이트 방식, 오류 정정 M(15%). 등록 주소에 넉넉한 20판까지만 만든다(ISO/IEC 18004).
package enum Qr {
    private static let largest = 20
    // M 단계에서 판마다 정해진 값. 0번은 쓰지 않는다.
    private static let correction = [0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26]
    private static let blocks = [0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16]

    /// 한 변의 칸 수와 행 순서로 이은 0/1. 여백은 넣지 않는다. 너무 길면 nil
    package static func encode(_ text: String) -> (size: Int, cells: String)? {
        let data = Array(text.utf8)
        guard let version = (1...largest).first(where: { 4 + countBits($0) + 8 * data.count <= 8 * room($0) }) else { return nil }
        let g = Grid(version, weave(version, pack(version, data)))
        return (g.size, String(decoding: g.cells.map { $0 ? UInt8(ascii: "1") : UInt8(ascii: "0") }, as: UTF8.self))
    }
    private static func countBits(_ version: Int) -> Int { version < 10 ? 8 : 16 }
    /// 무늬를 뺀 자리에 들어가는 바이트 수
    private static func whole(_ version: Int) -> Int {
        var bits = (16 * version + 128) * version + 64
        if version >= 2 { let n = version / 7 + 2; bits -= (25 * n - 10) * n - 55; if version >= 7 { bits -= 36 } }
        return bits / 8
    }
    private static func room(_ version: Int) -> Int { whole(version) - correction[version] * blocks[version] }

    private static func pack(_ version: Int, _ data: [UInt8]) -> [UInt8] {
        var bits: [Bool] = []
        func add(_ value: Int, _ n: Int) { for i in stride(from: n - 1, through: 0, by: -1) { bits.append(value >> i & 1 != 0) } }
        add(4, 4); add(data.count, countBits(version)); for b in data { add(Int(b), 8) }
        let room = 8 * room(version); add(0, min(4, room - bits.count)); add(0, (8 - bits.count % 8) % 8)
        var pad = 0xEC; while bits.count < room { add(pad, 8); pad ^= 0xEC ^ 0x11 }
        var r = [UInt8](repeating: 0, count: bits.count / 8); for (i, b) in bits.enumerated() where b { r[i / 8] |= 0x80 >> UInt8(i % 8) }
        return r
    }
    /// 덩이마다 정정 바이트를 붙이고 한 바이트씩 번갈아 놓는다.
    private static func weave(_ version: Int, _ data: [UInt8]) -> [UInt8] {
        let blocks = blocks[version], fix = correction[version], all = whole(version), brief = all / blocks - fix, few = blocks - all % blocks
        let by = divisor(fix); var parts: [(data: [UInt8], fix: [UInt8])] = [], at = 0
        for i in 0..<blocks { let d = Array(data[at..<(at + brief + (i < few ? 0 : 1))]); at += d.count; parts.append((d, remainder(d, by))) }
        var r: [UInt8] = []; r.reserveCapacity(all)
        for i in 0...brief { for p in parts where i < p.data.count { r.append(p.data[i]) } }
        for i in 0..<fix { for p in parts { r.append(p.fix[i]) } }
        return r
    }
    private static func times(_ a: UInt8, _ b: UInt8) -> UInt8 {
        var z = 0
        for i in stride(from: 7, through: 0, by: -1) { z = z << 1 ^ (z >> 7) * 0x11D; z ^= Int(b >> UInt8(i) & 1) * Int(a) }
        return UInt8(z)
    }
    private static func divisor(_ degree: Int) -> [UInt8] {
        var r = [UInt8](repeating: 0, count: degree), root: UInt8 = 1; r[degree - 1] = 1
        for _ in 0..<degree { for j in 0..<degree { r[j] = times(r[j], root); if j + 1 < degree { r[j] ^= r[j + 1] } }; root = times(root, 2) }
        return r
    }
    private static func remainder(_ data: [UInt8], _ by: [UInt8]) -> [UInt8] {
        var r = [UInt8](repeating: 0, count: by.count)
        for b in data { let f = b ^ r.removeFirst(); r.append(0); for i in r.indices { r[i] ^= times(by[i], f) } }
        return r
    }

    private struct Grid {
        let size: Int, version: Int
        var cells: [Bool], taken: [Bool]

        init(_ version: Int, _ code: [UInt8]) {
            self.version = version; size = 17 + 4 * version; cells = Array(repeating: false, count: size * size); taken = cells
            for i in 0..<size { fix(6, i, i % 2 == 0); fix(i, 6, i % 2 == 0) }
            finder(3, 3); finder(size - 4, 3); finder(3, size - 4)
            let at = alignments(), last = at.count - 1
            for i in at.indices { for j in at.indices where !(i == 0 && j == 0 || i == 0 && j == last || i == last && j == 0) { for y in -2...2 { for x in -2...2 { fix(at[i] + x, at[j] + y, max(abs(x), abs(y)) != 1) } } } }
            format(0); mark(); fill(code)
            // 여덟 가지 무늬를 씌워 보고 가장 고르게 섞인 것을 쓴다.
            let plain = cells; var best = plain, least = Int.max
            for m in 0..<8 { cells = plain; mask(m); format(m); let p = penalty(); if p < least { best = cells; least = p } }
            cells = best
        }
        private mutating func fix(_ x: Int, _ y: Int, _ dark: Bool) { cells[y * size + x] = dark; taken[y * size + x] = true }
        private mutating func finder(_ cx: Int, _ cy: Int) {
            for y in -4...4 { for x in -4...4 where (0..<size).contains(cx + x) && (0..<size).contains(cy + y) { let far = max(abs(x), abs(y)); fix(cx + x, cy + y, far != 2 && far != 4) } }
        }
        private func alignments() -> [Int] {
            if version == 1 { return [] }
            let n = version / 7 + 2, step = (version * 4 + n * 2 + 1) / (n * 2 - 2) * 2
            var r = Array(repeating: 6, count: n), p = size - 7
            for i in stride(from: n - 1, through: 1, by: -1) { r[i] = p; p -= step }
            return r
        }
        private mutating func format(_ mask: Int) {
            var rest = mask                                                             // M 단계의 표시는 00이다.
            for _ in 0..<10 { rest = rest << 1 ^ (rest >> 9) * 0x537 }
            let bits = (mask << 10 | rest) ^ 0x5412
            func bit(_ i: Int) -> Bool { bits >> i & 1 != 0 }
            for i in 0...5 { fix(8, i, bit(i)) }
            fix(8, 7, bit(6)); fix(8, 8, bit(7)); fix(7, 8, bit(8))
            for i in 9..<15 { fix(14 - i, 8, bit(i)) }
            for i in 0..<8 { fix(size - 1 - i, 8, bit(i)) }
            for i in 8..<15 { fix(8, size - 15 + i, bit(i)) }
            fix(8, size - 8, true)
        }
        private mutating func mark() {
            if version < 7 { return }
            var rest = version; for _ in 0..<12 { rest = rest << 1 ^ (rest >> 11) * 0x1F25 }
            let bits = version << 12 | rest
            for i in 0..<18 { let dark = bits >> i & 1 != 0, a = size - 11 + i % 3, b = i / 3; fix(a, b, dark); fix(b, a, dark) }
        }
        private mutating func fill(_ code: [UInt8]) {
            var i = 0, right = size - 1
            while right >= 1 {
                if right == 6 { right = 5 }
                for v in 0..<size {
                    for j in 0..<2 {
                        let x = right - j, y = (right + 1) & 2 == 0 ? size - 1 - v : v
                        if !taken[y * size + x], i < code.count * 8 { cells[y * size + x] = code[i >> 3] >> UInt8(7 - i & 7) & 1 != 0; i += 1 }
                    }
                }
                right -= 2
            }
        }
        private mutating func mask(_ m: Int) {
            for y in 0..<size {
                for x in 0..<size where !taken[y * size + x] {
                    let flip = switch m {
                    case 0: (x + y) % 2 == 0
                    case 1: y % 2 == 0
                    case 2: x % 3 == 0
                    case 3: (x + y) % 3 == 0
                    case 4: (x / 3 + y / 2) % 2 == 0
                    case 5: x * y % 2 + x * y % 3 == 0
                    case 6: (x * y % 2 + x * y % 3) % 2 == 0
                    default: ((x + y) % 2 + x * y % 3) % 2 == 0
                    }
                    if flip { cells[y * size + x].toggle() }
                }
            }
        }
        private func penalty() -> Int {
            var p = 0
            for turned in [false, true] {
                for a in 0..<size {
                    var run = 1, line = 0, before = false
                    for b in 0..<size {
                        let dark = turned ? cells[a * size + b] : cells[b * size + a]
                        if b > 0 { if dark == before { run += 1; if run == 5 { p += 3 } else if run > 5 { p += 1 } } else { run = 1 } }
                        before = dark
                        // 찾기 무늬와 헷갈리는 모양: 1011101의 앞이나 뒤에 밝은 칸 넷
                        line = (line << 1 | (dark ? 1 : 0)) & 0x7FF
                        if b >= 10, line == 0x05D || line == 0x5D0 { p += 40 }
                    }
                }
            }
            for y in 0..<(size - 1) { for x in 0..<(size - 1) { let c = cells[y * size + x]; if c == cells[y * size + x + 1], c == cells[(y + 1) * size + x], c == cells[(y + 1) * size + x + 1] { p += 3 } } }
            let dark = cells.reduce(0) { $0 + ($1 ? 1 : 0) }
            return p + abs(dark * 20 - size * size * 10) / (size * size) * 10
        }
    }
}
