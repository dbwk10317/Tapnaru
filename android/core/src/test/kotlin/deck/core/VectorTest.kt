package deck.core

import kotlinx.serialization.json.*
import java.io.File
import java.security.KeyFactory
import java.security.Signature
import java.security.spec.X509EncodedKeySpec
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

internal fun vector(name: String): JsonObject = json.parseToJsonElement(File(System.getProperty("contract"), "vectors/$name.json").readText()).jsonObject

class VectorTest {
    private fun JsonObject.text(name: String) = getValue(name).jsonPrimitive.content

    @Test fun `단축키 표기`() {
        for (c in vector("chords").getValue("cases").jsonArray.map { it.jsonObject }) {
            val os = Os.of(c.text("os")); val at = "${os.id} ${c.text("text")}"
            val chord = Chord.parse(c.text("text"), os)
            assertEquals(c.getValue("ok").jsonPrimitive.boolean, chord != null, at)
            assertEquals(c.getValue("blocked").jsonPrimitive.boolean, chord?.blocked ?: true, at)
            if (chord == null || chord.blocked) continue
            assertEquals(c.getValue("typing").jsonPrimitive.boolean, chord.typing, at)
            assertEquals(c.getValue("ime").jsonPrimitive.boolean, chord.composing, at)
            assertEquals(c.getValue("legend").jsonArray.map { it.jsonPrimitive.content }, chord.legend, at)
            assertEquals(c.text("text"), chord.text, at)
        }
    }

    @Test fun `모든 조합의 판정이 표와 같다`() {
        val table = vector("chords").getValue("table").jsonObject; val keys = table.getValue("keys").jsonArray.map { it.jsonPrimitive.content }
        for (r in table.getValue("rows").jsonArray.map { it.jsonObject }) {
            val os = Os.of(r.text("os")); val mods = r.text("mods")
            val got = keys.joinToString("") { k ->
                val c = Chord.parse(if (mods.isEmpty()) k else "$mods+$k", os)
                if (c == null) "-" else if (c.blocked) "x" else if (c.composing) "i" else if (c.typing) "t" else "c"
            }
            assertEquals(r.text("is"), got, "${os.id} $mods")
        }
    }

    @Test fun `등록과 인사의 값`() {
        val v = vector("pairing")
        val spki = v.text("spki"); val keyHash = v.text("keyHash")
        assertEquals(spki, Proof.hash(Proof.decode(v.text("hostSpkiDer"))))
        assertEquals(keyHash, Proof.hash(Proof.decode(v.text("tabletKeyDer"))))
        for (c in v.getValue("compare").jsonArray.map { it.jsonObject }) {
            assertEquals(c.text("commit"), Proof.commit(spki, keyHash, c.text("hostNonce")))
            assertEquals(c.text("code"), Proof.code(spki, keyHash, c.text("tabletNonce"), c.text("hostNonce")))
        }
        // 태블릿이 서명하는 글자열이 벡터와 같은지, 벡터의 서명이 그 글자열의 것인지 본다.
        val signed = ArrayList<String>()
        val me = object : Identity {
            override val id = v.text("tablet"); override val publicKey = Proof.decode(v.text("tabletKeyDer"))
            override fun sign(data: ByteArray): ByteArray { signed += String(data); return ByteArray(0) }
        }
        Proof.hello(me, v.text("host"), v.text("nonce"), spki); Proof.pair(me, v.text("host"), v.text("nonce"), spki, v.text("token")); Proof.pair(me, v.text("host"), v.text("nonce"), spki, null)
        val key = KeyFactory.getInstance("EC").generatePublic(X509EncodedKeySpec(me.publicKey))
        for ((i, name) in listOf("hello", "pair", "pairOpen").withIndex()) {
            val o = v.getValue(name).jsonObject
            assertEquals(o.getValue("lines").jsonArray.joinToString("\n") { it.jsonPrimitive.content }, signed[i], name)
            assertTrue(Signature.getInstance("SHA256withECDSA").run { initVerify(key); update(signed[i].toByteArray()); verify(Proof.decode(o.text("proof"))) }, name)
        }
    }

    @Test fun `시간과 크기의 상한이 규약과 같다`() {
        val block = java.io.File(System.getProperty("contract"), "protocol.ts").readText().substringAfter("export const LIMITS = {").substringBefore("} as const")
        val contract = Regex("(?m)^ {2}(\\w+): (\\d+),").findAll(block).associate { it.groupValues[1] to it.groupValues[2].toLong() }
        assertEquals(contract, with(Limits) {
            mapOf(
                "messageBytes" to MESSAGE_BYTES.toLong(), "leaseMs" to LEASE, "epochs" to EPOCHS.toLong(), "renewMs" to RENEW, "marginMs" to MARGIN, "beatMs" to BEAT, "silentMs" to SILENT, "pairMs" to PAIR,
                "confirmMs" to CONFIRM, "recordMs" to RECORD, "resultMs" to RESULT, "actionsPerSecond" to ACTIONS_PER_SECOND.toLong(), "results" to RESULTS.toLong(), "shortcuts" to SHORTCUTS.toLong(),
                "helloBytes" to HELLO_BYTES.toLong(), "helloMs" to HELLO, "strangers" to STRANGERS.toLong(), "speakerMs" to SPEAKER, "settleMs" to SETTLE, "calMs" to CAL, "windows" to WINDOWS.toLong(),
            )
        })
        val live = java.io.File(System.getProperty("contract"), "protocol.ts").readText().substringAfter("export const LIVE_LIMITS = {").substringBefore("} as const")
        assertEquals(Regex("(\\w+): ([\\d_]+)").findAll(live).associate { it.groupValues[1] to it.groupValues[2].replace("_", "").toInt() }, with(LiveLimits) { mapOf("list" to LIST, "name" to NAME, "shot" to SHOT, "blank" to BLANK, "shotHeight" to SHOT_HEIGHT, "shotQuality" to SHOT_QUALITY) })
    }
}
