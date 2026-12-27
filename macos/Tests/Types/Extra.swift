// 문서에 없거나 Windows의 Foundation에 없는 선언. 형식을 볼 때만 쓴다(scripts/test_macos.py). 맥에서 Swift가 보는 모습을 따른다.
import Foundation
@_exported import FoundationNetworking

public func _any<T>() -> T { fatalError() }

// ── 다윈 ──
public typealias OSStatus = Int32
public typealias pid_t = Int32
public typealias uid_t = UInt32
public typealias mode_t = UInt16
public typealias mach_port_t = UInt32
public typealias kern_return_t = Int32
public typealias boolean_t = UInt32
public typealias integer_t = Int32
public typealias natural_t = UInt32
public typealias mach_msg_type_number_t = UInt32
public typealias vm_size_t = UInt
public typealias host_t = UInt32
public typealias host_flavor_t = Int32
public typealias host_info_t = UnsafeMutablePointer<integer_t>
public typealias host_info64_t = UnsafeMutablePointer<integer_t>
public typealias dispatch_queue_t = DispatchQueue
public typealias OSType = UInt32
public typealias OptionBits = UInt32
public typealias UniChar = UInt16
public var noErr: OSStatus { fatalError() }
public var KERN_SUCCESS: Int32 { fatalError() }
public var HOST_CPU_LOAD_INFO: Int32 { fatalError() }
public var HOST_VM_INFO64: Int32 { fatalError() }
public var vm_kernel_page_size: vm_size_t { fatalError() }
public func mach_host_self() -> mach_port_t { fatalError() }
public func host_statistics(_ host_priv: host_t, _ flavor: host_flavor_t, _ host_info_out: host_info_t!, _ host_info_outCnt: UnsafeMutablePointer<mach_msg_type_number_t>!) -> kern_return_t { fatalError() }
public func host_statistics64(_ host_priv: host_t, _ flavor: host_flavor_t, _ host_info64_out: host_info64_t!, _ host_info64_outCnt: UnsafeMutablePointer<mach_msg_type_number_t>!) -> kern_return_t { fatalError() }
public struct host_cpu_load_info { public init() {}; public var cpu_ticks: (natural_t, natural_t, natural_t, natural_t) = (0, 0, 0, 0) }
public struct vm_statistics64 { public init() {}; public var internal_page_count: natural_t = 0, purgeable_count: natural_t = 0, wire_count: natural_t = 0, compressor_page_count: natural_t = 0 }
public func dlsym(_ handle: UnsafeMutableRawPointer!, _ symbol: UnsafePointer<CChar>!) -> UnsafeMutableRawPointer! { fatalError() }
@discardableResult public func kill(_ pid: pid_t, _ sig: Int32) -> Int32 { fatalError() }
public func getuid() -> uid_t { fatalError() }
@discardableResult public func usleep(_ us: UInt32) -> Int32 { fatalError() }
@discardableResult public func ftruncate(_ fd: Int32, _ size: Int64) -> Int32 { fatalError() }
public func pwrite(_ fd: Int32, _ from: UnsafeRawPointer!, _ n: Int, _ at: Int64) -> Int { fatalError() }
public func flock(_ fd: Int32, _ how: Int32) -> Int32 { fatalError() }
public func sysctlbyname(_ name: UnsafePointer<CChar>!, _ old: UnsafeMutableRawPointer!, _ oldlen: UnsafeMutablePointer<Int>!, _ new: UnsafeMutableRawPointer!, _ newlen: Int) -> Int32 { fatalError() }
public var O_CLOEXEC: Int32 { fatalError() }
public var LOCK_EX: Int32 { fatalError() }; public var LOCK_NB: Int32 { fatalError() }
public var SIG_IGN: (@convention(c) (Int32) -> Void)! { fatalError() }
public func autoreleasepool<R>(_ work: () throws -> R) rethrows -> R { try work() }
/// Darwin.open처럼 모듈 이름을 붙여 부르는 것
public enum Darwin { public static func open(_ path: UnsafePointer<CChar>, _ how: Int32, _ mode: mode_t) -> Int32 { fatalError() } }

