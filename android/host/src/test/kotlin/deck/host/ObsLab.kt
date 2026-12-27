package deck.host

import deck.core.Args
import deck.core.FromHost.Live
import deck.core.Job
import deck.core.json
import deck.core.wire
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import java.security.MessageDigest
import java.util.Base64
import kotlin.random.Random

/** 일이 일어날 차례. 같은 때의 일은 맡긴 차례대로 한다. */
class Agenda {
    private class Item(val at: Long, val nth: Long, val work: () -> Unit)
    private val items = java.util.PriorityQueue<Item>(compareBy({ it.at }, { it.nth }))
    private var nth = 0L
    var now = 1000L; private set
    fun after(ms: Long, work: () -> Unit) { items += Item(now + ms, nth++, work) }
    val next: Long? get() = items.peek()?.at
    /** until까지의 일을 한다. wake는 그 사이에 깨워 달라는 시각과 깨우는 일 */
    fun run(until: Long, wake: () -> Long?, wakened: () -> Unit) {
        while (true) {
            val due = listOfNotNull(next, wake()?.coerceAtLeast(now)).minOrNull()
            if (due == null || due > until) { now = until; return }
            now = maxOf(now, due)
            if (next?.let { it <= now } == true) items.poll().work() else wakened()
        }
    }
}

/**
 * 시간이 흐르는 가짜 OBS. 진짜 OBS 33.0.3(obs-websocket 5.7.6)에서 잰 대로 답하고 알린다.
 * 답과 알림의 앞뒤는 정해져 있지 않다. OBS가 여러 스레드에서 보내기 때문이다.
 */
class FakeObs(private val agenda: Agenda, private val rng: Random, val password: String? = "p4ss-word-만", private val say: (String) -> Unit, private val close: (Int) -> Unit) {
    class Item(val id: Int, var on: Boolean, val kind: String?, val scene: Scene? = null)
    class Scene(val uuid: String, var name: String, val group: Boolean = false) { val items = ArrayList<Item>() }
    class Output(val key: String) { var active = false; var starting = false; var stopping = false; var dying = false; var startedAt = 0L; var kept = 0L; val ending get() = stopping || dying
        /** 서버와 끊겨 다시 붙어 보는 중이다. */
        var retrying = false
        /**
         * 묻는 쪽이 시작한 때라고 여겨도 되는 때들. 시작한 때와, 줄이 이어지고 처음 물었을 때의 답에서 거꾸로 센 때다.
         * OBS가 다시 붙어 처음부터 세더라도 이것은 그대로다. 줄이 잠깐 끊겼다 이어지면 앞의 것을 그대로 쓰고, 오래 끊겼으면 새로 들은 것을 쓴다.
         */
        val bases = ArrayList<Long>(); var fresh = false
        /** 바란 대로인가. 끝나는 중이면 끝내라는 말대로 된 것이고, 마무리만 남았으면 하고 있는 것이 아니다. */
        fun be(on: Boolean) = if (on) active && !dying else !active || ending
    }

