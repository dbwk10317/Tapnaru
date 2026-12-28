package deck.host

import deck.core.Agent
import deck.core.Chord
import deck.core.Keys
import deck.core.Os
import deck.core.Packs
import deck.core.Text
import deck.core.json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

/**
 * 컴퓨터 창이 보여 줄 상태(contract/host-ui.ts의 HostState)와 그 창에서 온 사용자의 뜻(HostIntent).
 * 권한, 연동 설치, 상태 표시, 설정과 창의 모양은 운영체제마다 달라 각 프로그램이 채운다. pairing의 link는 프로그램이 QR 칸으로 바꾼다.
 */
class HostScreen(private val host: Host, private val machine: Machine) {
    private val shown = HashMap<String, JsonElement>()

    /** 지금의 모든 구획. 새로 연 창에 보낸다. */
    fun whole(): JsonObject = JsonObject(sections().onEach { (name, v) -> shown[name] = v }.mapValues { (name, v) -> timed(name, v) })
    /** 앞의 [whole]이나 [patch] 뒤에 달라진 구획. 없으면 null. 창이 닫혀 있으면([all]이 거짓) 알림 영역과 작은 창이 쓰는 것만 본다. */
    fun patch(all: Boolean = true): JsonObject? {
        val out = LinkedHashMap<String, JsonElement>()
        for ((name, v) in if (all) sections() else brief()) if (shown.put(name, v) != v) out[name] = timed(name, v)
        return if (out.isEmpty()) null else JsonObject(out)
    }

    private fun sections() = linkedMapOf(
        "status" to status(), "devices" to devices(), "pairing" to pairing(), "tablets" to tablets(), "apps" to apps(),
        "approvals" to approvals(), "shortcuts" to shortcuts(), "recorder" to recorder(), "confirm" to confirm(), "log" to log(),
        "agents" to JsonPrimitive(host.usageRevision),
    )
    private fun brief() = linkedMapOf("status" to status(), "pairing" to pairing(), "recorder" to recorder(), "confirm" to confirm())
    /** 기한은 절대 시각으로 견주고 보낼 때 남은 시간으로 바꾼다. 시간이 흐른 것만으로는 다시 보내지 않는다. */
    private fun timed(name: String, v: JsonElement): JsonElement {
        // 같은 측정값은 다시 보내지 않는다. 창을 다시 열면 그동안 지난 시간만 반영한다.
        if (name == "agents") return JsonArray(host.currentAgents().orEmpty().map { json.encodeToJsonElement(Agent.serializer(), it) })
        val until = (v as? JsonObject)?.get("until") ?: return v
        return JsonObject(v - "until" + ("expiresInMs" to if (until is JsonNull) JsonNull else JsonPrimitive(maxOf(0, until.jsonPrimitive.content.toLong() - machine.now()))))
    }

    private fun obj(vararg p: Pair<String, Any?>): JsonObject = JsonObject(p.associate { (k, v) -> k to when (v) { null -> JsonNull; is JsonElement -> v; is Boolean -> JsonPrimitive(v); is Number -> JsonPrimitive(v); is Text -> json.encodeToJsonElement(Text.serializer(), v); else -> JsonPrimitive(v as String) } })
    private fun reason(code: String?, app: String? = null, key: String? = null): JsonElement = if (code == null) JsonNull else obj(
        "code" to code,
        "params" to JsonObject(listOfNotNull("host" to machine.card.name, app?.let { "app" to it }, key?.let { "key" to Keys.label(it, Os.of(machine.card.os)) }).associate { it.first to JsonPrimitive(it.second) }),
    )
    private fun legend(c: Chord?): JsonElement = if (c == null) JsonNull else obj("kind" to "keys", "keys" to JsonArray(c.legend.map(::JsonPrimitive)))
    private fun name(ref: String?) = if (ref == null) Texts.anywhere.of(machine.lang()) else host.apps.firstOrNull { it.ref == ref }?.name ?: host.saved.names[ref] ?: ref

