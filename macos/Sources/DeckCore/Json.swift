/// 통신과 저장에 쓰는 JSON. 필드의 순서를 지킨다. 소수점이나 지수가 없는 수만 int다.
package enum Json: Equatable, Sendable {
    case null, bool(Bool), int(Int64), real(Double), text(String), list([Json]), map(Ordered<Json>)

    package subscript(key: String) -> Json? { if case .map(let m) = self { m[key] } else { nil } }
    package var text: String? { if case .text(let v) = self { v } else { nil } }
    package var bool: Bool? { if case .bool(let v) = self { v } else { nil } }
    package var int: Int64? { if case .int(let v) = self { v } else { nil } }
    package var list: [Json]? { if case .list(let v) = self { v } else { nil } }
    package var map: Ordered<Json>? { if case .map(let v) = self { v } else { nil } }

    /// 값이 nil인 필드는 적지 않는다. 받는 쪽은 null과 빠진 것을 같게 읽는다.
    package static func object(_ fields: KeyValuePairs<String, (any Jsonable)?>) -> Json {
        var m = Ordered<Json>()
        for (k, v) in fields { if let v { m[k] = v.json } }
        return .map(m)
    }
    /// 값이 nil이면 null로 적는다. 화면에 주는 상태가 이렇게 생겼다.
    package static func whole(_ fields: KeyValuePairs<String, (any Jsonable)?>) -> Json {
        var m = Ordered<Json>()
        for (k, v) in fields { m[k] = v?.json ?? .null }
        return .map(m)
    }
}

package protocol Jsonable { var json: Json { get } }
extension Json: Jsonable { package var json: Json { self } }
extension String: Jsonable { package var json: Json { .text(self) } }
extension Bool: Jsonable { package var json: Json { .bool(self) } }
extension Int: Jsonable { package var json: Json { .int(Int64(self)) } }
extension Int64: Jsonable { package var json: Json { .int(self) } }
extension Double: Jsonable { package var json: Json { .real(self) } }
extension Array: Jsonable where Element: Jsonable { package var json: Json { .list(map(\.json)) } }
extension Ordered: Jsonable where Value: Jsonable { package var json: Json { var m = Ordered<Json>(); for (k, v) in self { m[k] = v.json }; return .map(m) } }

// ── 읽기 ──

/// 글이 JSON이 아니거나, 있어야 할 필드가 없거나, 값의 형식이 다르다.
package struct Malformed: Error { package init() {} }

/// JSON에서 만들 수 있는 값. Int는 32비트에 드는 것만 받는다. 규약의 수는 모두 그 안이고, 다른 구현도 그렇게 거절한다.
package protocol Parsable { init(json: Json) throws }
extension String: Parsable { package init(json: Json) throws { guard let v = json.text else { throw Malformed() }; self = v } }
extension Bool: Parsable { package init(json: Json) throws { guard let v = json.bool else { throw Malformed() }; self = v } }
extension Int64: Parsable { package init(json: Json) throws { guard let v = json.int else { throw Malformed() }; self = v } }
extension Int: Parsable { package init(json: Json) throws { guard let v = json.int, let n = Int32(exactly: v) else { throw Malformed() }; self = Int(n) } }
extension Double: Parsable { package init(json: Json) throws { switch json { case .int(let v): self = Double(v); case .real(let v): self = v; default: throw Malformed() } } }
extension Array: Parsable where Element: Parsable { package init(json: Json) throws { guard let v = json.list else { throw Malformed() }; self = try v.map(Element.init(json:)) } }
extension Ordered: Parsable where Value: Parsable { package init(json: Json) throws { guard let v = json.map else { throw Malformed() }; self.init(); for (k, x) in v { self[k] = try Value(json: x) } } }

package extension Json {
    /// 꼭 있어야 하는 필드
    func need<T: Parsable>(_ key: String) throws -> T { guard let v: T = try may(key) else { throw Malformed() }; return v }
    /// 없어도 되는 필드. null도 없는 것이다. 있는데 형식이 다르면 던진다.
    func may<T: Parsable>(_ key: String) throws -> T? {
        guard case .map(let m) = self else { throw Malformed() }
        guard let v = m[key], v != .null else { return nil }
        return try T(json: v)
    }
    /// 빠졌으면 처음 값으로 본다. null은 틀린 것이다.
    func need<T: Parsable>(_ key: String, or missing: T) throws -> T {
        guard case .map(let m) = self else { throw Malformed() }
        return try m[key].map(T.init(json:)) ?? missing
    }

    static func parse(_ text: String) throws -> Json { var p = Parser(bytes: Array(text.utf8)); return try p.whole() }
}

private struct Parser {
    let bytes: [UInt8]
    var i = 0
    /// 이보다 깊으면 읽지 않는다. 깊이로 스택을 넘치게 할 수 없다.
    static let deepest = 64

    mutating func whole() throws -> Json {
        let v = try value(1); space()
        guard i == bytes.count else { throw Malformed() }
        return v
    }
    private mutating func space() { while i < bytes.count, bytes[i] == 0x20 || bytes[i] == 0x0A || bytes[i] == 0x0D || bytes[i] == 0x09 { i += 1 } }
    private mutating func next() throws -> UInt8 { guard i < bytes.count else { throw Malformed() }; defer { i += 1 }; return bytes[i] }
    private mutating func take(_ c: Character) -> Bool { if i < bytes.count, bytes[i] == c.asciiValue { i += 1; return true }; return false }
    private mutating func word(_ w: StaticString, _ v: Json) throws -> Json {
        for k in 0..<w.utf8CodeUnitCount { guard try next() == w.utf8Start[k] else { throw Malformed() } }
        return v
    }