    var version = "5.7.6"
    /** 화면에 보이는 차례 */
    val scenes = ArrayList<Scene>()
    /** 다른 장면에서 불러 쓰는 것과 묶음 */
    val groups = ArrayList<Scene>()
    var program: Scene? = null; var preview: Scene? = null; var studio = false
    /** 정말 방송에 나가고 있는(또는 바뀌고 나면 나갈) 장면. OBS가 말하는 것(program)과 다를 수 있다. */
    var air: Scene? = null; private set
    /** 장면이 바뀌는 중이다. */
    var turning = false; private set
    /** 끝난 뒤에 미리 보기에 앞의 장면을 올린다(OBS의 처음 설정). */
    var swap = true
    /** 바뀌기 시작한 때 */
    private var turnedAt = 0L
    /** 바뀌는 중인 줄 알면서 또 내보내라고 했다. 그러면 OBS는 내보내지 않고 내보냈다고 한다. 알림이 오고 가는 사이에 엇갈린 것은 세지 않는다. */
    var lied = 0; private set
    /** 사람이 OBS에서 바꾼 것과 태블릿에서 누른 것이 알림보다 빨리 엇갈렸다. 다음에 바뀔 때까지 OBS가 말하는 것이 틀리다. 알 길이 없다. */
    var crossed = false; private set
    /** 정말 방송에 나간 장면들 */
    val aired = ArrayList<String>()
    val mutes = LinkedHashMap<String, Boolean>()
    val special = LinkedHashMap<String, String?>()
    val profile = hashMapOf("Output/Mode" to "Simple", "SimpleOutput/RecQuality" to "Small", "AdvOut/RecType" to "Standard", "AdvOut/RecEncoder" to "none", "AdvOut/FFOutputToFile" to "true")
    val record = Output("RecordStateChanged"); val stream = Output("StreamStateChanged"); val replay = Output("ReplayBufferStateChanged"); val camera = Output("VirtualcamStateChanged")
    var paused = false; private var pausedAt = 0L
    var replayable = true; var cameraable = true; var chapterable = true
    /** 시작하라고 하면 묻는 창만 뜬다(디스크가 모자라다, 소스가 없다). */
    var asking = false
    /** 시작한다고 알린 뒤에 창을 띄우고 그만둔다(방송 설정이 없다, 인코더를 열지 못했다). 그만두었다고 알리지 않는다. */
    var broken = false
    /** 사람이 닫아야 하는 창이 떠 있다. */
    var box = false; private set
    private var boxAt = 0L
    fun pop() { if (!box) { box = true; boxAt = agenda.now } }
    /** 사람이 창을 닫는다. 읽지도 않고 닫더라도 이만큼은 걸린다. */
    fun dismiss() { if (box && agenda.now - boxAt >= 500) box = false }
    /** 방송 서버에 닿기까지 걸리는 시간. 음수면 그만큼 뒤에 실패한다. */
    var reach = 33L
    var fade = 300L
    /** 끝났다고 알린 뒤로 파일을 마무리하는 동안에는 아직 하는 중이라고 답한다(진짜에서 4~16ms). 음수면 알리기 전에 벌써 멈춰 있다. */
    var linger = 10L
    private var turn = 0
    var changing = false
    /** 앱이 멈춰 있다. 풀리면 밀린 부탁을 한다. */
    var frozen = false; private val stuck = ArrayList<() -> Unit>()
    var alive = true
    var picture: (Scene) -> String = { "A".repeat(6000) }

    /**
     * 창을 맡은 한 줄. 맡긴 차례대로 한다. OBS가 다른 일로 바쁘면 이만큼까지 늦게 한다.
     * 장면을 내보내라는 부탁은 다 한 뒤에 답하지만 미리 보기에 올리라는 부탁은 맡기기만 하고 바로 답한다.
     */
    var lag = 0L
    private var handsAt = 0L; private var due = 0; private val todo = ArrayDeque<() -> Unit>()
    fun window(work: () -> Unit) {
        handsAt = maxOf(handsAt, agenda.now + if (lag > 0) rng.nextLong(lag + 1) else 0)
        val at = handsAt - agenda.now; val first = todo.isEmpty(); todo += work
        if (first && at == 0L) { due++; hands() } else agenda.after(at) { due++; hands() }
    }
    /** 장면 모음을 바꾸는 동안에는 아무것도 하지 않는다. */
    private fun hands() { while (due > 0 && !changing) { due--; todo.removeFirst()(); changed() } }
    /** 부탁 하나나 창에서 한 일 하나가 끝날 때마다 부른다. 1밀리초도 가지 않은 모습까지 보려는 것이다. */
    var changed: () -> Unit = {}

    private var identified = false; private var challenge = ""
    /** 몇 번째로 이어진 줄인가. 끊긴 줄에서 받은 부탁도 하기는 하지만 답은 갈 곳이 없다. */
    private var session = 0
    /** 답하지 않은 부탁. 화면 찍기는 세지 않는다. */
    private var pending = 0
    /** 되었다고 답한 부탁. 읽기는 적지 않는다. */
    val did = ArrayList<String>()
    /** 받은 글의 수 */
    var heard = 0
    /** 듣는 쪽이 없을 때 알린 것. 다시 붙은 쪽은 그런 일이 있었는지 모른다. */
    val missed = HashSet<String>()
    private var serial = 0

    fun uuid() = "00000000-0000-4000-8000-%012x".format(++serial)
    fun scene(name: String, vararg kinds: String): Scene = Scene(uuid(), name).also { s -> kinds.forEach { s.items += Item(s.items.size + 1, true, it) }; scenes += s; if (program == null) { program = s; air = s } }
    val pausable get() = if (profile["Output/Mode"] == "Advanced") profile["AdvOut/RecEncoder"] != "none" else profile["SimpleOutput/RecQuality"] != "Stream"
    fun elapsed(o: Output): Long = when { !o.active -> 0; o.dying || o.retrying || o === record && paused -> o.kept; else -> o.kept + agenda.now - o.startedAt }

    // ── 줄 ──

