using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json.Nodes;
using Deck.Pc;

namespace Deck.Tests;

/// <summary>판단하는 스레드가 넘어져도 이어진 줄을 끊고 저장한 것에서 다시 일어서는지 본다.</summary>
[TestClass]
public sealed class RunnerTests
{
    /// <summary>아무것도 없는 컴퓨터. 시키는 때에 넘어진다.</summary>
    internal sealed class Bare : IDesk
    {
        public volatile string? Trip; public int Reads, Asks, Ended, Taught; public Ask? Asked; public Runner Runner = null!;
        private void Stumble(string at) { if (Trip != at) return; Trip = null; throw new InvalidOperationException("일부러 " + at); }
        public HostCard Card { get; } = new("h-1", "PC", "windows", "desktop", "1.0.0");
        public long Now() => Stopwatch.GetTimestamp() * 1000 / Stopwatch.Frequency;
        public long Wall() => DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        public string Lang() => "ko"; public string Network() => "ready"; public string Random() => Guid.NewGuid().ToString("N");
        public IReadOnlyList<string> Addresses() => ["127.0.0.1:1"]; public IReadOnlyList<string> Features() => [];
        public IReadOnlyList<UsbNode> Devices() { Reads++; Stumble("읽기"); return []; }
        public string Screen() => "ready"; public Front? Front() => null; public Input Input(bool exact) => new(false, false, null); public IReadOnlyList<string> Held() => [];
        public Heard Audio() => new(new AudioReport(null, "none", [], false, null), null, new HashSet<string>());
        public IReadOnlyList<Seen> Programs { get; set; } = [];
        public IReadOnlyList<Seen> Apps() => Programs; public string? Icon(string app) => null; public Metrics? Metrics() => null;
        public void Execute(Verdict.Run how, ToHost.Action a, Action<Done> done) => done(new Done("done"));
        public void Shot(string pack, string item, Action<string?> done) => done(null);
        public void Ask(Ask? what) { Asks++; Asked = what; Stumble("묻기"); }
        public void Begin(Runner runner, IEnumerable<string> savedRefs) { Runner = runner; Stumble("시작"); }
        public void Rest(Host host) => Stumble("쉬기");
        public void Teach() { Taught++; Runner.Post(h => h.LearnKeys(new Dictionary<string, string?> { ["blender.move"] = "Alt+W" })); }
        public void Dispose() => Ended++;
    }
    private sealed class Line : ISocket { public volatile int Closes; public readonly List<string> Got = []; public void Send(string text) { lock (Got) Got.Add(text); } public void Close() => Closes++; }

