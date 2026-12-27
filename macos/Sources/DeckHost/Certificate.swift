import Foundation

/// 이 컴퓨터의 공개키를 담는 인증서. 태블릿은 공개키의 지문만 보므로 켤 때마다 새로 만들고, 그래서 기한이 지나는 일이 없다.
/// 맥에는 인증서를 만드는 공개된 함수가 없어서 X.509(RFC 5280)의 표기를 여기서 적는다. 담는 것은 Windows의 것과 같다.
package enum Certificate {
    private static let day = 86400.0
    /// ecdsa-with-SHA256
    private static let how = seq(oid(1, 2, 840, 10045, 4, 3, 2))

    /// spki는 공개키(SPKI DER), serial은 아무렇게나 고른 수, sign은 글에 ECDSA로 서명해 DER로 돌려준다.
    package static func make(_ spki: [UInt8], serial: [UInt8], now: Date, _ sign: ([UInt8]) throws -> [UInt8]) rethrows -> [UInt8] {
        let name = seq(der(0x31, seq(oid(2, 5, 4, 3) + der(0x0C, Array("deck".utf8)))))
        func more(_ id: [UInt8], must: Bool, _ value: [UInt8]) -> [UInt8] { seq(id + (must ? der(1, [0xFF]) : []) + der(4, value)) }
        let rules = more(oid(2, 5, 29, 19), must: true, seq([])) + more(oid(2, 5, 29, 15), must: true, der(3, [7, 0x80])) + more(oid(2, 5, 29, 37), must: false, seq(oid(1, 3, 6, 1, 5, 5, 7, 3, 1)))
        let body = seq(der(0xA0, integer([2])) + integer(serial) + how + name + seq(time(now - 2 * day) + time(now + 3650 * day)) + name + spki + der(0xA3, seq(rules)))
        return try seq(body + how + der(3, [0] + sign(body)))
    }

    private static func der(_ tag: UInt8, _ v: [UInt8]) -> [UInt8] {
        if v.count < 128 { return [tag, UInt8(v.count)] + v }
        var size: [UInt8] = [], n = v.count; while n > 0 { size.insert(UInt8(n & 255), at: 0); n >>= 8 }
        return [tag, 0x80 | UInt8(size.count)] + size + v
    }
    private static func seq(_ v: [UInt8]) -> [UInt8] { der(0x30, v) }
    /// 음수로 읽히지 않게 앞을 채운다.
    private static func integer(_ v: [UInt8]) -> [UInt8] { let n = Array(v.drop { $0 == 0 }); return der(2, (n.first ?? 0x80) > 127 ? [0] + n : n) }
    private static func oid(_ parts: Int...) -> [UInt8] {
        var out = [UInt8(parts[0] * 40 + parts[1])]
        for p in parts.dropFirst(2) { var s = [UInt8(p & 127)], n = p >> 7; while n > 0 { s.insert(UInt8(n & 127) | 128, at: 0); n >>= 7 }; out += s }
        return der(6, out)
    }
    /// 2049년까지는 해를 두 자리로 적는다.
    private static func time(_ d: Date) -> [UInt8] {
        var c = Calendar(identifier: .gregorian); c.timeZone = TimeZone(secondsFromGMT: 0)!
        let p = c.dateComponents([.year, .month, .day, .hour, .minute, .second], from: d), year = p.year!, short = (1950..<2050).contains(year)
        func two(_ n: Int) -> String { n < 10 ? "0\(n)" : "\(n)" }
        return der(short ? 0x17 : 0x18, Array(((short ? two(year % 100) : "\(year)") + [p.month!, p.day!, p.hour!, p.minute!, p.second!].map(two).joined() + "Z").utf8))
    }
}