    fun greet() {
        session++; identified = false; pending = 0; challenge = "challenge-${rng.nextInt(1000)}"
        out(0, buildJsonObject {
            if (password != null) put("authentication", buildJsonObject { put("challenge", JsonPrimitive(challenge)); put("salt", JsonPrimitive(SALT)) })
            put("obsStudioVersion", JsonPrimitive("33.0.3")); put("obsWebSocketVersion", JsonPrimitive(version)); put("rpcVersion", JsonPrimitive(1))
        })
    }
    private fun out(op: Int, d: JsonObject) = say(JsonObject(mapOf("d" to d, "op" to JsonPrimitive(op))).toString())
    private fun event(type: String, delay: Long = 0, data: JsonObjectBuilder.() -> Unit = {}) { val d = buildJsonObject(data); agenda.after(delay + rng.nextLong(2)) { if (!identified) missed += type else { missed -= type; out(5, buildJsonObject { put("eventData", d); put("eventIntent", JsonPrimitive(4)); put("eventType", JsonPrimitive(type)) }) } } }

    fun hear(text: String) {
        heard++
        val m = json.parseToJsonElement(text).jsonObject; val d = m["d"]!!.jsonObject
        when (m["op"]!!.jsonPrimitive.int) {
            1 -> {
                check(!identified) { "두 번 밝혔다" }
                val proof = d["authentication"]?.jsonPrimitive?.content
                if (password != null && proof != hash(hash(password + SALT) + challenge)) { close(4009); return }
                identified = true; stream.fresh = true
                out(2, buildJsonObject { put("negotiatedRpcVersion", JsonPrimitive(1)) })
            }
            8 -> {
                if (!identified) { close(4007); return }
                val asks = d["requests"]!!.jsonArray.map { it.jsonObject }; val id = d["requestId"]!!.jsonPrimitive.content; val halt = d["haltOnFailure"]?.jsonPrimitive?.booleanOrNull == true
                check(asks.isNotEmpty()) { "빈 부탁" }
                val picture = asks.any { it.type == "GetSourceScreenshot" }; val mine = session
                if (!picture) check(++pending == 1) { "앞의 부탁에 답하기 전에 또 부탁했다: ${asks.map { it.type }}" }
                val results = ArrayList<JsonElement>()
                fun work(i: Int) {
                    if (i == asks.size || halt && i > 0 && results.last().jsonObject["requestStatus"]!!.jsonObject["code"]!!.jsonPrimitive.int != 100) {
                        agenda.after(rng.nextLong(2)) { if (mine != session) return@after; if (!picture) pending--; if (identified) out(9, buildJsonObject { put("requestId", JsonPrimitive(id)); put("results", JsonArray(results)) }) }
                        return
                    }
                    fun told(r: Pair<Int, JsonObject?>) {
                        results += buildJsonObject { put("requestStatus", buildJsonObject { put("code", JsonPrimitive(r.first)); put("result", JsonPrimitive(r.first == 100)) }); put("requestType", JsonPrimitive(asks[i].type)); r.second?.let { put("responseData", it) } }
                        work(i + 1)
                    }
                    if (changing) told(207 to null) else one(asks[i].type, asks[i]["requestData"]?.jsonObject ?: JsonObject(emptyMap()), ::told)
                }
                if (frozen) stuck += { work(0) } else work(0)
            }
            else -> error("모르는 글 $text")
        }
    }
    fun thaw() { frozen = false; val all = stuck.toList(); stuck.clear(); all.forEach { it() } }
    private val JsonObject.type get() = this["requestType"]!!.jsonPrimitive.content
    private fun JsonObject.word(name: String) = this[name]?.jsonPrimitive?.contentOrNull

    private val ok = 100 to null
    private fun active(o: Output) = 100 to buildJsonObject { if (o.fresh) { o.fresh = false; o.bases += agenda.now - elapsed(o) }; put("outputActive", JsonPrimitive(o.active)); put("outputDuration", JsonPrimitive(elapsed(o))); if (o === record) put("outputPaused", JsonPrimitive(paused)); if (o === stream) { put("outputCongestion", JsonPrimitive(0.0)); put("outputReconnecting", JsonPrimitive(o.retrying)) } }
    private fun find(uuid: String?) = scenes.firstOrNull { it.uuid == uuid }