    private sealed class Room : IDisposable
    {
        public readonly string Folder = Directory.CreateTempSubdirectory("deck-").FullName; public readonly Bare Pc = new(); public readonly Vault Vault; public readonly Runner Runner;
        public readonly List<(string Why, bool Over)> Falls = []; public readonly List<JsonObject> Shown = [];
        public Room(string? trip = null) { Pc.Trip = trip; Vault = new Vault(Folder); Runner = new Runner(Pc, "spki", Vault) { Fell = (e, over) => { lock (Falls) Falls.Add((e.Message, over)); }, Show = p => { lock (Shown) Shown.Add(p); } }; }
        public T On<T>(Func<T> work) { T r = default!; Exception? bad = null; using var done = new ManualResetEventSlim(); Runner.OnThread(() => { try { r = work(); } catch (Exception e) { bad = e; } finally { done.Set(); } }); Assert.IsTrue(done.Wait(5000), "판단하는 스레드가 멈췄다"); return bad is null ? r : throw bad; }
        public void Trip(string at) { var n = Falls.Count; Pc.Trip = at; Runner.Changed(); Assert.IsTrue(Until(() => { lock (Falls) return Falls.Count > n; }), at); }
        public JsonObject Whole() { JsonObject? w = null; using var done = new ManualResetEventSlim(); Runner.Whole(x => { w = x; done.Set(); }); Assert.IsTrue(done.Wait(3000)); return w!; }
        public void Dispose() { Runner.Dispose(); Vault.Dispose(); Directory.Delete(Folder, true); }
    }
    private static bool Until(Func<bool> ok, int ms = Vectors.Ample) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(2); } return true; }

    [TestMethod(DisplayName = "넘어지면 줄을 끊고 저장한 것에서 다시 일어선다")]
    public void Recovers()
    {
        using var room = new Room(); var line = new Line(); var ear = room.On(() => room.Runner.Connect(line));
        room.Runner.Post(h => h.OpenPairing()); Assert.IsTrue(Until(() => room.Whole()["pairing"]?["step"]?.ToString() == "open")); room.Runner.Post(h => h.Pause(true)); Assert.AreEqual("paused", (string?)room.Whole()["status"]!["control"]);
        room.Trip("읽기"); Assert.AreEqual(("일부러 읽기", false), room.Falls[^1]); Assert.AreEqual(1, line.Closes, "이어진 줄을 끊는다");
        Assert.AreNotEqual("open", (string?)room.Whole()["pairing"]?["step"], "새로 시작했다"); ear.Text("{}"); ear.Closed(); Assert.AreEqual(1, line.Closes, "끊긴 줄에서 뒤늦게 온 말은 버린다");
        // 다시 일어선 뒤에도 이어진다.
        var again = new Line(); room.On(() => room.Runner.Connect(again)); Assert.IsTrue(Until(() => { lock (again.Got) return again.Got.Count > 0; })); Assert.AreEqual(0, again.Closes);
        lock (room.Shown) Assert.IsTrue(room.Shown.Any(p => p.ContainsKey("status") && p.ContainsKey("tablets")), "창에 모든 구획을 다시 준다");
        Assert.AreEqual(2, room.Pc.Taught, "달라질 때만 알리던 것을 새로 시작한 쪽에 다시 알린다");
    }

    [TestMethod(DisplayName = "묻는 창이 떠 있는 채로 넘어지면 창을 닫는다")]
    public void Clears()
    {
        using var room = new Room(); room.Trip("쉬기"); Assert.IsNull(room.Pc.Asked); Assert.IsTrue(room.Pc.Asks > 0); Assert.IsFalse(room.Falls[^1].Over);
    }

    [TestMethod(DisplayName = "1분에 네 번 넘어지면 멈추고, 멈춘 뒤에도 끝낼 수 있다")]
    public void Stops()
    {
        using (var room = new Room())
        {
            for (var i = 0; i < 3; i++) { room.Trip("읽기"); Assert.IsFalse(room.Falls[^1].Over); }
            var line = new Line(); room.On(() => room.Runner.Connect(line)); room.Trip("읽기"); Assert.IsTrue(room.Falls[^1].Over); Assert.AreEqual(1, line.Closes);
            Assert.AreEqual(0, room.Whole().Count); var late = new Line(); room.On(() => room.Runner.Connect(late)); Assert.AreEqual(1, late.Closes, "멈춘 뒤에는 받지 않는다");
            var called = false; room.Runner.Post(_ => called = true); room.On(() => 0); Assert.IsFalse(called); var reads = room.Pc.Reads; room.Runner.Changed(); Thread.Sleep(50); Assert.AreEqual(reads, room.Pc.Reads);
            var t = Stopwatch.StartNew(); room.Runner.Dispose(); Assert.IsTrue(t.ElapsedMilliseconds < Vectors.Ample); Assert.AreEqual(1, room.Pc.Ended);
        }
    }

    [TestMethod(DisplayName = "시작하지 못하면 멈췄다고 말한다")]
    public void NeverBegan()
    {
        using var room = new Room("시작"); Assert.IsTrue(Until(() => { lock (room.Falls) return room.Falls.Count == 1; })); Assert.AreEqual(("일부러 시작", true), room.Falls[0]); Assert.AreEqual(0, room.Whole().Count);
    }

    [TestMethod(DisplayName = "아직 듣는 곳이 없을 때 넘어진 것도 알린다")]
    public void FellUnheard()
    {
        // 창은 판단하는 스레드보다 늦게 만들어진다. 켜지는 순간에 넘어지면 그 사이의 일이다.
        var folder = Directory.CreateTempSubdirectory("deck-").FullName;
        using (var vault = new Vault(folder)) using (var runner = new Runner(new Bare { Trip = "시작" }, "spki", vault))
        {
            using var past = new ManualResetEventSlim(); runner.OnThread(past.Set); Assert.IsTrue(past.Wait(Vectors.Ample)); var falls = new List<(string, bool)>();
            runner.Fell = (e, over) => { lock (falls) falls.Add((e.Message, over)); }; Assert.IsTrue(Until(() => { lock (falls) return falls.Count == 1; })); Assert.AreEqual(("일부러 시작", true), falls[0]);
            // 이미 알린 것을 새로 듣는 곳에 되풀이하지 않는다.
            runner.Fell = (_, _) => { lock (falls) falls.Add(("또", true)); }; using var next = new ManualResetEventSlim(); runner.OnThread(next.Set); Assert.IsTrue(next.Wait(Vectors.Ample)); lock (falls) Assert.HasCount(1, falls);
        }
        Directory.Delete(folder, true);
    }

    [TestMethod(DisplayName = "일어서다가 또 넘어지면 멈춘다")]
    public void FallsAgain()
    {
        using var room = new Room(); room.On(() => 0); room.Pc.Trip = null; var first = true;
        // 묻는 창을 닫는 일에서도 넘어진다.
        room.Runner.OnThread(() => { if (!first) return; first = false; room.Pc.Trip = "묻기"; throw new InvalidOperationException("처음"); });
        Assert.IsTrue(Until(() => { lock (room.Falls) return room.Falls.Count == 1; })); Assert.IsTrue(room.Falls[0].Over); StringAssert.Contains(room.Falls[0].Why, "처음"); StringAssert.Contains(room.Falls[0].Why, "일부러 묻기");
    }

    [TestMethod(DisplayName = "알림이 쏟아져도 한 번만 새로 읽고, 창에는 모아서 보낸다")]
    public void Gathers()
    {
        using var room = new Room(); room.Whole(); room.Runner.Showing(true); room.On(() => 0); int reads = room.Pc.Reads, shown; lock (room.Shown) shown = room.Shown.Count;
        room.Runner.OnThread(() => { for (var i = 0; i < 10_000; i++) room.Runner.Changed(); }); room.On(() => 0); room.On(() => 0); Assert.IsTrue(room.Pc.Reads - reads <= 2, $"{room.Pc.Reads - reads}");
        var t = Stopwatch.StartNew(); var n = 0; while (t.ElapsedMilliseconds < 300) { room.Runner.Post(h => h.Pause(++n % 2 == 0)); Thread.Sleep(1); }
        Thread.Sleep(60); lock (room.Shown) Assert.IsTrue(room.Shown.Count - shown is >= 3 and <= 14, $"{n}번 바꾸는 동안 {room.Shown.Count - shown}번 보냈다");
    }

    [TestMethod(DisplayName = "인사할 때 알리는 것이 바뀌면 줄만 끊고 상태는 둔다")]
    public void Regreets()
    {
        using var room = new Room(); var line = new Line(); room.On(() => room.Runner.Connect(line)); room.Runner.Post(h => h.Pause(true)); room.Runner.Regreet(); room.On(() => 0);
        Assert.AreEqual(1, line.Closes); Assert.AreEqual("paused", (string?)room.Whole()["status"]!["control"]); Assert.IsEmpty(room.Falls);
    }
}
