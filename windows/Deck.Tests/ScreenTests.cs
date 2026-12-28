using System.Diagnostics;
using System.Text.Json.Nodes;

namespace Deck.Tests;

/// <summary>컴퓨터 창이 열려 있어도 판단하는 스레드가 밀리지 않는지 본다. 창에 보낼 것을 만드는 일은 키를 판단하는 스레드가 한다.</summary>
[TestClass]
public sealed class ScreenTests
{
    [TestMethod(DisplayName = "보기 전용, 잠금, 일시 정지 화면으로 곡과 프로그램 음량을 보내지 않는다")]
    public void PrivateAudio()
    {
        var report = new AudioReport(new("out", 1, "출력", "speaker", false, 45, false, true, true),
            "none", [], false, null, [new("s1", "Chrome", 20, false)], new(11, "곡", "음악가", true, false, true, true));
        Assert.AreSame(report, report.ForTablet("control", true));
        foreach (var (role, ready) in new[] { ("observe", true), ("control", false), ("unknown", true) })
        {
            var view = report.ForTablet(role, ready);
            Assert.IsNull(view.Spotify);
            Assert.IsNull(view.Mixer);
            Assert.AreEqual(report.Output, view.Output);
            Assert.AreSame(view, view.ForTablet(role, ready));
        }
        var hidden = report.ForTablet(null, true);
        Assert.AreNotEqual(report, hidden);
        Assert.AreNotEqual(hidden, hidden with { Mixer = [] });
        Assert.AreEqual(report, report with { Mixer = [.. report.Mixer!] });
    }

    [TestMethod(DisplayName = "전용 앱을 처음 보면 자동으로 쓰고 사용자가 지우거나 차단한 선택은 기억한다")]
    public void DefaultsRespectUserChoice()
    {
        var pc = new RunnerTests.Bare();
        var saved = new HostSaved();
        Host Open() => new(pc, "spki", saved, s => saved = s);
        var host = Open();
        pc.Programs = [
            new("windows:chrome", "Google Chrome", "chrome", true),
            new("windows:blender", "Blender", "blender", false),
            new("windows:spotify", "Spotify", "spotify", false),
            new("windows:custom", "내 뷰어", null, true),
            new("windows:other", "Blender", "blender", true),
        ];
        host.AppsChanged();
        Assert.AreEqual(3, saved.Apps.Count);
        foreach (var id in new[] { "chrome", "blender", "spotify" }) Assert.AreEqual("active", saved.Apps["windows:" + id]);
        host.SetApp("windows:chrome", "excluded");
        host.SetApp("windows:spotify", "available");
        host.SetApp("windows:blender", "blocked");
        Assert.IsFalse(saved.Names.ContainsKey("windows:spotify"));
        var restart = Open();
        Assert.AreEqual("excluded", saved.Apps["windows:chrome"]);
        Assert.AreEqual("available", restart.Apps.Single(a => a.Ref == "windows:spotify").State);
        Assert.AreEqual("blocked", saved.Apps["windows:blender"]);
        restart.SetApp("windows:spotify", "active");
        Assert.AreEqual("active", saved.Apps["windows:spotify"]);
    }

    [TestMethod(DisplayName = "각 전용 배열은 설치된 실행 파일로 인식하고 제외한 뒤 재검색해도 다시 켜지지 않는다")]
    public void DetectAllDedicatedApps()
    {
        var apps = (from pack in Packs.All.Values
                    where pack.Modes.Length > 0
                    from file in pack.Match.Windows
                    select (pack, file)).ToArray();
        Assert.IsNotEmpty(apps);
        var pc = new RunnerTests.Bare();
        var saved = new HostSaved();
        var host = new Host(pc, "spki", saved, s => saved = s);
        var seen = new List<Seen>();
        foreach (var (pack, file) in apps)
        {
            var key = "windows:" + Path.GetFileNameWithoutExtension(file).ToLowerInvariant();
            Assert.AreSame(pack, Packs.OfProgram(file.ToUpperInvariant()), file);
            seen.Add(new(key, pack.Id, pack.Id, false));
            pc.Programs = [.. seen];
            host.AppsChanged();
            Assert.AreEqual("active", saved.Apps[key], file);
            host.SetApp(key, "excluded");
        }
        pc.Programs = [];
        host.AppsChanged();
        pc.Programs = [.. seen];
        host.AppsChanged();
        foreach (var app in seen) Assert.AreEqual("excluded", saved.Apps[app.Ref], app.Ref);
    }