    private fun one(type: String, d: JsonObject, told: (Pair<Int, JsonObject?>) -> Unit) {
        check(!type.startsWith("Toggle")) { "뒤집으라고 했다: $type" }
        fun note() { did += type + if (d.isEmpty()) "" else " " + d.values.joinToString(" ") { v -> v.jsonPrimitive.content } }
        val asked = agenda.now; val scene = find(d.word("sceneUuid"))
        when (type) {
            "SetCurrentProgramScene" -> if (scene == null) told(600 to null) else { note(); window { if (scene in scenes) cut(scene, asked) else crossed = true; told(ok) } }
            // 부탁을 받은 그때 올라와 있는 장면을 내보낸다. 바로 앞에 올리라고 맡긴 것은 아직 올라오지 않았을 수 있다.
            "TriggerStudioModeTransition" -> if (!studio) told(506 to null) else { note(); val up = preview; window { if (up != null && up in scenes) cut(up, asked) else crossed = true; told(ok) } }
            "SetStudioModeEnabled" -> { note(); window { studio(d["studioModeEnabled"]!!.jsonPrimitive.boolean); told(ok) } }
            "SetCurrentPreviewScene" -> if (!studio) told(506 to null) else if (scene == null) told(600 to null) else { note(); window { if (studio && scene in scenes) raise(scene) }; told(ok) }
            else -> told(quick(type, d).also { if (it.first == 100 && !type.startsWith("Get")) { note(); changed() } })
        }
    }
    private fun quick(type: String, d: JsonObject): Pair<Int, JsonObject?> = when (type) {
        "GetSceneList" -> 100 to buildJsonObject {
            put("currentPreviewSceneName", JsonPrimitive(preview?.name)); put("currentPreviewSceneUuid", JsonPrimitive(preview?.uuid)); put("currentProgramSceneName", JsonPrimitive(program?.name)); put("currentProgramSceneUuid", JsonPrimitive(program?.uuid))
            put("scenes", buildJsonArray { scenes.asReversed().forEachIndexed { i, s -> add(buildJsonObject { put("sceneIndex", JsonPrimitive(i)); put("sceneName", JsonPrimitive(s.name)); if (version >= "5.4") put("sceneUuid", JsonPrimitive(s.uuid)) }) } })
        }
        "GetCurrentSceneTransitionCursor" -> 100 to buildJsonObject { put("transitionCursor", JsonPrimitive(if (turning) (agenda.now - turnedAt + 1) / (fade + 2.0) else 1.0)) }
        "GetStudioModeEnabled" -> 100 to buildJsonObject { put("studioModeEnabled", JsonPrimitive(studio)) }
        "GetRecordStatus" -> active(record); "GetStreamStatus" -> active(stream)
        "GetReplayBufferStatus" -> if (replayable) active(replay) else 604 to null
        "GetVirtualCamStatus" -> if (cameraable) active(camera) else 604 to null
        "GetSpecialInputs" -> 100 to buildJsonObject { for (k in listOf("desktop1", "desktop2", "mic1", "mic2", "mic3", "mic4")) put(k, JsonPrimitive(special[k])) }
        "GetProfileParameter" -> 100 to buildJsonObject { put("parameterValue", JsonPrimitive(profile["${d.word("parameterCategory")}/${d.word("parameterName")}"])); put("defaultParameterValue", JsonNull) }
        "GetInputMute" -> mutes[d.word("inputName")]?.let { 100 to buildJsonObject { put("inputMuted", JsonPrimitive(it)) } } ?: (600 to null)
        "GetSceneItemList" -> (find(d.word("sceneUuid")) ?: groups.firstOrNull { it.uuid == d.word("sceneUuid") && !it.group })?.let { 100 to items(it) } ?: (600 to null)
        "GetGroupSceneItemList" -> groups.firstOrNull { it.uuid == d.word("sceneUuid") && it.group }?.let { 100 to items(it) } ?: (600 to null)
        "GetSourceScreenshot" -> find(d.word("sourceUuid"))?.let { check(d["imageHeight"]!!.jsonPrimitive.int == 288); 100 to buildJsonObject { put("imageData", JsonPrimitive("data:image/jpg;base64," + picture(it))) } } ?: (600 to null)

        "StartRecord" -> if (record.active) 500 to null else { start(record, 2); ok }
        "StopRecord" -> if (!record.active) 501 to null else { stop(record); ok }
        "PauseRecord" -> if (paused) 502 to null else { pause(true); ok }
        "ResumeRecord" -> if (!paused) 503 to null else { pause(false); ok }
        "CreateRecordChapter" -> if (!record.active) 501 to null else if (paused || !chapterable) 702 to null else ok
        "StartStream" -> if (stream.active) 500 to null else { start(stream, reach); ok }
        "StopStream" -> if (!stream.active) 501 to null else { stop(stream); ok }
        "StartReplayBuffer" -> if (!replayable) 604 to null else if (replay.active) 500 to null else { start(replay, 3); ok }
        "StopReplayBuffer" -> if (!replayable) 604 to null else if (!replay.active) 501 to null else { stop(replay); ok }
        "SaveReplayBuffer" -> if (!replayable) 604 to null else if (!replay.active) 501 to null else { if (!paused && !replay.dying) event("ReplayBufferSaved", 900) { put("savedReplayPath", JsonPrimitive("C:/x.mp4")) }; ok }
        "StartVirtualCam" -> if (!cameraable) 604 to null else if (camera.active) 500 to null else { start(camera, 1); ok }
        "StopVirtualCam" -> if (!cameraable) 604 to null else if (!camera.active) 501 to null else { stop(camera); ok }
        "SetInputMute" -> mute(d.word("inputName")!!, d["inputMuted"]!!.jsonPrimitive.boolean)
        "SetSceneItemEnabled" -> (scenes + groups).firstOrNull { it.uuid == d.word("sceneUuid") }?.let { s -> s.items.firstOrNull { it.id == d["sceneItemId"]!!.jsonPrimitive.int }?.let { show(s, it, d["sceneItemEnabled"]!!.jsonPrimitive.boolean); ok } } ?: (600 to null)
        else -> error("모르는 부탁 $type")
    }
    private fun items(s: Scene) = buildJsonObject {
        put("sceneItems", buildJsonArray { s.items.forEach { i -> add(buildJsonObject {
            put("inputKind", JsonPrimitive(i.kind)); put("isGroup", if (i.scene == null) JsonNull else JsonPrimitive(i.scene.group)); put("sceneItemEnabled", JsonPrimitive(i.on)); put("sceneItemId", JsonPrimitive(i.id))
            put("sourceType", JsonPrimitive(if (i.scene == null) "OBS_SOURCE_TYPE_INPUT" else "OBS_SOURCE_TYPE_SCENE")); put("sourceUuid", JsonPrimitive(i.scene?.uuid ?: "src-${s.uuid}-${i.id}"))
        }) } })
    }

