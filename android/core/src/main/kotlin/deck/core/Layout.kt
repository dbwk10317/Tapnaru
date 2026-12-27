package deck.core

import kotlinx.serialization.Serializable

/** 사용자가 바꾼 칸 하나. action이 null이면 비운 칸이다. */
@Serializable data class Cell(
    val action: String?,
    val label: String? = null,
    val icon: String? = null,
    /** "repeat" 또는 길게 누르면 실행할 동작 */
    val hold: String? = null,
    val double: String? = null,
    /** 이름을 컴퓨터만 아는 것(장면, 앱, 기록한 단축키)을 놓았을 때의 이름. 컴퓨터가 알려 줄 수 없는 동안 보인다. */
    val name: String? = null,
    /** 연속 동작(action이 [Steps.RUN])이면 차례대로 할 일 */
    val steps: List<Step>? = null,
) {
    /** 이 칸이 쓰는, 사용자가 기록한 단축키 */
    val user get() = (listOfNotNull(action, hold, double) + steps.orEmpty().map { it.action }).filter { it.startsWith("user.") }
}

/** 칸의 자리. cell은 1~12 */
data class Place(val mode: String, val page: Int, val cell: Int) {
    override fun toString() = "$mode/$page/$cell"
    companion object {
        fun of(text: String): Place? = text.split('/').takeIf { it.size == 3 }?.let { (m, p, c) ->
            Place(m, p.toIntOrNull() ?: return null, c.toIntOrNull() ?: return null).takeIf { it.page in 0..2 && it.cell in 1..12 }
        }
    }
}

/**
 * 한 컴퓨터의 한 앱에 대한 사용자 배열. 팩의 기본 배열과 다른 칸만 갖는다.
 * 팩이 새 판으로 바뀌어도 사용자가 손대지 않은 칸만 새 배치를 따른다.
 */
@Serializable data class Profile(val cells: Map<String, Cell> = emptyMap(), val versions: List<Version> = emptyList()) {
    @Serializable data class Version(val id: String, val at: Long, val summary: Text, val cells: Map<String, Cell>)

    val customKeys get() = cells.size

    /** 새 판을 기록한다. 되돌리기도 새 판으로 남는다. */
    fun commit(next: Map<String, Cell>, id: String, at: Long, summary: Text): Profile {
        val first = if (versions.isEmpty()) listOf(Version("$id-0", at, Text("처음 배열", "Original"), cells)) else versions
        return Profile(next, (listOf(Version(id, at, summary, next)) + first).take(KEEP))
    }
    companion object { const val KEEP = 10 }
}

/**
 * 팩의 기본 배열에서 때마다 달라지는 자리를 채우는 것. programs는 기본 덱의 프로그램 자리에 차례로 놓이는 앱이다. 아직 모르면 null이고 자리는 비어 있다.
 * agents는 사용량을 읽을 수 있는 에이전트, lists는 사용자가 앱에서 만든 것(팩 → 장면)이다. name은 앱을 여는 동작이나 기록한 단축키의 이름을 답한다.
 */
class Fill(val programs: List<String>? = null, val agents: Collection<String> = emptyList(), val lists: Map<String, List<FromHost.Live.Choice>> = emptyMap(), val name: (id: String) -> String? = { null }) {
    companion object { val NONE = Fill() }
}

/** 팩의 기본 배열에 사용자 배열을 얹은 결과 */
class Layout(val pack: Pack, val cells: Map<String, Cell>, private val fill: Fill = Fill.NONE) {
    fun mode(id: String?): PackMode = pack.modes.firstOrNull { it.id == id } ?: pack.modes.first()
    /** 앱 연동이 알려 준 상태 이름의 모드. 팩이 모르는 상태면 null */
    fun linked(state: String?): PackMode? = pack.modes.firstOrNull { state != null && state in it.link }

    /** 키가 하나라도 있는 쪽까지. 채울 것이 없어 첫 쪽과 똑같아진 쪽은 세지 않는다. 편집 중에는 빈 쪽 하나를 더 보여 준다. */
    fun pages(mode: String, editing: Boolean): Int {
        fun sheet(page: Int) = (1..12).map { n -> at(Place(mode, page, n)).takeIf { it?.action != null } }
        val first = sheet(0); val last = (2 downTo 1).firstOrNull { page -> sheet(page).let { s -> s.any { it != null } && (editing || s != first) } } ?: 0
        return (last + 1 + if (editing) 1 else 0).coerceIn(1, 3)
    }

    fun at(place: Place): Cell? = cells[place.toString()] ?: preset(place)
    fun custom(place: Place) = cells.containsKey(place.toString())