    /// <summary>앱과 단축키를 가득 채운 컴퓨터</summary>
    private sealed class Crowd(int apps, int icon) : IMachine
    {
        public long At; public string Language = "ko"; public int Away = -1; public string Edition = "";
        public readonly Dictionary<string, string> Pictures = Enumerable.Range(0, apps).ToDictionary(Ref, i => new string((char)('A' + i % 26), icon));
        public static string Ref(int i) => $"windows:app{i:000}";
        public string Name = "작업실 PC"; public HostCard Card => new("h-1", Name, "windows", "desktop", "1.0.0");
        public long Now() => At; public long Wall() => 1_766_600_000_000 + At; public string Lang() => Language; public string Network() => "ready"; public string Random() => Guid.NewGuid().ToString("N");
        public IReadOnlyList<string> Addresses() => ["127.0.0.1:47611"]; public IReadOnlyList<string> Features() => []; public IReadOnlyList<UsbNode> Devices() => []; public string Screen() => "ready"; public Front? Front() => null;
        public Input Input(bool exact) => new(false, false, null); public IReadOnlyList<string> Held() => []; public Heard Audio() => new(new AudioReport(null, "none", [], false, null), null, new HashSet<string>());
        public IReadOnlyList<Seen> Apps() => [.. Enumerable.Range(0, apps).Where(i => i != Away).Select(i => new Seen(Ref(i), $"프로그램 {i}{Edition}", i == 0 ? "blender" : null, i % 3 == 0, Pictures.ContainsKey(Ref(i))))];
        public string? Icon(string app) => Pictures.GetValueOrDefault(app); public Metrics? Metrics() => null;
        public void Execute(Verdict.Run how, ToHost.Action a, Action<Done> done) => done(new Done("sent")); public void Shot(string pack, string item, Action<string?> done) => done(null); public void Ask(Ask? what) { }
    }
    private static (Crowd Pc, Host Host, HostScreen Screen) Full(int apps, int icon)
    {
        var pc = new Crowd(apps, icon); var saved = new HostSaved
        {
            Tablets = [new("tablet-1", "갤럭시 탭", "k", "control", 5, 6)],
            Apps = new(Enumerable.Range(0, apps).Select(i => KeyValuePair.Create(Crowd.Ref(i), i % 9 == 8 ? "excluded" : "active"))), Names = new(Enumerable.Range(0, apps).Select(i => KeyValuePair.Create(Crowd.Ref(i), $"프로그램 {i}"))),
            User = new(Enumerable.Range(0, 120).Select(i => KeyValuePair.Create($"user.{i:00000000}", new UserKey("Ctrl+Alt+" + (char)('A' + i % 26), $"단축키 {i}", i % 4 == 0 ? null : Crowd.Ref(i % apps))))),
            Proposals = new(Enumerable.Range(0, 80).Select(i => KeyValuePair.Create($"user.p{i:0000000}", new UserKey("Ctrl+Shift+" + (char)('A' + i % 26), $"가져온 {i}", i % 5 == 0 ? null : Crowd.Ref(i % apps))))),
        };
        var host = new Host(pc, "spki", saved, _ => { }); for (var i = 0; i < 80; i++) { pc.At += 5000; host.Pause(i % 2 == 0); }
        return (pc, host, new HostScreen(host, pc, includeAvailable: true));
    }

