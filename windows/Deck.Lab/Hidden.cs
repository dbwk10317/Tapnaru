using System.Runtime.InteropServices;
using System.Text;
using Deck.Pc;

namespace Deck.Lab;

/// <summary>
/// 사용자의 화면에 보이지 않는 바탕 화면에서 Windows의 대화상자와 메뉴를 열고 스스로 눌러 본다. 딸린 창을 여러 모양으로 띄워 어느 창의 것인지 가리는지도 본다.
/// Deck.Lab hidden &lt;그림을 남길 폴더&gt;   → 새 바탕 화면을 만들고 거기서 dialogs를 돌린다.
/// </summary>
internal static unsafe partial class Hidden
{
    private const string Place = "DeckLab";

    [LibraryImport("user32", EntryPoint = "CreateDesktopW", StringMarshalling = StringMarshalling.Utf16, SetLastError = true)] private static partial nint CreateDesktop(string name, nint device, nint mode, uint flags, uint access, nint security);
    [LibraryImport("user32")] private static partial int CloseDesktop(nint desktop);
    [LibraryImport("kernel32", EntryPoint = "CreateProcessW", StringMarshalling = StringMarshalling.Utf16, SetLastError = true)] private static partial int CreateProcess(string app, char* line, nint a, nint b, int inherit, uint flags, nint env, string? dir, Startup* start, Made* made);
    [LibraryImport("kernel32")] private static partial uint WaitForSingleObject(nint handle, uint ms);
    [LibraryImport("kernel32")] private static partial int GetExitCodeProcess(nint process, uint* code);
    [LibraryImport("kernel32")] private static partial nint GetStdHandle(int which);
    [LibraryImport("user32", EntryPoint = "FindWindowExW", StringMarshalling = StringMarshalling.Utf16)] private static partial nint FindWindowEx(nint parent, nint after, string? cls, string? title);
    [LibraryImport("user32")] private static partial int IsWindowVisible(nint w);
    [LibraryImport("user32")] private static partial uint GetWindowThreadProcessId(nint w, uint* pid);
    [LibraryImport("user32")] private static partial nint GetDlgItem(nint w, int id);
    [LibraryImport("user32", EntryPoint = "SendMessageW", StringMarshalling = StringMarshalling.Utf16)] private static partial nint SendText(nint w, uint message, nint wp, string text);
    [LibraryImport("user32", EntryPoint = "SendMessageW")] private static partial nint Send(nint w, uint message, nint wp, nint lp);
    [LibraryImport("user32", EntryPoint = "PostMessageW")] private static partial int Post(nint w, uint message, nint wp, nint lp);
    [LibraryImport("user32")] private static partial int GetWindowRect(nint w, int* r);
    [LibraryImport("user32")] private static partial int PrintWindow(nint w, nint dc, uint flags);
    [LibraryImport("user32")] private static partial nint GetDC(nint w);
    [LibraryImport("user32")] private static partial int ReleaseDC(nint w, nint dc);
    [LibraryImport("gdi32")] private static partial nint CreateCompatibleDC(nint dc);
    [LibraryImport("gdi32")] private static partial nint CreateCompatibleBitmap(nint dc, int w, int h);
    [LibraryImport("gdi32")] private static partial nint SelectObject(nint dc, nint o);
    [LibraryImport("gdi32")] private static partial int DeleteObject(nint o);
    [LibraryImport("gdi32")] private static partial int DeleteDC(nint dc);
    [LibraryImport("gdi32")] private static partial int GetDIBits(nint dc, nint bitmap, uint from, uint lines, byte* bits, int* info, uint usage);
    [StructLayout(LayoutKind.Sequential)] private struct Startup { public int Size; public nint R, Desktop, Title; public int X, Y, W, H, Cx, Cy, Fill, Flags; public short Show, More; public nint Data, In, Out, Err; }
    [StructLayout(LayoutKind.Sequential)] private struct Made { public nint Process, Thread; public uint Pid, Tid; }

