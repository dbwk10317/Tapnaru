import DeckHost
import Foundation
import IOKit
import IOKit.usb

/// 꽂혀 있는 USB 장치. 물을 때마다 맥의 장치 나무에서 새로 읽는다. 읽지 못하면 없는 것으로 본다. 공유 장치가 없으면 태블릿은 이 컴퓨터를 제어하지 않으므로 그쪽이 안전하다.
final class Usb {
    private static let device = "IOUSBHostDevice", interface = "IOUSBHostInterface"
    /// 장치 안에서 기능을 찾아 내려가는 깊이
    private static let deep = 3

    private let queue = DispatchQueue(label: "USB", qos: .userInteractive)
    private var port: IONotificationPortRef?, iterators: [io_iterator_t] = []
    /// 장치나 그 기능이 붙거나 떨어졌다.
    var plugged: () -> Void = {}

    /// 알림을 듣기 시작한다. plugged를 먼저 정한다.
    func begin() {
        guard let port = IONotificationPortCreate(kIOMainPortDefault) else { return }
        self.port = port; IONotificationPortSetDispatchQueue(port, queue)
        let me = Unmanaged.passUnretained(self).toOpaque()
        for name in [Usb.device, Usb.interface] { for kind in [kIOFirstMatchNotification, kIOTerminatedNotification] {
            var all: io_iterator_t = 0
            let ok = IOServiceAddMatchingNotification(port, kind, IOServiceMatching(name), { me, all in Usb.drain(all); Unmanaged<Usb>.fromOpaque(me!).takeUnretainedValue().plugged() }, me, &all)
            // 목록을 끝까지 읽어야 다음 알림이 온다.
            if ok == KERN_SUCCESS { Usb.drain(all); iterators.append(all) }
        } }
    }
    /// 돌아온 뒤에는 알림이 오지 않는다. 알림은 이 물건을 붙잡지 않으므로 없어지기 전에 끊어야 한다.
    func end() { queue.sync { if let port { IONotificationPortDestroy(port) }; port = nil; for i in iterators { IOObjectRelease(i) }; iterators = [] } }
    private static func drain(_ all: io_iterator_t) { while case let one = IOIteratorNext(all), one != 0 { IOObjectRelease(one) } }

    /// 꽂혀 있는 장치의 번호. 꽂힐 때마다 새 번호가 붙는다.
    func all() -> [UInt64] {
        var found: io_iterator_t = 0
        guard IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching(Usb.device), &found) == KERN_SUCCESS else { return [] }
        defer { IOObjectRelease(found) }
        var ids: [UInt64] = []
        while case let one = IOIteratorNext(found), one != 0 { var id: UInt64 = 0; if IORegistryEntryGetRegistryEntryID(one, &id) == KERN_SUCCESS { ids.append(id) }; IOObjectRelease(one) }
        return ids
    }
    func fact(_ entry: UInt64) -> Ports.Fact? {
        guard let ask = IORegistryEntryIDMatching(entry) else { return nil }
        let d = IOServiceGetMatchingService(kIOMainPortDefault, ask); guard d != 0 else { return nil }
        defer { IOObjectRelease(d) }
        func text(_ names: String...) -> String { for n in names { if let s = Usb.value(d, n) as? String { return s } }; return "" }
        guard let at = (Usb.value(d, "locationID") as? NSNumber)?.uint32Value else { return nil }
        var parts: [Ports.Fact.Part] = []; Usb.inside(d, Usb.deep, &parts)
        return Ports.Fact(at: at, vendor: Usb.number(d, "idVendor"), product: Usb.number(d, "idProduct"), kind: Usb.number(d, "bDeviceClass"), serial: text("kUSBSerialNumberString", "USB Serial Number"), name: text("kUSBProductString", "USB Product Name"), parts: parts)
    }
    /// 장치의 기능들. 아래에 꽂힌 다른 장치로는 내려가지 않는다.
    private static func inside(_ e: io_registry_entry_t, _ deep: Int, _ parts: inout [Ports.Fact.Part]) {
        var all: io_iterator_t = 0
        guard deep > 0, IORegistryEntryGetChildIterator(e, kIOServicePlane, &all) == KERN_SUCCESS else { return }
        defer { IOObjectRelease(all) }
        while case let one = IOIteratorNext(all), one != 0 {
            defer { IOObjectRelease(one) }
            if IOObjectConformsTo(one, interface) != 0 {
                parts.append(.init(number(one, "bInterfaceClass"), number(one, "bInterfaceSubClass"), number(one, "bInterfaceProtocol"), value(one, "kUSBString") as? String ?? value(one, "USB Interface Name") as? String ?? ""))
            } else if IOObjectConformsTo(one, device) == 0 { inside(one, deep - 1, &parts) }
        }
    }
    private static func value(_ e: io_registry_entry_t, _ name: String) -> AnyObject? { IORegistryEntryCreateCFProperty(e, cf(name), kCFAllocatorDefault, 0)?.takeRetainedValue() }
    private static func number(_ e: io_registry_entry_t, _ name: String) -> Int { (value(e, name) as? NSNumber)?.intValue ?? 0 }
}