    private fun preset(place: Place): Cell? {
        val name = mode(place.mode).takeIf { it.id == place.mode }?.pages?.getOrNull(place.page)?.cells?.getOrNull(place.cell - 1) ?: return null
        if (':' !in name) return cell(Packs.full(pack, name))
        // 사용량을 읽을 컴퓨터가 없거나 그만큼 만든 장면이 없으면 | 뒤에 적은 동작이 대신 온다.
        val seat = name.substringBefore('|'); val spare = name.substringAfter('|', "").ifEmpty { null }
        if (seat.startsWith(PROGRAM)) {
            val n = seat.removePrefix(PROGRAM).toInt() - 1
            return program(n) ?: spare?.let { cell(Packs.full(pack, it)) }
        }
        val id = if (Agents.cell(seat)) seat.takeIf { it.removePrefix(Agents.CELL) in fill.agents } else fill.lists[pack.id]?.getOrNull(seat.substringAfter(':').toInt() - 1)?.let { Packs.full(pack, seat.substringBefore(':')) + ":" + it.ref }
        return (id ?: spare?.let { Packs.full(pack, it) })?.let(::cell)
    }
    /** 이 배열 대신 next를 놓으면 달라지는 칸. 장면의 이름은 앱이 알려 주는 것이라 견주지 않는다. */
    fun differs(next: Layout): List<Place> {
        fun Layout.look(p: Place) = at(p)?.takeIf { it.action != null }?.let { c -> c.copy(name = null, steps = c.steps?.map { it.copy(name = null) }) }
        return pack.modes.flatMap { m -> (0..2).flatMap { page -> (1..12).map { Place(m.id, page, it) } } }.filter { look(it) != next.look(it) }
    }
    /** 이 동작을 놓은 칸 */
    fun cell(id: String) = Cell(id, hold = Packs.hold(id), name = Packs.choice(id).let { ref -> if (ref != null) fill.lists[id.substringBefore('.')]?.firstOrNull { it.ref == ref }?.name else if (told(id)) fill.name(id) else null })

    /** 채울 앱이 떨어진 첫 자리에는 앱을 더 고르는 키가 선다. 그 뒤는 팩이 정한 공통 키를 쓴다. */
    private fun program(n: Int): Cell? = fill.programs?.let { all -> all.getOrNull(n)?.let { cell(Compose.OPEN + it) } ?: Cell(Compose.ADD).takeIf { n == all.size } }

    /** 강조할 칸. 사용자가 바꾼 칸은 강조하지 않는다. */
    fun lead(mode: String, page: Int): Int? = mode(mode).takeIf { it.id == mode }?.pages?.getOrNull(page)?.lead?.takeIf { !custom(Place(mode, page, it)) }

    fun with(place: Place, cell: Cell): Map<String, Cell> = if (cell == preset(place) || cell.action == null && preset(place) == null) cells - place.toString() else cells + (place.toString() to cell)

    companion object {
        /** 팩의 배열에서 프로그램이 들어갈 자리. 뒤에 1부터 센 차례가 붙는다. */
        const val PROGRAM = "program:"
        /** 길게 눌러야 하는 동작인가. 켜져 있을 때만 그런 동작도 마찬가지로 다룬다. */
        fun heavy(id: String) = Packs.action(id).let { it?.gesture == "hold" || it?.lit?.gesture == "hold" }
        /** 이름을 컴퓨터가 알려 주어야 아는 동작인가 */
        private fun told(id: String) = Packs.choice(id) != null || Compose.opens(id) || Compose.decks(id) || Transfer.user(id)
        /** 다른 누르기를 얹을 수 있는 칸인가 */
        fun plain(id: String) = !heavy(id) && !Agents.cell(id) && id != Steps.RUN

        /**
         * 이 판이 이해하는 배열로 고친다. 모르는 동작이 있던 칸은 비운다. 그 자리에 다른 동작이 몰래 들어서면 손이 기억하는 대로 눌렀을 때 엉뚱한 일이 벌어진다.
         * 아직 승인하지 않은 사용자 단축키, 지금은 없는 앱이나 장면의 자리는 지킨다. 어느 팩의 배열인지 모르면(null) 모드는 따지지 않는다.
         * 연속 동작은 단계 하나라도 모르면 통째로 비운다. 빠진 채로 나머지를 하면 다른 일이 된다.
         */
        fun sane(pack: Pack?, cells: Map<String, Cell>): Map<String, Cell> {
            fun name(id: String, name: String?) = name?.takeIf { told(id) }?.let { tidy(it, LiveLimits.NAME) }?.ifEmpty { null }
            fun fine(id: String) = Packs.action(id)?.let { !it.list || Packs.choice(id)?.let(Proof::plain) == true } ?: (Transfer.user(id) || Compose.opens(id) || Compose.decks(id))
            return cells.filterKeys { place -> Place.of(place).let { p -> p != null && p.toString() == place && (pack == null || pack.modes.any { it.id == p.mode }) } }.mapValues { (_, c) ->
                if (c.action == Steps.RUN) return@mapValues if (c.steps.isNullOrEmpty() || c.steps.size > Steps.MOST || c.steps.any { Steps.of(it.action) == null }) Cell(null)
                    else Cell(c.action, c.label?.let { tidy(it, Draft.LABEL) }?.ifEmpty { null }, c.icon?.takeIf(Icons::known), steps = c.steps.map { s -> s.copy(name = name(s.action, s.name)) })
                if (c.action == null || !fine(c.action) && Agents.name(c.action) == null) return@mapValues Cell(null)
                val plain = plain(c.action)
                c.copy(
                    label = c.label?.let { tidy(it, Draft.LABEL) }?.ifEmpty { null }, icon = c.icon?.takeIf(Icons::known),
                    hold = c.hold?.takeIf { plain && (it == "repeat" || fine(it)) }, double = c.double?.takeIf { plain && fine(it) && !heavy(it) },
                    name = name(c.action, c.name), steps = null,
                )
            }
        }
    }
}

