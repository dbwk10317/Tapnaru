using System.Text.Json.Nodes;
using Windows.Win32;

namespace Deck.Pc;

/// <summary>판단하는 스레드가 <see cref="IMachine"/>에 더해 쓰는 것. 모두 그 스레드에서 부른다.</summary>
internal interface IDesk : IMachine, IDisposable
{
    /// <summary>한 번 부른다. 이때부터 무엇이든 달라지면 <see cref="Runner.Changed"/>를 부른다.</summary>
    void Begin(Runner runner, IEnumerable<string> savedRefs);
    /// <summary>한 차례의 일이 끝났다. 무엇을 더 살펴야 하는지 host에 묻고 정한다.</summary>
    void Rest(Host host);
    /// <summary>새로 만든 Host는 아무것도 모른다. 달라질 때만 알리던 것(앱의 키 설정, 하고 있는 작업, 지켜보는 장비)을 다시 알린다.</summary>
    void Teach();
}

/// <summary>
/// 판단하는 스레드. <see cref="Deck.Host"/>는 여기서만 부른다. 다른 스레드의 알림은 표시만 남기고, 밀린 일을 마친 뒤 한 번 새로 읽는다.
/// 오류가 나면 이어진 줄을 모두 끊고 저장한 것에서 새로 시작한다. 태블릿은 끊긴 것으로 알고 다시 인사한다.
/// </summary>
internal sealed class Runner : IDisposable
{
    /// <summary>태블릿이 붙어 있는 동안에는 알림이 없어도 이만큼마다 새로 읽는다.</summary>
    private const long Recheck = 1000;
    /// <summary>창에 보내는 간격. 그 사이에 바뀐 것은 모아서 한 번에 보낸다.</summary>
    private const long Frame = 30;
    /// <summary>1분에 이보다 자주 넘어지면 다시 켜지 않는다.</summary>
    private const int Falls = 3;

    private readonly IDesk desk;
    private readonly string spki;
    private readonly Vault vault;
    private readonly Loop loop;
    private readonly HashSet<Wire> wires = [];
    private readonly Queue<long> falls = [];
    private Host? host;
    private HostScreen? screen;
    private long readAt, shownAt;
    private int changed, listed;
    private bool showing, begun;
    private Action<Exception, bool>? fell;
    private (Exception Error, bool Over)? unheard;

    /// <summary>달라진 구획. 창이 닫혀 있으면 알림 영역과 작은 창이 쓰는 것만 온다. 판단하는 스레드에서 부른다.</summary>
    public Action<JsonObject>? Show { get; set; }
    /// <summary>넘어졌다. 두 번째 값이 참이면 더 켜지 않는다. 판단하는 스레드에서 부른다. 켜지는 순간에 넘어져 아직 듣는 곳이 없었으면 정하자마자 알린다.</summary>
    public Action<Exception, bool>? Fell
    {
        get => fell;
        set => loop.Post(() => { fell = value; if (value is not null && unheard is { } u) { unheard = null; value(u.Error, u.Over); } });
    }

    public Runner(IDesk desk, string spki, Vault vault)
    {
        this.desk = desk; this.spki = spki; this.vault = vault;
        loop = new Loop("판단", ApartmentState.MTA, ThreadPriority.Highest) { Idle = Rest, Failed = Fall };
        loop.Start(); loop.Post(() => { var saved = Load(); desk.Begin(this, saved.Apps.Keys); begun = true; Build(saved); });
    }
    /// <summary>이어진 태블릿에 까닭을 알리고 끝낸다.</summary>
    public void Dispose()
    {
        using var done = new ManualResetEventSlim();
        loop.Post(() => { try { host?.Shutdown("shutdown"); desk.Dispose(); } finally { host = null; done.Set(); } });
        done.Wait(2000); loop.Dispose();
    }

    private HostSaved Load() => vault.Load("host", HostSaved.Read) ?? new HostSaved();
    private void Build(HostSaved saved)
    {
        host = new Host(desk, spki, saved, s => vault.Save("host", s.Write()));
        screen = new HostScreen(host, desk, includeAvailable: true); changed = listed = 1; readAt = shownAt = long.MinValue / 2;
        desk.Teach();
    }

