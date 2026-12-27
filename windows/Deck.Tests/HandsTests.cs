using System.Collections.Concurrent;
using System.Diagnostics;
using System.Net;
using System.Runtime.InteropServices;
using System.Text.Json;
using Deck.Pc;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.Graphics.Gdi;
using Windows.Win32.UI.Input.KeyboardAndMouse;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Tests;

/// <summary>
/// 진짜 바탕 화면에서 진짜 키를 누른다. 따로 띄운 시험용 창이 앞에 있을 때만 누른다.
/// 사람이 손을 대거나 다른 창이 앞에 나오면 그 자리에서 그만두고, 남은 시험은 창도 띄우지 않는다.
/// 전역 단축키로 등록된 조합은 알아보고 건너뛴다. 입력을 아래에서 가로채는 프로그램까지 알아볼 길은 없다.
/// DECK_HANDS가 있어야 돈다. 1은 아무도 없을 때 저절로 돌리는 것이라 마지막 입력에서 10분이 지났어야 하고, now는 사람이 지켜보며 직접 시작한 것이다(scripts/test.ps1 hands).
/// </summary>
[TestClass, TestCategory("hands"), DoNotParallelize]
public sealed class HandsTests
{
    private readonly record struct Stroke(bool Down, int Vk, int Scan, bool Ext, bool Sys, long At);

    // ── 사람 ──

    /// <summary>사람이 돌아왔다. 시험이 바뀌어도 풀리지 않는다.</summary>
    private static bool touched;
    /// <summary>마지막으로 본 입력의 때. 시험 사이에 들어온 것도 놓치지 않도록 이어서 본다.</summary>
    private static uint? known;
    private static void Leave(string why) { touched = true; Assert.Inconclusive(why); }
    /// <summary>우리가 넣지 않은 입력이 있었으면 사람이 돌아온 것이다.</summary>
    private static void Alone()
    {
        var at = Station.LastInput(); var ours = at == known || Math.Abs(unchecked((int)(at - Typist.LastAt))) <= 60; known = at;
        if (touched || !ours) Leave("사람이 쓰고 있어 그만두었다");
    }
    private static void Ready()
    {
        var how = Environment.GetEnvironmentVariable("DECK_HANDS"); if (how is not ("1" or "now")) Assert.Inconclusive("DECK_HANDS가 있을 때만 한다");
        if (touched) Assert.Inconclusive("사람이 돌아와 시작하지 않는다");
        if (!Foreground.Reachable() || Station.Locked()) Assert.Inconclusive("화면이 잠겨 있다");
        if (known is not null) Alone();
        else { known = Station.LastInput(); if (unchecked((uint)Environment.TickCount - known) < (how == "1" ? 600_000u : 2_000u)) Leave("사람이 쓰고 있어 시작하지 않는다"); }
        // 관리자 권한 창 앞에는 다른 창을 세울 수 없고, 끝난 뒤에 돌려놓을 수도 없다.
        using var processes = new Processes(); var front = new Foreground(processes); front.Look(); if (front.Lock == "elevated_window") Assert.Inconclusive("관리자 권한 창이 앞에 있어 시작하지 않는다");
    }

    // ── 창 ──

