package deck.core

/** 컴퓨터 등록 절차. 진행 중인 것 하나와 마지막 결과만 갖는다. */
class Onboarding(private val me: Identity, private val dialer: Dialer, private val device: Device, private val desk: Desk) {
    interface Desk {
        val hosts: List<String>
        /** 등록한 컴퓨터인가. 컴퓨터 쪽에서 등록을 지웠으면 아니다. 다시 등록할 수 있어야 한다. */
        fun paired(host: String): Boolean
        fun register(record: HostRecord)
        fun changed()
    }

    // ── 등록 ──

    private var step = "idle"
    /** 등록하는 컴퓨터. 끝나거나 실패한 뒤에도 무엇이었는지 보여 준다. */
    private var target: Invite? = null
    private var failure: String? = null
    private var pairing: Pairing? = null
    private var nearby: List<Invite> = emptyList()
    private val offers get() = nearby.filter { !desk.paired(it.host) }.take(8)
    private var scanning = false
    private var scanUntil: Long? = null
    /** 등록 화면이 열려 있어 가까운 컴퓨터를 찾아야 하는가 */
    val looking get() = step == "choose" || step == "scanning"

    fun open() { reset("choose") }
    fun close() { reset("idle") }
    fun scan(now: Long) { reset("scanning"); scanning = true; scanUntil = now + SCAN; device.scan(true) }

    fun scanned(text: String, now: Long) {
        if (step != "scanning" || !text.startsWith("deck:")) return            // 다른 QR이 비쳤다. 계속 찾는다.
        val invite = Invite.parse(text)
        if (invite == null) fail("qr_invalid") else pair(invite, now)
    }
    fun scanClosed(denied: Boolean) { if (step == "scanning") { scanning = false; if (denied) fail("camera_denied") else reset("choose") } }

    /** 와이파이와 유선에 함께 붙은 컴퓨터는 따로따로 찾힌다. 주소를 모아 한 대로 본다. */
    fun found(list: List<Invite>) {
        nearby = list.filter { Proof.plain(it.host) }.groupBy { it.host }.values.mapNotNull { same ->
            val addresses = same.flatMap { it.addresses }.filter(Invite::address).distinct()
            same[0].copy(name = tidy(same[0].name, 40).ifEmpty { "PC" }, addresses = addresses).takeIf { addresses.isNotEmpty() }
        }
        desk.changed()
    }
    fun choose(host: String, now: Long) { offers.firstOrNull { it.host == host }?.let { pair(it, now) } }
    fun accept() { pairing?.accept() }

    private fun pair(invite: Invite, now: Long) {
        reset("connecting"); target = invite
        if (invite.host !in desk.hosts && desk.hosts.size >= 2) { fail("pair_limit"); return }
        pairing = Pairing(me, device.meta.device, device.meta.version, dialer, invite, device::random, device::now, ::progressed).also { it.start(now) }
    }
    private fun progressed() {
        val p = pairing ?: return
        when (p.step) {
            Pairing.Step.CONNECTING -> Unit
            Pairing.Step.COMPARE -> step = "compare"
            Pairing.Step.FAILED -> fail(p.failure ?: "pair_unreachable")
            Pairing.Step.DONE -> { step = "done"; pairing = null; desk.register(p.record!!) }
        }
        desk.changed()
    }
    private fun fail(code: String) { reset("failed", keep = true); failure = code }
    private fun reset(next: String, keep: Boolean = false) {
        val p = pairing; pairing = null; p?.cancel()
        if (scanning) { scanning = false; device.scan(false) }
        scanUntil = null
        step = next; failure = null; if (!keep) target = null
        desk.changed()
    }

    // ── 시간과 화면 ──

    val wakeAt: Long? get() = listOfNotNull(scanUntil, pairing?.wakeAt).minOrNull()
    fun tick(now: Long) {
        // 켜 둔 채 잊은 카메라는 스스로 끈다.
        if (scanUntil.let { it != null && now >= it }) reset("choose")
        pairing?.tick(now)
    }

    fun pairingView() = PairingView(
        step, offers.map { Nearby(it.host, it.name, it.os) }, target?.host, target?.name, target?.os, pairing?.code, pairing?.accepted == true,
        failure?.let { code -> Reason(code, target?.let { mapOf("host" to it.name) }) },
    )
    companion object { const val SCAN = 5 * 60_000L }
}
