package deck.core

import kotlinx.serialization.Serializable

// contract/pack.ts의 형식. 태블릿은 이름·기호·자리를 읽는다. 실제로 보낼 단축키는 컴퓨터가 map으로 알려 준다.

@Serializable data class Pack(
    val format: Int, val id: String, val version: String, val name: Text, val match: PackMatch, val support: String, val palette: String,
    val groups: Map<String, PackGroup>, val actions: Map<String, PackAction>, val modes: List<PackMode>,
    /** 등록하지 않아도 전용 배열을 쓴다. 운영체제에 딸린 앱에만 있다. */
    val always: Boolean = false,
    /** 연동이 이어졌는데 모드를 말하지 않으면 아직 열린 작업이 없는 것이다. */
    val blank: Boolean = false,
    /** 뜻은 같은데 이 앱에서만 조합이 다른 공통 동작. 값이 null이면 이 앱에 없는 동작이다. */
    val common: Map<String, PackChord?> = emptyMap(),
)
@Serializable data class PackMatch(val windows: List<String>, val macos: List<String>) {
    /** 이 팩을 쓰는 프로그램들이 태블릿에서 불리는 이름(windows:chrome). 먼저 적은 것이 으뜸이다. */
    val refs: List<String> get() = windows.map { "windows:" + it.removeSuffix(".exe") } + macos.map { "macos:" + it.substringAfterLast('.').lowercase() }
}
/** 적지 않은 운영체제에서는 공통 조합 그대로다. */
@Serializable data class PackChord(val win: String? = null, val mac: String? = null)
@Serializable data class PackGroup(val ko: String, val en: String, val tone: Int, val extra: Map<String, String>? = null) { val name get() = Text(ko, en, extra) }
@Serializable data class PackAction(
    val label: Text, val icon: String, val group: String, val tone: Int? = null, val scope: String = "app",
    val win: String? = null, val mac: String? = null, val command: Boolean = false, val link: Boolean = false, val host: String? = null, val os: String? = null,
    val modes: List<String>? = null, val gesture: String = "tap", val repeat: Boolean = false, val pair: String? = null, val to: String? = null,
    val lit: PackLit? = null, val list: Boolean = false,
) {
    /** 떨어져서 조종하는 동작. 그 앱이 앞에 없어도 연동으로 실행한다. 지금 모습은 live가 알려 준다. */
    val far get() = scope == "host" && link
}
/** 켜져 있을 때의 이름과 기호. gesture는 그때만 길게 눌러야 하는 동작에 있다. */
@Serializable data class PackLit(val label: Text, val icon: String? = null, val gesture: String? = null)
@Serializable data class PackMode(val id: String, val label: Text, val link: List<String> = emptyList(), val open: Boolean = false, val pages: List<PackPage>)
@Serializable data class PackPage(val lead: Int?, val cells: List<String?>, val shape: String? = null)

object Packs {
    /** 기본 덱에 놓이는 차례이기도 하다. 두 운영체제에 다 있는 앱이 앞이라 컴퓨터가 바뀌어도 자리가 잘 어긋나지 않는다. */
    private val ids = json.decodeFromString<List<String>>(Resources.text("packs.json"))
    val all: Map<String, Pack> = ids.associateWith { json.decodeFromString(Pack.serializer(), Resources.text("packs/$it.json")) }
    val common = all.getValue("common")
    /** 떨어져서 조종하는 동작이 있는 앱 */
    val far = all.values.filter { p -> p.actions.values.any { it.far } }
    /** 앱을 앞으로 부르지 않고 배열만 펼칠 수 있는 앱인가. ref는 태블릿에서 불리는 이름이다. */
    fun spreads(ref: String) = far.any { ref in it.match.refs }
    /** 앱이 뒤에 있어도 쓸 수 있는 모드. 떨어져서 조종하는 동작이 놓인 모드다. */
    fun distant(pack: Pack, mode: PackMode) = mode.pages.any { s -> s.cells.any { it != null && pack.actions[it.substringBefore(':')]?.far == true } }

    /** 아는 앱이면 그 팩, 모르거나 배열이 없는 팩이면 공통 배열 */
    fun layout(pack: String?): Pack = pack?.let(all::get)?.takeIf { it.modes.isNotEmpty() } ?: common

    /** 제 단축키 표가 따로 있는 앱인가. 쓰기로 했거나 공통 동작의 조합이 다른 앱이다. 나머지는 모두 공통 표 하나를 함께 쓴다. */
    fun apart(app: Focus.App) = app.state == "active" || all[app.pack]?.common?.isNotEmpty() == true

    /** 사용자가 아직 정하지 않은 앱의 상태 */
    fun initial(pack: String?) = if (all[pack]?.always == true) "active" else "available"

