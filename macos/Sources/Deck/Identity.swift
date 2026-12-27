import CryptoKit
import DeckCore
import DeckHost
import Foundation
import Security

/// 이 컴퓨터의 신원. 태블릿은 공개키의 지문을 기억한다. 인증서는 그 키를 담는 봉투일 뿐이라 켤 때마다 새로 만든다.
/// 키는 이 사용자만 읽을 수 있는 파일에 둔다. 개발자 계정 없이 서명한 앱은 판이 바뀔 때마다 맥이 다른 앱으로 보아서, 키체인에 두면 업데이트할 때마다 암호를 묻는다.
struct Identity {
    private static let file = "identity", tries = 4, pause = 0.3
    /// 공개키(SPKI DER)의 SHA-256
    let spki: String
    let tls: sec_identity_t

    /// 신원이 바뀌면 태블릿을 모두 다시 등록해야 한다. 파일을 잠깐 읽지 못한 것이면 몇 번 더 해 보고, 그래도 안 되면 새로 만들지 않고 오류를 낸다.
    init(_ folder: URL) throws {
        let key = try Identity.key(folder.appendingPathComponent(Identity.file)), open = Array(key.publicKey.derRepresentation)
        spki = Proof.hash(open)
        let paper = try Certificate.make(open, serial: (0..<16).map { _ in UInt8.random(in: 0...255) }, now: Date()) { Array(try key.signature(for: Data($0)).derRepresentation) }
        guard let secret = signer(key.x963Representation), let certificate = SecCertificateCreateWithData(nil, cf(Data(paper))), let both = Identity.pair(certificate, secret), let tls = sec_identity_create(both) else { throw Disk.Trouble("인증서를 만들 수 없다") }
        self.tls = tls
    }
    /// 인증서와 개인키를 하나로 묶는다. SecIdentityCreate는 오래전부터 있지만 macOS 26의 개발 도구부터 선언되어 있어서, 그 앞의 도구로도 만들 수 있게 켜진 뒤에 찾는다.
    private static func pair(_ certificate: SecCertificate, _ key: SecKey) -> SecIdentity? {
        typealias Make = @convention(c) (UnsafeRawPointer?, UnsafeRawPointer, UnsafeRawPointer) -> UnsafeRawPointer?
        guard let at = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "SecIdentityCreate"),
              let made = unsafeBitCast(at, to: Make.self)(nil, Unmanaged.passUnretained(certificate).toOpaque(), Unmanaged.passUnretained(key).toOpaque()) else { return nil }
        return Unmanaged<SecIdentity>.fromOpaque(made).takeRetainedValue()
    }
    private static func key(_ at: URL) throws -> P256.Signing.PrivateKey {
        for n in 1... {
            do {
                let data = try Data(contentsOf: at)
                if let key = try? P256.Signing.PrivateKey(x963Representation: data) { return key }
                // 읽었지만 키가 아니다. 다시 읽어도 같다. 옆에 치워 두고 새로 만든다.
                try Disk.rename(at, at.appendingPathExtension("damaged")); break
            } catch CocoaError.fileReadNoSuchFile { break } catch { if n == tries { throw error }; Thread.sleep(forTimeInterval: pause) }
        }
        let key = P256.Signing.PrivateKey(), next = at.appendingPathExtension("new")
        try Disk.write(key.x963Representation, next); try Disk.rename(next, at); return key
    }
}