    // ── 다른 스레드에서 부른다 ──

    public void Post(Action<Host> work) => loop.Post(() => { if (host is not null) work(host); });
    /// <summary>무엇이든 달라졌다. 몇 번을 불러도 한 번 새로 읽는다.</summary>
    public void Changed() { if (Interlocked.Exchange(ref changed, 1) == 0) loop.Post(() => { }); }
    /// <summary>앱 목록이 달라졌다.</summary>
    public void AppsChanged() { if (Interlocked.Exchange(ref listed, 1) == 0) loop.Post(() => { }); }
    /// <summary>모든 구획을 보이는 창이 열려 있는가</summary>
    public void Showing(bool on) => loop.Post(() => showing = on);
    /// <summary>지금의 모든 구획을 한 번 준다. 그 뒤에는 여기서 달라진 것만 <see cref="Show"/>로 온다. 열린 창이 모두 이것을 받아야 한다. 멈춘 뒤에는 비어 있다. 판단하는 스레드에서 부른다.</summary>
    public void Whole(Action<JsonObject> give) => loop.Post(() =>
    {
        if (screen is null) { give([]); return; }
        give(screen.Whole()); shownAt = desk.Now();
    });
    /// <summary>처음 인사할 때 알리는 것(이름)이 달라졌다. 줄을 끊으면 태블릿이 곧바로 다시 인사한다.</summary>
    public void Regreet() => loop.Post(() => { foreach (var w in wires.ToList()) { w.Closed(); w.Drop(); } });
    /// <summary>창에서 온 뜻. 여기서 정하지 않는 것이면 other에 넘긴다.</summary>
    public void Intent(System.Text.Json.JsonElement intent, Action<System.Text.Json.JsonElement> other) => loop.Post(() => { if (screen?.Intent(intent) == false) other(intent); });
    public void OnThread(Action work) => loop.Post(work);

    /// <summary>새로 이어진 줄. 판단하는 스레드에서 부른다.</summary>
    public IEar Connect(ISocket socket)
    {
        var w = new Wire(this, socket);
        if (host is null) { socket.Close(); return w; }
        wires.Add(w); w.Session = host.Connect(socket);
        return w;
    }
    private sealed class Wire(Runner runner, ISocket socket) : IEar
    {
        public Host.Session? Session;
        public void Text(string text) => Session?.Text(text);
        public void Closed() { runner.wires.Remove(this); var s = Session; Session = null; s?.Closed(); }
        public void Drop() { Session = null; socket.Close(); }
    }

    // ── 한 차례가 끝날 때 ──

    private uint Rest()
    {
        if (host is null) return PInvoke.INFINITE;
        if (Interlocked.Exchange(ref listed, 0) == 1) host.AppsChanged();
        if (Interlocked.Exchange(ref changed, 0) == 1 || wires.Count > 0 && desk.Now() - readAt >= Recheck) { readAt = desk.Now(); host.Changed(); }
        if (host.WakeAt <= desk.Now()) host.Tick();
        desk.Rest(host);
        var now = desk.Now(); var next = Math.Min(host.WakeAt ?? long.MaxValue, wires.Count > 0 ? readAt + Recheck : long.MaxValue);
        if (Show is not null) { if (now - shownAt < Frame) next = Math.Min(next, shownAt + Frame); else if (screen!.Patch(showing) is { } p) { shownAt = now; Show(p); } }
        return next == long.MaxValue ? PInvoke.INFINITE : (uint)Math.Clamp(next - now, 0, 60_000);
    }

    private void Fall(Exception e)
    {
        host = null; screen = null;
        foreach (var w in wires.ToList()) w.Drop();
        wires.Clear();
        var now = Environment.TickCount64; falls.Enqueue(now);
        while (falls.Peek() < now - 60_000) falls.Dequeue();
        // 시작하지도 못했으면 알림이 오지 않는 채로 도는 셈이라 다시 켜지 않는다.
        var over = falls.Count > Falls || !begun;
        try { desk.Ask(null); if (!over) { Build(Load()); Show?.Invoke(screen!.Whole()); } }
        catch (Exception again) { host = null; screen = null; e = new AggregateException(e, again); over = true; }
        if (fell is null) unheard = (e, over); else fell(e, over);
    }
}
