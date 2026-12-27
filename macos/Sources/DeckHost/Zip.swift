/// 압축하지 않고 묶기만 한 ZIP. Blender가 애드온을 이 형식으로만 받는다.
package enum Zip {
    private static let table: [UInt32] = (0..<256).map { n in (0..<8).reduce(UInt32(n)) { c, _ in c & 1 == 1 ? 0xEDB8_8320 ^ c >> 1 : c >> 1 } }
    package static func crc(_ data: some Sequence<UInt8>) -> UInt32 { ~data.reduce(~0) { table[Int(($0 ^ UInt32($1)) & 255)] ^ $0 >> 8 } }

    package static func pack(_ files: [(name: String, data: [UInt8])]) -> [UInt8] {
        var out: [UInt8] = [], list: [UInt8] = []
        for f in files {
            let name = Array(f.name.utf8), size = UInt32(f.data.count), at = UInt32(out.count)
            // 풀 때 필요한 판 2.0, 이름은 UTF-8, 압축하지 않음, 1980년 1월 1일 0시
            let about = two(20) + two(0x0800) + two(0) + two(0) + two(0x21) + four(crc(f.data)) + four(size) + four(size) + two(UInt16(name.count)) + two(0)
            out += four(0x0403_4B50) + about + name + f.data
            list += four(0x0201_4B50) + two(20) + about + two(0) + two(0) + two(0) + four(0) + four(at) + name
        }
        let n = UInt16(files.count)
        return out + list + four(0x0605_4B50) + two(0) + two(0) + two(n) + two(n) + four(UInt32(list.count)) + four(UInt32(out.count)) + two(0)
    }
    private static func two(_ v: UInt16) -> [UInt8] { [UInt8(v & 255), UInt8(v >> 8)] }
    private static func four(_ v: UInt32) -> [UInt8] { two(UInt16(v & 0xFFFF)) + two(UInt16(v >> 16)) }
}