    [TestMethod(DisplayName = "상단 사용량은 창을 다시 열 때 경과 시간을 반영하고 공유를 끄면 사라진다")]
    public void AgentReadings()
    {
        var (pc, host, screen) = Full(4, 12);
        Assert.AreEqual(0, screen.Whole()["agents"]!.AsArray().Count);
        host.Usage([new("claude", 200, [new(300, null, 36, 5000)])]);
        Assert.IsNull(screen.Patch(false));
        pc.At += 1250;
        var patch = screen.Patch()!;
        Assert.AreEqual(1, patch.Count);
        var agent = patch["agents"]![0]!;
        Assert.AreEqual(1450L, (long)agent["ageMs"]!);
        Assert.AreEqual(3750L, (long)agent["limits"]![0]!["leftMs"]!);
        pc.At += 4000;
        Assert.IsNull(screen.Patch());
        Assert.AreEqual(0, (int)screen.Whole()["agents"]![0]!["limits"]![0]!["used"]!);
        host.Usage([]);
        Assert.AreEqual(0, screen.Patch()!["agents"]!.AsArray().Count);
    }

    [TestMethod(DisplayName = "등록하지 않은 앱도 검색할 수 있고 추가하면 한 줄만 남는다")]
    public void AvailableApps()
    {
        var pc = new Crowd(3, 50);
        var host = new Host(pc, "spki", new HostSaved(), _ => { });
        var screen = new HostScreen(host, pc, includeAvailable: true);
        var id = Crowd.Ref(2);
        var apps = screen.Whole()["apps"]!.AsArray();
        Assert.AreEqual(3, apps.Count);
        Assert.AreEqual("available", apps.Single(a => a!["ref"]!.ToString() == id)!["state"]!.ToString());
        host.SetApp(id, "active");
        var after = screen.Patch()!["apps"]!.AsArray();
        Assert.AreEqual(3, after.Count);
        var added = after.Single(a => a!["ref"]!.ToString() == id)!;
        Assert.AreEqual("active", added["state"]!.ToString());
        Assert.IsNotNull(added["icon"]);
    }

    [TestMethod(DisplayName = "창이 열려 있어도 판단하는 스레드를 붙잡지 않는다"), DoNotParallelize]
    public void Quick()
    {
        foreach (var (apps, icon) in new[] { (12, 12_000), (200, 45_000) })
        {
            var (pc, host, screen) = Full(apps, icon); Assert.IsNotNull(screen.Patch());
            pc.Pictures[Crowd.Ref(3)] = "새 그림"; host.SetApp(Crowd.Ref(1), "blocked"); host.Forget("user.00000001"); Assert.IsNotNull(screen.Patch()?["apps"]); Assert.IsNull(screen.Patch());
            var took = new double[200]; var before = GC.GetAllocatedBytesForCurrentThread();
            for (var i = 0; i < took.Length; i++) { var t = Stopwatch.GetTimestamp(); Assert.IsNull(screen.Patch()); took[i] = Stopwatch.GetElapsedTime(t).TotalMilliseconds; }
            var each = (GC.GetAllocatedBytesForCurrentThread() - before) / took.Length; Array.Sort(took);
            Console.WriteLine($"앱 {apps}개 × 그림 {icon / 1000}KB: 바뀐 것이 없을 때 p50 {took[100]:0.000} p95 {took[190]:0.000} 최대 {took[^1]:0.000}ms, 한 번에 {each / 1024.0:0.0}KB");
            Assert.IsLessThan(32 * 1024, each, "바뀐 것이 없는데 목록을 다시 만들었다"); Assert.IsLessThan(0.5, took[100]);
        }
    }

    /// <summary>창이 닫힌 사이에 바뀌었다가 다시 연 뒤에 처음으로 돌아온 것도 보낸다.</summary>
    [TestMethod(DisplayName = "전체를 받은 창에는 그 뒤에 달라진 것을 빠짐없이 보낸다")]
    public void Since()
    {
        var (_, host, screen) = Full(24, 40); var first = screen.Whole(); Assert.IsNull(screen.Patch()); static string text(JsonNode? n) => n!.ToJsonString();
        var app = Crowd.Ref(1); host.SetApp(app, "blocked"); host.Role("tablet-1", "observe"); var second = screen.Whole(); Assert.AreNotEqual(text(first["apps"]), text(second["apps"])); Assert.IsNull(screen.Patch());
        host.SetApp(app, "active"); host.Role("tablet-1", "control"); var back = screen.Patch()!; Assert.AreEqual(text(first["apps"]), text(back["apps"])); Assert.AreEqual(text(first["tablets"]), text(back["tablets"])); Assert.IsNull(screen.Patch());
    }

