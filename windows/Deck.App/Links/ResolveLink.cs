using System.Diagnostics;
using System.Globalization;
using Child = System.Diagnostics.Process;

namespace Deck.Pc;

/// <summary>
/// DaVinci Resolve의 지금 페이지와 렌더링 진행. Resolve에 딸린 스크립트 도구(fuscript)로 addons/resolve/watch.lua를 돌려 듣기만 한다.
/// 태블릿이 붙어 있거나 창이 열려 있고 Resolve가 켜져 있는 동안에만 돈다. 동작은 모두 단축키로 보낸다.
/// </summary>
internal sealed class ResolveLink : ILink
{
    /// <summary>Resolve가 켜지는 중이거나 받지 않을 때 다시 물어보는 간격</summary>
    private const int Retry = 3000;
    /// <summary>쓸 일이 없어져도 이만큼은 돌려 둔다. 태블릿이 잠깐 끊겼다 이어지는 일이 잦다.</summary>
    private const int Linger = 30_000;
    /// <summary>줄이 끊긴 뒤 다시 이어지기를 기다리는 시간</summary>
    private const int Grace = 10_000;
    /// <summary>Resolve가 켜져 있는데 이만큼 이어지지 않으면 설정을 바꿔야 하는 것이다. 켜지는 데 오래 걸리는 앱이라 넉넉히 둔다.</summary>
    private const int Deaf = 60_000;
    /// <summary>1초마다 오는 신호가 이만큼 없으면 멈춘 것으로 본다. 큰 프로젝트를 여는 동안에는 Resolve가 오래 답하지 않는다.</summary>
    private const int Silent = 120_000;
    private const string Name = "DaVinci Resolve", File_ = "resolve.lua";
    private static readonly string[] States = ["running", "done", "cancelled", "failed"];

    private readonly string script;
    private readonly Func<IReadOnlyList<string>> places;
    private readonly Setup setup;
    private readonly Board board;
    private Ears ears = null!;
    private Helper? helper;
    private bool wanted, waiting, opened;
    private uint process;
    private string? page, version;
    private long lostAt = long.MinValue / 2, triedAt = long.MinValue / 2, deafSince;
    private (string Id, long At) job;
    private Place? place;

    /// <param name="Version">깔린 Resolve의 판</param>
    /// <param name="Process">켜져 있으면 그 프로세스</param>
    private sealed record Place(string Tool, string Version, uint? Process);

    public string Pack => "resolve";
    public LinkCard Card { get; private set => Volatile.Write(ref field, value); } = new("resolve", Name, "not_found");
    public bool Up { get; private set => Volatile.Write(ref field, value); }
    public IReadOnlyDictionary<string, string?> Keys { get; } = new Dictionary<string, string?>();
    public IReadOnlyList<Job> Jobs => board.List;

    /// <param name="places">Resolve의 실행 파일이 있는 자리들</param>
    public ResolveLink(string folder, Func<IReadOnlyList<string>> places, Setup setup) { script = Path.Combine(folder, File_); this.places = places; this.setup = setup; board = new Board(() => ears); }
    public void Begin(Ears to) { ears = to; Look(); }
    public void Dispose() { helper?.Dispose(); helper = null; }

    private bool On => !setup.Now.Unlinked.Contains(Pack);
    public void Do(string action)
    {
        var on = action == "enable";
        setup.Change(s => s with { Unlinked = on ? [.. s.Unlinked.Where(x => x != Pack)] : [.. s.Unlinked.Append(Pack).Distinct()] });
        ears.Post(() => { if (on) Decide(); else { Drop(); lostAt = long.MinValue / 2; ears.Linked(); } Show(); });
    }

    // ── 살피기 ──

    /// <summary>깔렸는지, 켜져 있는지 본다. 뒤에서 한다.</summary>
    public void Look() => Task.Run(() =>
    {
        Place? next = null;
        foreach (var exe in places())
        {
            var tool = Path.Combine(Path.GetDirectoryName(exe)!, "fuscript.exe"); if (!File.Exists(exe) || !File.Exists(tool)) continue;
            uint? open = null; foreach (var p in Child.GetProcessesByName(Path.GetFileNameWithoutExtension(exe))) { open ??= (uint)p.Id; p.Dispose(); }
            var v = FileVersionInfo.GetVersionInfo(exe); next = new Place(tool, $"{v.FileMajorPart}.{v.FileMinorPart}.{v.FileBuildPart}", open); break;
        }
        ears?.Post(() => { if (next == place) return; place = next; Decide(); Show(); });
    });

    private void Show()
    {
        var p = place; var state = p is null ? "not_found" : !On ? "off" : Up ? "connected" : "installed";
        var steps = state == "installed" && deafSince != 0 && Environment.TickCount64 - deafSince >= Deaf ? App.Say("resolveScript") : null;
        var next = new LinkCard("resolve", Name, state, null, p is null ? null : version ?? p.Version, steps, p is null ? null : On ? "disable" : "enable");
        if (next == Card) return;
        Card = next; ears.Card();
    }

