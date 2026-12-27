package deck.core

/** 소리 구획을 만든다. 읽지 못한 값은 비워 둔다. 다른 컴퓨터의 값이나 전환 전의 값을 남기지 않는다. */
object Sound {
    fun token(host: HostState, ref: String, gen: Long) = "${host.id}|${host.session}|$ref|$gen"
    /** 화면에 보인 출력과 지금의 출력이 같은지 견주는 값. 쓸 출력이 없는 동안에는 연결마다 하나다. */
    fun token(target: HostState?): String {
        val o = target?.audio?.takeIf { it.speaker != "pending" }?.output
        return if (o != null) token(target, o.ref, o.gen) else "none|${target?.id}|${target?.session}"
    }

    fun view(target: HostState?, linked: List<HostState>, lock: Reason?): AudioView {
        val report = target?.audio
        val o = report?.output
        val output = when {
            target == null || report == null -> blank("locked", lock ?: Reason("observing"))
            // 곧 공유 스피커로 바뀐다. 잠깐 쓰는 다른 출력의 음량을 보이면 스피커의 것으로 안다.
            report.speaker == "pending" -> blank("connecting", Reason("speaker_connecting"), report)
            o == null -> blank("absent", Reason(if (report.speaker == "absent") "speaker_absent" else "output_absent"), report)
            else -> AudioView.Output(
                state = if (o.canVolume || o.canMute) "ready" else "unsupported",
                reason = when { !o.canVolume -> Reason("output_no_volume"); report.speaker == "absent" -> Reason("speaker_absent"); else -> null },
                name = o.name, kind = o.kind, shared = o.shared, volume = o.volume, muted = o.muted, canVolume = o.canVolume, canMute = o.canMute,
                choices = choices(report), switchable = report.switchable,
            )
        }
        return AudioView(
            hostId = target?.id,
            token = token(target),
            output = output,
            mixer = if (o != null && report.speaker != "pending") report.mixer else null,
            spotify = report?.spotify,
            mics = linked.map { h ->
                val m = h.audio?.mic
                AudioView.Mic(
                    hostId = h.id,
                    token = if (m != null) token(h, m.ref, m.gen) else "none|${h.id}|${h.session}",
                    name = m?.name,
                    live = m?.live,
                    controllable = h === target && m != null && m.canMute,
                    reason = when {
                        h.audio == null -> Reason("mic_unreadable")
                        m == null -> Reason("mic_absent")
                        m.live == null -> Reason("mic_unreadable")
                        h !== target -> Reason("not_target", mapOf("host" to h.name))
                        else -> null
                    },
                )
            },
        )
    }

    private fun choices(r: AudioReport) = r.choices.map { AudioView.Choice(it.ref, it.name, it.kind, it.ref == r.output?.ref) }
    private fun blank(state: String, reason: Reason, r: AudioReport? = null) =
        AudioView.Output(state, reason, null, "other", false, null, null, canVolume = false, canMute = false, choices = r?.let(::choices) ?: emptyList(), switchable = r?.switchable ?: false)
}