/** 편집 중인 초안. 저장하기 전에는 기기에도 컴퓨터에도 영향을 주지 않는다. */
class Draft(val host: String, val app: String, val name: Text, val pack: Pack, private val original: Map<String, Cell>, private val fill: Fill = Fill.NONE) {
    val key get() = "$host|$app"
    var cells = original; private set
    private val undo = ArrayDeque<Map<String, Cell>>()
    private val redo = ArrayDeque<Map<String, Cell>>()
    val canUndo get() = undo.isNotEmpty()
    val canRedo get() = redo.isNotEmpty()
    val dirty get() = cells != original
    val layout get() = layout(cells)
    private fun layout(cells: Map<String, Cell>) = Layout(pack, cells, fill)
    /** 앱을 더 고르는 키는 사용자가 놓은 것이 아니다. 편집할 때는 빈 칸이다. */
    private fun held(p: Place) = layout.at(p)?.takeIf { it.action != Compose.ADD } ?: Cell(null)

    private fun apply(next: Map<String, Cell>) {
        if (next == cells) return
        undo.addLast(cells); if (undo.size > 100) undo.removeFirst()
        redo.clear(); cells = next
    }
    fun undo() { undo.removeLastOrNull()?.let { redo.addLast(cells); cells = it } }
    fun redo() { redo.removeLastOrNull()?.let { undo.addLast(cells); cells = it } }

    // 제안에 없는 칸과 손으로 편집한 칸은 그대로 둔다. 한 번에 되돌린다.
    fun starter(changes: List<Starter.Change>) {
        apply(changes.fold(cells) { next, change ->
            val at = Place("edit", 0, change.cell)
            val l = layout(next)
            if (l.custom(at)) next else l.with(at, l.cell(change.action))
        })
    }

    fun swap(mode: String, page: Int, a: Int, b: Int) {
        if (a == b || a !in 1..12 || b !in 1..12) return
        val pa = Place(mode, page, a); val pb = Place(mode, page, b)
        val ca = held(pa); val cb = held(pb)
        apply(layout(layout.with(pa, cb)).with(pb, ca))
    }
    fun assign(place: Place, action: String?) = apply(layout.with(place, action?.let(layout::cell) ?: Cell(null)))
    /** 단계를 통째로 바꾼다. 연속 동작이 아니던 칸이면 연속 동작이 되고, 단계가 없으면 빈 칸이 된다. */
    fun steps(place: Place, ids: List<String>) {
        val c = layout.at(place)?.takeIf { it.action == Steps.RUN } ?: Cell(Steps.RUN)
        // 이미 있던 단계의 이름은 지금 컴퓨터가 알려 주지 못해도 남는다.
        val steps = ids.map { id -> layout.cell(id).name.let { name -> Step(id, name ?: c.steps?.firstOrNull { it.action == id }?.name) } }
        apply(layout.with(place, if (steps.isEmpty()) Cell(null) else c.copy(steps = steps)))
    }
    /** null이면 그대로 두고, 빈 글자면 동작이 정한 이름과 그림으로 돌아간다. */
    fun style(place: Place, label: String?, icon: String?) {
        val c = layout.at(place)?.takeUnless { Agents.cell(it.action) } ?: return
        apply(layout.with(place, c.copy(label = if (label == null) c.label else tidy(label, LABEL).ifEmpty { null }, icon = if (icon == null) c.icon else icon.ifEmpty { null })))
    }
    fun gesture(place: Place, hold: String?, double: String?) {
        val c = layout.at(place) ?: return
        apply(layout.with(place, c.copy(hold = hold, double = double)))
    }
    fun reset() = apply(emptyMap())
    fun restore(cells: Map<String, Cell>) = apply(cells)

    fun summary(): Text {
        val n = (cells.keys + original.keys).count { cells[it] != original[it] }
        return if (cells.isEmpty()) Text("기본 배열로 되돌림", "Reset to default") else Text("키 ${n}개 변경", if (n == 1) "1 key changed" else "$n keys changed")
    }
    companion object { const val LABEL = 24 }
}
