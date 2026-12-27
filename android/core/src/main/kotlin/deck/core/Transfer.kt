package deck.core

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/**
 * 내보내고 가져오는 배열. 컴퓨터 이름·주소·지문·등록 자격과 경로는 담지 않는다.
 * 단축키는 가져온 뒤 컴퓨터에서 승인해야 쓸 수 있다.
 */
@Serializable data class Transfer(val kind: String = KIND, val format: Int = FORMAT, val apps: List<Entry>, val prefs: Prefs? = null) {
    /**
     * ref는 앱의 별칭이다. 아는 앱은 어느 컴퓨터에서나 같고(windows:chrome) 모르는 앱은 그 컴퓨터에서만 같다. 앱의 자리는 알 수 없다.
     * from은 내보낸 컴퓨터의 표시다. 같은 컴퓨터에 되돌려 놓을 때만 쓰이고, 표시로 컴퓨터를 알아낼 수는 없다.
     */
    @Serializable data class Entry(
        val os: String, val pack: String?, val name: String, val cells: Map<String, Cell>, val shortcuts: List<Shortcut> = emptyList(), val ref: String? = null, val from: String? = null,
    )
    @Serializable data class Shortcut(val action: String, val chord: String, val label: String)

    /** 배열을 받을 컴퓨터. no는 지금 받을 수 없는 까닭이다. */
    class Shore(val id: String, val os: String, val apps: List<App>, val no: Reason?)
    /** 배열 하나가 놓일 자리. app이 null이면 기본 덱이다. */
    class Landing(val host: String, val app: App?, val entry: Entry, val cells: Map<String, Cell>) {
        val key get() = "$host|${app?.ref ?: Engine.COMMON}"
        val pack get() = if (app == null) Packs.common else Packs.layout(app.pack)
        /** 이 배열이 쓰는, 사용자가 기록한 단축키 */
        val shortcuts get() = cells.values.flatMapTo(HashSet()) { it.user }.let { used -> entry.shortcuts.filter { it.action in used } }
    }

    /**
     * 놓일 자리를 모두 정한다. 내보낸 컴퓨터가 등록돼 있으면 그 컴퓨터에만 되돌리고, 모르는 컴퓨터의 것은 운영체제가 같은 컴퓨터에 넣는다.
     * 한 자리에 둘이 오면 제 컴퓨터의 것이 이긴다. 놓지 못하는 배열은 까닭과 함께 돌려준다.
     */
    fun land(shores: List<Shore>): Pair<List<Landing>, List<Pair<Entry, Reason>>> {
        val own = shores.associateBy { mark(it.id) }; val places = LinkedHashMap<String, Landing>(); val left = ArrayList<Pair<Entry, Reason>>()
        for (a in apps.sortedBy { it.from !in own }) {
            val home = own[a.from]; val near = shores.filter { it.os == a.os && (home == null || it === home) }
            val fit = near.filter { it.no == null }.mapNotNull { s ->
                val app = if (a.pack == Packs.common.id) null else target(a, s.apps) ?: return@mapNotNull null
                Landing(s.id, app, a, if (home != null) a.cells else cells(a, s.apps))
            }
            val taken = fit.count { places.putIfAbsent(it.key, it) != null }
            // 닿지 않는 컴퓨터가 있으면 그것부터 말한다. 그 앱은 거기에 있을지도 모른다.
            if (near.isEmpty()) left += a to Reason("import_os", mapOf("name" to if (a.os == "macos") "Mac" else "Windows"))
            else if (fit.isEmpty()) left += a to (near.firstNotNullOfOrNull { it.no } ?: Reason("import_app"))
            else if (taken == fit.size) left += a to Reason("import_taken")
        }
        return places.values.toList() to left
    }

