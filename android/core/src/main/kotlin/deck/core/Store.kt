package deck.core

import kotlinx.serialization.Serializable
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.nio.channels.FileChannel
import java.nio.file.Files
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.nio.file.StandardCopyOption.REPLACE_EXISTING
import java.nio.file.StandardOpenOption.READ
import java.util.concurrent.Executor
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/** 등록한 컴퓨터. 주소는 다시 찾기 위한 단서일 뿐이고 신원은 spki로 확인한다. */
@Serializable data class HostRecord(
    val id: String, val name: String, val os: String, val form: String, val mark: Int, val spki: String,
    val addresses: List<String> = emptyList(), val version: String? = null, val renamed: Boolean = false,
)

@Serializable data class Saved(
    val format: Int = FORMAT,
    val hosts: List<HostRecord> = emptyList(),
    val preferred: String? = null,
    val prefs: Prefs = Prefs(),
    /** "컴퓨터|앱" → 사용자 배열. 앱을 제외하거나 컴퓨터에서 지워도 남는다. */
    val profiles: Map<String, Profile> = emptyMap(),
    /** 배열을 가진 앱의 이름과 팩. 컴퓨터에 닿지 않아도 보관함에 보이도록 둔다. */
    val apps: Map<String, SavedApp> = emptyMap(),
    /** "컴퓨터|user.값" → 배열에 놓은 사용자 단축키. 컴퓨터에 닿지 않아도 내보낼 수 있도록 마지막으로 받은 값을 둔다. */
    val keys: Map<String, SavedKey> = emptyMap(),
    /** 컴퓨터 → 기본 덱에 프로그램이 놓이는 차례. 손이 기억하는 자리가 바뀌지 않도록 남긴다. */
    val programs: Map<String, List<Program>> = emptyMap(),
    /** 컴퓨터 → 그 컴퓨터가 사용량을 읽을 수 있는 에이전트. 켤 때마다 배열이 달라 보이지 않도록 남긴다. */
    val agents: Map<String, List<String>> = emptyMap(),
    /** 컴퓨터 → 거기서 사용량을 마지막으로 읽은 날(1970년부터의 날수). 날이 바뀔 때만 적는다. */
    val read: Map<String, Long> = emptyMap(),
    /** 등록을 해제했지만 배열이 남아 있는 컴퓨터 → 운영체제. 그 배열도 내보낼 수 있다. */
    val once: Map<String, String> = emptyMap(),
) {
    /** 읽히기는 하지만 이 판이 이해하지 못하는 값을 뺀다. 이런 값 때문에 켜지지 않는 일이 없어야 한다. */
    internal fun sane(): Saved {
        val known = hosts.filter { Proof.plain(it.id) }.distinctBy { it.id }.take(2)
        val marks = known.map { it.mark }.toSet() == setOf(1, 2) || known.size < 2 && known.all { it.mark in 1..2 }
        return copy(
            hosts = known.mapIndexed { i, h -> h.copy(addresses = h.addresses.filter(Invite::address).distinct().take(Peer.ADDRESSES), mark = if (marks) h.mark else i + 1) },
            preferred = preferred?.takeIf { id -> known.any { it.id == id } },
            prefs = prefs.sane(), once = once.filter { (id, os) -> Proof.plain(id) && known.none { it.id == id } && Os.entries.any { it.id == os } },
            // 새 판에서 없어진 동작과 모드를 뺀다. 이름을 모르는 키가 남거나, 눌러 본 뒤에야 안 된다고 하는 일이 없다.
            profiles = profiles.mapValues { (key, p) ->
                val pack = if (key.endsWith("|${Engine.COMMON}")) Packs.common else apps[key]?.takeIf { it.pack == null || it.pack in Packs.all }?.let { Packs.layout(it.pack) }
                p.copy(cells = Layout.sane(pack, p.cells), versions = p.versions.map { it.copy(cells = Layout.sane(pack, it.cells)) })
            },
        )
    }
    companion object { const val FORMAT = 1 }
}
/** 기본 덱에 놓인 앱. 팩이 같으면 다른 컴퓨터에서도 같은 프로그램이다. */
@Serializable data class Program(val ref: String, val pack: String? = null)
@Serializable data class SavedKey(val chord: String, val label: String)
@Serializable data class SavedApp(val name: String, val pack: String?, val at: Long)

