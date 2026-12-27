package deck.host

import deck.core.BadMessage
import deck.core.FromHost
import deck.core.Proof
import deck.core.ToHost
import deck.core.over
import deck.core.sound
import deck.core.wire
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.security.KeyFactory
import java.security.MessageDigest
import java.security.Signature
import java.security.spec.X509EncodedKeySpec

/** 컴퓨터 쪽의 읽고 쓰기와 서명 확인 */
object HostWire {
    private val known = setOf(
        "hello", "pair", "pair.nonce", "pair.accept", "resync", "probe", "want", "beat", "lease.request", "lease.answer", "lease.release", "action",
        "app.set", "icon.get", "shot.get", "record", "record.cancel", "shortcut.propose", "cal.begin", "cal.mark", "cal.end",
    )
    /** 모르는 종류면 null. 형식이 다르면 [BadMessage] */
    fun read(text: String, limit: Int): ToHost? {
        if (over(text, limit)) throw BadMessage("너무 큰 메시지")
        if (!sound(text)) throw BadMessage("읽을 수 없음")
        try {
            val o = wire.parseToJsonElement(text) as? JsonObject ?: throw BadMessage("객체가 아님")
            if ((o["t"]?.jsonPrimitive?.content ?: throw BadMessage("종류가 없음")) !in known) return null
            return wire.decodeFromJsonElement(ToHost.serializer(), o)
        } catch (e: IllegalArgumentException) { throw BadMessage("읽을 수 없음", e) }
    }
    fun write(m: FromHost): String = wire.encodeToString(FromHost.serializer(), m)

    /** P-256 공개키(SPKI DER)의 앞부분. 이 뒤에 눌러 적지 않은 점 64바이트가 온다. 다른 곡선이나 다른 표기는 받지 않는다. */
    private val P256 = Proof.decode("MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE")

    fun verify(key: String, proof: String, vararg lines: String): Boolean = try {
        val der = Proof.decode(key)
        require(der.size == P256.size + 64 && P256.indices.all { der[it] == P256[it] })
        val k = KeyFactory.getInstance("EC").generatePublic(X509EncodedKeySpec(der))
        Signature.getInstance("SHA256withECDSA").run { initVerify(k); update(lines.joinToString("\n").toByteArray()); verify(Proof.decode(proof)) }
    } catch (_: java.security.GeneralSecurityException) { false } catch (_: IllegalArgumentException) { false }
    fun same(a: String, b: String) = MessageDigest.isEqual(a.toByteArray(), b.toByteArray())
}