    // ── 하는 일. OBS 창에서 사람이 직접 하는 것도 같은 길을 지난다. ──

    fun raise(to: Scene) { act("raise ${to.name}"); if (preview !== to) { preview = to; event("CurrentPreviewSceneChanged") { put("sceneUuid", JsonPrimitive(to.uuid)) } } }
    /** 있었던 일. 어긋났을 때 본다. */
    private val acts = ArrayDeque<String>()
    private fun act(what: String) { acts += "${agenda.now} $what"; if (acts.size > 16) acts.removeFirst() }
    fun history() = "air=${air?.name} program=${program?.name} preview=${preview?.name} studio=$studio turning=$turning lag=$lag fade=$fade\n${acts.joinToString("\n")}"
    /** asked는 부탁을 받은 때 */
    fun cut(to: Scene, asked: Long = agenda.now) {
        act("cut ${to.name} asked=$asked turning=$turning since=$turnedAt")
        val before = program; program = to
        // 스튜디오 모드에서는 바뀌는 중이면 하지 않는다. 그런데도 나가고 있는 것은 그 장면이라고 말한다.
        if (studio && turning) { if (air !== to) if (asked - turnedAt > 2) lied++ else crossed = true; return }
        if (!studio && before === to) return
        // 미리 보던 것과 나가던 것이 다르면 다 바뀐 뒤에 나가던 것을 미리 보기로 되돌린다. 그사이에 다른 것을 올려 두었어도 그런다.
        val back = before.takeIf { studio && swap && it !== preview }
        settled(); val nth = ++turn; air = to; aired += to.uuid; crossed = false; turning = true; turnedAt = agenda.now; event("SceneTransitionStarted")
        // 그림이 다 바뀐 뒤에 소리까지 바뀌면 끝난 것이다. 화면을 맡은 줄이 그사이에 미리 보기를 바꾸고 알린다.
        agenda.after(fade) {
            if (nth != turn || changing) return@after
            turning = false; event("SceneTransitionVideoEnded")
            window { if (studio && back != null && back in scenes) raise(back); event("CurrentProgramSceneChanged") { put("sceneUuid", JsonPrimitive(program?.uuid)) } }
            tail = true; agenda.after(rng.nextLong(20)) { if (nth == turn) { tail = false; event("SceneTransitionEnded") } }
        }
    }
    /** 소리가 아직 바뀌고 있다. */
    private var tail = false
    /** 바뀌던 것을 그 자리에서 끝낸다. */
    private fun settled() { if (turning || tail) { turning = false; tail = false; turn++; event("SceneTransitionEnded") } }
    fun studio(on: Boolean) {
        if (studio == on) return
        act("studio $on")
        // 끄면 나가고 있다고 하는 장면이 바로 다 나간다. 미리 보던 장면은 내려간다.
        studio = on; if (on) preview = program else { settled(); preview = null; crossed = false; if (air !== program) { air = program; program?.let { aired += it.uuid } }; event("CurrentProgramSceneChanged"); event("CurrentProgramSceneChanged") }
        event("StudioModeStateChanged") { put("studioModeEnabled", JsonPrimitive(on)) }
    }
    private fun state(o: Output, name: String, delay: Long = 0) = act("${o.key.removeSuffix("StateChanged")} $name active=${o.active} dying=${o.dying} linger=$linger").let { event(o.key, delay) { put("outputActive", JsonPrimitive(name == "STARTED")); put("outputState", JsonPrimitive("OBS_WEBSOCKET_OUTPUT_$name")) } }
    fun start(o: Output, ms: Long) {
        // 끝났다는 알림이 아직 나가지 않았으면 그 뒤에 시작한다. OBS는 창을 맡은 한 줄에서 차례로 한다.
        if (o.dying && !o.active) { agenda.after(1) { start(o, ms) }; return }
        if (o.active || o.starting) return
        if (asking) { pop(); return }
        if (o !== camera) state(o, "STARTING")
        if (broken) { pop(); return }
        o.starting = true
        agenda.after(maxOf(2, kotlin.math.abs(ms))) { if (o.starting) { o.starting = false; if (ms < 0) state(o, "STOPPED") else { o.active = true; o.startedAt = agenda.now; o.bases.clear(); o.bases += agenda.now; o.kept = 0; if (o === record) paused = false; state(o, "STARTED") } } }
    }
    fun stop(o: Output) {
        if (!o.active || o.ending) return
        o.stopping = true; if (o !== camera) state(o, "STOPPING")
        agenda.after(if (o === camera) 2 else if (o.retrying) 1 else 880 + rng.nextLong(200)) { if (o.stopping) { fall(o) } }
    }
    /** 서버와 끊겼다. 다시 붙어 보는 동안에도 방송하고 있다고 답하고 시간은 멈춘다. */
    fun drop(o: Output) { if (!o.active || o.dying || o.retrying) return; o.kept = elapsed(o); o.retrying = true; state(o, "RECONNECTING") }
    /** 다시 붙었다. 시간을 처음부터 다시 센다. */
    fun rejoin(o: Output) { if (!o.active || o.dying || !o.retrying) return; o.kept = 0; o.startedAt = agenda.now; o.retrying = false; state(o, "RECONNECTED") }
    /** 끝난다. 끝내라는 말 없이 부르면 오류로 끝난 것이다. */
    fun fall(o: Output) {
        if (!o.active || o.dying) return
        o.kept = elapsed(o); o.dying = true; o.stopping = false; o.retrying = false
        fun end() { o.active = false; if (o === record) paused = false }
        if (linger < 0) { end(); agenda.after(-linger) { o.dying = false; state(o, "STOPPED") } } else { state(o, "STOPPED"); agenda.after(linger) { end(); o.dying = false } }
    }
    /** 아주 짧은 전환의 시작과 끝을 거꾸로 알린다. */
    fun flip() { event("SceneTransitionEnded"); event("SceneTransitionStarted", 3) }
    /** 바뀌는 중에 또 바뀌기 시작했는데 앞의 것이 끝났다는 알림이 뒤에 온다. */
    fun cross() { event("SceneTransitionStarted"); event("SceneTransitionEnded", 3) }
    /** 하고 있는데 끝났다는 알림이 뒤늦게 온다. */
    fun stray(o: Output) = state(o, "STOPPED")
    fun pause(on: Boolean) {
        if (!record.active || record.dying || !pausable || paused == on) return
        if (on) record.kept = elapsed(record) else record.startedAt = agenda.now
        paused = on; state(record, if (on) "PAUSED" else "RESUMED", 1)
    }
    fun mute(name: String, on: Boolean): Pair<Int, JsonObject?> { if (name !in mutes) return 600 to null; mutes[name] = on; event("InputMuteStateChanged") { put("inputName", JsonPrimitive(name)); put("inputMuted", JsonPrimitive(on)) }; return ok }
    fun show(s: Scene, i: Item, on: Boolean) { i.on = on; event("SceneItemEnableStateChanged") { put("sceneItemId", JsonPrimitive(i.id)) } }
    fun rename(s: Scene, name: String) { s.name = name; event("SceneNameChanged") }
    fun remove(s: Scene) { if (scenes.size < 2) return; scenes -= s; if (program === s) { settled(); program = scenes.first(); air = program; crossed = false; event("CurrentProgramSceneChanged") }; if (preview === s) { preview = program; event("CurrentPreviewSceneChanged") }; event("SceneRemoved"); event("SceneListChanged") }
    fun change(fill: () -> Unit) {
        if (changing) return
        changing = true; turn++; turning = false; tail = false; event("CurrentSceneCollectionChanging")
        agenda.after(45) { scenes.clear(); groups.clear(); program = null; preview = null; fill(); air = program; crossed = false; if (studio) preview = program; changing = false; event("CurrentSceneCollectionChanged"); event("CurrentProgramSceneChanged"); hands() }
    }
    /** 창을 닫는다. */
    fun quit() { event("ExitStarted"); changing = true; agenda.after(100) { die(1001) } }
    /** 듣던 쪽이 줄을 놓았다. */
    fun left() { identified = false; session++ }
    fun die(code: Int) { if (!alive) return; alive = false; identified = false; close(code) }

