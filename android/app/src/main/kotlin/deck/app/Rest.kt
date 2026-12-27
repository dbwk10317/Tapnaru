package deck.app

/** 앞에 있는 덱이 컴퓨터와 연결된 동안만 화면을 켜 둔다. 시간은 ms. */
class Rest {
    /** 기본값 0은 밝기를 그대로 둔다. 사용자가 시간을 고른 경우에만 화면을 어둡게 한다. */
    var after = 0L
    private var visible = false
    private var linked = false
    val keep get() = visible && linked
    private var touchedAt = 0L
    private var wokeAt: Long? = null

    fun update(now: Long, visible: Boolean = this.visible, linked: Boolean = this.linked) {
        val before = keep
        this.visible = visible
        this.linked = linked
        if (before != keep) { touchedAt = now; wokeAt = null }
    }
    fun touch(now: Long) { if (dim(now)) wokeAt = now; touchedAt = now }
    fun dim(now: Long) = keep && after > 0 && now - touchedAt >= after
    /** 지금 닿는 손은 화면을 보고 댄 것이 아니다. 어둡거나, 밝아졌어도 사람이 알아보기에는 이르다. 이때 닿은 것은 화면에 전하지 않는다. */
    fun blind(now: Long) = dim(now) || wokeAt.let { it != null && now - it < BLIND }
    /** 위의 답이 저절로 바뀌는 다음 시각까지 남은 시간. 없으면 null */
    fun next(now: Long): Long? = if (!keep) null else listOfNotNull(
        (touchedAt + after).takeIf { after > 0 && !dim(now) },
        wokeAt?.let { it + BLIND }?.takeIf { it > now },
    ).minOrNull()?.let { it - now }

    companion object {
        /** 펜이 다가오거나 마우스가 움직이면 닿기 전에 먼저 밝아진다. 이만큼은 본 것으로 치지 않는다. */
        const val BLIND = 300L
    }
}
