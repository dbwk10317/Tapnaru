import DeckCore

/// 다른 앱에 묻고 키를 넣는 것을 맥이 어디까지 허용했는가. macOS 27.3부터는 일부 앱만 고를 수 있다(some).
/// 그때 맥에 넣은 키는 앞에 있는 앱이 고른 앱이어도 소리 없이 사라진다. 고른 앱의 프로세스에 직접 넣어야 간다.
package enum Grant { case none, some, all }

/// 맥에 묻고 부탁하는 일. 판단은 하지 않고, 묻는 대로 답하고 시키는 대로 한다. 따로 적지 않은 것은 판단하는 줄에서 부르므로 곧바로 돌아와야 한다.
/// 시간이 걸릴 수 있는 일은 뒤에서 하고 done으로 알린다. done은 어느 스레드에서 불러도 되고, 꼭 한 번 부른다.
package protocol Mac: AnyObject {
    /// 한 번 부른다. 이때부터 달라진 것을 알린다.
    func begin(_ ears: MacEars)
    func end()

    // ── 이 컴퓨터 ──

    /// 배터리가 있는가
    var laptop: Bool { get }
    /// 화면이 잠겼거나 다른 사용자의 차례인가, 화면이 꺼졌는가
    func session() -> (locked: Bool, dark: Bool)
    /// 키보드나 마우스가 마지막으로 움직인 때(Uptime). 프로그램이 넣은 것이 섞일 수 있다.
    func touched() -> Int64
    /// 마지막으로 잰 부하. 한동안 묻지 않았으면 다음 물음부터 새 값이 나온다.
    func load() -> Metrics
    /// 일이 있는 동안 맥이 이 프로그램을 재우지 않게 한다.
    func engaged(_ on: Bool)
    /// 꽂혀 있는 USB 장치의 번호. 꽂힐 때마다 새 번호가 붙는다.
    func usb() -> [UInt64]
    /// USB 장치 하나. 막 떨어졌으면 nil
    func usb(_ entry: UInt64) -> Ports.Fact?

    // ── 앞에 있는 앱 ──

    /// 다른 앱에 묻고 키를 넣어도 되는가
    func granted() -> Grant
    /// 앞에 있다고 맥이 알려 준 앱. 앱에 묻지 않는다. 어느 스레드에서나 부른다.
    func ahead() -> Scene.App?
    /// 지금 키를 받는 앱에 직접 묻는다. 앱이 바쁘면 걸리므로 전용 줄(Eyes)에서만 부른다.
    func scene() -> Scene
    /// 창이 아직 화면에 있는가. 앱에 묻지 않는다.
    func stays(_ key: Foreground.Key) -> Bool
    /// 한글처럼 글자를 조합하는 입력 상태인가
    func ime() -> Bool
    /// 실제 키보드에서 눌려 있는 수정 키의 비트
    func flags() -> UInt64

    // ── 부탁 ──

    /// 키를 차례대로 넣는다. to가 없으면 키보드로 누른 것처럼 맥에 넣고, 있으면 그 앱에만 넣는다. 거짓이면 넣을 수 없었다.
    func press(_ strokes: [Stroke], to: Int32?) -> Bool
    /// 재생 키(NX_KEYTYPE)를 눌렀다 뗀다.
    func media(_ key: Int32) -> Bool
    /// 지금 자판의 글자 자리. 한글처럼 조합하는 입력 상태면 단축키가 따르는 라틴 자판의 것이다.
    func places() -> KeyPlaces
    /// 사용자가 시스템 설정에서 바꾼 단축키(AppleSymbolicHotKeys)
    func shortcuts() -> [String: Any]?
    /// 쓸 수 있는 화면. 첫 화면이 앞에 온다.
    func screens() -> [Panes.Screen]
    /// 창을 옮긴다. 옮긴 뒤에 놓인 자리를 알려 준다. 옮길 수 없는 창이면 nil
    func arrange(_ key: Foreground.Key, _ to: Box, _ done: @escaping (Box?) -> Void)
    func minimize(_ key: Foreground.Key, _ done: @escaping (Bool) -> Void)
    /// 그 창을 앞으로 가져온다. 거짓이면 그럴 수 없었다. 창이 없는 앱이면 앱을 가져온다.
    func raise(_ key: Foreground.Key, _ done: @escaping (Bool) -> Void)
    /// 실행 중인 앱만 앞으로 가져온다. 종료했으면 nil, 전환이 거절되면 false.
    func focus(_ program: Program, _ done: @escaping (Bool?) -> Void)
    /// 앱이나 폴더, 시스템 설정의 한 칸(x-apple.systempreferences:)을 연다. true는 앞에 나왔다, nil은 켜는 중이다, false는 열 수 없다.
    func open(_ what: String, _ done: @escaping (Bool?) -> Void)
    /// 앞에 있는 앱의 메뉴에서 받아쓰기 시작을 고른다. 그런 메뉴가 없으면 거짓
    func dictate(_ done: @escaping (Bool) -> Void)
    /// 음량, 음소거, 마이크. device는 소리 장치의 id. 그사이 다른 장치를 쓰게 됐으면 바꾸지 않고 거짓이라고 한다.
    func sound(_ name: String, _ device: String, _ a: ToHost.Args, _ done: @escaping (Bool) -> Void)

    // ── 이 컴퓨터의 키보드 ──

    /// 확인하는 키를 듣는다. 듣는 동안의 키는 MacEars.key로 온다.
    func listen(_ on: Bool)
    /// 단축키를 기록한다. 누른 키는 앱에 가지 않고 recorder가 정한다. 거짓이면 키를 읽을 수 없다(허용되지 않았다).
    func record(_ recorder: Recorder?) -> Bool
}

/// 맥에서 온 알림. 모두 어느 스레드에서나 부를 수 있다. 다시 볼 때를 알려 줄 뿐이고, 무엇이 달라졌는지는 새로 묻는다.
package struct MacEars {
    /// 앞의 앱이나 창, 글자 칸, 메뉴가 달라졌을 수 있다.
    package let stirred: () -> Void
    /// USB 장치나 그 기능이 붙거나 떨어졌다.
    package let plugged: () -> Void
    /// 소리 장치나 음량이 달라졌다.
    package let heard: (Sounds.Fact) -> Void
    /// 잠기거나 풀렸다. 화면이 꺼지거나 켜졌다. 입력기가 바뀌었다.
    package let changed: () -> Void
    /// 절전에 들어간다. 깨어났다.
    package let sleep: () -> Void, wake: () -> Void
    /// 키보드의 키 하나. usage는 USB가 정한 번호, at은 그 키보드가 꽂힌 자리(내장 키보드면 nil)
    package let key: (_ usage: UInt16, _ up: Bool, _ at: UInt32?) -> Void
    package init(stirred: @escaping () -> Void, plugged: @escaping () -> Void, heard: @escaping (Sounds.Fact) -> Void, changed: @escaping () -> Void, sleep: @escaping () -> Void, wake: @escaping () -> Void, key: @escaping (UInt16, Bool, UInt32?) -> Void) {
        self.stirred = stirred; self.plugged = plugged; self.heard = heard; self.changed = changed; self.sleep = sleep; self.wake = wake; self.key = key
    }
}