    /**
     * 기본 덱에 저절로 놓이는 앱인가. 쓰기로 한 앱과, 깔려 있는 앱 가운데 배열이 준비된 것이다.
     * 같은 배열을 쓰는 앱이 여럿이면(Chrome과 Edge) 으뜸 하나만 놓는다. 나머지는 쓰기로 해야 놓인다.
     */
    fun offered(a: App, apps: List<App>): Boolean {
        val p = all[a.pack]
        if (p?.id == "files") return false
        if (a.state != "available") return a.state == "active"
        if (p == null || p.modes.isEmpty()) return false
        val refs = p.match.refs; fun rank(x: App) = refs.indexOf(x.ref).let { if (it < 0) refs.size else it }
        return apps.none { it.pack == a.pack && (it.state == "active" || it.state == "available") && rank(it) < rank(a) }
    }
    /**
     * 기본 덱에 놓이는 차례. 한 번 정한 차례는 바뀌지 않고 새로 본 앱은 뒤에 붙는다. 앱이 잠시 목록에서 빠져도 제자리로 돌아온다.
     * 같은 배열을 쓰는 앱의 으뜸이 바뀌면(Edge만 있던 곳에 Chrome을 깔면) 새 으뜸이 물러난 앱의 자리를 이어받는다. 뒤의 자리가 밀리지 않는다.
     * 처음 정할 때는 다른 컴퓨터의 차례(other)를 따른다. 같은 프로그램은 어느 컴퓨터에서나 같은 자리에 있고, 저쪽에만 있는 앱의 자리에는 이쪽에만 있는 앱이 온다.
     */
    fun order(old: List<Program>, apps: List<App>, other: List<Program> = emptyList()): List<Program> {
        val known = old.mapTo(HashSet()) { it.ref }; val here = apps.filter { offered(it, apps) }; val shown = here.mapTo(HashSet()) { it.ref }
        val fresh = here.filter { it.ref !in known }.sortedBy { a -> ids.indexOf(a.pack).let { if (it < 0) ids.size else it } }.mapTo(ArrayList()) { Program(it.ref, it.pack) }
        val next = if (old.isEmpty()) {
            val same = other.map { o -> fresh.firstOrNull { it.pack != null && it.pack == o.pack }?.also { fresh -= it } }
            same.mapNotNull { it ?: fresh.removeFirstOrNull() } + fresh
        } else old.map { p -> if (p.ref in shown || all[p.pack]?.modes.isNullOrEmpty()) p else fresh.firstOrNull { it.pack == p.pack }?.also { fresh -= it } ?: p } + fresh
        return if (next.size <= PROGRAMS) next else apps.mapTo(HashSet()) { it.ref }.let { all -> next.filter { it.ref in all } }.take(PROGRAMS)
    }
    private const val PROGRAMS = 200

    /** 팩 안에서 쓰는 이름(move, common.save)을 온전한 이름으로 */
    fun full(pack: Pack, name: String) = if ('.' in name) name else "${pack.id}.$name"

    /** 'obs.scene:<ref>'처럼 뒤에 붙은 것은 사용자가 앱에서 만든 것(장면)을 가리킨다. */
    fun action(id: String): PackAction? {
        val dot = id.indexOf('.')
        if (dot < 0) return null
        val name = id.substring(dot + 1); val a = all[id.substring(0, dot)]?.actions?.get(name.substringBefore(':'))
        return a?.takeIf { it.list || ':' !in name }
    }
    /** 사용자가 앱에서 만든 것을 고르는 칸이면 그 가운데 어느 것인가 */
    fun choice(id: String?): String? = id?.takeIf { ':' in it && action(it)?.list == true }?.substringAfter(':')
    /** 떨어져서 조종하는 동작이면 그 앱의 팩 */
    fun owner(id: String): Pack? = if (action(id)?.far == true) all[id.substringBefore('.')] else null
    /** 칸에 놓을 때부터 길게 누르기에 붙는 것. 반복이거나 짝 동작이다. 떨어져서 조종하는 앱을 여는 칸이면 앱은 뒤에 두고 배열만 펼치는 것이 붙는다. */
    fun hold(id: String): String? {
        if (Compose.opens(id)) return id.removePrefix(Compose.OPEN).takeIf(::spreads)?.let { Compose.DECK + it }
        val a = action(id) ?: return null
        return if (a.repeat) "repeat" else a.pair?.let { full(all.getValue(id.substringBefore('.')), it) }
    }
    /** pack의 앱에서 이 동작을 하는 단축키. 공통 동작은 앱마다 조합이 다를 수 있다. 없으면 null */
    fun chord(id: String, pack: String?, os: Os): String? {
        val a = action(id) ?: return null
        val own = differs(id, pack)?.let { it.value ?: return null }
        return if (os == Os.WINDOWS) own?.win ?: a.win else own?.mac ?: a.mac
    }
    /** 공통 동작인데 이 앱에는 없다. */
    fun absent(id: String, pack: String?) = differs(id, pack).let { it != null && it.value == null }
    private fun differs(id: String, pack: String?) = if (id.startsWith("common.")) all[pack]?.common?.entries?.firstOrNull { it.key == id.substringAfter('.') } else null
    fun group(id: String): PackGroup? = action(id)?.let { all.getValue(id.substringBefore('.')).groups[it.group] }
}