/**
 * 설정 파일. 새 내용을 옆에 다 쓰고 디스크에 닿은 것을 확인한 뒤 이름만 바꾼다. 어느 순간에 꺼져도 온전한 파일이 남는다.
 * 앞의 정상 파일 하나를 함께 두고, 읽을 수 없으면 그것으로 되돌린다.
 *
 * 디스크는 때로 수백 ms씩 늦는다. 사용자가 저장을 눌렀을 때만 [save]로 끝까지 기다리고, 나머지는 [keep]으로 later에 맡긴다. 엔진이 멈추면 제어권도 끊긴다.
 * first는 아직 정한 것이 없을 때의 설정이다.
 */
class Store(private val dir: File, private val first: Prefs = Prefs(), private val later: Executor = Executor(Runnable::run)) {
    private val main = File(dir, "deck.json")
    private val previous = File(dir, "deck.prev.json")
    private val temporary = File(dir, "deck.new.json")
    /** 파일을 만지는 동안 잡는다. */
    private val lock = ReentrantLock()
    /** 맡겼지만 아직 쓰지 않은 것 */
    @Volatile private var waiting: Saved? = null
    /** 맡긴 것을 쓰지 못했다. later의 스레드에서 부른다. */
    @Volatile var failed: () -> Unit = {}

    /** 되돌렸으면 [Loaded.recovered]가 true */
    class Loaded(val saved: Saved, val recovered: Boolean)

    fun load(): Loaded = lock.withLock {
        // 맡은 것을 디스크에 쓰지 못했으면 디스크에 있는 것은 옛것이다. 엔진이 새로 시작해도 지운 컴퓨터가 되살아나지 않는다.
        if (!flush()) waiting?.let { return Loaded(it.sane(), false) }
        read(main)?.let { return Loaded(it.sane(), false) }
        // 이름을 바꾸던 순간에 꺼졌다. 새 파일은 이미 다 써 두었다.
        if (!main.exists()) read(temporary)?.let { return Loaded(it.sane(), false) }
        read(previous)?.let { return Loaded(it.sane(), true) }
        // 처음 켠 것이 아니라 두 파일이 모두 망가졌다면 지우지 않고 옆에 남겨 둔다.
        val damaged = main.exists()
        if (damaged) try { val _ = main.copyTo(File(dir, "deck.damaged.json"), overwrite = true) } catch (_: IOException) {}
        Loaded(Saved(prefs = first), damaged)
    }

    /** 뒤에서 쓰게 한다. 쓰기 전에 새것이 오면 새것만 쓴다. */
    fun keep(saved: Saved) { waiting = saved; later.execute { if (!lock.withLock(::flush)) failed() } }
    /** 다 쓴 뒤에 돌아온다. 앞서 맡긴 것은 이 안에 들어 있으므로 따로 쓰지 않는다. */
    fun save(saved: Saved): Boolean = lock.withLock { write(saved).also { if (it) waiting = null } }

    private fun flush(): Boolean { val next = waiting ?: return true; return write(next).also { if (it && waiting === next) waiting = null } }
    private fun write(saved: Saved): Boolean = try {
        dir.mkdirs()
        val text = json.encodeToString(Saved.serializer(), saved)
        FileOutputStream(temporary).use { it.write(text.toByteArray()); it.flush(); it.fd.sync() }
        if (read(temporary) != saved) throw IOException("쓴 내용이 다르다")
        if (read(main) != null) { val _ = Files.move(main.toPath(), previous.toPath(), ATOMIC_MOVE, REPLACE_EXISTING) }
        val _ = Files.move(temporary.toPath(), main.toPath(), ATOMIC_MOVE, REPLACE_EXISTING)
        // 바뀐 이름까지 디스크에 닿게 한다. Windows에서는 폴더를 열 수 없고 그럴 필요도 없다.
        try { FileChannel.open(dir.toPath(), READ).use { it.force(true) } } catch (_: IOException) {}
        true
    } catch (_: IOException) { false }

    private fun read(file: File): Saved? = try {
        if (!file.exists()) null else json.decodeFromString(Saved.serializer(), file.readText()).takeIf { it.format == Saved.FORMAT }
    } catch (_: IOException) { null } catch (_: IllegalArgumentException) { null }
}
