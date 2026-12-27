using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Security.Cryptography;
using Microsoft.Win32;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.Shell;
using Child = System.Diagnostics.Process;

namespace Deck.Pc;

/// <summary>
/// 프로그램이 사는 곳. 내려받은 파일 하나가 설치 파일이자 프로그램이다. 설치는 사용자 폴더에 자기를 복사하고 시작 메뉴와 ‘설치된 앱’에 올리는 일이다.
/// 관리자 권한은 쓰지 않는다. 방화벽 규칙만 따로 승인을 받아 만들고 지운다.
/// </summary>
/// <param name="folder">실행 파일을 두는 곳</param>
/// <param name="menu">시작 메뉴의 바로 가기를 두는 곳</param>
/// <param name="root">사용자의 레지스트리에서 Windows의 설정이 있는 자리</param>
internal sealed class Home(string folder, string menu, string root)
{
    public static readonly Home Mine = new(
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", App.Id), Environment.GetFolderPath(Environment.SpecialFolder.Programs), @"Software\Microsoft\Windows\CurrentVersion");
#pragma warning disable IL3000 // 한 파일로 묶인 배포본인지 알아보려고 비어 있는 값을 일부러 읽는다.
    /// <summary>한 파일로 묶인 배포본이다. 개발하며 만든 것은 설치하지 않고 그 자리에서 돈다.</summary>
    public static bool Packed { get; } = typeof(Home).Assembly.Location.Length == 0;
#pragma warning restore IL3000

    private string Entry => $@"{root}\Uninstall\{App.Id}";
    public string Exe => Path.Combine(folder, App.Exe);
    public Startup Startup => new(root, Exe);
    /// <summary>지금 돌고 있는 것이 설치된 그 파일이다.</summary>
    public bool Here => string.Equals(Environment.ProcessPath, Exe, StringComparison.OrdinalIgnoreCase);
    /// <summary>설치된 판. 없으면 null</summary>
    public string? Version { get { using var k = Registry.CurrentUser.OpenSubKey(Entry); return File.Exists(Exe) ? k?.GetValue("DisplayVersion") as string : null; } }
    /// <summary>이 파일이 설치된 것과 같다.</summary>
    public bool Same(string file)
    {
        if (Version != App.Version) return false;
        using var here = File.OpenRead(Exe);
        using var next = File.OpenRead(file);
        return here.Length == next.Length && SHA256.HashData(here).AsSpan().SequenceEqual(SHA256.HashData(next));
    }

    // ── 넣기 ──

    /// <summary>파일을 이 자리에 놓는다. 켜져 있던 프로그램은 끝나 있어야 하지만, 아직 붙들고 있어도 바꿀 수 있다.</summary>
    public void Install(string from)
    {
        var fresh = Version is null; Directory.CreateDirectory(folder); Sweep();
        // 내용만 옮긴다. 인터넷에서 받았다는 표시까지 옮기면 켤 때마다 Windows가 다시 묻는다. 사용자는 이미 이 파일을 켜도 된다고 했다.
        var next = Exe + ".new"; using (var a = File.OpenRead(from)) using (var b = File.Create(next)) { a.CopyTo(b); b.Flush(true); }
        // 켜져 있는 파일은 덮어쓸 수 없지만 이름은 바꿀 수 있다.
        string? old = null; if (File.Exists(Exe)) File.Move(Exe, old = $"{Exe}.{Chance.Text(6)}.old");
        try { File.Move(next, Exe); } catch when (old is not null) { File.Move(old, Exe); throw; }
        Sweep();

        // 이름이 같은 다른 프로그램의 바로 가기가 있으면 그대로 두고 번호를 붙인다.
        using var k = Registry.CurrentUser.CreateSubKey(Entry); var link = Enumerable.Range(1, 99).Select(n => Path.Combine(menu, App.Name + (n == 1 ? "" : $" {n}") + ".lnk")).First(f => !File.Exists(f) || Ours(f));
        if (k.GetValue("Shortcut") is string before && !before.Equals(link, StringComparison.OrdinalIgnoreCase) && Ours(before)) Try(() => File.Delete(before));      // 제품의 이름이 바뀌었다.
        Shortcut(link);
        foreach (var (name, value) in new (string, object)[]
        {
            ("DisplayName", App.Name), ("DisplayVersion", App.Version), ("DisplayIcon", Exe), ("InstallLocation", folder), ("InstallDate", DateTime.Now.ToString("yyyyMMdd")), ("Shortcut", link),
            ("UninstallString", $"\"{Exe}\" --uninstall"), ("QuietUninstallString", $"\"{Exe}\" --uninstall --quiet"), ("EstimatedSize", (int)(new FileInfo(Exe).Length / 1024)), ("NoModify", 1), ("NoRepair", 1),
        }) k.SetValue(name, value);
        // 처음 설치할 때만 켠다. 나중에 사용자가 껐으면 업데이트해도 꺼진 채로 둔다.
        if (fresh) Startup.On = true;
    }
    /// <summary>예전 파일을 지운다. 아직 돌고 있으면 다음에 지운다.</summary>
    public void Sweep()
    {
        if (!Directory.Exists(folder)) return;
        // 설치 중에 만든 파일만 거둔다. Deck.exe.config처럼 사용자가 둔 파일도 있다.
        var prefix = App.Exe + ".";
        foreach (var file in Directory.EnumerateFiles(folder))
        {
            var name = Path.GetFileName(file);
            if (!name.StartsWith(prefix, StringComparison.OrdinalIgnoreCase)) continue;
            var suffix = name[prefix.Length..];
            if (suffix == "new" || suffix.Length == 10 && suffix.EndsWith(".old", StringComparison.Ordinal) &&
                suffix[..6].All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '_')) Try(() => File.Delete(file));
        }
    }
    private void Shortcut(string link)
    {
        Directory.CreateDirectory(menu); var l = (IShellLinkW)new ShellLink();
        try
        {
            l.SetPath(Exe); l.SetWorkingDirectory(folder); l.SetDescription(App.Name);
            var props = (IProps)l; var id = Prop.Of(App.Id);
            try { Marshal.ThrowExceptionForHR(props.SetValue(Props.App, id)); Marshal.ThrowExceptionForHR(props.Commit()); } finally { id.Clear(); }
            ((IPersistFile)l).Save(link, true);
        }
        finally { Marshal.ReleaseComObject(l); }
    }
    /// <summary>이 프로그램이 만든 바로 가기인가. 읽을 수 없으면 아니다.</summary>
    private static bool Ours(string link) { try { return Read(link).App == App.Id; } catch (Exception e) when (e is COMException or IOException or UnauthorizedAccessException or ArgumentException) { return false; } }
    /// <summary>바로 가기가 가리키는 파일과 프로그램 이름</summary>
    internal static unsafe (string Path, string? App) Read(string link)
    {
        var l = (IShellLinkW)new ShellLink();
        try { ((IPersistFile)l).Load(link, 0); var path = stackalloc char[1024]; l.GetPath(path, 1024, null, 0); return (new string(path), ((IProps)l).Text(Props.App)); } finally { Marshal.ReleaseComObject(l); }
    }

