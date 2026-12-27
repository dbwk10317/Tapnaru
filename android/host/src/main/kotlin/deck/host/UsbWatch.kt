package deck.host

import deck.core.CalCount
import deck.core.FromHost
import deck.core.Limits
import deck.core.Usb
import kotlinx.serialization.Serializable

/**
 * USB 장치 하나. 여러 인터페이스로 보이는 장치는 하나로 묶는다.
 * id는 이 컴퓨터에서의 자리와 제품을 합친 값, product는 제품만의 값이다. 둘 다 밖으로 내보내지 않는다.
 */
@Serializable data class UsbNode(val id: String, val parent: String?, val product: String, val kinds: Set<String>)

/** 교정으로 정한 기준. 이 컴퓨터에만 저장한다. */
@Serializable data class Boundary(
    val cal: String, val basis: String,
    /** 통째로 움직이는 허브. basis가 keyboard면 null */
    val hub: Device?,
    val keyboards: List<Device>, val speakers: List<Device>,
) {
    /** only는 교정할 때 이 컴퓨터에 같은 제품이 따로 없었다는 뜻이다. 그러면 자리가 달라져도 알아본다(노트북의 다른 포트에 꽂은 경우). */
    @Serializable data class Device(val id: String, val product: String, val only: Boolean)
}

/**
 * 공유 장치가 지금 이 컴퓨터에 있는지 본다. 교정하는 동안에는 무엇이 함께 움직이는지 찾는다.
 * 시각은 이 컴퓨터의 단조 시계. contract/vectors/usb.json이 기준이다.
 */
class UsbWatch(private var saved: Boundary?, private val report: (FromHost.CalReport) -> Unit, private val save: (Boundary) -> Unit) {
    private var tree: List<UsbNode> = emptyList()
    private var gen = 0L
    val boundary get() = saved

    var usb = Usb(saved?.cal, 0, "unknown", "unknown"); private set
    /** 교정한 자리에 지금 있는 공유 키보드들의 id */
    var keyboards: Set<String> = emptySet(); private set
    /** 공유 스피커가 지금 붙어 있는가. 교정에서 찾지 못했으면 null */
    val speaker: Boolean? get() = saved?.speakers?.takeIf { it.isNotEmpty() }?.any { find(it) != null }
    /** 지금 붙어 있는 공유 스피커의 id */
    val speakerId: String? get() = saved?.speakers?.firstNotNullOfOrNull { find(it) }?.id
    /** 공유 장치가 이 컴퓨터에 와 있으니 공유 스피커도 있어야 한다. */
    val speakerDue: Boolean get() = saved?.speakers?.isNotEmpty() == true && (usb.hub == "present" || saved?.hub == null && usb.keyboard == "on_path")

    /**
     * 장치 목록을 새로 읽었다. replugged는 그 사이 떨어졌다 다시 붙은 장치의 id. 목록이 같아도 연결은 끊겼던 것이다.
     * 돌려주는 값은 [usb]가 달라졌는지다.
     */
    fun seen(next: List<UsbNode>, now: Long, replugged: Set<String> = emptySet()): Boolean {
        val before = tree
        val same = before == next && replugged.isEmpty()
        if (same) return false
        tree = next
        val basis = saved
        val moved = if (basis == null) {
            fun watched(t: List<UsbNode>) = t.filter { "hub" in it.kinds || "keyboard" in it.kinds }.mapTo(HashSet()) { it.id }
            watched(before) != watched(next) || next.any { it.id in replugged && ("hub" in it.kinds || "keyboard" in it.kinds) }
        } else basisId(basis, before) != basisId(basis, next) || basisId(basis, next).let { it != null && it in replugged }
        if (moved) gen++
        if (run?.old(now) == true) run = null
        run?.changed(now)
        return refresh()
    }

    private fun refresh(): Boolean {
        val b = saved
        val next = if (b == null) Usb(null, gen, "unknown", "unknown") else {
            val hub = hub(b)
            keyboards = if (hub == null && b.hub != null) emptySet() else b.keyboards.mapNotNullTo(LinkedHashSet()) { k -> (if (hub == null) find(k) else under(hub.id, tree).firstOrNull { it.product == k.product })?.id }
            Usb(b.cal, gen, if (b.hub == null) "unknown" else if (hub != null) "present" else "absent", when {
                keyboards.isNotEmpty() -> "on_path"
                hub != null && tree.any { n -> b.keyboards.any { it.product == n.product } } -> "off_path"
                else -> "absent"
            })
        }
        val changed = next != usb
        usb = next
        return changed
    }

    private fun basisId(b: Boundary, t: List<UsbNode>) = if (b.hub != null) hub(b, t)?.id else b.keyboards.firstNotNullOfOrNull { find(it, t) }?.id
    private fun find(d: Boundary.Device, t: List<UsbNode> = tree) = t.firstOrNull { it.id == d.id } ?: if (d.only) t.firstOrNull { it.product == d.product } else null
    /** 다른 포트에 꽂힌 허브는 교정한 키보드까지 그 아래에 있어야 같은 허브로 본다. 나중에 산 같은 허브에 속지 않는다. */
    private fun hub(b: Boundary, t: List<UsbNode> = tree): UsbNode? {
        val d = b.hub ?: return null
        return t.firstOrNull { it.id == d.id } ?: if (!d.only) null else t.firstOrNull { h -> h.product == d.product && under(h.id, t).any { n -> b.keyboards.any { it.product == n.product } } }
    }

