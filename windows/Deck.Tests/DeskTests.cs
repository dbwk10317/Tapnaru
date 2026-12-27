using System.Diagnostics;
using System.Net;
using Deck.Pc;
using Windows.Win32;

namespace Deck.Tests;

/// <summary>진짜 Windows에 이어진 실행 경로와 계기. 키를 누르거나 창을 띄우거나 소리를 바꾸는 일은 시키지 않는다.</summary>
[TestClass, TestCategory("pc"), DoNotParallelize]
public sealed class DeskTests
{
    private static bool Until(int ms, Func<bool> ok) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(5); } return true; }

    /// <summary>부탁을 받지 않는 연동. 부르면 센다.</summary>
    private sealed class Quiet : ILink
    {
        public int Began, Watched, Ran, Ended;
        public string Pack => "blender"; public LinkCard Card { get; } = new("blender", "Blender", "not_found"); public bool Up => false;
        public void Begin(Ears to) => Began++; public (string, string?) Of(uint process) => ("none", null);
        public void Run(uint process, string action, Action<Done> done) { Ran++; done(new Done("done")); }
        public IReadOnlyList<Job> Jobs => []; public IReadOnlyDictionary<string, string?> Keys => new Dictionary<string, string?>();
        public void Watch(bool connected, Foreground.Ahead? ahead) => Watched++; public void Look() { } public void Do(string action) { } public void Dispose() => Ended++;
    }

    /// <summary>다른 앱을 쓰는 동안에도 부리는 앱의 연동. 부탁받은 것을 적는다.</summary>
    private sealed class Afar : ILive
    {
        public readonly List<string> Asked = []; public Ears Ears = null!; public int Ended;
        public string Pack => "obs"; public LinkCard Card { get; } = new("obs", "OBS Studio", "connected"); public bool Up => true;
        public FromHost.Live Now { get; set; } = new("obs", "on", null, new Dictionary<string, FromHost.Live.Item> { ["record"] = new(false, null) }, [new("scene-1", "화면")], "scene-1", null);
        public void Begin(Ears to) => Ears = to; public (string, string?) Of(uint process) => ("none", null); public void Run(uint process, string action, Action<Done> done) => throw new InvalidOperationException("앞에 있는 앱의 연동으로 불렀다");
        public void Press(string name, Args args, Action<Done> done) { Asked.Add($"{name} {args.Ref} {args.On}"); Now = Now with { Items = new Dictionary<string, FromHost.Live.Item> { ["record"] = new(true, null) } }; Ears.Live!(); done(new Done("done")); }
        public void Shoot(string item, Action<string?> done) => done(item + "의 그림");
        public IReadOnlyList<Job> Jobs => []; public IReadOnlyDictionary<string, string?> Keys => new Dictionary<string, string?>(); public void Watch(bool connected, Foreground.Ahead? ahead) { } public void Look() { } public void Do(string action) { } public void Dispose() => Ended++;
    }

    [TestMethod(DisplayName = "떨어져서 조종하는 앱의 동작은 앞에 있는 창과 상관없이 그 연동으로 간다")]
    public void Reaches()
    {
        var folder = Directory.CreateTempSubdirectory("deck-").FullName; var link = new Afar(); var falls = new List<Exception>();
        try
        {
            using (var vault = new Vault(folder))
            {
                var setup = new Setup(vault, "시험"); using var net = new Net(() => { }, IPAddress.Loopback); using var programs = new Programs(setup.Now.Salt, () => { });
                var desk = new Desk(setup, net, programs, [new Quiet(), link]); using var runner = new Runner(desk, "spki", vault) { Fell = (e, _) => { lock (falls) falls.Add(e); } };
                Done Ask(string name, Args? args) { Done? r = null; var inside = true; using var done = new ManualResetEventSlim(); runner.OnThread(() => { desk.Execute(new Verdict.Run(Way.Link), new ToHost.Action(1, 1, "n", name, Args: args), x => { Assert.IsFalse(inside, "부르는 동안에 답했다"); r = x; done.Set(); }); inside = false; }); Assert.IsTrue(done.Wait(5000), "답이 없다: " + name); return r!; }
                string? Shoot(string pack, string item) { string? r = null; using var done = new ManualResetEventSlim(); runner.OnThread(() => desk.Shot(pack, item, x => { r = x; done.Set(); })); Assert.IsTrue(done.Wait(5000)); return r; }
                Assert.AreEqual(new Done("done"), Ask("obs.record", new Args(On: true))); Assert.AreEqual(new Done("done"), Ask("obs.scene", new Args("scene-1", On: true))); Assert.AreEqual(new Done("done"), Ask("obs.transition", null));
                CollectionAssert.AreEqual(new[] { "record  True", "scene scene-1 True", "transition  " }, link.Asked);
                Assert.AreEqual("scene-1의 그림", Shoot("obs", "scene-1")); Assert.IsNull(Shoot("blender", "x"));
                // 넘어져서 새로 시작한 쪽에도 지금 모습을 다시 알린다.
                string Lit() { string? r = null; using var done = new ManualResetEventSlim(); runner.Post(h => { r = h.LiveOf("obs").ToString() + h.LiveOf("obs").Items.GetValueOrDefault("record"); done.Set(); }); Assert.IsTrue(done.Wait(5000)); return r!; }
                var lit = Lit(); Assert.Contains("On = True", lit); runner.OnThread(() => throw new InvalidOperationException("일부러")); Assert.IsTrue(Until(5000, () => { lock (falls) return falls.Count == 1; })); Assert.AreEqual(lit, Lit());
            }
            Assert.AreEqual(1, link.Ended); Assert.HasCount(1, falls);
        }
        finally { Directory.Delete(folder, true); }
    }

    [TestMethod(DisplayName = "하지 못할 일은 까닭을 말하고, 할 일이 없으면 쉰다"), DoNotParallelize]
    public void Refuses()
    {
        var folder = Directory.CreateTempSubdirectory("deck-").FullName; var link = new Quiet(); var falls = new List<Exception>();
        try
        {
            using (var vault = new Vault(folder))
            {
                var setup = new Setup(vault, "시험"); using var net = new Net(() => { }, IPAddress.Loopback); using var programs = new Programs(setup.Now.Salt, () => { });
                var desk = new Desk(setup, net, programs, [link]); using var runner = new Runner(desk, "spki", vault) { Fell = (e, _) => { lock (falls) falls.Add(e); } };
                // 결과는 판단하는 스레드에서 꼭 한 번 온다.
                (Done Done, double Ms) Ask(Way way, string name, Args? args = null)
                {
                    Done? r = null; int times = 0, judge = 0, at = -1; var from = Stopwatch.GetTimestamp(); double ms = 0; using var done = new ManualResetEventSlim();
                    runner.OnThread(() => { judge = Environment.CurrentManagedThreadId; desk.Execute(new Verdict.Run(way), new ToHost.Action(1, 1, "n", name, Args: args), x => { ms = Stopwatch.GetElapsedTime(from).TotalMilliseconds; at = Environment.CurrentManagedThreadId; r = x; times++; done.Set(); }); });
                    Assert.IsTrue(done.Wait(5000), "답이 없다: " + name); Assert.AreEqual(judge, at, "다른 스레드에서 답했다: " + name); Assert.AreEqual(1, times); return (r!, ms);
                }
                Assert.IsTrue(Until(5000, () => { var a = Ask(Way.Audio, "host.volume", new Args("o99", 1, 50)).Done; return a == new Done("cancelled", "endpoint_changed"); }), "옛 손잡이의 소리는 바꾸지 않는다");
                Assert.AreEqual(new Done("failed", "app_refused"), Ask(Way.Host, "host.open", new Args("windows:none")).Done);
                foreach (var odd in new[] { "common.none", "none.none", "", "host.sleep", "common." }) Assert.AreEqual(new Done("failed", "update_host"), Ask(Way.Host, odd).Done, odd);
                Assert.AreEqual(new Done("failed", "link_lost"), Ask(Way.Link, "resolve.play").Done, "연동이 없는 앱"); Assert.AreEqual(0, link.Ran);
                var all = Enumerable.Range(0, 300).Select(_ => Ask(Way.Host, "common.none").Ms).Order().ToList(); Console.WriteLine($"판단하는 스레드를 다녀오기 p50 {all[150]:0.000} · p95 {all[285]:0.000} · 최대 {all[^1]:0.000} ms");

                // 폴더는 정하면 곧바로 쓴다. 없는 폴더는 거절된다. 정하지 않으면 탐색기가 열리므로 여기서는 누르지 않는다.
                setup.Change(s => s with { Folder = Path.Combine(folder, "없는 폴더") }); var gone = Ask(Way.Host, "common.folder"); Assert.AreEqual(new Done("failed", "app_refused"), gone.Done); Console.WriteLine($"없는 폴더 {gone.Ms:0.0} ms");

                // 창도 태블릿도 없으면 거의 쓰지 않는다. 켜자마자의 앱 살피기가 끝난 뒤를 잰다. 프로그램 전체가 쓴 시간이라 다른 시험과 나란히 재지 않는다.
                Assert.IsTrue(Until(30000, () => programs.List().Count > 0)); double Used() { using var me = System.Diagnostics.Process.GetCurrentProcess(); return me.TotalProcessorTime.TotalMilliseconds; }
                var calm = Until(40000, () => { var a = Used(); Thread.Sleep(1000); return Used() - a < 40; }); var before = Used(); Thread.Sleep(4000); var used = (Used() - before) / 4000 * 100;
                Console.WriteLine($"쉬는 동안 CPU 한 개의 {used:0.00}%"); Assert.IsTrue(calm && used < 2, $"{used:0.00}% {calm}");
                desk.Shown = true; Thread.Sleep(500); before = Used(); Thread.Sleep(4000); used = (Used() - before) / 4000 * 100; Console.WriteLine($"창이 열려 있는 동안 {used:0.00}%"); Assert.IsTrue(used < 10, $"{used:0.00}%");
                Assert.AreEqual(1, link.Began); Assert.IsTrue(link.Watched > 0); Assert.AreEqual(0, link.Ended);
            }
            Assert.AreEqual(1, link.Ended, "끝낼 때 연동도 끝낸다"); Assert.IsEmpty(falls, string.Join('\n', falls));
        }
        finally { Directory.Delete(folder, true); }
    }

    [TestMethod(DisplayName = "절전에 들어간다고 하면 깨어날 때까지 아무것도 받지 않는다")]
    public unsafe void Dozes()
    {
        var folder = Directory.CreateTempSubdirectory("deck-").FullName; var falls = new List<Exception>(); var was = Desk.Doze;
        try
        {
            using var vault = new Vault(folder); var setup = new Setup(vault, "시험"); using var net = new Net(() => { }, IPAddress.Loopback); using var programs = new Programs(setup.Now.Salt, () => { });
            var desk = new Desk(setup, net, programs, []); using var runner = new Runner(desk, "spki", vault) { Fell = (e, _) => { lock (falls) falls.Add(e); } };
            T On<T>(Func<T> work) { T r = default!; using var done = new ManualResetEventSlim(); runner.OnThread(() => { r = work(); done.Set(); }); Assert.IsTrue(done.Wait(5000)); return r; }
            string Now() => On(desk.Screen); var awake = Now(); Assert.AreNotEqual("asleep", awake, "화면이 켜져 있어야 한다"); var pane = On(() => desk.Handle);
            void Tell(uint what) => PInvoke.SendMessage(pane, PInvoke.WM_POWERBROADCAST, what, 0);
            foreach (var up in new[] { PInvoke.PBT_APMRESUMEAUTOMATIC, PInvoke.PBT_APMRESUMESUSPEND, PInvoke.PBT_APMRESUMECRITICAL }) { Tell(PInvoke.PBT_APMSUSPEND); Assert.AreEqual("asleep", Now()); Thread.Sleep(600); Assert.AreEqual("asleep", Now()); Tell(up); Assert.AreEqual(awake, Now()); }
            // 잠들지 못했는데 깨어났다는 말도 오지 않으면 스스로 풀린다.
            Desk.Doze = 4; Tell(PInvoke.PBT_APMSUSPEND); Assert.AreEqual("asleep", Now()); Assert.IsTrue(Until(5000, () => Now() == awake)); Assert.IsEmpty(falls, string.Join('\n', falls));
        }
        finally { Desk.Doze = was; Directory.Delete(folder, true); }
    }

    [TestMethod(DisplayName = "부하와 온도는 묻는 동안에만 잰다")]
    public void Loads()
    {
        using var g = new Gauge(); Assert.AreEqual(new Metrics(), g.Read(), "처음 물으면 아직 모른다");
        var t = Stopwatch.StartNew(); Assert.IsTrue(Until(2000, () => g.Read().Cpu is not null)); var first = t.ElapsedMilliseconds; var m = g.Read();
        Console.WriteLine($"첫 값까지 {first} ms · CPU {m.Cpu} GPU {m.Gpu} 메모리 {string.Join('/', m.Ram ?? [])} 그래픽 메모리 {string.Join('/', m.Vram ?? [])} 온도 {m.Temp} 디스크 {m.Disk}");
        Assert.IsTrue(m.Cpu is >= 0 and <= 100 && m.Disk is > 0 and <= 100 && m.Ram is [> 0, var all] && m.Ram[0] <= all);
        if (m.Vram is { } v) Assert.IsTrue(v is [>= 0, > 0] && v[0] <= v[1] && m.Gpu is >= 0 and <= 100 && m.Temp is > 0 and < 120);
        // 값은 1초마다 새것이 된다.
        var seen = new HashSet<Metrics>(ReferenceEqualityComparer.Instance); t.Restart(); while (t.ElapsedMilliseconds < 3100) { seen.Add(g.Read()); Thread.Sleep(20); } Assert.IsTrue(seen.Count is 3 or 4 or 5, $"{seen.Count}");
        // 한동안 묻지 않다가 물으면 옛 값을 내놓지 않는다.
        Thread.Sleep(5300); Assert.AreEqual(new Metrics(), g.Read(), "쉬다가 깨면 옛 값은 버린다"); t.Restart(); Assert.IsTrue(Until(2000, () => g.Read().Cpu is not null)); Console.WriteLine($"다시 깨어나 {t.ElapsedMilliseconds} ms");
    }
}
