/// 앞에 있는 창. window는 창마다 다른 값이고, root는 대화상자나 패널이면 그것이 딸린 창이다. link와 mode는 그 앱의 연동이 알려 준 상태
package struct Front {
    package let window: AnyHashable, root: AnyHashable, ref: String, name: String, pack: String?, link: String, mode: String?
    package init(window: AnyHashable, ref: String, name: String, pack: String?, link: String = "none", mode: String? = nil, root: AnyHashable? = nil) { self.window = window; self.root = root ?? window; self.ref = ref; self.name = name; self.pack = pack; self.link = link; self.mode = mode }
}
/// 설치됐거나 켜져 있는 앱
package struct Seen: Equatable, Sendable {
    package let ref: String, name: String, pack: String?, running: Bool, icon: Bool, link: String?
    package init(ref: String, name: String, pack: String?, running: Bool, icon: Bool = true, link: String? = nil) { self.ref = ref; self.name = name; self.pack = pack; self.running = running; self.icon = icon; self.link = link }
}
/// 지금의 소리. report의 shared와 speaker는 비워 두면 Host가 채운다.
/// node는 지금 출력이 달린 USB 장치(Machine.devices의 id와 같은 값), nodes는 쓸 수 있는 모든 출력이 달린 USB 장치
package struct Heard {
    package let report: AudioReport, node: String?, nodes: Set<String>
    package init(report: AudioReport, node: String?, nodes: Set<String>) { self.report = report; self.node = node; self.nodes = nodes }
}
/// 실행한 결과. state는 sent, done, cancelled, failed. key는 눌려 있어서 막은 수정 키
package struct Done: Equatable, Sendable {
    package let state: String, code: String?, key: String?
    package init(_ state: String, code: String? = nil, key: String? = nil) { self.state = state; self.code = code; self.key = key }
}

/// 운영체제에 묻고 부탁하는 일. 물을 때마다 새로 읽는다. 명령마다 부르므로 앞서 읽은 것이 그대로인지 확인하는 정도로 빨라야 한다.
package protocol Machine: AnyObject {
    var card: HostCard { get }
    /// 절전 시간까지 흐르는 단조 시계(ms)
    func now() -> Int64
    /// 달력의 시각(epoch ms). 기록과 목록에 보일 때만 쓴다.
    func wall() -> Int64
    /// 창에 쓰는 말. ko 또는 en
    func lang() -> String
    /// ready, offline, blocked(방화벽이 막음)
    func network() -> String
    func random() -> String
    func addresses() -> [String]
    func features() -> [String]
    func devices() -> [UsbNode]
    /// ready, locked, asleep
    func screen() -> String
    func front() -> Front?
    /// lock은 언제나 새로 읽는다. exact면 글자 칸과 한글 상태도 지금 그 앱에 물어본다. 답이 없으면 막힌 것으로 본다.
    /// exact가 아니면 text와 ime는 마지막으로 살핀 값이어도 된다. 문자 단축키가 아니면 쓰지 않는 값이다.
    func input(exact: Bool) -> Input
    /// 실제 키보드에서 눌려 있는 수정 키
    func held() -> [String]
    func audio() -> Heard
    func apps() -> [Seen]
    func icon(_ app: String) -> String?
    /// 떨어져서 조종하는 앱에 있는 것(장면)의 지금 모습. base64 JPEG를 done으로 한 번만 알린다. 찍을 수 없으면 nil
    func shot(_ pack: String, _ item: String, _ done: @escaping (String?) -> Void)
    func metrics() -> Metrics?
    /// 결과는 done으로 한 번만 알린다. 앱이 답해야 아는 일이면 나중에 알려도 된다. 답이 없어도 태블릿이 기다리는 시간 안에는 알린다.
    func execute(_ how: Way, _ action: ToHost.Action, _ done: @escaping (Done) -> Void)
    /// 사용자가 이 컴퓨터에서 답해야 하는 작은 창. nil이면 닫는다.
    func ask(_ what: Ask?)
}

package enum Ask: Equatable, Sendable {
    /// 직접 고르기. 공유 키보드로 key를 누르면 Host.confirm
    case confirm(tablet: String, key: String)
    /// 단축키 기록. 누른 조합은 Host.captured
    case record(app: String?, label: String)
    /// 여섯 자리 비교. 사용자가 답하면 Host.match
    case compare(tablet: String, code: String)
}

/// 태블릿과 이어진 줄. 여기서 부르는 두 함수는 곧바로 돌아오고, 그 안에서 Host를 부르지 않는다.
package protocol Socket: AnyObject {
    func send(_ text: String)
    func close()
}

/// paired는 등록한 때, seen은 마지막으로 이어져 있던 때(epoch ms)
package struct PairedTablet: Equatable, Sendable, Jsonable, Parsable {
    package let id: String; package var name: String; package let key: String; package var role: String, paired: Int64, seen: Int64?
    package init(id: String, name: String, key: String, role: String, paired: Int64 = 0, seen: Int64? = nil) { self.id = id; self.name = name; self.key = key; self.role = role; self.paired = paired; self.seen = seen }
    package init(json j: Json) throws { id = try j.need("id"); name = try j.need("name"); key = try j.need("key"); role = try j.need("role"); paired = try j.need("paired", or: 0); seen = try j.may("seen") }
    package var json: Json { .object(["id": id, "name": name, "key": key, "role": role, "paired": paired, "seen": seen]) }
}

/// 이 컴퓨터에 남기는 것. 태블릿의 배열은 여기 없다.
package struct HostSaved: Equatable, Sendable, Jsonable, Parsable {
    package var tablets: [PairedTablet] = []
    /// 등록한 앱 → active, excluded, blocked
    package var apps = Ordered<String>()
    /// 등록할 때의 앱 이름. 앱을 지운 뒤에도 목록에 보인다.
    package var names = Ordered<String>()
    package var user = Ordered<UserKey>()
    /// 가져온 단축키. 이 컴퓨터에서 승인하면 user로 옮긴다.
    package var proposals = Ordered<UserKey>()
    package var boundary: Boundary?

    package init() {}
    package init(json j: Json) throws {
        tablets = try j.need("tablets", or: []); apps = try j.need("apps", or: [:]); names = try j.need("names", or: [:])
        user = try j.need("user", or: [:]); proposals = try j.need("proposals", or: [:]); boundary = try j.may("boundary")
    }
    package var json: Json { .object(["tablets": tablets, "apps": apps, "names": names, "user": user, "proposals": proposals, "boundary": boundary]) }

    /// 저장한 글을 읽는다. 빠진 칸은 비었다고 보고 모르는 칸은 무시한다. 읽을 수 없으면 nil
    package static func read(_ text: String) -> HostSaved? { try? HostSaved(json: Json.parse(text)) }
}
