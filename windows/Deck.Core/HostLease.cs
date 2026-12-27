namespace Deck;

/// <summary>자격 판단에 쓰는 컴퓨터의 상태</summary>
/// <param name="Cal">통과한 교정. 없으면 null</param>
/// <param name="Gen">기준 장치가 바뀔 때마다 오르는 번호</param>
public sealed record HostEnv(bool Paused = false, string Screen = "ready", string? Cal = null, string Basis = "hub", string Hub = "unknown", string Keyboard = "unknown", long Gen = 0);

/// <summary>
/// 한 태블릿에게 주는 제어 자격. 시각은 이 컴퓨터의 단조 시계(절전 시간 포함).
///
/// 명령은 태블릿이 답한 nonce에 매인다. nonce의 수명은 낸 순간에 정해지므로 답이나 명령이 아무리 늦게 와도 늘어나지 않는다.
/// contract/vectors/lease.json이 기준이다.
/// </summary>
public sealed class HostLease(Func<string> nonce, Func<string> key, Action<FromHost> send)
{
    public HostEnv Env { get; private set; } = new();
    /// <summary>지금까지 본 가장 큰 epoch. 태블릿이 다시 붙어도 이어서 쓴다.</summary>
    public int Highest;
    private int? epoch;
    private string basis = "";
    private bool open;                                       // 직접 고르기에서는 확인 키를 누른 뒤 열린다.
    private (string Nonce, long At)? waiting;                // 답을 기다리는 nonce와 낸 시각
    private readonly List<(string Nonce, long Until)> good = [];
    private long nextAt;
    private long? confirmUntil;
    private bool manualGranted;

    public string? Holding => epoch is not null && open ? basis : null;
    public bool Confirming => confirmUntil is not null;
    public long? ConfirmBy => confirmUntil;
    /// <summary>마지막 자격이 끝난 이유. 태블릿이 내려놓았으면 null</summary>
    public string? Ended { get; private set; }
    /// <summary>다음에 <see cref="Tick"/>을 불러야 하는 시각</summary>
    public long? WakeAt => confirmUntil ?? (epoch is null ? null : waiting is { } w ? w.At + Limits.Lease : nextAt);

    public void Request(int epoch, string basis, long now)
    {
        if (epoch <= Highest || epoch > Limits.Epochs) { send(new FromHost.LeaseRefused(epoch, "stale_session")); return; }
        Highest = epoch;
        End("replaced");
        if (Refusal(basis) is { } code) { send(new FromHost.LeaseRefused(epoch, code)); return; }
        this.epoch = epoch; this.basis = basis;
        if (basis == "manual" && !manualGranted)
        {
            confirmUntil = now + Limits.Confirm;
            send(new FromHost.LeaseConfirm(epoch, key(), Limits.Confirm));
        }
        else { open = true; Issue(now); }
    }

    public void Answer(int epoch, string nonce, long now)
    {
        if (this.epoch != epoch || waiting is not { } w || w.Nonce != nonce) return;
        if (now - w.At >= Limits.Lease) { End("lease_expired"); return; }
        good.Add((nonce, w.At + Limits.Lease));
        waiting = null;
        nextAt = w.At + Limits.Renew;
        Tick(now);
    }

    /// <summary>태블릿이 내려놓았다. 이 번호까지는 다시 받지 않는다.</summary>
    public void Release(int epoch)
    {
        if (epoch <= Limits.Epochs) Highest = Math.Max(Highest, epoch);
        // 가장 최근 번호를 내려놓으면 직접 고르기의 허락도 끝난다. 자격이 먼저 끝나 있었더라도 같다.
        if (epoch >= Highest) manualGranted = false;
        if (this.epoch <= epoch) Clear();
        send(new FromHost.LeaseEnded(epoch, "released"));
    }

    public void Confirm(bool yes, long now)
    {
        if (confirmUntil is null || epoch is not { } e) return;
        confirmUntil = null;
        if (yes) { manualGranted = true; open = true; Issue(now); } else { Clear(); send(new FromHost.LeaseRefused(e, "pick_denied")); }
    }

    public void Update(HostEnv next)
    {
        var moved = next.Gen != Env.Gen;
        Env = next;
        if (moved || Refusal("manual") is not null) manualGranted = false;
        if (epoch is not { } e) return;
        var code = Refusal(basis) ?? (basis == "manual" && moved ? "manual_device_changed" : null);
        if (code is null) return;
        if (confirmUntil is not null) { Clear(); send(new FromHost.LeaseRefused(e, code)); } else End(code);
    }

    public void Tick(long now)
    {
        if (epoch is not { } e) return;
        if (confirmUntil is { } until) { if (now >= until) { Clear(); send(new FromHost.LeaseRefused(e, "pick_expired")); } return; }
        if (waiting is { } w) { if (now - w.At >= Limits.Lease) End("lease_expired"); } else if (now >= nextAt) Issue(now);
        good.RemoveAll(g => g.Until <= now);
    }

    /// <summary>이 증표로 온 명령을 받아도 되는가. 되면 null</summary>
    public string? Check(int epoch, string nonce, long now)
    {
        if (this.epoch != epoch) return "route_lost";
        foreach (var g in good) if (g.Nonce == nonce && now < g.Until) return null;
        return "expired";
    }

    public void Close() { manualGranted = false; Clear(); }

    /// <summary>자동 자격을 지금 줄 수 없는 이유</summary>
    public string? Why => Refusal("auto");

    private string? Refusal(string basis)
    {
        var e = Env;
        if (e.Paused) return "host_paused";
        if (e.Screen == "locked") return "host_locked";
        if (e.Screen != "ready") return "host_asleep";
        // 직접 고르기는 사람이 확인했고, 한 대만 쓰는 태블릿에는 견줄 상대가 없다. 전에 확인해 둔 배선이 남아 있어도 보지 않는다.
        if (basis is "single" or "manual") return null;
        if (basis != "auto") return "update_tablet";
        if (e.Cal is null) return "not_calibrated";
        return (e.Basis == "keyboard" ? e.Keyboard == "on_path" : e.Hub == "present") ? null : "hub_left";
    }

    private void Issue(long now)
    {
        var n = nonce();
        waiting = (n, now);
        send(new FromHost.LeaseChallenge(epoch!.Value, n));
    }

    private void End(string code) { if (epoch is not { } e) return; Clear(); Ended = code; send(new FromHost.LeaseEnded(e, code)); }
    private void Clear() { Ended = null; epoch = null; open = false; waiting = null; good.Clear(); confirmUntil = null; }
}
