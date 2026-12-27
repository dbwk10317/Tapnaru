import DeckCore
#if canImport(CryptoKit)
import CryptoKit

/// 시험에서 태블릿 노릇을 하는 열쇠
final class Signer {
    private let key: P256.Signing.PrivateKey
    init(_ secret: [UInt8]? = nil) { key = secret.map { try! P256.Signing.PrivateKey(x963Representation: $0) } ?? P256.Signing.PrivateKey() }
    /// 공개키의 점(65바이트)과 비밀값(32바이트)
    var secret: [UInt8] { Array(key.x963Representation) }
    /// SPKI DER을 base64url로 적은 것
    var publicKey: String { Proof.encode(key.publicKey.derRepresentation) }
    /// DER로 적은 서명
    func sign(_ message: [UInt8]) -> [UInt8] { Array(try! key.signature(for: message).derRepresentation) }
}
#elseif os(Windows)
import WinSDK

final class Signer {
    private nonisolated(unsafe) static let ec: BCRYPT_ALG_HANDLE = {
        var h: BCRYPT_ALG_HANDLE?
        guard "ECDSA_P256".withCString(encodedAs: UTF16.self, { BCryptOpenAlgorithmProvider(&h, $0, nil, 0) }) == 0, let h else { fatalError("ECDSA_P256") }
        return h
    }()
    private let key: BCRYPT_KEY_HANDLE
    let publicKey: String
    /// 공개키의 점(65바이트)과 비밀값(32바이트)
    let secret: [UInt8]
    init(_ secret: [UInt8]? = nil) {
        var k: BCRYPT_KEY_HANDLE?, blob: [UInt8] = [0x45, 0x43, 0x53, 0x32, 32, 0, 0, 0] + (secret?.dropFirst() ?? [UInt8](repeating: 0, count: 96)[...]), n: UInt32 = 0
        let made = secret == nil ? BCryptGenerateKeyPair(Signer.ec, &k, 256, 0) == 0 && BCryptFinalizeKeyPair(k, 0) == 0 : "ECCPRIVATEBLOB".withCString(encodedAs: UTF16.self) { BCryptImportKeyPair(Signer.ec, nil, $0, &k, &blob, 104, 0) } == 0
        guard made, let k, "ECCPRIVATEBLOB".withCString(encodedAs: UTF16.self, { BCryptExportKey(k, nil, $0, &blob, 104, &n, 0) }) == 0 else { fatalError("P-256") }
        key = k; self.secret = [4] + blob.suffix(96); publicKey = Proof.encode(Proof.p256 + blob[8..<72])
    }
    deinit { BCryptDestroyKey(key) }
    func sign(_ message: [UInt8]) -> [UInt8] {
        var hash = Proof.sha256(message), raw = [UInt8](repeating: 0, count: 64), n: UInt32 = 0
        guard BCryptSignHash(key, nil, &hash, 32, &raw, 64, &n, 0) == 0 else { fatalError("sign") }
        func integer(_ v: ArraySlice<UInt8>) -> [UInt8] { var v = Array(v.drop { $0 == 0 }); if v.isEmpty || v[0] > 127 { v.insert(0, at: 0) }; return [2, UInt8(v.count)] + v }
        let body = integer(raw[0..<32]) + integer(raw[32..<64])
        return [0x30, UInt8(body.count)] + body
    }
}
#endif

extension Signer {
    /// 등록과 인사의 글자열에 하는 서명
    func sign(_ lines: String...) -> String { Proof.encode(sign(Array(lines.joined(separator: "\n").utf8))) }
}