    // ── 지우기 ──

    /// <summary>Windows에 등록한 것을 지운다.</summary>
    public void Unlist()
    {
        using (var k = Registry.CurrentUser.OpenSubKey(Entry)) if (k?.GetValue("Shortcut") is string link && Ours(link)) Try(() => File.Delete(link));
        Startup.On = false; Registry.CurrentUser.DeleteSubKeyTree(Entry, false);
    }
    /// <summary>프로그램을 지운다. 지금 도는 파일은 자기를 지울 수 없어, 끝난 뒤에 지울 것을 맡겨 둔다. 40초 안에 끝나야 한다. 이 프로그램이 만들지 않은 파일은 남긴다.</summary>
    public void Erase()
    {
        if (!Directory.Exists(folder)) return;
        Sweep();
        var start = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "cmd.exe")) { CreateNoWindow = true, UseShellExecute = false, WorkingDirectory = Environment.SystemDirectory };
        start.Environment["DECK_GONE"] = folder;                                         // 느낌표로 부르면 폴더 이름에 어떤 글자가 있어도 명령으로 읽히지 않는다.
        start.Arguments = $"/d /v:on /c for /l %i in (1,1,40) do @(del /f /q \"!DECK_GONE!\\{App.Exe}\" 2>nul & rd \"!DECK_GONE!\" 2>nul & if exist \"!DECK_GONE!\\{App.Exe}\" (ping -n 2 127.0.0.1 >nul) else exit)";
        Child.Start(start)?.Dispose();
    }
    /// <summary>설정, 등록한 태블릿, 이 컴퓨터의 신원까지 지운다. all이 거짓이면 화면이 쓰던 임시 자료만 지운다.</summary>
    public static void Forget(string data, string key, bool all)
    {
        // 화면을 그리던 프로세스가 조금 늦게 파일을 놓는다.
        for (var i = 0; i < 20; i++, Thread.Sleep(250))
        {
            var at = all ? data : Path.Combine(data, "view");
            if (!Directory.Exists(at) || Try(() => Directory.Delete(at, true))) break;
        }
        if (all) Identity.Forget(key);
    }
    private static bool Try(Action work) { try { work(); return true; } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; } }

    // ── 켜져 있는 프로그램 ──

    /// <summary>프로그램이 켜져 있는 동안 쥐고 있는 것의 이름</summary>
    public static readonly string Running = @"Local\" + App.Id;
    /// <summary>켜져 있는 프로그램을 끝낸다. 태블릿에 알리고 저장을 마칠 때까지 기다린다.</summary>
    public static unsafe void Leave()
    {
        for (var i = 0; i < 3; i++)
        {
            var h = PInvoke.FindWindow("DeckPane", Center.Title);
            // 켜지는 중이면 부탁을 받을 창이 아직 없다.
            for (var t = Stopwatch.StartNew(); h.IsNull && t.ElapsedMilliseconds < 8000 && Mutex.TryOpenExisting(Running, out var up); h = PInvoke.FindWindow("DeckPane", Center.Title)) { up.Dispose(); Thread.Sleep(50); }
            if (h.IsNull) return;
            uint id; if (PInvoke.GetWindowThreadProcessId(h, &id) == 0) return;
            try { using var p = Child.GetProcessById((int)id); PInvoke.PostMessage(h, Center.Leave, 0, 0); if (!p.WaitForExit(10_000)) { p.Kill(); p.WaitForExit(3000); } }
            catch (Exception e) when (e is ArgumentException or InvalidOperationException or System.ComponentModel.Win32Exception) { }
        }
    }
    /// <summary>설치된 것을 켠다. 앞에 뜰 수 있게 해 준다.</summary>
    private Child Start(params string[] args) { var p = Child.Start(new ProcessStartInfo(Exe, args) { UseShellExecute = false, WorkingDirectory = folder })!; PInvoke.AllowSetForegroundWindow((uint)p.Id); return p; }

    // ── 묻고 하기 ──

    /// <summary>설치와 제거는 한 번에 하나만 한다. 파일을 두 번 눌러 둘이 켜졌으면 뒤의 것은 먼저 뜬 창을 앞으로 가져오고 끝난다. 묻지 않는 실행은 앞의 일이 끝나기를 기다린다.</summary>
    private static int Alone(bool ask, Func<int> work)
    {
        using var turn = new Mutex(false, Running + ".Setup"); bool mine;
        try { mine = turn.WaitOne(ask ? 0 : 60_000); } catch (AbandonedMutexException) { mine = true; }
        if (!mine) { if (!ask) return 1; if (PInvoke.FindWindow("#32770", App.Name) is { IsNull: false } w) PInvoke.SetForegroundWindow(w); return 0; }
        try { return work(); } finally { turn.ReleaseMutex(); }
    }
    /// <summary>설치된 판(was)과 이 파일의 판(now)에 맞는 말. native-text.json에 있는 이름이다.</summary>
    internal static (string Title, string What, string Do, string Doing) Words(string? was, string now) =>
        was is null ? ("installTitle", "installWhat", "installDo", "installing")
        : was == now ? ("againTitle", "againWhat", "againDo", "installing")
        : System.Version.TryParse(was, out var a) && System.Version.TryParse(now, out var b) && b < a ? ("olderTitle", "olderWhat", "olderDo", "installing")
        : ("updateTitle", "updateWhat", "updateDo", "updating");

    /// <summary>내려받은 파일을 켰다. 설치하거나 업데이트할지 묻고 설치된 것을 켠다.</summary>
    /// <param name="ask">거짓이면 묻지 않고, 창도 열지 않는다.</param>
    public int Offer(string file, bool ask, string lang) => Alone(ask, () =>
    {
        string S(string id) => App.Say(id).Of(lang); var was = Version;
        if (was is not null && Same(file)) { Start(ask ? [] : ["--background"]).Dispose(); return 0; }
        var (title, what, go, doing) = Words(was, App.Version); Exception? fell = null;
        if (!ask) fell = Put(file, false);
        else
        {
            if (!Dialogs.Choose(S(title), S(what).Replace("{from}", was).Replace("{to}", App.Version), S(go), S("cancel"))) return 0;
            Dialogs.Busy(S(doing), S("close"), _ => (fell = Put(file, true)) is null ? null : (false, S("installFailed"), S("installFailedWhy")));
        }
        if (fell is not null) Console.Error.WriteLine(fell);
        return fell is null ? 0 : 1;
    });
    /// <summary>켜져 있는 것을 끝내고, 파일을 바꾸고, 켠다. 하지 못했으면 까닭을 돌려준다. 그때도 쓰던 것이 있으면 다시 켜 둔다.</summary>
    /// <param name="open">창까지 연다. 처음 켤 때는 몇 초 걸리므로 창이 뜰 때까지 기다린다.</param>
    private Exception? Put(string file, bool open)
    {
        static bool Known(Exception e) => e is IOException or UnauthorizedAccessException or COMException or System.Security.SecurityException or System.ComponentModel.Win32Exception;
        try
        {
            Leave(); Install(file); using var p = Start(open ? [] : ["--background"]);
            for (var t = Stopwatch.StartNew(); open && t.ElapsedMilliseconds < 20_000 && !p.HasExited && PInvoke.FindWindow("DeckPane", App.Name).IsNull;) Thread.Sleep(30);
            return null;
        }
        catch (Exception e) when (Known(e)) { try { if (File.Exists(Exe)) Start("--background").Dispose(); } catch (Exception x) when (Known(x)) { } return e; }
    }
    /// <summary>‘설치된 앱’에서 제거를 눌렀다.</summary>
    /// <param name="data">설정을 두는 곳</param>
    public int Remove(string data, bool ask, string lang) => Alone(ask, () =>
    {
        string S(string id) => App.Say(id).Of(lang); var all = false; List<string> left = [];
        if (ask && !Dialogs.Choose(S("removeTitle"), S("removeWhat"), S("removeDo"), S("cancel"), S("removeAll"), out all)) return 0;
        if (ask) Dialogs.Busy(S("removing"), S("close"), w => { Clear(w); return (true, S("removed"), string.Join("\n\n", left)); }); else { Clear(default); foreach (var l in left) Console.Error.WriteLine(l); }
        Erase(); return left.Count == 0 ? 0 : 2;                                         // 사용자가 창을 닫기 전에는 이 파일이 돌고 있어 지워지지 않는다.

        void Clear(HWND owner)
        {
            Leave();
            // 이 프로그램이 다른 곳에 만들어 둔 것부터 거둔다. 거두지 못한 것은 어디서 지울 수 있는지 말한다.
            using var programs = new Programs("", () => { }); programs.Look(catalog: true); for (var t = Stopwatch.StartNew(); programs.List().Count == 0 && t.ElapsedMilliseconds < 8000;) Thread.Sleep(50);
            using (var addon = new BlenderAddon(Path.GetTempPath(), () => programs.Places("blender"), () => { })) if (!addon.Clear()) left.Add(S("leftBlender"));
            if (Firewall.Knows(Exe)) { _ = ask ? Firewall.Forget(owner, Exe) : Firewall.Change(false, Exe, App.Ports) == 0; if (Firewall.Knows(Exe)) left.Add(S("leftFirewall")); }
            Unlist(); Forget(data, App.Id, all);
        }
    });
}
