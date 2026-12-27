import AppKit
import Carbon.HIToolbox
import CoreGraphics
import DeckCore
import DeckHost
import Foundation
import IOKit.hid

/// 앱에 키를 넣고, 확인하는 키를 듣고, 단축키를 기록하고, 자판과 입력기의 상태를 안다.
final class Keyboard {
    /// 우리가 넣은 키라는 표시. 단축키를 기록하는 동안 우리 것은 기록하지 않는다.
    private static let mark: Int64 = 0x4445434B
    /// 왼쪽과 오른쪽의 Cmd, Shift, Opt, Ctrl
    private static let modifiers: Set<UInt16> = [54, 55, 56, 60, 58, 61, 59, 62]

    private let source: CGEventSource?, lock = NSLock()
    private var shape = KeyPlaces(), composing = false
    /// 입력기나 자판이 바뀌었다. 화면 스레드에서 부른다.
    var turned: () -> Void = {}

    init() {
        source = CGEventSource(stateID: .privateState)
        // 넣은 키 때문에 진짜 키보드가 잠깐 멈추지 않게 한다.
        source?.localEventsSuppressionInterval = 0
        source?.setLocalEventsFilterDuringSuppressionState([.permitLocalMouseEvents, .permitLocalKeyboardEvents, .permitSystemDefinedEvents], state: .eventSuppressionStateSuppressionInterval)
        // 자판을 묻는 함수는 화면 스레드에서만 쓸 수 있다.
        look(); _ = DistributedNotificationCenter.default().addObserver(forName: Notification.Name("com.apple.Carbon.TISNotifySelectedKeyboardInputSourceChanged"), object: nil, queue: .main) { [weak self] _ in self?.look(); self?.turned() }
    }

    // ── 넣기 ──

    /// to가 있으면 그 앱에만 넣는다. 허용되지 않았으면 맥은 아무 말 없이 버리므로, 부르는 쪽이 먼저 허용을 본다.
    func press(_ strokes: [Stroke], _ to: Int32?) -> Bool {
        var all: [CGEvent] = []
        for s in strokes {
            guard let e = CGEvent(keyboardEventSource: source, virtualKey: s.code, keyDown: s.down) else { return false }
            if Keyboard.modifiers.contains(s.code) { e.type = .flagsChanged }
            e.flags = CGEventFlags(rawValue: s.flags); e.setIntegerValueField(.eventSourceUserData, value: Keyboard.mark); all.append(e)
        }
        for e in all { if let to { e.postToPid(to) } else { e.post(tap: .cgSessionEventTap) } }
        return true
    }
    /// 키보드의 재생 키. 눌렀다 뗀다.
    func media(_ key: Int32) -> Bool {
        func one(_ down: Bool) -> CGEvent? {
            let state = down ? 0xA : 0xB
            return NSEvent.otherEvent(with: .systemDefined, location: .zero, modifierFlags: NSEvent.ModifierFlags(rawValue: UInt(state << 8)), timestamp: 0, windowNumber: 0, context: nil, subtype: 8, data1: Int(key) << 16 | state << 8, data2: -1)?.cgEvent
        }
        guard let down = one(true), let up = one(false) else { return false }
        down.post(tap: .cgSessionEventTap); up.post(tap: .cgSessionEventTap); return true
    }
    /// 실제 키보드에서 눌려 있는 수정 키
    func flags() -> UInt64 { CGEventSource.flagsState(.hidSystemState).rawValue }

    // ── 자판과 입력기 ──

    var places: KeyPlaces { lock.lock(); defer { lock.unlock() }; return shape }
    /// 한글처럼 글자를 조합하는 입력 상태인가
    var ime: Bool { lock.lock(); defer { lock.unlock() }; return composing }

    private func look() {
        func of(_ s: TISInputSource, _ key: CFString) -> AnyObject? { TISGetInputSourceProperty(s, key).map { Unmanaged<AnyObject>.fromOpaque($0).takeUnretainedValue() } }
        // 로그인한 바로 뒤처럼 맥이 아직 모를 때가 있다. 그러면 알던 것을 그대로 쓰고, 바뀌었다는 알림이 오면 다시 묻는다.
        guard let now = TISCopyCurrentKeyboardInputSource()?.takeRetainedValue(), let board = TISCopyCurrentASCIICapableKeyboardLayoutInputSource()?.takeRetainedValue() else { return }
        let plain = of(now, kTISPropertyInputSourceType).map { CFEqual($0, kTISTypeKeyboardLayout) } ?? true, latin = (of(now, kTISPropertyInputSourceIsASCIICapable) as? NSNumber)?.boolValue ?? true
        let layout = of(board, kTISPropertyUnicodeKeyLayoutData) as? Data
        let kind = UInt32(LMGetKbdType()), next = KeyPlaces { code, command in layout.flatMap { Keyboard.letter($0, code, command, kind) } }
        lock.lock(); composing = !plain && !latin; shape = next; lock.unlock()
    }
    /// 이 자판에서 그 자리의 키를 눌렀을 때 나오는 글자
    private static func letter(_ layout: Data, _ code: UInt16, _ command: Bool, _ kind: UInt32) -> String? {
        layout.withUnsafeBytes { raw in
            guard let at = raw.baseAddress?.assumingMemoryBound(to: UCKeyboardLayout.self) else { return nil }
            var dead: UInt32 = 0, n = 0, text = [UniChar](repeating: 0, count: 4)
            guard UCKeyTranslate(at, code, UInt16(kUCKeyActionDisplay), command ? UInt32(cmdKey >> 8) & 0xFF : 0, kind, OptionBits(kUCKeyTranslateNoDeadKeysMask), &dead, text.count, &n, &text) == noErr, n > 0 else { return nil }
            return String(utf16CodeUnits: text, count: n)
        }
    }