    companion object {
        const val SALT = "salt+/="
        fun hash(s: String): String = Base64.getEncoder().encodeToString(MessageDigest.getInstance("SHA-256").digest(s.toByteArray()))
    }
}

/** 기계와 가짜 OBS를 잇는 컴퓨터. 파일을 읽고 붙고 프로세스를 살피는 데 걸리는 시간이 있다. 기계에 준 것과 기계가 한 말을 모두 적는다. */
class ObsLab(seed: Int = 1, private val brisk: Boolean = true) : Obs.Out {
    val rng = Random(seed)
    val agenda = Agenda()
    val now get() = agenda.now
    val link = Obs(this)
    var fake: FakeObs? = null; private set
    val fakes = ArrayList<FakeObs>()
    /** 켜져 있는 OBS의 번호. 서버를 끈 OBS도 켜져 있는 것이다. */
    var run: String? = null
    var config: ObsServer? = ObsServer(true, 4455, "p4ss-word-만")
    private var line = 0
    private var runs = 0

    /** 기계에 준 것 하나와 그때 기계가 한 말 */
    class Step(val at: Long, val put: JsonObject) { val said = ArrayList<JsonObject>(); var wake: Long? = null }
    val steps = ArrayList<Step>()
    private var step: Step? = null
    var live: Live? = null
    var card: Obs.Card? = null
    val sent = ArrayList<String>()
    var reads = 0