    /// <summary>키를 받아 적는 다른 프로그램의 창. 이 시험이 끝나면 그 프로그램도 스스로 끝난다.</summary>
    private sealed class Target : IDisposable
    {
        private readonly System.Diagnostics.Process process; public readonly ConcurrentQueue<Stroke> Strokes = new(); public nint Window; public volatile bool Ahead; private readonly ManualResetEventSlim up = new();
        public Target(string title, int x, int y)
        {
            var exe = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "../../../../Deck.Lab/bin/Release/net10.0-windows/Deck.Lab.exe"));
            process = System.Diagnostics.Process.Start(new ProcessStartInfo(exe, ["target", title, x.ToString(), y.ToString()]) { RedirectStandardInput = true, RedirectStandardOutput = true, UseShellExecute = false, CreateNoWindow = true })!;
            process.OutputDataReceived += (_, e) =>
            {
                if (e.Data?.Split(' ') is not { } p) return;
                if (p[0] == "w") { Window = nint.Parse(p[1]); up.Set(); } else if (p[0] == "a") Ahead = p[1] == "1";
                else if (p[0] == "k") Strokes.Enqueue(new Stroke(p[1] == "1", int.Parse(p[2]), int.Parse(p[3]), p[4] == "1", p[5] == "1", long.Parse(p[6])));
            };
            process.BeginOutputReadLine(); if (!up.Wait(10_000)) { Dispose(); Assert.Fail("시험용 창이 뜨지 않았다"); }
        }
        public List<Stroke> Take(int n, int ms = 1000) { var t = Stopwatch.StartNew(); while (Strokes.Count < n && t.ElapsedMilliseconds < ms) Thread.Sleep(1); var all = new List<Stroke>(); while (Strokes.TryDequeue(out var s)) all.Add(s); return all; }
        public void Dispose() { try { process.StandardInput.WriteLine("quit"); if (!process.WaitForExit(3000)) process.Kill(); } catch (InvalidOperationException) { } process.Dispose(); }
    }

    /// <summary>진짜 실행 경로와 시험용 창 둘</summary>
    private sealed class Room : IDisposable
    {
        private readonly string folder = Directory.CreateTempSubdirectory("deck-").FullName; private readonly Vault vault; private readonly Net net; private readonly Programs programs; private readonly Runner runner; private readonly HWND before = PInvoke.GetForegroundWindow();
        public readonly Desk Desk; public readonly Target A, B; public readonly List<Exception> Falls = [];
        public Room()
        {
            vault = new Vault(folder); var setup = new Setup(vault, "시험"); net = new Net(() => { }, IPAddress.Loopback); programs = new Programs(setup.Now.Salt, () => { });
            Desk = new Desk(setup, net, programs, []); runner = new Runner(Desk, "spki", vault) { Fell = (e, _) => { lock (Falls) Falls.Add(e); } };
            var work = Area(before); A = new Target("Deck 시험 창 1 (곧 사라집니다)", work.right - 900, work.bottom - 260);
            try { B = new Target("Deck 시험 창 2 (곧 사라집니다)", work.right - 460, work.bottom - 260); } catch { A.Dispose(); throw; }
        }
        /// <summary>시험용 창이 앞에 있다.</summary>
        public bool Ours => PInvoke.GetForegroundWindow() is var h && (h == A.Window || h == B.Window);
        public T On<T>(Func<T> work) { T r = default!; Exception? bad = null; using var done = new ManualResetEventSlim(); runner.OnThread(() => { try { r = work(); } catch (Exception e) { bad = e; } finally { done.Set(); } }); Assert.IsTrue(done.Wait(5000)); return bad is null ? r : throw bad; }
        public Done Ask(Way way, string name, Chord? chord = null, Args? args = null)
        {
            Alone(); Done? r = null; var strange = false; using var done = new ManualResetEventSlim();
            runner.OnThread(() =>
            {
                // 여기서 본 창이 누르는 순간까지 그대로 앞에 있어야 눌린다.
                _ = Desk.Front(); _ = Desk.Input(true); if (!Ours) { strange = true; done.Set(); return; }
                Desk.Execute(new Verdict.Run(way, chord), new ToHost.Action(1, 1, "n", name, Args: args), x => { r = x; done.Set(); });
            });
            Assert.IsTrue(done.Wait(5000), "답이 없다"); if (strange) Leave("다른 창이 앞에 나와 그만두었다"); return r!;
        }
        /// <summary>실행 경로를 거치지 않고 바로 누른다.</summary>
        public void Press(params Keys.Code[] keys) { Alone(); if (!Ours) Leave("다른 창이 앞에 나와 그만두었다"); Assert.IsTrue(Typist.Press(keys)); }
        public void Press(Chord c) => Press([.. c.Mods.Append(c.Key).Select(Keys.Of)]);
        public void Raise(Target t) { Alone(); Typist.Nudge(); PInvoke.SetForegroundWindow((HWND)t.Window); Assert.IsTrue(Until(2000, () => PInvoke.GetForegroundWindow() == t.Window && t.Ahead), "앞으로 나오지 않는다"); _ = On(Desk.Front); }
        private static readonly Keys.Code hangul = new((ushort)VIRTUAL_KEY.VK_HANGUL, 0x72, false);
        public Sight See() => On(() => { _ = Desk.Front(); using var processes = new Processes(); var f = new Foreground(processes); f.Look(); return new Eyes().Look(f.App ?? throw new InvalidOperationException(), null); });
        /// <summary>한글과 영문을 바꾼다.</summary>
        public void Toggle() { Press(hangul); Thread.Sleep(60); }
        /// <summary>영문 상태에서 시작한다. 한글 상태면 문자 단축키 앞뒤로 한글 키가 더 들어가 적힌 것이 달라진다.</summary>
        public void InLatin(Action work)
        {
            var first = See().Ime;
            try { if (first) { Toggle(); Assert.IsFalse(See().Ime, "영문으로 바뀌지 않는다"); } _ = A.Take(99, 100); work(); }
            // 어디서 그만두든 처음 상태로 돌려놓는다. 사람이 돌아왔으면 지금 앞에 있는 것은 그 사람의 창이므로 두고 나간다.
            finally { if (!touched && Ours && See().Ime != first) { _ = Typist.Press([hangul]); Thread.Sleep(60); } }
            Assert.AreEqual(first, See().Ime, "처음 상태로");
        }
        /// <summary>셸이 시험용 창 위에 화면을 덮어 앞의 앱은 그대로인데 키가 잠겼다.</summary>
        public bool Covered(Front? front) => On(() => Equals(Desk.Front(), front) && Desk.Input(false).Lock == "dialog_open");
        /// <summary>덮은 화면이 정말 앞에 있을 때만 Esc를 눌러 물린다.</summary>
        public void Dismiss(Front? front)
        {
            Alone(); var h = PInvoke.GetForegroundWindow();
            if (h != A.Window && h != B.Window && (Covered(front) || Cutting(h))) Assert.IsTrue(Typist.Press([Keys.Of("Esc")]));
        }
        /// <summary>화면을 자르는 프로그램의 창</summary>
        private static unsafe bool Cutting(HWND h) { uint pid = 0; _ = PInvoke.GetWindowThreadProcessId(h, &pid); using var processes = new Processes(); return Path.GetFileName(processes.Of(pid)?.Path)?.ToLowerInvariant() is "snippingtool.exe" or "screenclippinghost.exe"; }
        public void Dispose()
        {
            // 그사이 사람이 다른 창을 골랐으면 그대로 둔다.
            var back = !touched && Ours; A.Dispose(); B.Dispose(); if (back) { Typist.Nudge(); PInvoke.SetForegroundWindow(before); }
            runner.Dispose(); programs.Dispose(); net.Dispose(); vault.Dispose(); Directory.Delete(folder, true);
        }
    }
    private static bool Until(int ms, Func<bool> ok) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(1); } return true; }
    private static string Took(List<double> all) { all.Sort(); return $"p50 {all[all.Count / 2]:0.00} · p95 {all[all.Count * 95 / 100]:0.00} · 최대 {all[^1]:0.00} ms ({all.Count})"; }

    [TestMethod(DisplayName = "팩의 단축키가 앞에 있는 앱에 그대로 들어간다")]
    public void Chords()
    {
        Ready(); using var room = new Room(); room.Raise(room.A); room.InLatin(() => Chords(room)); Assert.IsEmpty(room.Falls);
    }
    private static void Chords(Room room)
    {
        var chords = Packs.All.Values.SelectMany(p => p.Actions.Values).Select(a => a.Win).OfType<string>().Distinct().Select(c => Chord.Parse(c, Os.Windows)!).Where(c => !c.Blocked).ToList(); var taken = new List<string>(); var took = new List<double>(); var wrong = new List<string>();
        foreach (var c in chords)
        {
            // 다른 프로그램이 전역 단축키로 쓰고 있으면 누르지 않는다. 그 프로그램이 무언가를 할 수 있다.
            if (Typist.Taken(c)) { taken.Add(c.Text); continue; }
            while (room.A.Strokes.TryDequeue(out _)) { }
            var from = Stopwatch.GetTimestamp(); var r = room.Ask(Way.Keys, "x", c); Assert.AreEqual(new Done("sent"), r, c.Text);
            var want = c.Mods.Append(c.Key).Select(Keys.Of).ToList(); var got = room.A.Take(want.Count * 2, 300);
            var right = got.Count == want.Count * 2 && want.Select((k, i) => got[i] is { Down: true } d && d.Vk == k.Vk && d.Scan == k.Scan && d.Ext == k.Extended && got[^(i + 1)] is { Down: false } u && u.Vk == k.Vk).All(x => x);
            if (right) took.Add(Stopwatch.GetElapsedTime(from, got[want.Count - 1].At).TotalMilliseconds); else wrong.Add($"{c.Text} → {string.Join(' ', got.Select(s => (s.Down ? "↓" : "↑") + s.Vk + "/" + s.Scan + (s.Ext ? "e" : "")))}");
        }
        Console.WriteLine($"조합 {chords.Count} · 들어간 것 {took.Count} · 다른 프로그램의 전역 단축키라 누르지 않은 것 [{string.Join(", ", taken)}]"); Console.WriteLine("부탁에서 그 앱에 닿기까지 " + Took(took));
        Assert.IsEmpty(wrong, string.Join('\n', wrong)); Assert.IsEmpty(Typist.Held());
    }

    [TestMethod(DisplayName = "한글 상태에서도 문자 단축키가 조합되지 않고 들어가고 한글 상태로 돌아온다")]
    public void Hangul()
    {
        Ready(); using var room = new Room(); room.Raise(room.A); var b = Chord.Parse("B", Os.Windows)!;
        room.InLatin(() =>
        {
            Assert.AreEqual(new Done("sent"), room.Ask(Way.Keys, "x", b)); var plain = room.A.Take(2); Assert.AreEqual("1:66 0:66", Text(plain), "영문 상태");
            room.Toggle(); var seen = room.See(); Console.WriteLine($"한글 상태 {seen}"); Assert.IsTrue(seen.Hangul && seen.Ime);
            // 그냥 누르면 입력기가 가로챈다. 그래서 바꿔 누른다.
            _ = room.A.Take(99, 100); room.Press(b); var eaten = room.A.Take(2); Console.WriteLine("그냥 누르면 " + Text(eaten)); Assert.AreEqual(229, eaten[0].Vk);
            room.Press(Keys.Of("Backspace")); _ = room.A.Take(99, 150);
            foreach (var text in new[] { "B", "Shift+Z", "V", "Shift+D" })
            {
                var c = Chord.Parse(text, Os.Windows)!; _ = room.A.Take(99, 60); Assert.AreEqual(new Done("sent"), room.Ask(Way.Keys, "x", c)); var got = room.A.Take(2 * (c.Mods.Length + 1) + 2, 300).Where(s => s.Vk != 21).ToList();
                Assert.AreEqual(string.Join(' ', c.Mods.Append(c.Key).Select(k => "1:" + Keys.Of(k).Vk).Concat(c.Mods.Append(c.Key).Reverse().Select(k => "0:" + Keys.Of(k).Vk))), Text(got), text); Assert.IsTrue(room.See().Hangul, text + " 뒤에 한글 상태가 아니다");
            }
            // 글자가 아닌 것은 바꾸지 않는다.
            _ = room.A.Take(99, 60); Assert.AreEqual(new Done("sent"), room.Ask(Way.Keys, "x", Chord.Parse("Ctrl+S", Os.Windows)!)); Assert.AreEqual("1:17 1:83 0:83 0:17", Text(room.A.Take(4)));
        });
        Assert.IsEmpty(room.Falls);
        static string Text(List<Stroke> all) => string.Join(' ', all.Select(s => (s.Down ? 1 : 0) + ":" + s.Vk));
    }

    [TestMethod(DisplayName = "앞의 창을 바꾸고 직전 앱으로 돌아가고 화면을 자를 때는 잠근다")]
    public void Fronts()
    {
        Ready(); using var room = new Room(); room.Raise(room.A); room.Raise(room.B);
        Done Host(string name) => room.Ask(Way.Host, "common." + name); nint Now() => (nint)PInvoke.GetForegroundWindow(); var took = new List<double>();
        for (var i = 0; i < 10; i++) { var to = i % 2 == 0 ? room.A : room.B; var from = Stopwatch.GetTimestamp(); var r = Host("last"); took.Add(Stopwatch.GetElapsedTime(from).TotalMilliseconds); Assert.AreEqual(new Done("done"), r, $"{i}"); Assert.AreEqual(to.Window, Now(), $"{i}"); _ = room.On(room.Desk.Front); }
        Console.WriteLine("직전 앱으로 " + Took(took));
        var h = (HWND)room.B.Window; Assert.AreEqual(room.B.Window, Now()); PInvoke.GetWindowRect(h, out var was); var front = room.On(room.Desk.Front);
        Assert.AreEqual(new Done("done"), Host("maximize")); Assert.IsTrue(Until(1000, () => PInvoke.IsZoomed(h))); Assert.AreEqual(new Done("done"), Host("maximize")); Assert.IsTrue(Until(1000, () => !PInvoke.IsZoomed(h))); PInvoke.GetWindowRect(h, out var back); Assert.AreEqual(was, back);
        // 반쪽으로 붙이면 Windows가 나머지 반쪽에 둘 창을 고르라고 할 수 있다. Esc로 물린다.
        var work = Area(h); var middle = (work.left + work.right) / 2;
        Assert.AreEqual(new Done("sent"), Host("left")); Assert.IsTrue(Until(1500, () => PInvoke.GetWindowRect(h, out var r) && Math.Abs(r.right - middle) < 40 && r.left < work.left + 40), "왼쪽 반");
        Thread.Sleep(400); Console.WriteLine($"붙인 뒤 앞 창 {Foreground.ClassOf(PInvoke.GetForegroundWindow())}");
        if (Now() != room.B.Window) { Assert.IsTrue(room.Covered(front), "창을 고르는 동안 잠기지 않았다"); room.Dismiss(front); Assert.IsTrue(Until(1500, () => Now() == room.B.Window), "고르는 화면이 물러나지 않는다"); }
        // 화면 자르기. 덮은 동안에는 앞의 앱을 그대로 두고 키만 잠근다. 자르는 프로그램이 처음 켜질 때는 몇 초 걸리므로 뜰 때까지 기다리고, 뜨지 않았으면 아무것도 누르지 않는다.
        bool Open() => room.On(() => Equals(room.Desk.Front(), front) && room.Desk.Input(false).Lock is null); Assert.IsTrue(Open()); Assert.AreEqual(new Done("sent"), Host("capture"));
        var shut = Until(20_000, () => { Alone(); return room.Covered(front); }); Console.WriteLine($"자르는 동안 앞 창 {Foreground.ClassOf(PInvoke.GetForegroundWindow())} · 잠금 {shut}");
        Thread.Sleep(300); room.Dismiss(front); var open = Until(3000, Open); if (!open) { room.Dismiss(front); _ = Until(2000, Open); }
        Assert.IsTrue(shut, "자르는 동안 잠기지 않았다"); Assert.IsTrue(open, "자르기를 물린 뒤에도 잠겨 있다");
        // 내리면 앞 앱이 아니다.
        Assert.AreEqual(new Done("done"), Host("minimize")); Assert.IsTrue(Until(1000, () => PInvoke.IsIconic(h))); Assert.IsTrue(Until(1500, () => room.On(room.Desk.Front) is var f && !Equals(f, front)), "내린 창이 앞 앱으로 남는다");
        Assert.IsEmpty(room.Falls);
    }
    /// <summary>그 창이 있는 모니터에서 작업 표시줄을 뺀 자리</summary>
    private static RECT Area(HWND h)
    {
        var i = new MONITORINFO { cbSize = (uint)Marshal.SizeOf<MONITORINFO>() }; PInvoke.GetMonitorInfo(PInvoke.MonitorFromWindow(h, MONITOR_FROM_FLAGS.MONITOR_DEFAULTTOPRIMARY), ref i); return i.rcWork;
    }
}