// ── Foundation과 오브젝티브C ──
public struct DarwinBoolean: ExpressibleByBooleanLiteral { public init(_ v: Bool) {}; public init(booleanLiteral v: Bool) {}; public var boolValue: Bool { fatalError() } }
@frozen public struct AutoreleasingUnsafeMutablePointer<Pointee> { public var pointee: Pointee { get { fatalError() } nonmutating set { fatalError() } } }
public struct Selector: Hashable, ExpressibleByStringLiteral { public init(_ s: String) {}; public init(stringLiteral s: String) {} }
public struct UTType: Hashable { public init?(_ s: String) { fatalError() }; public init?(filenameExtension: String) { fatalError() } }
open class DistributedNotificationCenter: NotificationCenter, @unchecked Sendable {
    public class func `default`() -> DistributedNotificationCenter { fatalError() }
    public func postNotificationName(_ name: NSNotification.Name, object: String?, userInfo: [AnyHashable: Any]? = nil, deliverImmediately: Bool) { fatalError() }
}
extension ProcessInfo {
    public struct ActivityOptions: OptionSet, Sendable {
        public let rawValue: UInt64; public init(rawValue: UInt64) { self.rawValue = rawValue }
        public static var userInitiatedAllowingIdleSystemSleep: ActivityOptions { fatalError() }; public static var latencyCritical: ActivityOptions { fatalError() }
    }
    public func beginActivity(options: ActivityOptions = [], reason: String) -> any NSObjectProtocol { fatalError() }
    public func endActivity(_ activity: any NSObjectProtocol) { fatalError() }
}
extension Bundle { public func image(forResource name: String) -> NSImage? { fatalError() } }

// ── 카본: 자판과 입력기 ──
public final class CFBoolean: _CFObject { init() {} }
public final class TISInputSource: _CFObject { init() {} }
public func TISCopyCurrentKeyboardInputSource() -> Unmanaged<TISInputSource>! { fatalError() }
public func TISCopyCurrentASCIICapableKeyboardLayoutInputSource() -> Unmanaged<TISInputSource>! { fatalError() }
public func TISGetInputSourceProperty(_ inputSource: TISInputSource!, _ propertyKey: CFString!) -> UnsafeMutableRawPointer! { fatalError() }
public var kTISPropertyInputSourceType: CFString! { fatalError() }
public var kTISPropertyInputSourceIsASCIICapable: CFString! { fatalError() }
public var kTISPropertyUnicodeKeyLayoutData: CFString! { fatalError() }
public var kTISTypeKeyboardLayout: CFString! { fatalError() }
public func IsSecureEventInputEnabled() -> Bool { fatalError() }
public func LMGetKbdType() -> UInt8 { fatalError() }
public var cmdKey: Int { fatalError() }

// ── CF의 바탕 ──
public protocol _CFObject: AnyObject, Hashable {}
extension _CFObject { public static func == (a: Self, b: Self) -> Bool { fatalError() }; public func hash(into h: inout Hasher) {} }
extension URLResourceKey { public static var volumeAvailableCapacityForImportantUsageKey: URLResourceKey { fatalError() } }
extension URLResourceValues { public var volumeAvailableCapacityForImportantUsage: Int64? { fatalError() } }

// ── IOKit. 문서에는 C의 선언만 있다 ──
public typealias IOReturn = Int32
public final class IOHIDManager: _CFObject { init() {} }
public final class IOHIDDevice: _CFObject { init() {} }
public final class IOHIDElement: _CFObject { init() {} }
public final class IOHIDValue: _CFObject { init() {} }
public typealias IOHIDValueCallback = (UnsafeMutableRawPointer?, IOReturn, UnsafeMutableRawPointer?, IOHIDValue) -> Void
public var kIOHIDOptionsTypeNone: Int { fatalError() }
public var kIOHIDDeviceUsagePageKey: String { fatalError() }
public var kIOHIDDeviceUsageKey: String { fatalError() }
public var kIOHIDTransportKey: String { fatalError() }
public var kIOHIDLocationIDKey: String { fatalError() }
public func IOHIDManagerCreate(_ allocator: CFAllocator?, _ options: IOOptionBits) -> IOHIDManager { fatalError() }
@discardableResult public func IOHIDManagerOpen(_ manager: IOHIDManager, _ options: IOOptionBits) -> IOReturn { fatalError() }
@discardableResult public func IOHIDManagerClose(_ manager: IOHIDManager, _ options: IOOptionBits) -> IOReturn { fatalError() }
public func IOHIDManagerScheduleWithRunLoop(_ manager: IOHIDManager, _ runLoop: CFRunLoop, _ runLoopMode: CFString) { fatalError() }
public func IOHIDManagerUnscheduleFromRunLoop(_ manager: IOHIDManager, _ runLoop: CFRunLoop, _ runLoopMode: CFString) { fatalError() }
public func IOHIDManagerSetDeviceMatchingMultiple(_ manager: IOHIDManager, _ multiple: CFArray?) { fatalError() }
public func IOHIDManagerRegisterInputValueCallback(_ manager: IOHIDManager, _ callback: IOHIDValueCallback?, _ context: UnsafeMutableRawPointer?) { fatalError() }
public func IOHIDValueGetElement(_ value: IOHIDValue) -> IOHIDElement { fatalError() }
public func IOHIDValueGetIntegerValue(_ value: IOHIDValue) -> CFIndex { fatalError() }
public func IOHIDElementGetUsage(_ element: IOHIDElement) -> UInt32 { fatalError() }
public func IOHIDElementGetUsagePage(_ element: IOHIDElement) -> UInt32 { fatalError() }
public func IOHIDElementGetDevice(_ element: IOHIDElement) -> IOHIDDevice { fatalError() }
public func IOHIDDeviceGetProperty(_ device: IOHIDDevice, _ key: CFString) -> CFTypeRef? { fatalError() }
public struct IOHIDRequestType: RawRepresentable, Equatable { public var rawValue: UInt32; public init(rawValue: UInt32) { self.rawValue = rawValue } }
public struct IOHIDAccessType: RawRepresentable, Equatable { public var rawValue: UInt32; public init(rawValue: UInt32) { self.rawValue = rawValue } }
public var kIOHIDRequestTypeListenEvent: IOHIDRequestType { fatalError() }
public var kIOHIDAccessTypeGranted: IOHIDAccessType { fatalError() }
public func IOHIDCheckAccess(_ requestType: IOHIDRequestType) -> IOHIDAccessType { fatalError() }
@discardableResult public func IOHIDRequestAccess(_ requestType: IOHIDRequestType) -> Bool { fatalError() }
// 문서에 빠져 있지만 swiftinterface에 있는 것(RawRepresentable)
extension NWEndpoint.Port { public var rawValue: UInt16 { fatalError() }; public init?(rawValue: UInt16) { fatalError() } }
extension POSIXErrorCode { public static var EADDRINUSE: POSIXErrorCode { fatalError() } }

