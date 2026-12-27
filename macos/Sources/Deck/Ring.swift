import CoreFoundation
import Foundation

/// 맥의 알림 가운데 실행 고리(run loop)로만 오는 것을 받는 스레드. 화면 스레드가 메뉴를 펴고 있거나 바빠도 늦지 않는다.
final class Ring {
    private var loop: CFRunLoop!

    init(_ name: String) {
        let ready = DispatchSemaphore(value: 0)
        let thread = Thread { [self] in
            loop = CFRunLoopGetCurrent()
            // 들을 것이 하나도 없으면 고리가 곧바로 끝난다. 울리지 않는 것을 하나 달아 둔다.
            var nothing = CFRunLoopSourceContext(); CFRunLoopAddSource(loop, CFRunLoopSourceCreate(nil, 0, &nothing), .defaultMode)
            ready.signal()
            while true { autoreleasepool { _ = CFRunLoopRunInMode(.defaultMode, 3600, true) } }
        }
        thread.name = name; thread.qualityOfService = .userInteractive; thread.start(); ready.wait()
    }
    func add(_ s: CFRunLoopSource) { CFRunLoopAddSource(loop, s, .defaultMode) }
    func remove(_ s: CFRunLoopSource) { CFRunLoopRemoveSource(loop, s, .defaultMode) }
    /// 이 스레드에서 한다.
    func post(_ work: @escaping () -> Void) { CFRunLoopPerformBlock(loop, CFRunLoopMode.defaultMode.rawValue, work); CFRunLoopWakeUp(loop) }
    /// 이 스레드의 고리에 스스로 다는 것(IOHIDManager)에 준다.
    var raw: CFRunLoop { loop }
}