    // ── 도구를 켜고 끄기 ──

    public void Watch(bool connected, Foreground.Ahead? ahead)
    {
        // 앱 목록은 몇 초마다 살핀다. 앞에 나온 Resolve는 그보다 먼저 안다.
        if (ahead?.Process is { } a && place is { } p && p.Process != a.Id && Path.GetFileName(a.Path).Equals("Resolve.exe", StringComparison.OrdinalIgnoreCase)) { place = p with { Process = a.Id }; opened = true; }
        if (connected == wanted && !opened) return;
        (wanted, opened) = (connected, false);
        if (wanted) Decide(); else ears.After(Linger, () => { if (!wanted) Drop(); });
    }
    /// <summary>돌아야 하는데 돌고 있지 않으면 켠다.</summary>
    private void Decide()
    {
        if (place is not { Process: { } open } p) { deafSince = 0; return; }
        if (!wanted || !On || helper is not null || waiting) return;
        var left = triedAt + Retry - Environment.TickCount64;
        if (left > 0) { waiting = true; ears.After((int)left, () => { waiting = false; Decide(); }); return; }
        triedAt = Environment.TickCount64; process = open;
        if (deafSince == 0) { deafSince = triedAt; ears.After(Deaf, Show); }
        helper = Helper.Start(p.Tool, script, ears.Post, this);
        if (helper is null) { waiting = true; ears.After(Retry, () => { waiting = false; Decide(); }); }
    }
    private void Drop() { deafSince = 0; if (helper is not { } h) return; helper = null; h.Dispose(); Left(); }

    private void Hear(Helper from, string line)
    {
        if (from != helper) return;
        switch (line.Split(' '))
        {
            case ["app", var v]:
                version = HostWire.Tidy(string.Join('.', v.Split('.').Take(3)), 16); deafSince = 0; page = null; Up = true; Show(); ears.Linked();
                break;
            case ["page", var now]: page = now == "-" ? null : HostWire.Tidy(now, 16); ears.Linked(); break;
            case ["job", var id, var state, var done, .. var more] when States.Contains(state) && int.TryParse(done, NumberStyles.None, CultureInfo.InvariantCulture, out var percent):
                var tick = Environment.TickCount64; if (job.Id != id) job = (id, tick);
                var took = more is [var ms] && long.TryParse(ms, NumberStyles.None, CultureInfo.InvariantCulture, out var t) ? t : tick - job.At;
                board.Put(process, new Job("resolve:" + HostWire.Tidy(id, 40), Name, "export", state, Math.Min(percent, 100), 100, "percent", took, 0));
                break;
        }
    }
    private void Ended(Helper from) { if (from != helper) return; helper = null; from.Dispose(); Left(); Decide(); }
    private void Left()
    {
        if (!Up) { Show(); return; }
        Up = false; lostAt = Environment.TickCount64; var was = process;
        ears.After(Grace, ears.Linked); board.Lost(was, () => Up); Show(); ears.Linked(); Look();
    }

    public (string State, string? Mode) Of(uint process) => Up ? ("on", page) : Environment.TickCount64 - lostAt < Grace ? ("lost", null) : ("none", null);
    /// <summary>Resolve의 동작은 모두 단축키로 보낸다.</summary>
    public void Run(uint process, string action, Action<Done> done) => done(new Done("failed", "update_host"));

    /// <summary>돌고 있는 도구 하나</summary>
    private sealed class Helper : IDisposable
    {
        private readonly Child child;
        private readonly Timer guard;
        private int over;
        private Helper(Child child, Action<Action> post, ResolveLink link)
        {
            this.child = child; guard = new Timer(_ => Stop(), null, Silent, Timeout.Infinite);
            _ = Task.Run(async () =>
            {
                try { while (await child.StandardOutput.ReadLineAsync().ConfigureAwait(false) is { } line) { guard.Change(Silent, Timeout.Infinite); if (line is not "beat" and { Length: > 0 and < 200 }) post(() => link.Hear(this, line)); } }
                catch (Exception e) when (e is IOException or ObjectDisposedException or InvalidOperationException) { }
                post(() => link.Ended(this));
            });
        }
        public static Helper? Start(string tool, string script, Action<Action> post, ResolveLink link)
        {
            try
            {
                var text = App.Read(File_); if (!File.Exists(script) || !File.ReadAllBytes(script).AsSpan().SequenceEqual(text)) File.WriteAllBytes(script, text);
                var p = Child.Start(new ProcessStartInfo(tool, ["-q", "-l", "lua", script]) { CreateNoWindow = true, UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardInput = true, WorkingDirectory = Path.GetDirectoryName(script)! });
                return p is null ? null : new Helper(p, post, link);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception or InvalidOperationException) { return null; }
        }
        private void Stop() { try { child.Kill(); } catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception) { } }
        public void Dispose() { if (Interlocked.Exchange(ref over, 1) != 0) return; guard.Dispose(); Stop(); child.Dispose(); }
    }
}