    /// <summary>다시 만들지 않는 만큼, 달라진 것을 놓치지 않아야 한다. 무엇을 어떤 차례로 바꾸든 조금씩 받은 창과 새로 연 창이 같아야 한다.</summary>
    [TestMethod(DisplayName = "조금씩 받은 창은 새로 연 창과 같다")]
    public void Exact()
    {
        Parallel.For(1, 13, seed =>
        {
            var r = new Random(seed); var (pc, host, screen) = Full(24, 40); var view = screen.Whole(); Assert.IsNull(screen.Patch(), "방금 다 보냈다"); var quiet = 0;
            for (var i = 0; i < 120; i++)
            {
                pc.At += r.Next(400); var app = Crowd.Ref(pc.Away >= 0 && r.Next(3) == 0 ? pc.Away : r.Next(26)); string? pick(IEnumerable<string> ids) => ids.OrderBy(_ => r.Next()).FirstOrDefault(); var what = r.Next(15);
                switch (what)
                {
                    case 0: pc.Pictures[app] = new string((char)('a' + r.Next(26)), 40); break;                                      // 그림만 새것이다. 앱 목록은 그대로다.
                    case 1: pc.Pictures.Remove(app); host.AppsChanged(); break;
                    case 2: pc.Away = r.Next(-1, 24); host.AppsChanged(); break;
                    case 3: host.SetApp(app, r.Next(3) switch { 0 => "active", 1 => "excluded", _ => "blocked" }); break;
                    case 4: if (pick(host.Saved.User.Keys) is { } u) host.Forget(u); break;
                    case 5: if (pick(host.Saved.Proposals.Keys) is { } p) host.Approve(p, r.Next(2) == 0); break;
                    case 6: pc.Language = pc.Language == "ko" ? "en" : "ko"; break;
                    case 7: host.Pause(r.Next(2) == 0); break;
                    case 8: if (r.Next(2) == 0) host.OpenPairing(); else host.ClosePairing(); break;
                    case 9: host.Role("tablet-1", r.Next(2) == 0 ? "observe" : "control"); break;
                    case 10: pc.Name = r.Next(2) == 0 ? "작업실 PC" : "거실 PC"; break;
                    case 11: host.Changed(new HashSet<string>()); host.Tick(); break;
                    case 12: pc.Edition = r.Next(2) == 0 ? "" : " 2027"; host.AppsChanged(); break;
                    case 13: host.OpenPairing(); pc.At += Limits.Pair + 1; host.Tick(); break;                                          // 까닭이 있는 기록이 남는다.
                    default: break;
                }
                // 창을 새로 열면 전체를 받는다. 닫힌 사이에 바뀐 것도 그때 함께 온다.
                if (r.Next(6) == 0) view = screen.Whole();
                var all = r.Next(4) != 0; if (screen.Patch(all) is { } patch) foreach (var (k, v) in patch) view[k] = v?.DeepClone(); else quiet++;
                if (!all) continue;
                var fresh = new HostScreen(host, pc, includeAvailable: true).Whole(); foreach (var (k, v) in fresh) { if (k == "pairing") { v!.AsObject().Remove("expiresInMs"); view[k]!.AsObject().Remove("expiresInMs"); } Assert.IsTrue(JsonNode.DeepEquals(v, view[k]), $"씨앗 {seed} {i}번째({what}) {k}\n{v?.ToJsonString()}\n{view[k]?.ToJsonString()}"); }
            }
            Assert.IsGreaterThan(5, quiet, "바뀐 것이 없을 때는 보내지 않는다");
        });
    }
}