    /// <summary>보이지 않는 바탕 화면에서 자기 자신을 다시 돌린다.</summary>
    /// <param name="limit">이만큼(ms) 지나도 끝나지 않으면 끈다.</param>
    public static int Run(string[] args, uint limit = 90_000)
    {
        var desk = CreateDesktop(Place, 0, 0, 0, 0x01FF, 0); if (desk == 0) { Console.WriteLine($"바탕 화면을 만들지 못했다 {Marshal.GetLastPInvokeError()}"); return 1; }
        try
        {
            fixed (char* name = Place)
            {
                var s = new Startup { Size = sizeof(Startup), Desktop = (nint)name, Flags = 0x100, In = GetStdHandle(-10), Out = GetStdHandle(-11), Err = GetStdHandle(-12) }; Made m;
                var line = new StringBuilder($"\"{Environment.ProcessPath}\""); foreach (var a in args) line.Append($" \"{a}\"");
                var text = (line + "\0").ToCharArray();
                fixed (char* l = text) if (CreateProcess(Environment.ProcessPath!, l, 0, 0, 1, 0, 0, null, &s, &m) == 0) { Console.WriteLine($"켜지 못했다 {Marshal.GetLastPInvokeError()}"); return 1; }
                if (WaitForSingleObject(m.Process, limit) != 0) { System.Diagnostics.Process.GetProcessById((int)m.Pid).Kill(); Console.WriteLine("제때 끝나지 않았다"); return 1; }
                uint code = 1; _ = GetExitCodeProcess(m.Process, &code); return (int)code;
            }
        }
        finally { _ = CloseDesktop(desk); }
    }

    // ── 여기부터는 보이지 않는 바탕 화면에서 돈다 ──

