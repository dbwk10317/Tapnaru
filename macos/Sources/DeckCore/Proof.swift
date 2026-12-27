import Foundation

/// 등록과 인사에 쓰는 지문과 서명. 글자열은 contract/protocol.ts 그대로이고 contract/vectors/pairing.json이 기준이다.
package enum Proof {
    private static let letters = Array("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_".utf8)
    private static let values: [UInt8] = { var v = [UInt8](repeating: 255, count: 256); for (i, c) in letters.enumerated() { v[Int(c)] = UInt8(i) }; return v }()

    /// base64url. 끝을 채우는 =는 쓰지 않는다.
    package static func encode(_ data: some Sequence<UInt8>) -> String {
        var out: [UInt8] = [], bits: UInt32 = 0, n = 0
        for b in data { bits = bits << 8 | UInt32(b); n += 8; while n >= 6 { n -= 6; out.append(letters[Int(bits >> UInt32(n) & 63)]) } }
        if n > 0 { out.append(letters[Int(bits << UInt32(6 - n) & 63)]) }
        return String(decoding: out, as: UTF8.self)
    }
    /// 다른 글자가 있거나 길이가 맞지 않으면 nil
    package static func decode(_ text: String) -> [UInt8]? {
        var out: [UInt8] = [], bits: UInt32 = 0, n = 0
        guard text.utf8.count % 4 != 1 else { return nil }
        for c in text.utf8 {
            let v = values[Int(c)]; guard v != 255 else { return nil }
            bits = bits << 6 | UInt32(v); n += 6
            if n >= 8 { n -= 8; out.append(UInt8(bits >> UInt32(n) & 255)) }
        }
        return out
    }
    package static func hash(_ data: some Sequence<UInt8>) -> String { encode(sha256(Array(data))) }
    private static func digest(_ lines: String...) -> [UInt8] { sha256(Array(lines.joined(separator: "\n").utf8)) }

    package static func commit(spki: String, keyHash: String, hostNonce: String) -> String { encode(digest("deck.1 commit", spki, keyHash, hostNonce)) }
    package static func code(spki: String, keyHash: String, tabletNonce: String, hostNonce: String) -> String {
        let n = digest("deck.1 code", spki, keyHash, tabletNonce, hostNonce).prefix(4).reduce(UInt32(0)) { $0 << 8 | UInt32($1) }
        let s = String(n % 1_000_000)
        return String(repeating: "0", count: 6 - s.utf8.count) + s
    }
    /// 줄바꿈으로 잇는 글자열에 끼어들 수 없는 이름인가
    package static func plain(_ text: String) -> Bool { (3...64).contains(text.utf8.count) && text.utf8.allSatisfy { values[Int($0)] != 255 } }

    /// P-256 공개키(SPKI DER)의 앞부분. 이 뒤에 눌러 적지 않은 점 64바이트가 온다. 다른 곡선이나 다른 표기는 받지 않는다.
    package static let p256 = decode("MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE")!

    package static func verify(key: String, proof: String, _ lines: String...) -> Bool { verify(key: key, proof: proof, lines: lines) }
    package static func verify(key: String, proof: String, lines: [String]) -> Bool {
        guard let der = decode(key), der.count == p256.count + 64, der.starts(with: p256), let signature = decode(proof) else { return false }
        return verify(point: Array(der.suffix(65)), signature: signature, message: Array(lines.joined(separator: "\n").utf8))
    }
    /// HMAC-SHA256(RFC 2104)
    package static func seal(_ key: [UInt8], _ message: [UInt8]) -> [UInt8] {
        let k = key.count > 64 ? sha256(key) : key, block = k + [UInt8](repeating: 0, count: 64 - k.count)
        return sha256(block.map { $0 ^ 0x5C } + sha256(block.map { $0 ^ 0x36 } + message))
    }
    package static func same(_ a: String, _ b: String) -> Bool {
        let x = Array(a.utf8), y = Array(b.utf8)
        // Swift에서는 |와 ^의 차례가 같다. 괄호가 없으면 다른 글을 같다고 할 때가 있다.
        return x.count == y.count && zip(x, y).reduce(UInt8(0)) { $0 | ($1.0 ^ $1.1) } == 0
    }
}