    // ── 교정 ──

    private var run: Run? = null
    val wakeAt: Long? get() = run?.settleAt

    fun begin(id: String, now: Long) { run = Run(id, now) }
    fun mark(id: String, leg: Int, now: Long) { run?.takeIf { it.id == id }?.mark(leg, now) }
    fun tick(now: Long) { run?.tick(now) }
    /** 통과했으면 기준을 저장한다. 그 밖에는 앞서 쓰던 기준을 그대로 둔다. */
    fun end(id: String, accept: Boolean, basis: String): Boolean {
        val r = run?.takeIf { it.id == id } ?: return false
        run = null
        if (!accept) return false
        val b = r.boundary(basis) ?: return false
        saved = b; save(b)
        return refresh()
    }

    /** 교정 한 번. 구간마다 앞 구간이 끝났을 때의 모습과 견준다. */
    private inner class Run(val id: String, private val startedAt: Long) {
        private var leg = 0
        private var from = tree
        /** 마지막으로 조용했을 때의 모습. 구간은 이 모습에서 끝난다. 다음 전환이 일찍 시작돼도 섞이지 않는다. */
        private var calm = tree
        /** 지금까지의 모든 구간에서 빠짐없이 오간 장치 */
        private var moving: Map<String, UsbNode>? = null
        private var changedAt = startedAt
        val settleAt: Long? get() = if (calm === tree) null else changedAt + Limits.SETTLE

        fun old(now: Long) = now - startedAt > Limits.CAL
        fun changed(now: Long) { changedAt = now; if (leg > 0) say() }
        fun tick(now: Long) { if (calm !== tree && now >= changedAt + Limits.SETTLE) { calm = tree; if (leg > 0) say() } }

        /** 새 구간. 같은 번호가 다시 오면(다시 이어졌다) 견주는 모습은 그대로 두고 지금 모습만 다시 알린다. */
        fun mark(next: Int, now: Long) {
            if (next > leg) {
                if (leg > 0) { moving = together(calm); from = calm }
                leg = next
            }
            if (calm !== tree && now >= changedAt + Limits.SETTLE) calm = tree
            say()
        }

        private fun gained(to: List<UsbNode>) = to.filter { n -> from.none { it.id == n.id } }
        private fun lost(to: List<UsbNode>) = from.filter { n -> to.none { it.id == n.id } }
        private fun together(to: List<UsbNode>): Map<String, UsbNode> {
            val changed = (gained(to) + lost(to)).associateBy { it.id }
            return moving?.filterKeys(changed::containsKey) ?: changed
        }
        /** 키보드와 같은 때에 붙고 같은 때에 떨어진 장치만. 공유 장치가 떠날 때 나타나는 것은 다른 일로 움직인 것이다. */
        private fun shared(to: List<UsbNode>): Map<String, UsbNode> {
            val all = together(to)
            val here = to.mapTo(HashSet()) { it.id }
            val keyboards = all.values.filter { "keyboard" in it.kinds }
            val key = keyboards.firstOrNull { top(it, all) != null } ?: keyboards.firstOrNull() ?: return all
            return all.filterKeys { (it in here) == (key.id in here) }
        }
        /** 키보드 위쪽에서 함께 움직인 허브 가운데 가장 위의 것 */
        private fun top(keyboard: UsbNode, among: Map<String, UsbNode>): UsbNode? =
            generateSequence(keyboard.parent?.let(among::get)) { h -> h.parent?.let(among::get) }.filter { "hub" in it.kinds }.lastOrNull()
        private fun top(among: Map<String, UsbNode>) = among.values.filter { "keyboard" in it.kinds }.firstNotNullOfOrNull { top(it, among) }

        private fun say() {
            val m = shared(tree)
            fun has(kind: String) = if (m.isEmpty()) null else m.values.any { kind in it.kinds }
            report(FromHost.CalReport(id, leg, calm === tree, count(gained(tree)), count(lost(tree)), if (m.isEmpty()) null else top(m) != null, has("keyboard"), has("speaker"), has("tablet")))
        }

        fun boundary(basis: String): Boundary? {
            val m = shared(calm)
            val all = (calm + from).distinctBy { it.id }
            fun device(n: UsbNode) = Boundary.Device(n.id, n.product, only = all.none { it.product == n.product && it.id !in m })
            val hub = if (basis == "hub") top(m) ?: return null else null
            val keyboards = (if (hub == null) m.values else under(hub.id, m.values)).filter { "keyboard" in it.kinds }.map(::device)
            if (keyboards.isEmpty()) return null
            return Boundary(id, basis, hub?.let(::device), keyboards, m.values.filter { "speaker" in it.kinds }.map(::device))
        }
    }

    companion object {
        private fun under(root: String, nodes: Collection<UsbNode>): List<UsbNode> {
            val parents = nodes.associateBy({ it.id }, { it.parent })
            return nodes.filter { n -> generateSequence(n.parent) { parents[it] }.any { it == root } }
        }
        private fun count(nodes: List<UsbNode>): CalCount {
            fun of(kind: String) = nodes.count { kind in it.kinds }
            return CalCount(of("hub"), of("keyboard"), of("mouse"), of("speaker"), nodes.count { n -> n.kinds.none { it in COUNTED } })
        }
        private val COUNTED = setOf("hub", "keyboard", "mouse", "speaker")
    }
}