    private fun put(kind: String, vararg more: Pair<String, JsonElement>, work: () -> Unit) {
        check(step == null) { "기계 안에서 기계를 불렀다" }
        val s = Step(now, JsonObject(mapOf("do" to JsonPrimitive(kind)) + more)); step = s; steps += s
        try { work() } finally { step = null }
        s.wake = link.wakeAt
        check(s.wake.let { it == null || it > now }) { "지난 때에 깨워 달라고 했다: $kind ${s.wake} <= $now" }
    }
    private fun said(kind: String, vararg more: Pair<String, JsonElement>) { step!!.said += JsonObject(mapOf("do" to JsonPrimitive(kind)) + more) }
    private fun soon(ms: Long) = if (brisk) 1L else rng.nextLong(ms) + 1

    // 기계가 시키는 일
    override fun read() { said("read"); reads++; agenda.after(soon(20)) { val c = config; put("config", "server" to (c?.let { buildJsonObject { put("enabled", JsonPrimitive(it.enabled)); put("port", JsonPrimitive(it.port)); put("password", JsonPrimitive(it.password)) } } ?: JsonNull)) { link.config(c, now) } } }
    override fun dial(port: Int) {
        said("dial", "port" to JsonPrimitive(port)); val mine = ++line
        val f = fake?.takeIf { it.alive && config?.enabled == true && config?.port == port }
        if (f == null) agenda.after(if (brisk) 1 else 1000 + rng.nextLong(1100)) { if (line == mine) closed(null) }
        else agenda.after(soon(5)) { if (line == mine) if (f.alive) { put("opened") { link.opened(now) }; if (line == mine) f.greet() } else closed(null) }
    }
    private fun closed(code: Int?) { line++; put("closed", "code" to JsonPrimitive(code)) { link.closed(code, now) } }
    override fun send(text: String) {
        said("send", "text" to JsonPrimitive(text)); sent += text
        check(config?.password.let { it.isNullOrEmpty() || it !in text } && "p4ss" !in text) { "비밀번호가 나갔다" }
        val mine = line; val f = fake
        agenda.after(rng.nextLong(2)) { if (line == mine && f?.alive == true) f.hear(text) }
    }
    override fun hang() { said("hang"); line++; fake?.left() }
    override fun look() { said("look"); agenda.after(soon(300)) { app() } }
    override fun live(live: Live) { said("live", "live" to JsonPrimitive(wire.encodeToString(Live.serializer(), live))); check(live != this.live) { "같은 모습을 또 알렸다" }; this.live = live }
    override fun jobs() { said("jobs", "jobs" to wire.encodeToJsonElement(ListSerializer(Job.serializer()), link.jobs(now))) }
    override fun card() { val c = link.card; card = c; said("card", "state" to JsonPrimitive(c.state), "steps" to JsonPrimitive(c.steps), "version" to JsonPrimitive(c.version)) }

