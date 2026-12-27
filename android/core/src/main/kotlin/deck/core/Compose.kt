package deck.core

/** 태블릿이 알고 있는 컴퓨터 한 대의 지금 상태 */
class HostState(val id: String, val os: Os) {
    var name = ""
    var session = ""
    var focus: Focus? = null
    var input = Input(text = false, ime = false, lock = null)
    var audio: AudioReport? = null
    val maps = LinkedHashMap<Int, FromHost.ActionMap>()
    var apps: List<App> = emptyList()
    private val lives = HashMap<String, FromHost.Live>()
    /** 이번 세션에서 모습을 알려 준 앱 */
    private val told = HashSet<String>()
    val map: FromHost.ActionMap? get() = focus?.let { maps[it.map] }
    /** 떨어져서 조종하는 앱의 지금 모습. 새로 받을 때까지는 앞서 받은 것이 남아 흐린 배열의 이름이 바뀌지 않는다. */
    fun live(pack: String?): FromHost.Live? = lives[pack]
    /** 앞에 있지 않은 앱은 마지막으로 받은 표를 쓴다(편집하거나 잠긴 배열을 보여 줄 때). ref가 null이면 공통 배열 */
    fun mapOf(ref: String?): FromHost.ActionMap? = maps.values.lastOrNull { it.ref == ref }

    /** 새 세션이다. 앞 세션에서 본 것은 앱 목록과 떨어져서 조종하는 앱의 모습 말고는 모두 버린다. */
    fun begin(session: String) { this.session = session; lost(); maps.clear(); told.clear() }
    /** 전체 상태를 다 받았다. 그 전에 모습을 알려 주지 않은 앱은 이 컴퓨터가 모르는 앱이다. */
    fun whole() { lives.keys.retainAll(told) }
    /** 지금 상태를 모른다. 단축키 표는 잠긴 배열을 그대로 보여 주려고 남긴다. */
    fun lost() { focus = null; input = Input(false, false, null); audio = null }
    /** 앱마다 새 표 하나만 남긴다(지금 쓰는 표는 바뀔 때까지 함께 둔다). 말이 되지 않을 만큼 많으면 false */
    fun put(map: FromHost.ActionMap): Boolean {
        maps.values.removeIf { it.ref == map.ref && it.rev != focus?.map }
        maps[map.rev] = map
        return maps.size <= MAPS
    }
    fun put(live: FromHost.Live) {
        if (Packs.far.none { it.id == live.pack }) return
        told += live.pack
        lives[live.pack] = live.copy(list = live.list.filter { Proof.plain(it.ref) }.distinctBy { it.ref }.take(LiveLimits.LIST).map { it.copy(name = tidy(it.name, LiveLimits.NAME)) })
    }
    private companion object { const val MAPS = 512 }
}

/** 화면에 놓인 칸 하나가 실제로 하는 일 */
data class Target(val action: String, val args: Args? = null, val scope: String)

/**
 * 배열 하나를 그리는 데 필요한 모든 것. 같은 입력이면 언제나 같은 배열이 나온다.
 * 키를 누를 수 있는지는 여기서 정하고, 컴퓨터가 실행하기 직전에 같은 조건을 다시 검사한다.
 */