    private static string to = ""; private static int bad;
    private static void Check(bool ok, string what) { Console.WriteLine((ok ? "맞음 " : "틀림 ") + what); if (!ok) bad++; }
    private static bool Until(Func<bool> ok, int ms = 6000) { var t = System.Diagnostics.Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(10); } return true; }
    /// <summary>이 프로그램의 보이는 창 가운데 제목이 맞는 것</summary>
    private static nint Window(string cls, string? title, int ms = 6000)
    {
        nint got = 0;
        Until(() => { nint w = 0; while ((w = FindWindowEx(0, w, cls, title)) != 0) { uint pid; _ = GetWindowThreadProcessId(w, &pid); if (pid == Environment.ProcessId && IsWindowVisible(w) != 0) { got = w; return true; } } return false; }, ms);
        return got;
    }
    private static string TextOf(nint w) { var b = stackalloc char[4096]; var n = Send(w, 0x000D, 4096, (nint)b); return new string(b, 0, (int)n); }
    private static void Shot(nint w, string name)
    {
        var r = stackalloc int[4]; _ = GetWindowRect(w, r); int cx = r[2] - r[0], cy = r[3] - r[1]; if (cx <= 0 || cy <= 0) return;
        var screen = GetDC(0); var dc = CreateCompatibleDC(screen); var bitmap = CreateCompatibleBitmap(screen, cx, cy); var old = SelectObject(dc, bitmap);
        Thread.Sleep(150); _ = PrintWindow(w, dc, 2); _ = SelectObject(dc, old);
        var info = stackalloc int[11]; info[0] = 40; info[1] = cx; info[2] = -cy; info[3] = 1 | 32 << 16; for (var i = 4; i < 11; i++) info[i] = 0;
        var bits = new byte[cx * cy * 4]; fixed (byte* p = bits) _ = GetDIBits(dc, bitmap, 0, (uint)cy, p, info, 0);
        for (var i = 0; i < bits.Length; i += 4) { (bits[i], bits[i + 2]) = (bits[i + 2], bits[i]); bits[i + 3] = 255; }
        File.WriteAllBytes(Path.Combine(to, name + ".png"), Png.Encode(bits, cx, cy)); _ = DeleteObject(bitmap); _ = DeleteDC(dc); _ = ReleaseDC(0, screen);
    }

    /// <summary>파일과 폴더 창은 사용자의 폴더 이름이 보이므로 그림을 남기지 않는다.</summary>
    public static int Dialogs(string folder)
    {
        to = folder; Directory.CreateDirectory(to); using var d = new Dialogs(); const int Ok = 1, Cancel = 2; const uint Command = 0x0111, SetText = 0x000C;
        foreach (var lang in new[] { "ko", "en" })
        {
            string S(string id) => Pc.App.Say(id).Of(lang); bool Gone(string? title) => Until(() => Window("#32770", title, 0) == 0);
            // 저장. 이름 칸은 창이 뜬 뒤에 채워진다.
            var fell = 0; var text = string.Join("\r\n", Enumerable.Range(1, 60).Select(i => $"2026-01-02 03:04:{i % 60:00} · 기록 {i} · Blender · 이동")); var name = $"deck-lab-{Guid.NewGuid():N}.txt"; var file = Path.Combine(Path.GetFullPath(to), name);
            d.Save(default, name, text, () => fell++); d.Save(default, "둘째.txt", text, () => fell++); var w = Window("#32770", null); Check(w != 0, $"{lang} 저장할 곳을 묻는다"); if (w == 0) return 1;
            Check(Until(() => Named(w, name)), "파일 이름을 채워 둔다 " + TextOf(Edit(w))); Post(w, Command, Cancel, 0); Check(Gone(null), "그만두면 닫힌다"); Thread.Sleep(200); Check(Window("#32770", null, 100) == 0 && !File.Exists(file) && fell == 0, "겹쳐 열지 않고, 그만두면 쓰지 않는다");
            d.Save(default, name, text, () => fell++); Check(Save(file) is not null && Until(() => File.Exists(file) && Read(file) == text), "받은 글을 그대로 쓴다"); Check(fell == 0, "실패하지 않았다"); if (File.Exists(file)) File.Delete(file); Gone(null);
            // 폴더 고르기
            string? chosen = null; d.Folder(default, Pc.App.Say("folderWatch"), lang, p => chosen = p); w = Window("#32770", S("folderWatch")); Check(w != 0, "폴더 창"); Thread.Sleep(300);
            // 폴더 창은 단추를 눌러야 받는다. 적은 폴더로 먼저 들어가고, 한 번 더 눌러야 고르는 때도 있다.
            for (var i = 0; i < 4 && chosen is null && w != 0; i++) { SendText(Edit(w), SetText, 0, Path.GetFullPath(to)); Until(() => TextOf(Edit(w)) == Path.GetFullPath(to), 1000); Post(GetDlgItem(w, Ok), 0x00F5, 0, 0); Until(() => chosen is not null, 1500); w = Window("#32770", S("folderWatch"), 100); }
            Check(Until(() => chosen is not null, 3000) && chosen!.Equals(Path.GetFullPath(to), StringComparison.OrdinalIgnoreCase), "폴더를 받는다 " + Path.GetFileName(chosen)); w = Window("#32770", S("folderWatch"), 100); if (w != 0) Post(w, Command, Cancel, 0); Gone(null);
            // 한 문장
            d.Tell(default, lang, Pc.App.Say("viewMissing")); w = Window("#32770", Pc.App.Name); Check(w != 0, "알림 창"); Shot(w, $"tell-{lang}"); Post(w, 0x0010, 0, 0); Check(Gone(Pc.App.Name), "닫힌다");
        }
        foreach (var lang in new[] { "ko", "en" }) Asks(lang);
        Menu(); Fronts(); return bad == 0 ? 0 : 1;

        // 탐색기에서 확장자를 숨겨 두었으면 이 칸에도 보이지 않는다.
        static bool Named(nint w, string name) => TextOf(Edit(w)) is var t && (t == name || t == Path.GetFileNameWithoutExtension(name));
        static string Read(string file) { try { return File.ReadAllText(file); } catch (IOException) { return ""; } }
        static nint Edit(nint w) { nint got = 0; Until(() => { got = Deep(w); return got != 0; }, 3000); return got; }
    }
    /// <summary>창을 띄워 주는 다른 프로그램</summary>
    private sealed class Other : IDisposable
    {
        private readonly System.Diagnostics.Process process; public readonly nint Window;
        public Other(string title) { process = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(Environment.ProcessPath!, ["target", title, "100", "100"]) { RedirectStandardInput = true, RedirectStandardOutput = true, UseShellExecute = false, CreateNoWindow = true })!; Window = Read("w"); }
        private nint Read(string kind) { while (process.StandardOutput.ReadLine() is { } l) if (l.Split(' ') is [var k, var w, ..] && k == kind) return nint.Parse(w); return 0; }
        public nint Own(nint to) { process.StandardInput.WriteLine($"own {to}"); return Read("o"); }
        public void Dispose() { process.StandardInput.WriteLine("quit"); if (!process.WaitForExit(3000)) process.Kill(); process.Dispose(); }
    }
    /// <summary>앞에 온 창이 어느 창에 딸렸는지 가린다. 이 바탕 화면에는 입력이 오지 않아 앞의 창이 없으므로, 앞에 왔다고 칠 창을 하나씩 준다.</summary>
    private static void Fronts()
    {
        using var a = new Other("가"); using var b = new Other("나"); using var processes = new Processes(); nint top = 0; var f = new Foreground(processes) { Top = () => (Windows.Win32.Foundation.HWND)top };
        Foreground.Ahead? See(nint w) { top = w; f.Look(); return f.App; }
        nint Root(nint w) => See(w) is { } s && s.Key.Window == w && f.Lock is null ? s.Root.Window : -1;
        Check(a.Window != 0 && Root(a.Window) == a.Window && Root(b.Window) == b.Window, "본 창은 제 창이다"); var tool = a.Own(a.Window); var deep = a.Own(tool); var lone = a.Own(0);
        Check(Root(tool) == a.Window, "딸린 창은 주인의 창으로 친다"); Check(Root(deep) == a.Window, "딸린 창에 딸린 창도 그렇다"); Check(Root(lone) == lone, "주인이 숨어 있으면 제 창이다");
        Check(See(a.Window)?.Root == See(tool)?.Root && See(tool)?.Key != See(a.Window)?.Key, "주인은 같고 창은 다르다");
        // 파일을 고르는 창처럼 다른 프로그램이 앱의 창에 붙여 띄운 것
        var pick = b.Own(a.Window); foreach (var on in new[] { a.Window, tool }) { _ = See(on); Check(See(pick)?.Key.Window == on && f.Lock == "dialog_open", "다른 프로그램이 붙여 띄운 창이 앞에 있으면 앱은 그대로이고 잠근다"); Check(See(on)?.Key.Window == on && f.Lock is null, "돌아오면 풀린다"); }
        _ = See(b.Window); Check(Root(pick) == a.Window, "쓰던 앱의 것이 아니면 앞의 창으로 친다"); Check(f.Trail.Count >= 5 && f.Trail[0].Window == pick, "앞에 있던 창을 차례로 기억한다");
    }

    /// <summary>설치, 업데이트, 제거를 묻는 창과, 그 일을 하는 동안 떠 있는 창</summary>
    private static void Asks(string lang)
    {
        const uint Click = 0x0400 + 102, Tick = 0x0400 + 113; string S(string id) => Pc.App.Say(id).Of(lang).Replace("{from}", "1.0.0").Replace("{to}", "1.1.0");
        using var loop = new Loop("묻기", ApartmentState.STA).Start();
        (bool Yes, bool Ticked)? Ask(string id, string? box, string? shot, Action<nint> press)
        {
            (bool, bool)? got = null; loop.Post(() => { var yes = Pc.Dialogs.Choose(S(id + "Title"), S(id + "What"), S(id + "Do"), S("cancel"), box is null ? null : S(box), out var on); got = (yes, on); });
            var w = Window("#32770", Pc.App.Name); if (w == 0) { Check(false, "묻는 창이 뜨지 않았다 " + id); return null; }
            if (shot is not null) Shot(w, shot); press(w); Check(Until(() => got is not null), "답하면 닫힌다"); return got;
        }
        Check(Ask("install", null, $"install-{lang}", w => Post(w, Click, 100, 0)) == (true, false), $"{lang} 설치"); Check(Ask("install", null, null, w => Post(w, Click, 2, 0)) == (false, false), "취소"); Check(Ask("update", null, $"update-{lang}", w => Post(w, 0x0010, 0, 0)) == (false, false), "닫기 단추도 취소다");
        Check(Ask("again", null, $"again-{lang}", w => Post(w, Click, 100, 0)) == (true, false), "다시 설치"); Check(Ask("older", null, $"older-{lang}", w => Post(w, Click, 100, 0)) == (true, false), "이전 버전 설치");
        Check(Ask("remove", "removeAll", $"remove-{lang}", w => { Post(w, Tick, 1, 0); Post(w, Click, 100, 0); }) == (true, true), "네모 칸을 켜고 제거"); Check(Ask("remove", "removeAll", null, w => Post(w, Click, 100, 0)) == (true, false), "네모 칸은 처음에 비어 있다");

        // 하는 동안에는 닫히지 않는다. 알릴 말이 없으면 저절로 닫히고, 있으면 같은 창에서 알린다.
        void Busy(string doing, (bool, string, string)? said, string shot)
        {
            using var go = new ManualResetEventSlim(); nint given = 0; var done = false; loop.Post(() => { Pc.Dialogs.Busy(S(doing), S("close"), w => { given = (nint)w.Value; go.Wait(); return said; }); done = true; });
            var w = Window("#32770", Pc.App.Name); Check(w != 0 && Until(() => given == w), "하는 일이 그 창을 받는다 " + doing); if (w == 0) return; Shot(w, $"{doing}-{lang}");
            Post(w, 0x0010, 0, 0); Post(w, Click, 2, 0); Post(w, 0x0100, 0x1B, 0); Thread.Sleep(300); Check(!done && IsWindowVisible(w) != 0, "하는 동안에는 닫히지 않는다"); go.Set();
            if (said is not null) { Thread.Sleep(400); Check(!done && IsWindowVisible(w) != 0, "같은 창에서 알린다"); Shot(w, $"{shot}-{lang}"); Post(w, 0x0010, 0, 0); }
            Check(Until(() => done), "닫힌다"); Check(Until(() => Window("#32770", Pc.App.Name, 0) == 0), "창이 남지 않는다");
        }
        Busy("installing", null, ""); Busy("updating", (false, S("installFailed"), S("installFailedWhy")), "failed"); Busy("removing", (true, S("removed"), S("leftBlender") + "\n\n" + S("leftFirewall")), "left"); Busy("removing", (true, S("removed"), ""), "removed");
        string? fell = null; loop.Post(() => { try { Pc.Dialogs.Busy(S("installing"), S("close"), _ => throw new InvalidOperationException("하던 일")); fell = ""; } catch (InvalidOperationException e) { fell = e.Message; } }); Check(Until(() => fell is not null) && fell == "하던 일", "하던 일의 오류는 부른 쪽이 받는다");
    }
    /// <summary>칸의 글을 모두 골라 새 글로 바꾼다. 글자를 통째로 넣기만 하면(WM_SETTEXT) 파일 창은 사용자가 적은 것으로 보지 않는다.</summary>
    private static void Write(nint edit, string text) { _ = Send(edit, 0x00B1, 0, -1); SendText(edit, 0x00C2, 1, text); }
    /// <summary>열려 있는 저장 창에 파일을 적고 저장을 누른다. 채워져 있던 이름을 돌려준다.</summary>
    public static string? Save(string file)
    {
        var w = Window("#32770", null); if (w == 0) return null; nint edit = 0; if (!Until(() => (edit = Deep(w)) != 0)) return null;
        // 창이 뜨고 나서 이름을 채운다. 다 채운 뒤에 바꿔야 덮이지 않는다. 바뀐 채로 있는지 본 뒤에만 누른다.
        var was = ""; Until(() => (was = TextOf(edit)).Length > 0, 2000); Thread.Sleep(500); was = TextOf(edit); Write(edit, file); Thread.Sleep(300); if (TextOf(edit) != file) { Post(w, 0x0111, 2, 0); return null; }
        Post(w, 0x0111, 1, 0); return Until(() => IsWindowVisible(w) == 0) ? was : null;
    }
    /// <summary>파일 창에서 이름을 적는 칸. 몇 겹 안에 있다.</summary>
    private static nint Deep(nint w)
    {
        nint c = 0;
        while ((c = FindWindowEx(w, c, null, null)) != 0)
        {
            var cls = Foreground.ClassOf(new Windows.Win32.Foundation.HWND((void*)c)); if (cls is "Edit" && IsWindowVisible(c) != 0) return c;
            if (cls is "ComboBoxEx32" or "ComboBox" or "DUIViewWndClassName" or "DirectUIHWND" or "FloatNotifySink" && Deep(c) is not 0 and var e) return e;
        }
        return 0;
    }

    /// <summary>알림 영역의 메뉴. 화살표와 Enter로 고른다.</summary>
    private static void Menu()
    {
        using var loop = new Loop("메뉴", ApartmentState.STA).Start(); Pane? pane = null; Tray? tray = null; using var made = new ManualResetEventSlim(); loop.Post(() => { pane = new Pane((_, _, _) => null, "메뉴 시험"); tray = new Tray(pane.Handle); made.Set(); }); made.Wait();
        var items = Tray.Items("ko", paused: false, stopped: false);
        Tray.Command? Choose(string? shot, params int[] keys)
        {
            Tray.Command? got = null; loop.Post(() => got = tray!.Ask(200, 200, items)); var w = Window("#32768", null); if (w == 0) { Check(false, "메뉴가 뜨지 않았다"); return null; }
            if (shot is not null) Shot(w, shot);
            foreach (var k in keys) Post((nint)pane!.Handle.Value, 0x0100, k, 0);
            Check(Until(() => got is not null), "메뉴가 닫힌다"); return got;
        }
        const int Down = 0x28, Up = 0x26, Enter = 0x0D, Esc = 0x1B;
        Check(Choose("menu", Down, Enter) == Tray.Command.Open, "첫째 항목은 창 열기");
        Check(Choose(null, Down, Down, Enter) == Tray.Command.Apps, "앱 관리");
        Check(Choose(null, Down, Down, Down, Enter) == Tray.Command.Log, "활동 기록");
        Check(Choose(null, Down, Down, Down, Down, Enter) == Tray.Command.Settings, "설정");
        Check(Choose(null, Up, Up, Up, Enter) == Tray.Command.Pause, "입력 멈춤");
        Check(Choose(null, Up, Up, Enter) == Tray.Command.Pair, "태블릿 등록");
        Check(Choose(null, Up, Enter) == Tray.Command.Quit, "마지막 항목은 종료");
        Check(Choose(null, Esc) == Tray.Command.None, "메뉴를 닫아도 종료하지 않는다");
        items = Tray.Items("en", paused: true, stopped: false);
        Check(Choose("menu-en", Up, Up, Up, Enter) == Tray.Command.Resume, "입력 재개");
        items = Tray.Items("ko", paused: false, stopped: true);
        Check(Choose(null, Up, Up, Enter) == Tray.Command.None, "비활성 항목은 실행되지 않는다");
    }
}
