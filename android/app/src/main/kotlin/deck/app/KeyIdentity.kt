package deck.app

import android.os.SystemClock
import android.security.KeyStoreException
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Log
import deck.core.Identity
import deck.core.Proof
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.PrivateKey
import java.security.Signature
import java.security.spec.ECGenParameterSpec

/**
 * 이 태블릿의 신원. 개인키는 기기의 보안 영역에서 만들어지고 밖으로 나오지 않는다. 앱을 지우면 함께 사라진다. 엔진의 스레드에서만 쓴다.
 *
 * 새로 만들면 등록한 컴퓨터가 모두 풀린다. 그래서 키가 없다는 분명한 답을 들었을 때만 만든다. 다른 오류는 대개 보안 영역이 다시 시작하는 중이다.
 * 그 자리에서 한 번 다시 열어 보고, 그래도 안 되면 던진다. 엔진이 조금씩 늦춰 가며 다시 부른다. 키가 망가졌다고 하거나 [LOST] 동안 내내 쓰지 못하면
 * 되살릴 수 없는 키로 보고 새로 만든다. 켜지지 않는 앱보다 다시 등록하는 쪽이 낫다.
 */
class KeyIdentity : Identity {
    private class Opened(val key: PrivateKey, val spki: ByteArray) { val id = "tablet-" + Proof.hash(spki).take(22) }
    private var opened: Opened? = null
    /** 잇달아 실패하기 시작한 때와 마지막으로 실패한 때 */
    private var since = 0L
    private var last: Long? = null

    override val publicKey: ByteArray get() = use { it.spki }
    override val id: String get() = use { it.id }
    override fun sign(data: ByteArray): ByteArray = use { Signature.getInstance("SHA256withECDSA").run { initSign(it.key); update(data); sign() } }

    private fun <T> use(work: (Opened) -> T): T = try { work(open()) } catch (e: Exception) {
        Log.w("Deck", "신원 키를 다시 연다", e)
        opened = null
        if (lost(e)) KeyStore.getInstance(STORE).run { load(null); deleteEntry(NAME) }
        work(open())
    }

    private fun open(): Opened = opened ?: run {
        val store = KeyStore.getInstance(STORE).apply { load(null) }
        // 있는지 묻는 함수(containsAlias)는 보안 영역이 답하지 못할 때도 없다고 한다. 열어 보면 없을 때만 null이고 나머지는 던진다.
        val key = store.getKey(NAME, null) ?: KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, STORE).run {
            initialize(KeyGenParameterSpec.Builder(NAME, KeyProperties.PURPOSE_SIGN).setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1")).setDigests(KeyProperties.DIGEST_SHA256).build())
            generateKeyPair().private
        }
        Opened(key as PrivateKey, checkNotNull(store.getCertificate(NAME)).publicKey.encoded).also { opened = it }
    }

    private fun lost(e: Exception): Boolean {
        val now = SystemClock.elapsedRealtime()
        if (last.let { it == null || now - it > CALM }) since = now
        last = now
        return now - since >= LOST || generateSequence<Throwable>(e) { it.cause }.any { it is KeyStoreException && it.numericErrorCode == KeyStoreException.ERROR_KEY_CORRUPTED }
    }

    private companion object {
        const val STORE = "AndroidKeyStore"
        const val NAME = "tablet"
        const val LOST = 30_000L
        /** 이만큼 탈이 없었으면 처음부터 다시 센다. */
        const val CALM = 60_000L
    }
}
