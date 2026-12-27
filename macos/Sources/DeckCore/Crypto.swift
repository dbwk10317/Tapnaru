// 해시와 서명 확인. 맥에서는 CryptoKit을 쓴다. 맥이 없는 곳에서 DeckCore를 시험할 때는 Windows의 같은 기능을 쓴다.
#if canImport(CryptoKit)
import CryptoKit

extension Proof {
    package static func sha256(_ data: [UInt8]) -> [UInt8] { Array(SHA256.hash(data: data)) }
    /// 웹소켓의 인사에만 쓴다. 비밀을 지키는 데 쓰지 않는다.
    package static func sha1(_ data: [UInt8]) -> [UInt8] { Array(Insecure.SHA1.hash(data: data)) }
    /// point는 x963, signature는 DER로 적은 것
    package static func verify(point: [UInt8], signature: [UInt8], message: [UInt8]) -> Bool {
        guard let k = try? P256.Signing.PublicKey(x963Representation: point), let s = try? P256.Signing.ECDSASignature(derRepresentation: signature) else { return false }
        return k.isValidSignature(s, for: message)
    }
}
#elseif os(Windows)
import WinSDK

extension Proof {
    private static func provider(_ name: String) -> BCRYPT_ALG_HANDLE {
        var h: BCRYPT_ALG_HANDLE?
        guard name.withCString(encodedAs: UTF16.self, { BCryptOpenAlgorithmProvider(&h, $0, nil, 0) }) == 0, let h else { fatalError(name) }
        return h
    }
    private nonisolated(unsafe) static let sha = provider("SHA256"), old = provider("SHA1"), ec = provider("ECDSA_P256")

    package static func sha256(_ data: [UInt8]) -> [UInt8] { hash(sha, data, 32) }
    package static func sha1(_ data: [UInt8]) -> [UInt8] { hash(old, data, 20) }
    private static func hash(_ how: BCRYPT_ALG_HANDLE, _ data: [UInt8], _ size: Int) -> [UInt8] {
        var data = data, out = [UInt8](repeating: 0, count: size)
        guard BCryptHash(how, nil, 0, &data, UInt32(data.count), &out, UInt32(size)) == 0 else { fatalError("해시") }
        return out
    }
    package static func verify(point: [UInt8], signature: [UInt8], message: [UInt8]) -> Bool {
        guard var raw = raw(signature) else { return false }
        var blob: [UInt8] = [0x45, 0x43, 0x53, 0x31, 32, 0, 0, 0] + point.dropFirst(), key: BCRYPT_KEY_HANDLE?, hash = sha256(message)
        guard "ECCPUBLICBLOB".withCString(encodedAs: UTF16.self, { BCryptImportKeyPair(ec, nil, $0, &key, &blob, UInt32(blob.count), 0) }) == 0 else { return false }
        defer { BCryptDestroyKey(key) }
        return BCryptVerifySignature(key, nil, &hash, 32, &raw, 64, 0) == 0
    }
    /// SEQUENCE { INTEGER r, INTEGER s } → r‖s
    private static func raw(_ der: [UInt8]) -> [UInt8]? {
        guard der.count > 6, der[0] == 0x30, Int(der[1]) == der.count - 2 else { return nil }
        var out: [UInt8] = [], i = 2
        for _ in 0..<2 {
            guard i + 2 <= der.count, der[i] == 2 else { return nil }
            let n = Int(der[i + 1]); guard n > 0, i + 2 + n <= der.count else { return nil }
            let v = Array(der[(i + 2)..<(i + 2 + n)].drop { $0 == 0 }); guard v.count <= 32 else { return nil }
            out += [UInt8](repeating: 0, count: 32 - v.count) + v; i += 2 + n
        }
        return i == der.count ? out : nil
    }
}
#endif