    private fun status(): JsonObject {
        val t = host.controller
        val lease = t?.let { host.lease(it.id) }
        val up = t != null && host.up(t.id)
        val control = when { host.paused -> "paused"; lease?.holding == "manual" -> "manual"; lease?.holding != null -> "here"; up -> "elsewhere"; else -> "none" }
        val usb = host.usb.usb
        return obj(
            "computer" to machine.card.name, "control" to control,
            // 키보드가 저쪽에 있는 것은 정상이다. 그 밖의 이유로 제어하지 못할 때만 알린다.
            "reason" to reason(if (control == "elsewhere") lease?.why?.takeIf { it != "hub_left" } else null),
            "tablet" to t?.let {
                val look = host.tabletLook
                if (up && look != null) obj("name" to it.name, "link" to "up", "skin" to look.skin, "dark" to look.dark)
                else obj("name" to it.name, "link" to if (up) "up" else "down")
            },
            "hub" to when { host.usb.boundary == null -> "unknown"; host.usb.boundary!!.hub != null -> if (usb.hub == "present") "here" else "away"; else -> if (usb.keyboard == "on_path") "here" else "away" },
            "network" to machine.network(),
        )
    }
    private fun devices(): JsonArray {
        val b = host.usb.boundary; val usb = host.usb.usb
        fun one(role: String, present: Boolean?, basis: Boolean) = obj("role" to role, "present" to present, "basis" to basis)
        if (b == null) return JsonArray(listOf(one("hub", null, false), one("keyboard", null, false)))
        return JsonArray(listOfNotNull(
            b.hub?.let { one("hub", usb.hub == "present", true) }, one("keyboard", usb.keyboard == "on_path", b.hub == null),
            host.usb.speaker?.let { one("speaker", it, false) },
        ))
    }
    private fun pairing(): JsonObject {
        val w = host.window; val o = host.outcome
        val compare = w?.theirs != null
        return obj(
            "step" to if (compare) "compare" else if (w != null) "open" else o?.step ?: "closed",
            "link" to if (w != null && !compare) host.link(w) else null, "until" to w?.until,
            "tablet" to if (compare) w.tablet!!.name else o?.tablet, "code" to if (compare) host.code(w) else null, "matched" to (compare && w.yes),
            "reason" to reason(if (w == null) o?.code else null),
        )
    }
    private fun tablets() = JsonArray(host.saved.tablets.map { obj("id" to it.id, "name" to it.name, "role" to it.role, "link" to if (host.up(it.id)) "up" else "down", "pairedAt" to it.paired, "lastSeenAt" to it.seen) })
    private fun apps() = JsonArray(host.saved.apps.map { (ref, state) ->
        val a = host.apps.firstOrNull { it.ref == ref }
        obj(
            "ref" to ref, "name" to name(ref), "icon" to a?.takeIf { it.icon }?.let { machine.icon(ref) }?.let { "data:image/png;base64,$it" }, "state" to state, "running" to (a?.running == true),
            "support" to (a?.pack?.let(Packs.all::get)?.support ?: "template"), "customKeys" to host.saved.user.values.count { it.ref == ref },
        )
    })
    private fun approvals() = JsonArray(host.saved.proposals.map { (id, k) -> obj("id" to id, "app" to name(k.ref), "label" to k.label, "legend" to legend(Chord.parse(k.chord, Os.of(machine.card.os)))) })
    private fun shortcuts() = JsonArray(host.saved.user.map { (id, k) -> obj("id" to id, "ref" to k.ref, "app" to name(k.ref), "label" to k.label, "legend" to legend(Chord.parse(k.chord, Os.of(machine.card.os)))) })
    private fun recorder(): JsonElement = host.recording?.let { r ->
        obj("app" to name(r.ref), "label" to r.label, "state" to when { r.code != null -> "rejected"; r.chord != null -> "captured"; else -> "waiting" }, "legend" to legend(r.chord), "reason" to reason(r.code), "until" to r.until)
    } ?: JsonNull
    private fun confirm(): JsonElement = host.saved.tablets.firstNotNullOfOrNull { t -> host.lease(t.id)?.confirmBy?.let { obj("tablet" to t.name, "key" to Host.CONFIRM_KEY, "shared" to host.usb.keyboards.isNotEmpty(), "until" to it) } } ?: JsonNull
    private fun log() = JsonArray(host.entries.map { e ->
        val text = if (e.app == null) e.text else Text("${e.text.ko} · ${e.app}", "${e.text.en} · ${e.app}", e.text.extra?.mapValues { "${it.value} · ${e.app}" })
        obj("id" to e.id.toString(), "at" to e.at, "kind" to e.kind, "text" to text, "result" to e.result, "reason" to reason(e.code, e.app, e.key))
    })

    /** 창에서 온 사용자의 뜻. 여기서 정하지 않는 것(설정, 연동, 창)이면 false */
    fun intent(o: JsonObject): Boolean {
        fun text(name: String) = o[name]?.jsonPrimitive?.contentOrNull ?: ""
        fun flag(name: String) = o[name]?.jsonPrimitive?.booleanOrNull == true
        when (text("t")) {
            "control.pause" -> host.pause(flag("on"))
            // 이미 열려 있으면 그대로 둔다. 새로 열면 태블릿이 읽고 있던 QR과 비교하던 숫자가 못 쓰게 된다.
            "pair.open" -> if (host.window == null) { val _ = host.openPairing() }
            "pair.close" -> host.closePairing()
            "pair.match" -> host.match(flag("same"))
            "tablet.role" -> text("role").let { if (it == "control" || it == "observe") host.role(text("id"), it) }
            "tablet.remove" -> host.remove(text("id"))
            "app.state" -> text("state").let { if (it == "active" || it == "excluded" || it == "blocked") host.setApp(text("ref"), it) }
            "approval" -> host.approve(text("id"), flag("allow"))
            "approval.all" -> for (id in host.saved.proposals.keys.toList()) host.approve(id, flag("allow"))
            "shortcut.remove" -> host.forget(text("id"))
            "recorder.accept" -> host.recording?.chord?.let { val _ = host.recorded(it.text) }
            "recorder.retry" -> host.retry()
            "recorder.cancel" -> host.recordDenied()
            "confirm.deny" -> host.confirm(false)
            else -> return false
        }
        return true
    }
}