    private mutating func value(_ depth: Int) throws -> Json {
        space()
        guard i < bytes.count else { throw Malformed() }
        if bytes[i] == 0x7B || bytes[i] == 0x5B { guard depth <= Self.deepest else { throw Malformed() } }
        switch UnicodeScalar(bytes[i]) {
        case "{":
            i += 1; var m = Ordered<Json>(); space()
            if take("}") { return .map(m) }
            repeat {
                space(); guard take("\"") else { throw Malformed() }
                let k = try string(); space(); guard take(":") else { throw Malformed() }
                m[k] = try value(depth + 1); space()
            } while take(",")
            guard take("}") else { throw Malformed() }
            return .map(m)
        case "[":
            i += 1; var a: [Json] = []; space()
            if take("]") { return .list(a) }
            repeat { a.append(try value(depth + 1)); space() } while take(",")
            guard take("]") else { throw Malformed() }
            return .list(a)
        case "\"": i += 1; return .text(try string())
        case "t": return try word("true", .bool(true))
        case "f": return try word("false", .bool(false))
        case "n": return try word("null", .null)
        default: return try number()
        }
    }

    /// 여는 따옴표 다음부터 닫는 따옴표까지
    private mutating func string() throws -> String {
        let from = i
        while i < bytes.count, bytes[i] != 0x22, bytes[i] != 0x5C, bytes[i] >= 0x20 { i += 1 }
        if i < bytes.count, bytes[i] == 0x22 { defer { i += 1 }; return String(decoding: bytes[from..<i], as: UTF8.self) }
        var s = Array(bytes[from..<i])
        while true {
            let c = try next()
            if c == 0x22 { return String(decoding: s, as: UTF8.self) }
            guard c >= 0x20 else { throw Malformed() }
            guard c == 0x5C else { s.append(c); continue }
            switch UnicodeScalar(try next()) {
            case "\"": s.append(0x22)
            case "\\": s.append(0x5C)
            case "/": s.append(0x2F)
            case "b": s.append(0x08)
            case "f": s.append(0x0C)
            case "n": s.append(0x0A)
            case "r": s.append(0x0D)
            case "t": s.append(0x09)
            case "u":
                var u = try hex()
                // 두 글자로 나눠 적은 글자. 짝이 없으면 글자가 아니다.
                if u & 0xFC00 == 0xD800 {
                    guard try next() == 0x5C, try next() == 0x75 else { throw Malformed() }
                    let low = try hex(); guard low & 0xFC00 == 0xDC00 else { throw Malformed() }
                    u = 0x10000 + (u & 0x3FF) << 10 + low & 0x3FF
                }
                guard let c = UnicodeScalar(u) else { throw Malformed() }
                s.append(contentsOf: Array(String(c).utf8))
            default: throw Malformed()
            }
        }
    }
    private mutating func hex() throws -> UInt32 {
        var u: UInt32 = 0
        for _ in 0..<4 {
            let c = try next()
            switch c {
            case 0x30...0x39: u = u << 4 | UInt32(c - 0x30)
            case 0x41...0x46: u = u << 4 | UInt32(c - 0x37)
            case 0x61...0x66: u = u << 4 | UInt32(c - 0x57)
            default: throw Malformed()
            }
        }
        return u
    }

    private mutating func digits() throws { let from = i; while i < bytes.count, bytes[i] >= 0x30, bytes[i] <= 0x39 { i += 1 }; if i == from { throw Malformed() } }
    private mutating func number() throws -> Json {
        let from = i
        _ = take("-")
        let zero = i; try digits()
        if bytes[zero] == 0x30, i > zero + 1 { throw Malformed() }
        var whole = true
        if take(".") { whole = false; try digits() }
        if take("e") || take("E") { whole = false; if !take("+") { _ = take("-") }; try digits() }
        let s = String(decoding: bytes[from..<i], as: UTF8.self)
        if whole, let n = Int64(s) { return .int(n) }
        guard let d = Double(s), d.isFinite else { throw Malformed() }
        return .real(d)
    }
}

// ── 쓰기 ──

package extension Json {
    /// 한 줄로 적은 글
    var line: String { var out: [UInt8] = []; out.reserveCapacity(256); write(&out); return String(decoding: out, as: UTF8.self) }

    private func write(_ o: inout [UInt8]) {
        switch self {
        case .null: o.append(contentsOf: "null".utf8)
        case .bool(let v): o.append(contentsOf: (v ? "true" : "false").utf8)
        case .int(let v): o.append(contentsOf: String(v).utf8)
        case .real(let v): o.append(contentsOf: (v.isFinite ? "\(v)" : "null").utf8)
        case .text(let v): Json.quote(v, &o)
        case .list(let a):
            o.append(0x5B)
            for (i, v) in a.enumerated() { if i > 0 { o.append(0x2C) }; v.write(&o) }
            o.append(0x5D)
        case .map(let m):
            o.append(0x7B); var first = true
            for (k, v) in m { if !first { o.append(0x2C) }; first = false; Json.quote(k, &o); o.append(0x3A); v.write(&o) }
            o.append(0x7D)
        }
    }
    private static func quote(_ s: String, _ o: inout [UInt8]) {
        o.append(0x22)
        for c in s.utf8 {
            switch c {
            case 0x22, 0x5C: o.append(0x5C); o.append(c)
            case 0x0A: o.append(contentsOf: [0x5C, 0x6E])
            case 0..<0x20: o.append(contentsOf: "\\u00".utf8); o.append(hexDigits[Int(c >> 4)]); o.append(hexDigits[Int(c & 15)])
            default: o.append(c)
            }
        }
        o.append(0x22)
    }
    private static let hexDigits = Array("0123456789abcdef".utf8)
}
