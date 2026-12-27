import DeckCore
import Foundation
#if os(Windows)
import WinSDK
#endif

/// 설정 파일. 새 내용을 옆에 다 쓰고 디스크에 닿은 것을 읽어 확인한 뒤 이름을 바꾼다. 앞의 정상 파일을 하나 더 둔다.
/// 쓰는 일은 전용 줄이 하고, 같은 파일에 밀린 것이 있으면 마지막 것만 쓴다.
package final class Vault {
    private let folder: URL, queue = DispatchQueue(label: "저장", qos: .utility), lock = NSLock(), busy = DispatchGroup()
    private var waiting: Set<String> = []
    /// 맡았지만 아직 디스크에 온전히 닿지 않은 내용. 쓰지 못한 것도 남는다.
    private var kept: [String: String] = [:]
    /// 쓰지 못했다. 다음에 저장할 때 다시 시도한다. 전용 줄에서 울린다.
    package let failed = Bell()

    package init(_ folder: URL) throws {
        self.folder = folder
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true, attributes: Disk.mine(0o700))
    }

    package func save(_ name: String, _ text: String) {
        lock.lock(); let fresh = waiting.insert(name).inserted; kept[name] = text; lock.unlock()
        if fresh { queue.async(group: busy) { [self] in
            lock.lock(); waiting.remove(name); let text = kept[name]!; lock.unlock()
            // 쓰는 사이에 또 맡았으면 그것이 마지막 내용이다. 내용이 같아도 다음 차례가 읽는다.
            if write(name, text) { lock.lock(); if !waiting.contains(name) { kept[name] = nil }; lock.unlock() }
        } }
    }
    /// 밀린 것이 디스크에 닿을 때까지 기다린다.
    @discardableResult package func flush(_ ms: Int) -> Bool { busy.wait(timeout: .now() + .milliseconds(ms)) == .success }

    /// 마지막 정상 내용. 처음이거나 읽을 수 있는 것이 없으면 nil. 읽을 수 없는 파일은 지우지 않고 옆에 남긴다.
    /// read는 내용이 망가졌으면 nil을 돌려준다.
    package func load<T>(_ name: String, _ read: (String) -> T?) -> T? {
        // 아직 디스크에 닿지 않았거나 쓰지 못한 것이 있으면 그것이 마지막 내용이다. 디스크에 있는 것은 옛것이다. 다시 시작해도 뺀 태블릿이 되살아나지 않는다.
        flush(2000); lock.lock(); let text = kept[name]; lock.unlock()
        if let text, let value = read(text) { return value }
        let at = path(name), exists = { (p: URL) in FileManager.default.fileExists(atPath: p.path) }
        // 이름을 바꾸는 사이에 전원이 꺼지면 정상 파일이 잠깐 없다. 그때의 .new는 이미 확인을 마친 마지막 내용이다.
        for p in [at] + (exists(at) ? [] : [at.appendingPathExtension("new")]) + [at.appendingPathExtension("bak")] where exists(p) {
            if let data = try? Data(contentsOf: p), let text = String(strict: data), let value = read(text) { return value }
            let kept = p.appendingPathExtension(Vault.stamp() + ".unread")
            try? FileManager.default.removeItem(at: kept); try? FileManager.default.copyItem(at: p, to: kept)
        }
        return nil
    }
    private func path(_ name: String) -> URL { folder.appendingPathComponent(name + ".json") }
    private static func stamp() -> String {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.timeZone = TimeZone(secondsFromGMT: 0); f.dateFormat = "yyyyMMddHHmmss"
        return f.string(from: Date())
    }

    private func write(_ name: String, _ text: String) -> Bool {
        let at = path(name), next = at.appendingPathExtension("new"), data = Data(text.utf8)
        do {
            try Disk.write(data, next)
            guard try Data(contentsOf: next) == data else { throw Disk.Trouble("쓴 것과 읽은 것이 다르다") }
            if FileManager.default.fileExists(atPath: at.path) { try Disk.rename(at, at.appendingPathExtension("bak")) }
            try Disk.rename(next, at); return true
        } catch { failed.ring(); return false }
    }
}

package enum Disk {
    package struct Trouble: Error, CustomStringConvertible { package let description: String; package init(_ s: String) { description = s } }
    /// 이 사용자만 읽는 파일이나 폴더
    package static func mine(_ mode: Int) -> [FileAttributeKey: Any] {
#if os(Windows)
        [:]
#else
        [.posixPermissions: mode]
#endif
    }
    /// 디스크에 닿을 때까지 돌아오지 않는다.
    package static func write(_ data: Data, _ to: URL) throws {
        guard FileManager.default.createFile(atPath: to.path, contents: nil, attributes: mine(0o600)) else { throw Trouble("쓸 수 없다: \(to.lastPathComponent)") }
        let f = try FileHandle(forWritingTo: to); defer { try? f.close() }
        try f.write(contentsOf: data)
#if canImport(Darwin)
        // fsync는 디스크의 캐시까지만 보낸다.
        if fcntl(f.fileDescriptor, F_FULLFSYNC) != 0 { try f.synchronize() }
#else
        try f.synchronize()
#endif
    }
    /// 있던 것이 있으면 바꿔치기한다. 도중에 끊겨도 둘 가운데 하나는 온전하다.
    package static func rename(_ from: URL, _ to: URL) throws {
#if os(Windows)
        let ok = from.path.withCString(encodedAs: UTF16.self) { a in to.path.withCString(encodedAs: UTF16.self) { b in MoveFileExW(a, b, DWORD(MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) } }
        guard ok else { throw Trouble("이름을 바꿀 수 없다: \(GetLastError())") }
#else
        guard Foundation.rename(from.path, to.path) == 0 else { throw Trouble("이름을 바꿀 수 없다: \(errno)") }
#endif
    }
}

package extension String {
    /// UTF-8이 아닌 곳이 있으면 nil. 고쳐 읽지 않는다.
    init?(strict bytes: some Collection<UInt8>) {
        let s = String(decoding: bytes, as: UTF8.self)
        guard s.utf8.elementsEqual(bytes) else { return nil }
        self = s
    }
}