    companion object {
        private const val KIND = "deck-profile"
        private const val FORMAT = 1
        /** 이보다 긴 글은 읽지 않는다. 배열을 가득 채워도 이만큼 길지 않다. */
        const val LARGEST = 1_000_000

        /** os는 컴퓨터의 운영체제다. 등록을 해제한 컴퓨터의 것도 배열이 남아 있으면 안다. 모르는 컴퓨터의 배열은 담지 않는다. */
        fun write(saved: Saved, os: (host: String) -> String?): String {
            val entries = saved.profiles.filterValues { it.cells.isNotEmpty() }.mapNotNull { (key, p) ->
                val host = key.substringBefore('|')
                val system = os(host) ?: return@mapNotNull null
                val app = saved.apps[key]
                val common = key.endsWith("|${Engine.COMMON}")
                if (app == null && !common) return@mapNotNull null
                val used = p.cells.values.flatMapTo(LinkedHashSet()) { it.user }
                val shortcuts = used.mapNotNull { id -> saved.keys["$host|$id"]?.let { Shortcut(id, it.chord, it.label) } }
                Entry(system, if (common) "common" else app!!.pack, if (common) "" else app!!.name, p.cells, shortcuts, ref = if (common) null else key.substringAfter('|'), from = mark(host))
            }
            return json.encodeToString(serializer(), Transfer(apps = entries, prefs = saved.prefs))
        }

        /** 파일도 바깥에서 온 글이다. 컴퓨터가 받지 않을 글자가 섞여 있으면 배열에 넣지 않는다. */
        private fun fine(text: String) = !over(text, LARGEST) && sound(text)
        fun read(text: String): Transfer? {
            if (!fine(text)) return null
            val t = try { json.decodeFromString(serializer(), text) } catch (_: IllegalArgumentException) { return null }
            if (t.kind != KIND || t.format != FORMAT) return null
            return t.copy(prefs = t.prefs?.sane(), apps = t.apps.mapNotNull { a ->
                val os = Os.entries.firstOrNull { it.id == a.os } ?: return@mapNotNull null
                a.copy(
                    name = tidy(a.name, 80), cells = Layout.sane(Packs.layout(a.pack), a.cells),
                    shortcuts = a.shortcuts.filter { s -> user(s.action) && Chord.parse(s.chord, os)?.blocked == false }.map { it.copy(label = tidy(it.label, Draft.LABEL)) },
                )
            })
        }
        /** 내보낸 컴퓨터의 표시 */
        fun mark(host: String) = Proof.hash("deck-profile|$host".toByteArray()).take(12)
        /**
         * 배열이 놓일 앱. 같은 앱이라고 확인한 것만 고른다. 팩이 같아도 다른 앱일 수 있고(Chrome과 Edge) 이름만 같아도 다른 앱일 수 있다.
         * 판이 달라 별칭이 다른 앱(Resolve와 그 무료판)은 팩과 이름이 함께 같아야 한다. 배열의 틀이 다르면 놓지 않는다.
         */
        fun target(a: Entry, apps: List<App>): App? =
            (apps.firstOrNull { it.ref == a.ref } ?: apps.singleOrNull { a.pack != null && it.pack == a.pack && it.name.equals(a.name, ignoreCase = true) })?.takeIf { Packs.layout(it.pack) === Packs.layout(a.pack) }

        /** 다른 컴퓨터에서 만든 배열의 칸. 앱을 여는 칸은 같은 별칭의 앱이 이 컴퓨터에도 있을 때만 남고, 없으면 빈 칸이 된다. 그 자리에 다른 동작이 몰래 들어서지 않는다. */
        fun cells(a: Entry, apps: List<App>): Map<String, Cell> {
            fun here(id: String) = !Compose.opens(id) && !Compose.decks(id) || apps.any { it.ref == id.substringAfter(':') }
            return a.cells.mapValues { (_, c) -> if (c.action?.let(::here) == false) Cell(null) else c.copy(hold = c.hold?.takeIf(::here), double = c.double?.takeIf(::here)) }
        }

        /** 더 새로운 앱에서 만든 파일인가. 모양이 달라져 읽을 수 없어도 까닭은 말할 수 있다. */
        fun newer(text: String): Boolean = fine(text) && try {
            val o = json.parseToJsonElement(text).jsonObject
            o["kind"]?.jsonPrimitive?.contentOrNull == KIND && (o["format"]?.jsonPrimitive?.intOrNull ?: 0) > FORMAT
        } catch (_: IllegalArgumentException) { false }
        /** 사용자가 기록한 단축키의 이름. 컴퓨터도 같은 규칙으로 받는다. */
        fun user(id: String) = id.startsWith("user.") && Proof.plain(id.drop(5))
    }
}