// ── 다윈: 시계, 파일, 파이프 ──
public typealias clockid_t = UInt32
public typealias nfds_t = UInt32
public var CLOCK_MONOTONIC_RAW: clockid_t { fatalError() }
public func clock_gettime_nsec_np(_ clock: clockid_t) -> UInt64 { fatalError() }
@discardableResult public func fcntl(_ fd: Int32, _ cmd: Int32) -> Int32 { fatalError() }
public var F_FULLFSYNC: Int32 { fatalError() }
@discardableResult public func rename(_ from: UnsafePointer<CChar>!, _ to: UnsafePointer<CChar>!) -> Int32 { fatalError() }
public struct pollfd { public var fd: Int32, events: Int16, revents: Int16; public init(fd: Int32, events: Int16, revents: Int16) { self.fd = fd; self.events = events; self.revents = revents } }
public func poll(_ all: UnsafeMutablePointer<pollfd>!, _ n: nfds_t, _ ms: Int32) -> Int32 { fatalError() }
public var POLLIN: Int32 { fatalError() }; public var POLLOUT: Int32 { fatalError() }; public var SIGKILL: Int32 { fatalError() }

// ── 다윈: 소켓 ──
public typealias sa_family_t = UInt8
public typealias in_port_t = UInt16
public typealias in_addr_t = UInt32
public typealias socklen_t = UInt32
public struct sockaddr { public init() {}; public var sa_len: UInt8 = 0, sa_family: sa_family_t = 0 }
public struct in_addr { public init() {}; public var s_addr: in_addr_t = 0 }
public struct sockaddr_in { public init() {}; public var sin_len: UInt8 = 0, sin_family: sa_family_t = 0, sin_port: in_port_t = 0, sin_addr = in_addr() }
public var AF_INET: Int32 { fatalError() }; public var SOCK_STREAM: Int32 { fatalError() }; public var SOL_SOCKET: Int32 { fatalError() }; public var SO_ERROR: Int32 { fatalError() }
public var F_SETFL: Int32 { fatalError() }; public var O_NONBLOCK: Int32 { fatalError() }
public func socket(_ domain: Int32, _ type: Int32, _ proto: Int32) -> Int32 { fatalError() }
public func connect(_ fd: Int32, _ to: UnsafePointer<sockaddr>!, _ size: socklen_t) -> Int32 { fatalError() }
public func getsockopt(_ fd: Int32, _ level: Int32, _ name: Int32, _ to: UnsafeMutableRawPointer!, _ size: UnsafeMutablePointer<socklen_t>!) -> Int32 { fatalError() }
public func inet_addr(_ text: UnsafePointer<CChar>!) -> in_addr_t { fatalError() }
@discardableResult public func fcntl(_ fd: Int32, _ cmd: Int32, _ value: Int32) -> Int32 { fatalError() }
extension Darwin { public static func read(_ fd: Int32, _ to: UnsafeMutableRawPointer!, _ n: Int) -> Int { fatalError() } }
extension FileHandle { public var macDescriptor: Int32 { fatalError() } }
// CryptoKit: hash(data:)는 HashFunction에 적혀 있다. 돌려주는 것은 바이트의 차례다.
public struct _Digest: Sequence { public func makeIterator() -> Array<UInt8>.Iterator { fatalError() } }
extension SHA256 { public static func hash<D: DataProtocol>(data: D) -> _Digest { fatalError() } }
extension Insecure.SHA1 { public static func hash<D: DataProtocol>(data: D) -> _Digest { fatalError() } }
