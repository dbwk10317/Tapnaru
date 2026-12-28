using System.Diagnostics;
using Deck.Pc;

namespace Deck.Tests;

/// <summary>이 컴퓨터에 실제로 물어본다. 읽기만 하고 아무것도 바꾸지 않는다. 장치 이름은 출력에 남기지 않는다.</summary>
[TestClass, TestCategory("pc")]
public sealed partial class PcTests
{
    private static string Took(int times, Action work)
    {
        work(); var all = new double[times];
        for (var i = 0; i < times; i++) { var t = Stopwatch.GetTimestamp(); work(); all[i] = Stopwatch.GetElapsedTime(t).TotalMilliseconds; }
        Array.Sort(all); return $"p50 {all[times / 2]:0.000} · p95 {all[times * 95 / 100]:0.000} · 최대 {all[^1]:0.000} ms";
    }

    private static bool Until(int ms, Func<bool> ok) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(5); } return true; }

    [TestMethod(DisplayName = "앱별 소리와 Spotify 세션을 읽되 제어하지 않는다")]
    public void Sessions()
    {
        using var sound = new Sound(() => { });
        sound.Poll(true);
        Assert.IsTrue(Until(6000, () => sound.Now.Report.Mixer != null));
        var r = sound.Now.Report;
        Assert.IsTrue(r.Mixer!.All(x => x.Volume is >= 0 and <= 100));
        Assert.AreEqual(r.Mixer!.Count, r.Mixer.Select(x => x.Ref).Distinct().Count());
        Assert.IsTrue(r.ForTablet("observe", true) is { Mixer: null, Spotify: null });
        Assert.IsTrue(r.ForTablet("control", false) is { Mixer: null, Spotify: null });
        Console.WriteLine($"세션 {r.Mixer.Count}, Spotify 감지 {r.Spotify != null}");

        // 연결을 새로 맺으면 같은 앱이 계속 열려 있어도 예전 화면의 명령은 쓸 수 없다.
        sound.Forget();
        Assert.IsTrue(Until(3000, () => sound.Now.Report is { Mixer: null, Spotify: null }));
        sound.Poll(true);
        Assert.IsTrue(Until(6000, () => sound.Now.Report.Mixer != null));
        var next = sound.Now.Report;
        Assert.IsFalse(r.Mixer.Select(x => x.Ref).Intersect(next.Mixer!.Select(x => x.Ref)).Any());
        if (r.Spotify is { } old && next.Spotify is { } current)
            Assert.IsGreaterThan(old.Gen, current.Gen);
        sound.Forget();
        Assert.IsTrue(Until(3000, () => sound.Now.Report is { Mixer: null, Spotify: null }));
    }

    [TestMethod(DisplayName = "다른 소리 조회를 종료해도 사용 중인 기본 장치와 앱별 음량을 읽을 수 있다")]
    public void ConcurrentAudioReads()
    {
        using var first = new Sound(() => { });
        for (var pass = 0; pass < 5; pass++)
        {
            using (var second = new Sound(() => { }))
            {
                first.Poll(false);
                second.Poll(false);
                Assert.IsTrue(Until(6000, () => first.Now.Report.Mixer != null && second.Now.Report.Mixer != null));
            }
            first.Forget();
            Assert.IsTrue(Until(3000, () => first.Now.Report.Mixer is null));
        }
        first.Poll(false);
        Assert.IsTrue(Until(6000, () => first.Now.Report.Mixer != null));
    }

    [TestMethod(DisplayName = "소리 장치를 읽고 옛 손잡이는 받지 않는다")]
    public void Sounds()
    {
        var changes = 0;
        var t = Stopwatch.StartNew(); using var sound = new Sound(() => Interlocked.Increment(ref changes));
        Assert.IsTrue(Until(5000, () => sound.Now.Output is not null), "소리 출력을 찾지 못했다"); var now = sound.Now; var o = now.Report.Output!;
        Console.WriteLine($"처음 {t.ElapsedMilliseconds} ms · 출력 {now.Outputs.Count} · 지금 {o.Kind} 음량 {o.Volume} 음소거 {o.Muted} · 마이크 {(now.Report.Mic is { } m ? $"켜짐 {m.Live}" : "없음")}");
        foreach (var (id, c) in now.Outputs.Zip(now.Report.Choices)) Console.WriteLine($"  {c.Ref} {c.Kind}{(id == now.Output ? " ← 지금" : "")}");
        Done Ask(string name, Args a) { Done? d = null; using var done = new ManualResetEventSlim(); sound.Set(new ToHost.Action(1, 1, "n", name, Args: a), r => { d = r; done.Set(); }); Assert.IsTrue(done.Wait(3000)); return d!; }
        // 소리를 바꾸지 않는 물음만 한다. 지금과 같은 음소거 값을 다시 준다.
        Assert.AreEqual(new Done("cancelled", "endpoint_changed"), Ask("host.volume", new Args(o.Ref, o.Gen + 1, 50))); Assert.AreEqual(new Done("cancelled", "endpoint_changed"), Ask("host.mute", new Args("o99", o.Gen, On: true)));
        if (o.Muted is { } muted) { Console.WriteLine("바꾸기 " + Took(100, () => Assert.AreEqual("done", Ask("host.mute", new Args(o.Ref, o.Gen, On: muted)).State))); }
        Assert.AreEqual(o, sound.Now.Report.Output); Console.WriteLine($"알림 {changes}");
    }

    /// <summary>반투명한 점의 색이 곁의 불투명한 점들과 얼마나 다른가. 투명도를 잘못 셈하면 둘레가 통째로 밝아지거나 어두워진다.</summary>
    private static double? Rim(byte[] dots)
    {
        const int S = Icons.Side; double sum = 0; var n = 0;
        for (var y = 2; y < S - 2; y++) for (var x = 2; x < S - 2; x++)
        {
            var i = (y * S + x) * 4; if (dots[i + 3] is < 40 or > 215) continue; var near = new double[3]; var full = 0;
            for (var v = -2; v <= 2; v++) for (var u = -2; u <= 2; u++) { var k = i + (v * S + u) * 4; if (dots[k + 3] < 250) continue; full++; for (var c = 0; c < 3; c++) near[c] += dots[k + c]; }
            if (full > 0) { n++; for (var c = 0; c < 3; c++) sum += Math.Abs(dots[i + c] - near[c] / full) / 3; }
        }
        return n < 20 ? null : sum / n;
    }

    [TestMethod(DisplayName = "앱 목록과 아이콘을 만든다")]
    public void Apps()
    {
        var changes = 0; var t = Stopwatch.StartNew(); using var programs = new Programs("시험", () => Interlocked.Increment(ref changes));
        programs.Look(catalog: true); Assert.IsTrue(Until(20000, () => programs.List().Count > 0)); Console.WriteLine($"목록 {t.ElapsedMilliseconds} ms");
        Assert.IsTrue(Until(30000, () => programs.List().Count(a => a.Icon) >= programs.List().Count * 9 / 10), "아이콘이 모자란다"); var all = programs.List();
        Console.WriteLine($"아이콘까지 {t.ElapsedMilliseconds} ms · 앱 {all.Count} · 켜짐 {all.Count(a => a.Running)} · 알림 {changes}");
        foreach (var a in all) Console.WriteLine($"  {(a.Running ? "●" : " ")} {a.Ref} {a.Name} {a.Pack} {(a.Icon ? programs.Icon(a.Ref)!.Length : 0)}");
        Assert.AreEqual(all.Count, all.Select(a => a.Ref).Distinct().Count()); Assert.IsTrue(all.All(a => a.Ref.StartsWith("windows:") && !a.Ref.Contains('\\') && a.Name.Length is > 0 and <= 40));
        Assert.IsTrue(all.Where(a => a.Icon).All(a => programs.Icon(a.Ref)!.Length <= 45_000));
        // 스토어에서 받은 앱. 설명서에 적힌 파일이 정말로 도는 파일이고, 전용 배열이 있으면 그것을 쓴다.
        using var processes = new Processes(); var ran = System.Diagnostics.Process.GetProcesses().Select(p => processes.Of((uint)p.Id)).OfType<Pc.Process>().Where(p => p.Package is not null && p.Path.Length > 0).DistinctBy(p => (p.Package, p.Path)).ToLookup(p => p.Package!, p => p.Path);
        var told = ran.Select(g => (g.Key, Exe: Programs.ExeOf(g.Key))).ToList(); var same = told.Count(x => ran[x.Key].Contains(x.Exe, StringComparer.OrdinalIgnoreCase)); Console.WriteLine($"도는 패키지 앱 {told.Count} · 설명서와 같은 파일 {same}"); if (told.Count >= 3) Assert.IsTrue(same * 2 > told.Count, string.Join('\n', told));
        foreach (var (package, app, pack) in new[] { ("Microsoft.WindowsTerminal_8wekyb3d8bbwe", "windows:windowsterminal", "terminal"), ("Canva.Affinity_8a0j1tnjnt4a4", "windows:affinity", "affinity"), ("Microsoft.OutlookForWindows_8wekyb3d8bbwe", "windows:olk", "olk"), ("BlenderFoundation.Blender_ppwjx1n5r4v9t", "windows:blender", "blender") })
            if (Directory.Exists(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Packages", package))) { Console.WriteLine($"  {package} → {all.FirstOrDefault(a => a.Ref == app)}"); Assert.AreEqual(pack, all.SingleOrDefault(a => a.Ref == app)?.Pack, package); }
        // 진짜 앱의 그림. 셸이 두른 상자가 남지 않고, 둘레가 밝게 번지지 않는다.
        var drawn = all.Where(a => a.Icon).Select(a => (a.Name, PartsTests.Dots(Convert.FromBase64String(programs.Icon(a.Ref)!)))).ToList(); Assert.IsTrue(drawn.All(d => d.Item2.Wide == d.Item2.High && d.Item2.Wide is Icons.Side or 88));
        drawn = [.. drawn.Select(d => (d.Name, (Icons.Side, Icons.Side, Icons.Fit(d.Item2.Dots, d.Item2.Wide, Icons.Side))))];
        foreach (var (name, (_, _, dots)) in drawn) { Assert.IsFalse(Icons.Boxed(dots), $"{name}: 상자가 남았다"); Assert.IsTrue(dots.Where((_, i) => i % 4 == 3).Count(a => a > 200) > 200, $"{name}: 그림이 비었다"); }
        var rims = drawn.Select(d => Rim(d.Item2.Dots)).OfType<double>().Order().ToList(); Console.WriteLine($"둘레의 색 차이 가운데 {(rims.Count > 0 ? rims[rims.Count / 2] : 0):0.0} · 견준 아이콘 {rims.Count}"); if (rims.Count >= 5) Assert.IsTrue(rims[rims.Count / 2] < 20);
        if (Environment.GetEnvironmentVariable("DECK_OUT") is { Length: > 0 } dir) { Directory.CreateDirectory(dir); foreach (var a in all.Where(a => a.Icon)) File.WriteAllBytes(Path.Combine(dir, a.Ref[8..] + ".png"), Convert.FromBase64String(programs.Icon(a.Ref)!)); }
        // 창의 모양으로 안 팩은 앱이 뒤에 있어도 남고, 실행 파일로 안 팩을 덮지 않는다.
        var plain = all.First(a => a.Pack is null).Ref; var known = all.First(a => a.Pack is not null); var n = changes;
        programs.Learn(plain, "console"); Assert.AreEqual(n + 1, changes); programs.Learn(plain, "console"); programs.Learn(plain, "chromium"); Assert.AreEqual(n + 1, changes); programs.Learn(known.Ref, "console");
        Assert.AreEqual("console", programs.List().Single(a => a.Ref == plain).Pack); Assert.AreEqual(known.Pack, programs.List().Single(a => a.Ref == known.Ref).Pack);
        // 켜진 앱을 다시 살피는 일은 자주 한다.
        n = changes; Console.WriteLine("다시 " + Took(20, () => { using var done = new ManualResetEventSlim(); programs.Look(catalog: false); Thread.Sleep(20); }));
    }

    [TestMethod(DisplayName = "실행 파일에 든 큰 그림을 꺼낸다. 셸이 보여 준 것과 다른 그림이면 쓰지 않는다")]
    public void IconFiles()
    {
        static double Gap(byte[] a, byte[] b) { double sum = 0; for (var i = 0; i < a.Length; i += 4) for (var c = 0; c < 4; c++) sum += c == 3 ? Math.Abs(a[i + 3] - b[i + 3]) : Math.Abs(a[i + c] * a[i + 3] - b[i + c] * b[i + 3]) / 255.0; return sum / a.Length; }
        string windows = Environment.GetFolderPath(Environment.SpecialFolder.Windows), explorer = Path.Combine(windows, "explorer.exe"), registry = Path.Combine(windows, "regedit.exe"); var small = new Dictionary<string, byte[]>();
        foreach (var file in new[] { explorer, registry })
        {
            var seen = Icons.Ask(file, Icons.Side)!; var little = small[file] = Icons.Ask(file, Icons.Small)!; Assert.IsFalse(Icons.Boxed(seen)); Assert.IsTrue(Icons.Alike(seen, little), file);
            var found = Icons.Inside(file, little); Assert.IsNotNull(found, file); double got = Gap(found, seen), grown = Gap(Icons.Fit(little, Icons.Small, Icons.Side), seen);
            Console.WriteLine($"{Path.GetFileName(file)}: 셸이 준 96화소와 다른 정도 {got:0.00} · 48화소를 키우면 {grown:0.00}"); Assert.IsTrue(got < grown / 2, $"{file} {got} {grown}");
        }
        Assert.IsNull(Icons.Inside(registry, small[explorer]), "다른 앱의 그림이다"); Assert.IsNull(Icons.Inside(explorer, small[registry]), "다른 앱의 그림이다");
        foreach (var none in new[] { "", @"C:\없는 폴더\없는 파일.exe", typeof(PcTests).Assembly.Location, Path.Combine(AppContext.BaseDirectory, "Deck.Tests.runtimeconfig.json") }) Assert.IsNull(Icons.Inside(none, small[explorer]), none);
        Assert.IsNull(Icons.Ask(@"C:\없는 폴더\없는 파일.exe", Icons.Side)); Assert.IsNull(Icons.Of(@"C:\없는 폴더\없는 파일.exe", ""));
        CollectionAssert.AreEqual(Icons.Of(explorer, explorer), Icons.Of(@"C:\없는 폴더\없는 파일.exe", explorer), "바로 가기를 읽지 못하면 실행 파일에서 가져온다");
    }

    [TestMethod(DisplayName = "태블릿이 들어올 네트워크의 종류를 안다")]
    public void Networks()
    {
        var lanes = Net.Find(); if (lanes.Count == 0) Assert.Inconclusive("네트워크에 이어져 있지 않다"); Assert.IsTrue(lanes.All(w => Guid.TryParse(w.Adapter, out _) && w.At.Count > 0));
        var kinds = Firewall.Kinds(lanes); Assert.AreEqual(lanes.Count, kinds.Count); Assert.IsTrue(kinds[0] is 1 or 2 or 4, $"{kinds[0]}"); Console.WriteLine($"어댑터 {lanes.Count} · 종류 {string.Join(" ", kinds.Select(k => k?.ToString() ?? "모름"))} · " + Took(50, () => Firewall.Kinds(lanes)));
        Assert.IsEmpty(Firewall.Kinds([])); var more = Firewall.Kinds([new Lane(Guid.NewGuid().ToString("B"), lanes[0].At), .. lanes]); Assert.IsNull(more[0], "모르는 어댑터의 종류는 안다고 하지 않는다"); Assert.IsTrue(more.Skip(1).SequenceEqual(kinds), "다른 어댑터의 답은 그대로다");
        if (Firewall.Read() is { } w) { Assert.IsTrue(kinds.All(k => k is null || (w.Active & k) != 0), $"{w.Active}"); Console.WriteLine($"규칙 {w.Rules.Count} · " + Took(5, () => Firewall.Read())); }
    }

    [TestMethod(DisplayName = "관리자 승인 없이는 방화벽을 바꾸지 못한다. 규칙은 다 만들어지고 넣는 자리에서 거절당한다")]
    public void Walls()
    {
        if (Environment.IsPrivilegedProcess) Assert.Inconclusive("관리자 권한으로 돌고 있어 정말로 바꾸게 된다");
        var exe = Path.Combine(Path.GetTempPath(), $"deck-lab-{Guid.NewGuid():N}", Pc.App.Exe); var me = Environment.CurrentManagedThreadId; var at = new List<string>();
        void Note(object? _, System.Runtime.ExceptionServices.FirstChanceExceptionEventArgs e) { if (Environment.CurrentManagedThreadId == me) at.Add($"{e.Exception.GetType().Name}: {e.Exception.StackTrace}"); }
        AppDomain.CurrentDomain.FirstChanceException += Note;
        try { Assert.AreEqual(1, Firewall.Change(true, exe, Pc.App.Ports)); } finally { AppDomain.CurrentDomain.FirstChanceException -= Note; }
        Assert.HasCount(1, at); Assert.Contains("INetFwRules.Add", at[0], at[0]); Assert.IsFalse(Firewall.Knows(exe));
        Assert.AreEqual(0, Firewall.Change(false, exe, Pc.App.Ports), "치울 규칙이 없으면 바꾼 것이 없다");
    }

    [TestMethod(DisplayName = "다른 프로그램이 등록한 전역 단축키를 알아본다")]
    public void Clashes()
    {
        static Chord Of(string text) => Chord.Parse(text, Os.Windows)!; var free = new[] { "Ctrl+Alt+Shift+F24", "Ctrl+Alt+Shift+F23", "Ctrl+Alt+Shift+F22", "Ctrl+Alt+Shift+F21" }.FirstOrDefault(t => !Typist.Taken(Of(t)));
        if (free is null) Assert.Inconclusive("쓰지 않는 조합이 없다");
        // 다른 프로그램처럼 다른 스레드가 쥐고 있는 동안에만 겹친다. 쓰지 않는 키이고 아무것도 누르지 않는다.
        using var held = new ManualResetEventSlim(); using var drop = new ManualResetEventSlim(); var got = 0; var key = Keys.Of(Of(free).Key).Vk;
        var other = new Thread(() => { got = RegisterHotKey(0, 7, 1 | 2 | 4, key); held.Set(); drop.Wait(5000); if (got != 0) _ = UnregisterHotKey(0, 7); }); other.Start(); Assert.IsTrue(held.Wait(5000)); Assert.AreNotEqual(0, got);
        try { Assert.IsTrue(Typist.Taken(Of(free))); } finally { drop.Set(); other.Join(); }
        Assert.IsFalse(Typist.Taken(Of(free)), "놓으면 풀린다"); Console.WriteLine("묻기 " + Took(500, () => Typist.Taken(Of(free))));
        // 디버거 몫이라 늘 등록되어 있지만 앱에 닿는 키와, 아무도 등록하지 않는 글자는 묻지 않는다.
        foreach (var text in new[] { "F12", "Shift+F12", "G", "Shift+G" }) Assert.IsFalse(Typist.Taken(Of(text)), text);
        // 팩에 든 조합 가운데 이 컴퓨터에서 겹치는 것. 고장이 아니므로 적기만 한다.
        var all = Packs.All.Values.SelectMany(p => p.Actions.Keys.Select(n => Packs.Chord(p.Id + "." + n, p.Id, Os.Windows, out _))).OfType<string>().Distinct().ToList();
        Console.WriteLine($"조합 {all.Count} · 겹침 [{string.Join(", ", all.Where(t => Chord.Parse(t, Os.Windows) is { Blocked: false } c && Typist.Taken(c)))}]");
    }
    [System.Runtime.InteropServices.LibraryImport("user32")] private static partial int RegisterHotKey(nint window, int id, uint mods, uint key);
    [System.Runtime.InteropServices.LibraryImport("user32")] private static partial int UnregisterHotKey(nint window, int id);

    [TestMethod(DisplayName = "앞에 있는 창을 읽는다")]
    public void Front()
    {
        using var processes = new Processes(); var front = new Foreground(processes); front.Look();
        Console.WriteLine($"닿을 수 있는 화면 {Foreground.Reachable()} · 앱 {front.App?.Class ?? "없음"} {Path.GetFileName(front.App?.Process?.Path)} · 잠금 {front.Lock ?? "없음"} · 눌린 키 [{string.Join(' ', Typist.Held())}]");
        Console.WriteLine("앞 창 " + Took(2000, front.Look)); Console.WriteLine("화면 " + Took(2000, () => Foreground.Reachable())); Console.WriteLine("수정 키 " + Took(2000, () => Typist.Held()));
        var me = processes.Of((uint)Environment.ProcessId)!; Assert.IsFalse(me.Higher); Assert.AreEqual(Environment.ProcessPath, me.Path, true); Assert.IsNull(me.Package);
        Assert.IsTrue(processes.Of(4)!.Higher, "시스템 프로세스에는 보낼 수 없어야 한다"); Assert.IsNull(processes.Of(0));
    }
}