    // ── 확인하는 키를 듣는다 ──

    private lazy var ears = Ring("키보드")
    private var manager: IOHIDManager?
    /// 키 하나. usage는 USB가 정한 번호, at은 USB 키보드가 꽂힌 자리
    var heard: (_ usage: UInt16, _ up: Bool, _ at: UInt32?) -> Void = { _, _, _ in }

    /// 어느 키보드에서 눌렀는지 알아야 해서 키보드에 직접 묻는다.
    func listen(_ on: Bool) {
        if let m = manager { manager = nil; ears.post { [ears] in IOHIDManagerUnscheduleFromRunLoop(m, ears.raw, CFRunLoopMode.defaultMode.rawValue); IOHIDManagerClose(m, IOOptionBits(kIOHIDOptionsTypeNone)) } }
        guard on else { return }
        let m = IOHIDManagerCreate(kCFAllocatorDefault, IOOptionBits(kIOHIDOptionsTypeNone)); manager = m
        IOHIDManagerSetDeviceMatchingMultiple(m, cf([6, 7].map { [kIOHIDDeviceUsagePageKey: 1, kIOHIDDeviceUsageKey: $0] }))
        IOHIDManagerRegisterInputValueCallback(m, { me, _, _, value in Unmanaged<Keyboard>.fromOpaque(me!).takeUnretainedValue().got(value) }, Unmanaged.passUnretained(self).toOpaque())
        ears.post { [ears] in IOHIDManagerScheduleWithRunLoop(m, ears.raw, CFRunLoopMode.defaultMode.rawValue); IOHIDManagerOpen(m, IOOptionBits(kIOHIDOptionsTypeNone)) }
    }
    private func got(_ value: IOHIDValue) {
        let e = IOHIDValueGetElement(value), usage = IOHIDElementGetUsage(e)
        guard IOHIDElementGetUsagePage(e) == 7, (4...0xE7).contains(usage) else { return }
        let device = IOHIDElementGetDevice(e), usb = IOHIDDeviceGetProperty(device, cf(kIOHIDTransportKey)) as? String == "USB"
        heard(UInt16(usage), IOHIDValueGetIntegerValue(value) == 0, usb ? (IOHIDDeviceGetProperty(device, cf(kIOHIDLocationIDKey)) as? NSNumber)?.uint32Value : nil)
    }

    // ── 단축키를 기록한다 ──

    private lazy var gate = Ring("단축키 기록")
    private var tap: (port: CFMachPort, source: CFRunLoopSource)?
    private var recorder: Recorder?

    /// 누른 키가 앱에 가기 전에 지나는 길목에 선다. 허용되지 않았으면 거짓
    func record(_ r: Recorder?) -> Bool {
        lock.lock(); let before = tap; tap = nil; recorder = r; lock.unlock()
        if let t = before { CGEvent.tapEnable(tap: t.port, enable: false); gate.remove(t.source); CFMachPortInvalidate(t.port) }
        guard r != nil else { return true }
        let kinds = [CGEventType.keyDown, .keyUp, .flagsChanged].reduce(CGEventMask(0)) { $0 | 1 << CGEventMask($1.rawValue) }
        guard let port = CGEvent.tapCreate(tap: .cgSessionEventTap, place: .headInsertEventTap, options: .defaultTap, eventsOfInterest: kinds, callback: { _, type, event, me in
            Unmanaged<Keyboard>.fromOpaque(me!).takeUnretainedValue().passes(type, event) ? Unmanaged.passUnretained(event) : nil
        }, userInfo: Unmanaged.passUnretained(self).toOpaque()), let source = CFMachPortCreateRunLoopSource(nil, port, 0) else { return false }
        lock.lock(); tap = (port, source); lock.unlock(); gate.add(source); return true
    }
    /// 이 키를 앱에 보내는가
    private func passes(_ type: CGEventType, _ e: CGEvent) -> Bool {
        lock.lock(); let r = recorder, t = tap; lock.unlock()
        // 조금만 늦어도 맥이 길목을 닫는다. 허용을 거둔 뒤에 다시 열면 모든 앱의 키보드가 막힐 수 있다.
        if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput { if let t, Trust.now == .all { CGEvent.tapEnable(tap: t.port, enable: true) }; return true }
        guard let r, e.getIntegerValueField(.eventSourceUserData) != Keyboard.mark else { return true }
        let code = UInt16(truncatingIfNeeded: e.getIntegerValueField(.keyboardEventKeycode))
        return switch type { case .keyDown: !r.feed(.down(code)); case .keyUp: !r.feed(.up(code)); case .flagsChanged: !r.feed(.flags(code, e.flags.rawValue)); default: true }
    }
}