    // 시험이 하는 일
    /** OBS를 켠다. */
    fun start(prepare: FakeObs.() -> Unit = {}): FakeObs {
        val mine = ++runs; run = "obs$mine"
        lateinit var f: FakeObs
        f = FakeObs(agenda, rng, config?.password, { text -> if (fake === f && f.alive) heard(bend?.invoke(text) ?: text) }) { code -> if (fake === f) { if (code != 4009) run = null; val l = line; agenda.after(1) { if (line == l) closed(code) } } }
        fake = f; fakes += f
        with(f) { mutes["데스크탑 오디오"] = false; mutes["마이크/보조"] = false; special["desktop1"] = "데스크탑 오디오"; special["mic1"] = "마이크/보조"; prepare(); if (scenes.isEmpty()) { scene("화면", "monitor_capture"); scene("카메라", "dshow_input"); scene("쉬는 시간", "image_source") } }
        return f
    }
    /** OBS가 보낸 글을 뒤튼다. */
    var bend: ((String) -> String?)? = null
    private fun heard(text: String) = put("heard", "text" to JsonPrimitive(text)) { link.heard(text, now) }
    /** 묻는 창이 떠 있는지 볼 수 있는 컴퓨터인가. 맥에서는 아직 보지 않는다. */
    var sees = true
    fun app(installed: Boolean = true, version: String? = "33.0.3") = run.let { r -> val box = sees && r != null && fake?.box == true; put("app", "installed" to JsonPrimitive(installed), "version" to JsonPrimitive(version), "run" to JsonPrimitive(r), "asking" to JsonPrimitive(box)) { link.app(installed, version, r, box, now) } }
    fun enable(on: Boolean) = put("enable", "on" to JsonPrimitive(on)) { link.enable(on, now) }
    fun want(on: Boolean) = put("want", "on" to JsonPrimitive(on)) { link.want(on, now) }

    class Pressed(val name: String, val args: Args, val at: Long, val truth: () -> Boolean) { /** 결과를 알린 그때 정말 그랬는가 */ var held = false; var done: Done? = null; var doneAt = 0L; override fun toString() = "$name $args → ${done?.state} ${done?.code} ${doneAt - at}ms" }
    val presses = ArrayList<Pressed>()
    fun press(name: String, on: Boolean? = null, ref: String? = null, truth: () -> Boolean = { false }): Pressed {
        val p = Pressed(name, Args(ref = ref, on = on), now, truth); presses += p; val nth = presses.size
        put("press", "nth" to JsonPrimitive(nth), "name" to JsonPrimitive(name), "ref" to JsonPrimitive(ref), "on" to JsonPrimitive(on)) {
            link.press(name, p.args, now) { d -> check(p.done == null) { "결과를 두 번 알렸다: $p" }; p.done = d; p.doneAt = now; p.held = truth(); said("done", "nth" to JsonPrimitive(nth), "state" to JsonPrimitive(d.state), "code" to JsonPrimitive(d.code)) }
        }
        return p
    }
    class Picture(val at: Long) { var answered = false; var jpg: String? = null; var doneAt = 0L }
    val pictures = ArrayList<Picture>()
    fun shot(ref: String): Picture {
        val p = Picture(now); pictures += p; val nth = pictures.size
        put("shot", "nth" to JsonPrimitive(nth), "ref" to JsonPrimitive(ref)) { link.shot(ref, now) { jpg -> check(!p.answered); p.answered = true; p.jpg = jpg; p.doneAt = now; said("shot", "nth" to JsonPrimitive(nth), "size" to JsonPrimitive(jpg?.length)) } }
        return p
    }
    fun run(ms: Long) = agenda.run(now + ms, { link.wakeAt }) { put("tick") { link.tick(now) } }
    /** 될 때까지 기다린다. */
    fun until(limit: Long = 10_000, what: () -> Boolean): Long { val from = now; while (!what()) { check(now - from < limit) { "${limit}ms 안에 되지 않았다. live=$live presses=${presses.takeLast(3)}" }; run(1) }; return now - from }

    /** 켜져 있고 이어져서 한 번 읽은 상태로 만든다. */
    fun ready(prepare: FakeObs.() -> Unit = {}): FakeObs { val f = start(prepare); app(); enable(true); want(true); until { live?.link == "on" }; return f }
    fun item(name: String) = live!!.items[name]!!
    /** 어긋났을 때 볼 마지막 몇 걸음 */
    fun tail(n: Int) = steps.takeLast(n).joinToString("\n") { s -> "${s.at} ${s.put.toString().take(300)} → ${s.said.joinToString { it.toString().take(200) }} (${s.wake})" }
}