class Compose(
    private val host: HostState,
    private val map: FromHost.ActionMap?,
    private val appName: Text,
    /** 이 배열을 쓰는 앱의 팩. 배열이 없는 팩이면 layout은 공통 배열이다. */
    private val pack: String?,
    private val layout: Layout,
    private val mode: String,
    private val page: Int,
    /** 배열 전체를 잠그는 이유(제어권 없음, 전환 중 등). null이면 칸마다 따로 본다. */
    private val lock: Reason? = null,
    /** 앞에 있는 앱과 이 배열의 앱이 다르다(고정). */
    private val away: Boolean = false,
    /** map이 이 앱의 것이 아니라 공통 표다. 이 앱의 표는 아직 오지 않았다. 거기 없는 동작은 할 수 없는 것이 아니라 모르는 것이다. */
    private val borrowed: Boolean = false,
    /** 편집 중에는 지금 보낼 수 있는지가 아니라 이 컴퓨터에서 쓸 수 있는 동작인지만 본다. */
    private val editing: Boolean = false,
    private val recording: Int? = null,
    /** 앱 그림의 주소. 아직 받지 못했으면 null */
    private val picture: (String) -> String? = { null },
    /** 장면 그림의 주소(팩, 장면) */
    private val view: (String, String) -> String? = { _, _ -> null },
    /** 이 배열의 앱. 기본 덱이면 null */
    private val own: String? = null,
    /** 하고 있는 연속 동작의 칸과 그 이름 */
    private val busy: Pair<Int, String>? = null,
) {
    private val focus = host.focus

    fun slots(): List<Slot> = (1..12).map(::slot)

    private fun slot(n: Int): Slot {
        val cell = layout.at(Place(mode, page, n))
        val id = cell?.action?.takeUnless { editing && it == ADD } ?: return Slot.empty(n)
        if (id == Steps.RUN) return sequence(n, cell)
        val known = describe(id, cell.name)
        val target = target(id)
        // 사용량을 보이는 칸은 컴퓨터로 보내는 것이 없다. 창이나 컴퓨터가 바뀌고 제어권이 없어도 그대로다.
        val still = Agents.cell(id)
        val reason = if (still) null else lock ?: refusal(id, target)
        val state = when {
            recording == n -> "approval"
            reason == null -> "ready"
            reason.code in UNSUPPORTED && lock == null -> "unsupported"
            else -> "locked"
        }
        // 이 컴퓨터에서 아예 할 수 없는 짝은 보이지 않는다. 눌러 본 뒤에야 안 된다고 하지 않는다. 고칠 때는 보인다. 끊긴 연동은 돌아오므로 그동안은 그대로 둔다.
        fun able(more: String?) = more?.takeIf { known.gesture != "hold" && (editing || it == "repeat" || if (opens(it) || decks(it)) refusal(it) == null else lasting(it).let { why -> why !in UNSUPPORTED || why == "link_needed" && focus?.link == "lost" }) }
        val hold = able(cell.hold)?.let { if (it == "repeat") Slot.Hold("repeat") else Slot.Hold("secondary", it, if (decks(it)) SHOW else describe(it).label) }
        val double = able(cell.double)?.takeIf { !Layout.heavy(it) }?.let { Slot.Double(it, describe(it).label) }
        // 창과 무관한 일뿐인 칸은 앞의 창이 바뀌어도 그대로 누를 수 있다.
        val aloof = editing || listOfNotNull(id, hold?.action, double?.action).all { target(it).scope == "host" }
        val meaning = if (still) id else listOf(host.id, if (aloof) "" else "${focus?.epoch}", aim(id), hold?.let { h -> h.action?.let(::aim) ?: h.kind }, double?.action?.let(::aim)).joinToString("|")
        return Slot(
            cell = n,
            token = (if (still) listOf(n, meaning, state) else listOf(n, meaning, host.session, if (aloof) "" else "${focus?.modeEpoch}|${focus?.map}", mode, page, state)).joinToString("|"),
            meaning = meaning,
            actionId = id,
            label = cell.label?.let { Text(it) } ?: known.label,
            icon = cell.icon ?: known.icon,
            tone = known.tone,
            // 사용자가 기호를 골랐으면 그 기호를 그린다.
            picture = known.picture.takeIf { cell.icon == null },
            view = known.view.takeIf { cell.icon == null },
            legend = legend(id),
            emphasis = layout.lead(mode, page) == n,
            lit = lit(id),
            gesture = known.gesture,
            hold = hold,
            double = double,
            state = state,
            reason = if (state == "approval") Reason("not_approved", mapOf("host" to host.name)) else reason,
            own = own(cell),
        )
    }
    /** 사용자가 직접 정한 이름과 기호. 편집하는 화면이 무엇을 되돌릴 수 있는지 안다. 켜짐이나 장면에 따라 모습이 바뀌는 동작은 보이는 기호만으로 알 수 없다. */
    private fun own(cell: Cell) = if (editing && (cell.label != null || cell.icon != null)) Slot.Own(cell.label?.let { Text(it) }, cell.icon) else null

    class Known(val label: Text, val icon: String, val gesture: String, val group: Text, val tone: Int, val picture: String? = null, val view: String? = null)

    /** name은 놓을 때의 이름. 컴퓨터가 지금 이름을 알려 줄 수 없으면 그것으로 보인다. off면 켜져 있어 누르면 꺼지는 모습이다. */
    fun describe(id: String, name: String? = null, off: Boolean = lit(id) == "on"): Known {
        Packs.action(id)?.let { a ->
            val pack = Packs.all.getValue(id.substringBefore('.')); val group = Packs.group(id); val own = pack === layout.pack
            val ref = Packs.choice(id); val on = a.lit.takeIf { off }
            val label = if (ref == null) on?.label ?: a.label else (host.live(pack.id)?.list?.firstOrNull { it.ref == ref }?.name ?: name)?.ifEmpty { null }?.let(::Text) ?: a.label
            // 제 팩의 동작만 묶음의 색을 띤다. 다른 팩에서 온 동작은 어디서나 같은 은색이다.
            return Known(label, on?.icon ?: a.icon, on?.gesture ?: a.gesture, if (a.far && !own) pack.name else group?.name ?: OTHER, if (own) a.tone ?: group?.tone ?: 0 else 0, view = ref?.let { view(pack.id, it) })
        }
        if (opens(id) || decks(id)) {
            val ref = id.substringAfter(':'); val app = host.apps.firstOrNull { it.ref == ref }?.name ?: name
            return Known(if (app == null) GONE else if (opens(id)) Text(app) else Text("$app 덱", "$app Deck"), "app", "tap", APPS, 0, picture(ref))
        }
        if (id == ADD) return Known(Text("프로그램 추가", "Add Program"), "add", "tap", APPS, 0)
        Agents.name(id)?.let { return Known(it, "usage", "tap", AGENTS, 0) }
        return Known(Text(map?.items?.get(id)?.label ?: name ?: "?"), "key", "tap", USER, 1)
    }

    fun target(id: String): Target = when {
        opens(id) -> Target("host.open", Args(ref = id.removePrefix(OPEN)), "host")
        silent(id) || decks(id) -> Target(id, null, "host")
        Packs.owner(id) != null -> Target(id.substringBefore(':'), wish(id), "host")
        else -> Target(id, null, Packs.action(id)?.scope ?: "app")
    }
    /**
     * 떨어져서 조종하는 동작에는 뒤집으라고 하지 않고 바라는 상태를 적는다. 같은 말이 두 번 닿거나 화면이 늦어도 거꾸로 되지 않는다.
     * 장면은 골라 둔 것을 다시 누르거나 고르면 바로 나가는 때(스튜디오 모드가 꺼짐)에만 내보낸다(on).
     */
    private fun wish(id: String): Args? {
        val ref = Packs.choice(id)
        return if (ref != null) Args(ref = ref, on = host.live(Packs.owner(id)!!.id)?.next.let { it == null || it == ref }) else if (Packs.action(id)!!.lit != null) Args(on = lit(id) != "on") else null
    }
    /** 누르면 될 일. 상태에 따라 하는 일이 달라지는 동작은 상태가 바뀌면 다른 뜻이다. */
    private fun aim(id: String) = if (editing || Packs.owner(id) == null) id else "$id=${wish(id)?.on}"
    /** 떨어져서 조종하는 동작의 지금 상태. 켜져 있거나 나가고 있으면 on, 다음에 나갈 장면이면 next */
    private fun lit(id: String): String? {
        val live = Packs.owner(id)?.let { host.live(it.id) }?.takeIf { it.link == "on" && !editing } ?: return null
        val ref = Packs.choice(id) ?: return if (live.items[short(id)]?.on == true) "on" else null
        return if (ref == live.now) "on" else if (ref == live.next) "next" else null
    }

    fun legend(id: String): Legend {
        if (opens(id)) return Legend.HOST
        if (Packs.owner(id) != null) return Legend.LINKED
        val item = map?.items?.get(id) ?: return Packs.action(id)?.let { a ->
            if (a.host != null) Legend.HOST else keys(Packs.chord(id, pack, host.os))?.let { Legend("keys", it) }
        } ?: Legend.NONE
        return when (item.via) {
            "keys" -> keys(item.chord)?.let { Legend("keys", it) } ?: Legend.NONE
            "link" -> Legend("linked", keys(item.chord))
            "host" -> Legend.HOST
            // 다른 프로그램이 가져가는 조합은 막혀 있어도 보인다. 무엇을 바꿔야 하는지 알아야 한다.
            else -> keys(item.chord)?.let { Legend("keys", it) } ?: Legend.NONE
        }
    }
    private fun keys(chord: String?) = chord?.let { Chord.parse(it, host.os)?.legend }

    /** 이 동작을 지금 보낼 수 없는 이유. 컴퓨터의 검사와 같은 순서로 본다. */
    fun refusal(id: String, target: Target = target(id)): Reason? {
        fun no(code: String, vararg more: Pair<String, String>) = Reason(code, mapOf("host" to host.name, "app" to appName.ko) + more)
        if (opens(id) || decks(id)) {
            val app = host.apps.firstOrNull { it.ref == id.substringAfter(':') } ?: return no(if (host.apps.isEmpty()) "observing" else "app_absent")
            if (app.state == "blocked") return no("app_blocked")
            // 아직 덱에 추가하지 않은 앱은 처음 누를 때 추가한다. 앱은 뒤에 두고 배열만 펼치는 키는 뒤에서 조종할 수 없으면 쓸 데가 없다.
            return if (opens(id)) null else if (app.state == "excluded") no("layout_off") else if (host.live(app.pack).let { it == null || it.link == "none" }) no("link_off", "app" to app.name)
            else if (!app.running && !editing) no("app_closed", "app" to app.name) else null
        }
        if (silent(id)) return null
        Packs.owner(id)?.let { p -> return distant(p, id, target.args?.on)?.let { no(it, "app" to p.name.ko) } }
        val never = lasting(id)
        if (editing) return never?.takeIf { it != "update_host" }?.let { no(it) }
        if (away && target.scope != "host") return no("away")
        val action = Packs.action(id)
        if (target.scope != "host" && map != null) {
            val app = (focus ?: return no("observing")).app ?: return no("no_window")
            if (app.state == "blocked") return no("app_blocked")
            if (target.scope == "app" && action != null) {
                if (app.state == "excluded") return no("not_approved")
                // 열린 프로젝트가 없으면 받은 키를 버리는 앱이다. 앱을 여는 연속 동작은 프로젝트가 열리기를 여기서 기다린다.
                if (focus.link == "on" && focus.mode == null && Packs.all[pack]?.blank == true) return no("no_project")
                if (action.modes != null) when (focus.link) {
                    "on" -> if (current()?.id !in action.modes) return no("wrong_mode")
                    "lost" -> return no("link_lost")
                }
            }
        }
        // 연동이 있어야만 하는 동작이다. 끊긴 것은 곧 돌아온다. 새로 깔라고 하지 않는다.
        never?.let { return no(if (it == "link_needed" && focus?.link == "lost") "link_lost" else it) }
        val item = (map ?: return no("observing")).items[id] ?: return no("not_approved")
        if (target.scope == "host") return item.code?.let { no(it) }
        host.input.lock?.let { return no(it) }
        if (item.via == "link" && host.input.text) return no("text_input")
        if (item.via == "keys") {
            val chord = item.chord?.let { Chord.parse(it, host.os) } ?: return no("unsupported_os")
            if (host.input.text && chord.typing && action?.command != true) return no("text_input")
            if (host.input.ime && chord.composing && action?.command != true) return no("ime_active")
        }
        return item.code?.let { no(it) }
    }

    /** 떨어져서 조종하는 동작을 지금 할 수 없는 까닭. 앞에 있는 앱이나 글자 칸과는 상관없다. 고칠 때는 이 컴퓨터에서 쓰는 연동인지만 본다. on은 바라는 상태 */
    private fun distant(p: Pack, id: String, on: Boolean? = wish(id)?.on): String? {
        val live = host.live(p.id) ?: return "update_host".takeIf { !editing }
        if (live.link == "none") return live.code ?: "link_off"
        if (editing) return null
        if (live.link != "on") return live.code ?: "link_lost"
        val item = live.items[short(id)]; val ref = Packs.choice(id)
        // 장면에 붙은 까닭은 지금 내보낼 수 없다는 뜻이다. 미리 보기에 올리는 것은 된다.
        item?.code?.takeIf { ref == null || on != false }?.let { return it }
        return if (ref != null) "choice_gone".takeIf { live.list.none { it.ref == ref } } else "observing".takeIf { Packs.action(id)!!.lit != null && item?.on == null }
    }

    /** 지금 상황과 상관없이 이 컴퓨터의 이 앱에서 할 수 없는 까닭. 앱 연동이 이어지거나 컴퓨터의 프로그램이 새 판이 되어야 풀린다. */
    private fun lasting(id: String): String? {
        Packs.owner(id)?.let { p -> return host.live(p.id).let { if (it == null) "update_host" else if (it.link == "none") "link_off" else null } }
        val item = map?.items?.get(id)
        return when {
            item != null && !(borrowed && Packs.absent(id, pack)) -> if (item.via == "none") item.code ?: "unsupported_os" else null
            Packs.absent(id, pack) -> "not_in_app"
            map == null || borrowed || id.startsWith("user.") || opens(id) -> null
            else -> "update_host"
        }
    }

    // ── 연속 동작 ──

    private fun sequence(n: Int, cell: Cell): Slot {
        val deeds = cell.steps.orEmpty().map { Steps.of(it.action)!! }
        val steps = views(cell.steps.orEmpty(), deeds)
        val busy = busy?.takeIf { it.first == n }?.second
        // 하는 중에는 멈추는 단추다. 무엇이 앞에 있든 누를 수 있다.
        val reason = if (busy != null) null else lock ?: steps.firstNotNullOfOrNull { it.reason } ?: if (editing) null else first(deeds)
        val state = if (reason == null) "ready" else if (reason.code in UNSUPPORTED && lock == null) "unsupported" else "locked"
        // 앞의 창으로 가는 단계가 앱을 여는 단계보다 먼저 있을 때만 지금의 창에 매인다.
        val aloof = editing || early(deeds) == null
        val meaning = listOf(host.id, if (aloof) "" else "${focus?.epoch}", Steps.RUN, deeds.joinToString(",") { it.id }, busy ?: "").joinToString("|")
        val head = (deeds[0] as? Steps.Act)?.takeIf { opens(it.action) }?.let { describe(it.action, cell.steps!![0].name).label } ?: steps[0].label; val more = steps.size - 1
        return Slot(
            cell = n, token = listOf(n, meaning, host.session, if (aloof) "" else "${focus?.modeEpoch}|${focus?.map}", mode, page, state).joinToString("|"), meaning = meaning,
            actionId = Steps.RUN, label = cell.label?.let { Text(it) } ?: if (more == 0) head else Text("${head.ko} 외 ${more}개", "${head.en} +$more"),
            icon = cell.icon ?: "sequence", tone = 1, picture = null, view = null, legend = Legend.NONE, emphasis = false, lit = null,
            gesture = if (busy == null && deeds.any(Steps::heavy)) "hold" else "tap", hold = null, double = null, state = state, reason = reason, steps = steps, own = own(cell),
        )
    }
    /** 지금 앞에 있는 창으로 가는 첫 단계. 그 앞에서 창을 바꾸면 null */
    private fun early(deeds: List<Steps.Deed>) = deeds.takeWhile { Steps.move(it) == null }.firstOrNull(Steps::front) as Steps.Act?

    /** 첫 단계를 지금 할 수 없는 까닭. 뒤의 단계가 할 수 있는지는 그때 가서 본다. */
    private fun first(deeds: List<Steps.Deed>): Reason? {
        val d = deeds.firstOrNull { it !is Steps.Wait } as? Steps.Act
        d?.let { refusal(it.action, Steps.target(it)) }?.let { return it }
        // 앞의 창으로 가는 단계가 나중에 있어도 그 창은 지금부터 앞에 있어야 한다.
        val app = focus?.app; val params = mapOf("host" to host.name, "app" to appName.ko)
        return early(deeds)?.takeIf { it !== d }?.let { if (away) "away" else if (app == null) "no_window" else if (app.state == "blocked") "app_blocked" else null }?.let { Reason(it, params) }
    }

    /** 단계마다 이름과 모양, 그리고 이 컴퓨터에서 할 수 없으면 그 까닭. 지금 앞에 무엇이 있는지는 보지 않는다. */
    fun views(steps: List<Step>, deeds: List<Steps.Deed> = steps.map { Steps.of(it.action)!! }): List<StepView> {
        val needs = Steps.needs(deeds, own, host.apps); var loose = false
        return deeds.mapIndexed { i, d ->
            val k = known(d, steps[i].name); val why = (d as? Steps.Act)?.let { fault(it, steps[i].name, needs[i], loose) }
            if (Steps.move(d) != null) loose = true
            StepView(d.id, k.label, k.icon, k.tone, k.picture, k.view, if (d is Steps.Act) legend(d.action) else if (d is Steps.Wait) Legend.NONE else Legend.HOST, why?.let { (code, app) -> Reason(code, mapOf("host" to host.name, "app" to app)) })
        }
    }
    /** 까닭과 그 앱의 이름. loose면 앞의 단계가 창을 바꾸었으므로 지금 앞에 있는 앱으로 판단하지 않는다. */
    private fun fault(d: Steps.Act, name: String?, need: Steps.Need?, loose: Boolean): Pair<String, String>? {
        val id = d.action
        if (opens(id)) return refusal(id)?.let { it.code to describe(id, name).label.ko }
        Packs.owner(id)?.let { p -> return lasting(id)?.takeIf { it != "update_host" }?.to(p.name.ko) }
        if (need?.ok == false) return "step_order" to (Packs.all[id.substringBefore('.')]?.name ?: appName).ko
        val app = need?.ref?.takeIf { it != own || loose }?.let { ref -> host.apps.firstOrNull { it.ref == ref } }
        // 여는 앱의 표는 그 앱이 앞에 온 적이 있어야 안다. 모르면 팩에 적힌 것만 본다.
        val item = if (app == null) null else host.mapOf(app.ref)?.items?.get(id)
        val code = if (app == null && !loose) lasting(id)?.takeIf { it != "update_host" } ?: if (id.startsWith("user.") && !borrowed && map != null && map.items[id] == null) "not_approved" else null
            else if (item != null) if (item.via == "none") item.code ?: "unsupported_os" else null
            else if (Packs.absent(id, app?.pack)) "not_in_app"
            else if (Packs.action(id).let { it != null && !it.link && it.host == null } && Packs.chord(id, app?.pack, host.os) == null) "unsupported_os" else null
        return code?.to(app?.name ?: appName.ko)
    }
    /** 단계의 이름과 모양. 켜고 끄는 동작은 지금 상태와 상관없이 정해 둔 쪽의 모습이다. */
    fun known(d: Steps.Deed, name: String? = null): Known = when (d) {
        is Steps.Act -> describe(d.action, name, off = d.on == false).let { k -> if (opens(d.action)) Known(Text("${k.label.ko} 열기", "Open ${k.label.en}"), k.icon, k.gesture, k.group, k.tone, k.picture) else k }
        is Steps.Wait -> { val s = if (d.ms % 1000 == 0L) "${d.ms / 1000}" else "${d.ms / 1000.0}"; if (d.ms % 60_000 == 0L) Known(Text("${d.ms / 60_000}분 기다리기", "Wait ${d.ms / 60_000} min"), "timer", "tap", WAITS, 0) else Known(Text("${s}초 기다리기", "Wait $s s"), "timer", "tap", WAITS, 0) }
        is Steps.Mic -> if (d.on) Known(Text("마이크 켜기", "Mic On"), "mic", "tap", SOUND, 0) else Known(Text("마이크 끄기", "Mic Off"), "mic-off", "tap", SOUND, 0)
        is Steps.Mute -> if (d.on) Known(Text("소리 끄기", "Mute"), "sound-off", "tap", SOUND, 0) else Known(Text("소리 켜기", "Unmute"), "volume-up", "tap", SOUND, 0)
        is Steps.Volume -> Known(Text("음량 ${d.value}", "Volume ${d.value}"), "volume-up", "tap", SOUND, 0)
        // 출력을 바꿀 수 없는 컴퓨터에서는 그 장치로 나가는지 확인만 한다.
        is Steps.Output -> Known(if (host.audio?.switchable != false) Text("소리 출력: ${d.device}", "Sound to ${d.device}") else Text("소리 출력 확인: ${d.device}", "Check Output: ${d.device}"), "desktop-audio", "tap", SOUND, 0)
    }

    /** 연동이 알려 준 지금 모드. 팩이 모르는 상태면 null */
    private fun current(): PackMode? = layout.linked(focus?.mode)

    companion object {
        const val OPEN = "open:"
        fun opens(id: String) = id.startsWith(OPEN)
        /** 그 앱을 앞으로 부르지 않고 배열만 펼쳐 고정하는 키. 컴퓨터로 가는 것이 없다. */
        const val DECK = "deck:"
        fun decks(id: String) = id.startsWith(DECK)
        /** 'obs.scene:<ref>'에서 팩 안의 이름만 */
        private fun short(id: String) = id.substringAfter('.').substringBefore(':')
        /** 기본 덱에 놓을 앱을 고르는 키. 컴퓨터로 가지 않고 화면이 보관함을 연다. */
        const val ADD = "deck.add"
        /** 컴퓨터로 가는 것이 없고 화면이 스스로 창을 여는 칸인가 */
        fun silent(id: String) = id == ADD || Agents.cell(id)
        private val OTHER = Text("기타", "Other")
        private val USER = Text("내 단축키", "My Shortcuts")
        private val APPS = Text("앱 열기", "Open Apps")
        private val AGENTS = Text("에이전트", "Agents")
        private val WAITS = Text("기다리기", "Wait")
        private val SOUND = Text("소리", "Sound")
        private val SHOW = Text("덱만 보기", "Show Deck Only")
        private val GONE = Text("없는 앱", "Missing App")
        internal val UNSUPPORTED = setOf("unsupported_os", "unsupported_version", "update_host", "host_only", "link_needed", "link_off", "not_in_app", "app_absent", "step_order")
    }
}
