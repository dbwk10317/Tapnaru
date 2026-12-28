using System.Diagnostics;

namespace Deck.Lab;

/// <summary>흉내 낸 컴퓨터. 키를 실제로 누르지 않고 무엇이 어떤 창에서 실행됐는지 적는다. android/host의 SimPc.kt와 같다.</summary>
internal sealed class SimPc(string id, string os, string name) : Pc.IDesk
{
    public sealed class Window(string app, string name, string? pack) { public readonly string App = app, Name = name; public readonly string? Pack = pack; }
    private static readonly UsbNode[] Own = [new("1-9:IK", null, "IK", ["keyboard"]), new("1-7:CM", null, "CM", [])];
    private static readonly UsbNode[] Shared =
    [
        new("1-4:HA", null, "HA", ["hub"]), new("1-4.2:HB", "1-4:HA", "HB", ["hub"]),
        new("1-4.2.1:KB", "1-4.2:HB", "KB", ["keyboard", "mouse"]), new("1-4.2.2:SP", "1-4.2:HB", "SP", ["speaker"]), new("1-4.2.3:TB", "1-4.2:HB", "TB", ["tablet"]),
    ];

    private Pc.Runner runner = null!;
    public bool Hub;
    public Window? Ahead;
    public int Volume = 40;
    public bool Muted, Live = true;
    public readonly List<string> Executed = [];
    /// <summary>켜져 있는 진짜 OBS와 이어진 줄. 없으면 연동을 켜지 않은 컴퓨터다.</summary>
    public Pc.ILive? Obs;
    /// <summary>다음 물음에서 오류를 낸다.</summary>
    public bool Poison;
    private long outputGen = 1;
    private bool hadSpeaker;

    public string[] At = [];
    public HostCard Card { get; } = new(id, name, os, os == "windows" ? "desktop" : "laptop", "1.0.0");
    public long Now() => Stopwatch.GetTimestamp() / (Stopwatch.Frequency / 1000);
    public long Wall() => DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
    public string Lang() => "ko";
    public string Network() => "ready";
    public string Random() => Guid.NewGuid().ToString("N");
    public IReadOnlyList<string> Addresses() => At;
    public IReadOnlyList<string> Features() => [];
    public IReadOnlyList<UsbNode> Devices() { if (Poison) { Poison = false; throw new InvalidOperationException("일부러 낸 오류"); } return Hub ? [.. Own, .. Shared] : Own; }
    public string Screen() => "ready";
    public Front? Front() => Ahead is { } w ? new Front(w, w.App, w.Name, w.Pack) : null;
    public Input Input(bool exact) => new(false, false, null);
    public IReadOnlyList<string> Held() => [];
    public Heard Audio()
    {
        if (Hub != hadSpeaker) { hadSpeaker = Hub; outputGen++; }
        var o = Hub ? new AudioReport.Endpoint("s", outputGen, "Shared Speaker", "speaker", false, Volume, Muted, true, true)
            : new AudioReport.Endpoint("i", outputGen, "Built-in", os == "windows" ? "display" : "speaker", false, Volume, Muted, os != "windows", true);
        var node = Hub ? "1-4.2.2:SP" : null;
        return new Heard(new AudioReport(o, "none", [new("i", "Built-in", "speaker")], false, new AudioReport.Microphone("m", 1, "Mic", Live, true)), node, node is null ? new HashSet<string>() : [node]);
    }
    public IReadOnlyList<Seen> Apps() =>
        [new($"{os}:blender", "Blender", "blender", Ahead?.App == $"{os}:blender"), new($"{os}:chrome", "Chrome", "chrome", true), new($"{os}:notes", "Notes", null, true, false), .. Obs is null ? [] : new Seen[] { new($"{os}:obs64", "OBS Studio", "obs", true) }];
    public string? Icon(string app) => app.EndsWith("notes", StringComparison.Ordinal) ? null : "iVBORw0KGgo=";
    public Metrics? Metrics() => new(7, null, [8, 32], null, null, 50);
    public void Execute(Verdict.Run how, ToHost.Action a, Action<Done> done)
    {
        Executed.Add(a.Name);
        if (Obs is not null && Packs.Owner(a.Name) is not null) { Obs.Press(Packs.Split(a.Name).Action, a.Args ?? new Args(), r => runner.OnThread(() => done(r))); return; }
        switch (a.Name)
        {
            case "host.volume": Volume = a.Args!.Value!.Value; runner.Changed(); break;
            case "host.mute": Muted = a.Args!.On!.Value; runner.Changed(); break;
            case "host.mic": Live = a.Args!.On!.Value; runner.Changed(); break;
        }
        done(new Done(how.Way == Way.Keys ? "sent" : "done"));
    }
    public void Shot(string pack, string item, Action<string?> done) { if (Obs is null) done(null); else Obs.Shoot(item, jpg => runner.OnThread(() => done(jpg))); }
    public void Ask(Ask? what) { }

    public void Begin(Pc.Runner to, IEnumerable<string> savedRefs)
    {
        runner = to;
        Obs?.Begin(new Pc.Ears(runner.OnThread, runner.Changed, () => runner.Post(h => h.Observed([.. Obs.Jobs], [])), () => { }, () => { }, Teach)); Obs?.Watch(true, null);
    }
    public void Rest(Host host) { }
    public void Teach() { if (Obs is not null) runner.Post(h => h.Live(Obs.Now)); }
    public void Dispose() => Obs?.Dispose();
}
