using System.Collections.Concurrent;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.Graphics.Dwm;
using Windows.Win32.Graphics.Gdi;
using Windows.Win32.UI.Shell;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>앱 하나. 태블릿에는 Ref와 이름만 간다. 실행 파일의 자리는 이 컴퓨터 밖으로 나가지 않는다.</summary>
/// <param name="Launch">켤 때 쓰는 이름. 앱 폴더의 이름(AUMID)이거나 실행 파일</param>
/// <param name="Listed">시작 메뉴에 있다.</param>
internal sealed record Program(string Ref, string Name, string? Pack, string Launch, bool Listed);

/// <summary>
/// 설치된 앱과 켜져 있는 앱. 셸에 묻는 일은 느릴 수 있어 전용 스레드가 하고, 밖에는 마지막으로 만든 표를 내놓는다.
/// 앞에 있는 앱을 알아보는 일은 이 표만으로 끝난다.
/// </summary>
internal sealed unsafe partial class Programs : IDisposable
{
    /// <param name="Known">프로그램의 정체 → 앱</param>
    /// <param name="Menu">시작 메뉴에 있는 앱과 그 바로 가기가 가리키는 실행 파일</param>
    /// <param name="Places">팩이 있는 앱의 실행 파일이 있는 자리들. 팩 → 자리</param>
    private sealed record Table(IReadOnlyDictionary<string, Program> Known, IReadOnlyList<(string Path, Program Program)> Menu, IReadOnlyDictionary<string, Program> ByRef, IReadOnlySet<string> Running, IReadOnlyDictionary<string, string> Icons, ILookup<string, string> Places)
    {
        public static readonly Table Empty = new(new Dictionary<string, Program>(), [], new Dictionary<string, Program>(), new HashSet<string>(), new Dictionary<string, string>(), Array.Empty<string>().ToLookup(x => x));
    }
    private static readonly string Windows = Environment.GetFolderPath(Environment.SpecialFolder.Windows) + "\\";
    /// <summary>Windows에 딸린 도구 가운데 앱처럼 쓰는 것. 나머지는 켜져 있을 때만 보인다.</summary>
    private static readonly HashSet<string> Tools = new(StringComparer.OrdinalIgnoreCase) { "explorer.exe", "cmd.exe", "powershell.exe", "mstsc.exe", "taskmgr.exe", "notepad.exe", "mspaint.exe" };

    private readonly string salt;
    private readonly HashSet<string> savedRefs = [];
    /// <summary>처음 목록을 만들기 전에만 부른다. 새 팩이 생겨도 이미 선택하거나 차단한 앱의 이름표를 유지한다.</summary>
    internal void Remember(IEnumerable<string> refs) => savedRefs.UnionWith(refs);

    private readonly Action changed;
    private readonly Loop lister = new("앱 목록", ApartmentState.STA, ThreadPriority.BelowNormal), opener = new("앱 열기", ApartmentState.STA, ThreadPriority.AboveNormal);
    private readonly Processes listed = new(), opening = new();
    private volatile Table table = Table.Empty;
    private readonly ConcurrentDictionary<string, string> shapes = [];
    private int waiting;
    private readonly List<FileSystemWatcher> folders = [];
    private long refreshAt, recheckAt;

    /// <param name="salt">앱의 별칭을 만들 때 섞는다. 설치마다 달라서 별칭으로 무엇이 깔려 있는지 맞춰 볼 수 없다.</param>
    /// <param name="changed">표가 바뀌었다. 전용 스레드에서 부른다.</param>
    public Programs(string salt, Action changed) { this.salt = salt; this.changed = changed; lister.Start(); opener.Start(); }
    public void Dispose() { foreach (var f in folders) f.Dispose(); lister.Dispose(); opener.Dispose(); listed.Dispose(); opening.Dispose(); }

    /// <summary>바로 가기가 생기면 셸이 목록을 갱신할 시간을 준다. 이벤트에서 받은 경로는 열지 않는다.</summary>
    internal void WatchMenu(params string[] roots)
    {
        // 이 PC에서 바로 가기를 만든 뒤 AppsFolder에 나타나거나 사라지기까지 약 3초가 걸렸다.
        void Changed(object sender, EventArgs e) => Interlocked.Exchange(ref refreshAt, Environment.TickCount64 + 4000);
        foreach (var root in roots.Distinct(StringComparer.OrdinalIgnoreCase))
        {
            if (string.IsNullOrEmpty(root) || root.StartsWith(@"\\", StringComparison.Ordinal)) continue;
            try
            {
                var f = new FileSystemWatcher(root) { IncludeSubdirectories = true };
                folders.Add(f);
                f.Created += Changed; f.Deleted += Changed; f.Changed += Changed; f.Renamed += Changed; f.Error += Changed;
                f.EnableRaisingEvents = true;
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or System.ComponentModel.Win32Exception) { } // 정기 확인은 계속한다.
        }
    }
    internal bool MenuDue(long now)
    {
        var due = Volatile.Read(ref refreshAt);
        if (due != 0)
        {
            if (now < due || Interlocked.CompareExchange(ref refreshAt, 0, due) != due) return false;
            // 설치가 늦거나 첫 조회에 그림이 없을 수 있다. 마지막 변경 묶음만 한 번 더 확인한다.
            recheckAt = now + 8000;
            return true;
        }
        if (recheckAt == 0 || now < recheckAt) return false;
        recheckAt = 0;
        return true;
    }

    public IReadOnlyList<Seen> List() { var t = table; return [.. t.ByRef.Values.Select(p => new Seen(p.Ref, p.Name, p.Pack ?? shapes.GetValueOrDefault(p.Ref), t.Running.Contains(p.Ref), t.Icons.ContainsKey(p.Ref)))]; }
    /// <summary>창의 모양을 보고야 안 팩(콘솔 창, 크로미움으로 만든 앱). 그 앱이 뒤에 있을 때도 조합과 할 수 없는 동작을 맞게 보인다.</summary>
    public void Learn(string app, string pack) { if (shapes.TryAdd(app, pack)) changed(); }
    /// <summary>팩이 있는 앱의 실행 파일들. 여러 판이 깔려 있거나 시작 메뉴에 없는 자리에서 돌고 있을 수 있다.</summary>
    public IReadOnlyList<string> Places(string pack) => [.. table.Places[pack]];
    /// <summary>base64 PNG, 보통 96×96</summary>
    public string? Icon(string app) => table.Icons.GetValueOrDefault(app);

    /// <summary>프로그램의 앱. 표에 없으면 실행 파일 이름으로 부르고, 제대로 된 이름은 전용 스레드가 알아낸다.</summary>
    public Program Of(Process p)
    {
        var id = IdentityOf(p);
        if (Find(table.Known, table.Menu, id, p) is { } known) return known;
        if (p.Path.Length > 0) Look(catalog: false);
        return Make(id, FileOf(p), Path.GetFileNameWithoutExtension(p.Path) is { Length: > 0 } name ? name : "-", p.Path, false);
    }
    private static Program? Find(IReadOnlyDictionary<string, Program> known, IReadOnlyList<(string Path, Program Program)> menu, string id, Process p)
    {
        if (known.TryGetValue(id, out var x)) return x;
        // 한 패키지의 다른 창(설정 창 따위)은 그 패키지의 앱으로 본다.
        if (p.Package is { } a && a.IndexOf('!') is > 0 and var n) { var family = "app:" + a[..(n + 1)].ToLowerInvariant(); var same = known.Where(k => k.Key.StartsWith(family, StringComparison.Ordinal)).Select(k => k.Value).Distinct().Take(2).ToList(); if (same.Count == 1) return same[0]; }
        // 바로 가기는 켜 주는 프로그램만 가리키고 앱은 그 옆이나 아래 폴더에서 도는 일이 있다. 자리와 이름이 함께 맞아야 같은 앱이다.
        string? title = null;
        foreach (var (path, program) in menu)
            if (Near(path, p.Path) && (Path.GetFileName(path).Equals(Path.GetFileName(p.Path), StringComparison.OrdinalIgnoreCase) || program.Name.Equals(title ??= Title(p.Path), StringComparison.OrdinalIgnoreCase))) return program;
        return null;
    }
    private static readonly string[] Shared = [.. new[] { Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.ProgramFilesX86, Environment.SpecialFolder.LocalApplicationData, Environment.SpecialFolder.ApplicationData, Environment.SpecialFolder.Windows, Environment.SpecialFolder.System }
        .Select(Environment.GetFolderPath).SelectMany(f => new[] { f, Path.Combine(f, "Programs") })];
    /// <summary>한 프로그램의 폴더 안에 함께 있는가. 여러 프로그램이 모인 폴더는 치지 않는다.</summary>
    internal static bool Near(string a, string b)
    {
        string? x = Path.GetDirectoryName(a), y = Path.GetDirectoryName(b);
        if (string.IsNullOrEmpty(x) || string.IsNullOrEmpty(y)) return false;
        if (x.Length > y.Length) (x, y) = (y, x);
        return x.Count(c => c == '\\') >= 2 && !Shared.Contains(x, StringComparer.OrdinalIgnoreCase) && (y + "\\").StartsWith(x + "\\", StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>다시 살핀다. 여러 번 불러도 밀린 것은 한 번에 한다.</summary>
    /// <param name="catalog">시작 메뉴까지 새로 읽는다. 아니면 켜진 앱만 본다.</param>
    public void Look(bool catalog)
    {
        if (catalog) { lister.Post(() => Build(true)); return; }
        if (Interlocked.Exchange(ref waiting, 1) == 0) lister.Post(() => { Volatile.Write(ref waiting, 0); Build(false); });
    }

    // ── 알아보기 ──

    internal static string IdentityOf(Process p) => p.Package is { } a ? "app:" + a.ToLowerInvariant() : "exe:" + Plain(p.Path);
    /// <summary>판 번호가 든 폴더를 지운다. 앱이 스스로 업데이트해도 같은 앱이다.</summary>
    internal static string Plain(string path) => string.Join('\\', path.ToLowerInvariant().Split('\\').Select(s => Versioned().IsMatch(s) ? "*" : s));
    [GeneratedRegex(@"^(app-|v|version-)?\d+(\.\d+)+([-+_].*)?$")] private static partial Regex Versioned();
    [GeneratedRegex(@"uninstall|readme|release notes|manual|website|license|제거|도움말", RegexOptions.IgnoreCase)] private static partial Regex Useless();

    private static string FileOf(Process p) => Path.GetFileName(p.Path);

    /// <summary>팩이 있는 앱은 이름이 별칭이다. 다시 설치하거나 다른 판을 깔아도 배열이 이어진다. 그 밖의 앱은 뜻을 알 수 없는 값을 쓴다.</summary>
    private Program Make(string identity, string file, string name, string launch, bool inMenu)
    {
        var pack = Packs.OfProgram(file)?.Id;
        var key = "windows:" + Proof.Encode(SHA256.HashData(Encoding.UTF8.GetBytes(salt + "\n" + identity)))[..12];
        if (pack is not null && !savedRefs.Contains(key)) key = "windows:" + Path.GetFileNameWithoutExtension(file).ToLowerInvariant();
        return new Program(key, HostWire.Tidy(name, 40) is { Length: > 0 } n ? n : "-", pack, launch, inMenu);
    }

    private readonly Dictionary<string, Program> menu = [];
    private List<(string Path, Program Program)> targets = [];
    private readonly Dictionary<string, string> icons = [];
    private readonly HashSet<string> tried = [];
    /// <summary>켜져 있는 것을 본 적이 있는 자리</summary>
    private readonly HashSet<(string Pack, string Path)> met = [];

    private void Build(bool catalog)
    {
        if (catalog) { menu.Clear(); targets = []; foreach (var (id, path, p) in Menu()) { menu.TryAdd(id, p); if (path.Length > 0) targets.Add((path, p)); } }
        var windows = Shown(listed); foreach (var p in windows) Correct(p);
        var known = new Dictionary<string, Program>(menu); var running = new HashSet<string>(); var paths = new Dictionary<string, string>();
        foreach (var p in windows)
        {
            var id = IdentityOf(p); var x = Find(known, targets, id, p);
            if (x is null)
            {
                x = Make(id, FileOf(p), Title(p.Path), p.Package ?? p.Path, false);
                // 팩이 있는 앱은 다른 자리에 깔린 것도 같은 앱이다. 켤 때는 시작 메뉴의 것을 쓴다.
                x = known.Values.FirstOrDefault(k => k.Ref == x.Ref) ?? x;
            }
            known[id] = x; running.Add(x.Ref); paths[x.Ref] = p.Path; if (x.Pack is { } pack) met.Add((pack, p.Path));
        }
        var byRef = new Dictionary<string, Program>(); foreach (var p in known.Values.OrderBy(p => p.Name, StringComparer.CurrentCultureIgnoreCase).ThenBy(p => p.Ref, StringComparer.Ordinal)) byRef.TryAdd(p.Ref, p);
        var places = targets.Where(t => t.Program.Pack is not null).Select(t => (Pack: t.Program.Pack!, t.Path)).Union(met).ToLookup(t => t.Pack, t => t.Path);
        // 설치 도중 한 번 실패해도 다음 목록 갱신이나 실행 때 다시 읽는다. 지웠다 다시 설치한 앱의 이전 그림은 버린다.
        if (catalog) tried.Clear();
        else tried.ExceptWith(running.Except(table.Running));
        foreach (var key in icons.Keys.Where(k => !byRef.ContainsKey(k)).ToArray()) icons.Remove(key);
        tried.IntersectWith(byRef.Keys);
        void Publish() => Offer(new Table(known, targets, byRef, running, new Dictionary<string, string>(icons), places));
        Publish();
        // 실행 중인 앱의 아이콘을 먼저 태블릿에 보낸다. 다른 앱의 느린 셸 조회가 독을 막지 않는다.
        var missing = byRef.Values.Where(p => !icons.ContainsKey(p.Ref) && !tried.Contains(p.Ref));
        foreach (var group in missing.GroupBy(p => running.Contains(p.Ref)).OrderByDescending(g => g.Key))
        {
            var more = false;
            foreach (var p in group)
            {
                var own = paths.GetValueOrDefault(p.Ref); var file = targets.FirstOrDefault(t => t.Program.Ref == p.Ref).Path ?? own ?? "";
                if (ReadIcon(p.Listed ? @"shell:AppsFolder\" + p.Launch : own ?? p.Launch, file) is not { } png) { tried.Add(p.Ref); continue; }
                icons[p.Ref] = Convert.ToBase64String(png);
                more = true;
            }
            if (more) Publish();
        }
    }
    /// <summary>시작 메뉴가 가리킨 것은 켜 주는 프로그램이고 정작 도는 것이 팩이 있는 앱일 때가 있다. 도는 것을 보고 고쳐 적는다. 그 앱이 따로 있으면 다른 앱이다.</summary>
    private void Correct(Process p)
    {
        if (Packs.OfProgram(FileOf(p)) is null || Find(menu, targets, IdentityOf(p), p) is not { Pack: null } was) return;
        var now = Make(IdentityOf(p), FileOf(p), was.Name, was.Launch, true);
        if (savedRefs.Contains(was.Ref)) now = now with { Ref = was.Ref };
        if (menu.Values.Any(x => x != was && x.Ref == now.Ref)) return;
        foreach (var id in menu.Where(x => x.Value == was).Select(x => x.Key).ToList()) menu[id] = now;
        targets = [.. targets.Select(t => t.Program == was ? (t.Path, now) : t)];
    }
    private void Offer(Table next)
    {
        var t = table;
        if (next.ByRef.Count == t.ByRef.Count && next.ByRef.SequenceEqual(t.ByRef) && next.Running.SetEquals(t.Running) && next.Icons.Count == t.Icons.Count && next.Known.Count == t.Known.Count && next.Places.Sum(p => p.Count()) == t.Places.Sum(p => p.Count())) return;
        table = next; changed();
    }
    /// <summary>실행 파일에 적힌 이름</summary>
    private static string Title(string path)
    {
        try { var v = FileVersionInfo.GetVersionInfo(path); foreach (var s in new[] { v.FileDescription, v.ProductName }) if (!string.IsNullOrWhiteSpace(s)) return s; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { }
        return Path.GetFileNameWithoutExtension(path);
    }

    // ── 시작 메뉴 ──

    private static readonly PROPERTYKEY Target = new() { fmtid = new Guid("B9B4B3FC-2B51-4A42-B5D8-324146AFCF25"), pid = 2 }, Arguments = new() { fmtid = new Guid("436F2667-14E2-4FEB-B30A-146C53B5B674"), pid = 100 };

    private IEnumerable<(string Identity, string Path, Program Program)> Menu()
    {
        var all = new List<(string Identity, string Path, Program Program, bool Arguments, Version Version)>();
        foreach (var (name, id, link, arguments) in Listing())
        {
            if (Useless().IsMatch(name) || id.StartsWith("MicrosoftWindows.Client.", StringComparison.OrdinalIgnoreCase)) continue;
            string identity, file, path = "";
            if (Package().IsMatch(id))
            {
                identity = "app:" + id.ToLowerInvariant();
                path = Real(link.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) ? link : Within(id), "");
                file = Path.GetFileName(path);
                if (Packs.OfProgram(file) is null && Packs.OfStore(id)?.Match.Windows is [var main, ..]) file = main;
            }
            else
            {
                path = id == "Microsoft.Windows.Explorer" ? Windows + "explorer.exe" : Real(link, arguments); file = Path.GetFileName(path);
                if (!file.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) || file.Contains("unins", StringComparison.OrdinalIgnoreCase)) continue;
                if (path.StartsWith(Windows, StringComparison.OrdinalIgnoreCase) && (!Tools.Contains(file) || path.Contains("syswow64", StringComparison.OrdinalIgnoreCase))) continue;
                identity = "exe:" + Plain(path);
            }
            all.Add((identity, path, Make(identity, file, name, id, true), arguments.Length > 0, file.Length > 0 && Packs.OfProgram(file) is not null ? VersionOf(path) : new Version()));
        }
        // 같은 실행 파일이 여러 번 나오면 덧붙인 인자가 없는 것이 그 앱이다. 여러 판이 깔려 있으면 가장 새것을 켠다.
        return all.OrderByDescending(x => x.Version).ThenBy(x => x.Arguments).GroupBy(x => x.Program.Ref).SelectMany(g => { var first = g.First().Program; return g.Select(x => (x.Identity, x.Path, first)).DistinctBy(x => x.Identity); });
    }
    [GeneratedRegex(@"_[a-z0-9]{13}!", RegexOptions.IgnoreCase)] private static partial Regex Package();
    /// <summary>바로 가기가 다른 프로그램을 거쳐 켜는 앱이면 그 앱의 실행 파일</summary>
    private static string Real(string target, string arguments)
    {
        if (target.EndsWith(@"\Update.exe", StringComparison.OrdinalIgnoreCase) && Started().Match(arguments) is { Success: true } m) return Path.Combine(Path.GetDirectoryName(target)!, "app-0.0", m.Groups[1].Value);
        if (target.EndsWith("-launcher.exe", StringComparison.OrdinalIgnoreCase) && target[..^13] + ".exe" is var main && File.Exists(main)) return main;
        return target;
    }
    [GeneratedRegex(@"--processStart[= ]""?([^""\\/ ]+\.exe)""?", RegexOptions.IgnoreCase)] private static partial Regex Started();
    private static Version VersionOf(string path)
    {
        try { var v = FileVersionInfo.GetVersionInfo(path); return new Version(v.FileMajorPart, v.FileMinorPart, v.FileBuildPart, v.FilePrivatePart); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { return new Version(); }
    }

    /// <summary>패키지 앱의 실행 파일. 시작 메뉴는 이름만 알려 주어서 패키지에 든 설명서를 읽는다. 알 수 없으면 빈 문자열</summary>
    internal static string ExeOf(string id)
    {
        var cut = id.IndexOf('!');
        foreach (var folder in Folders(id[..cut]))
            if (Runs(Path.Combine(folder, "AppxManifest.xml"), id[(cut + 1)..]) is { } exe && Path.GetFullPath(exe, folder) is var path && File.Exists(path)) return path;
        return "";
    }
    /// <summary>패키지의 설명서에 적힌, 이 앱이 켜는 파일</summary>
    internal static string? Runs(string manifest, string app)
    {
        try
        {
            using var file = File.OpenRead(manifest); using var x = XmlReader.Create(file);
            while (x.Read())
                if (x is { NodeType: XmlNodeType.Element, LocalName: "Application" } && string.Equals(x.GetAttribute("Id"), app, StringComparison.OrdinalIgnoreCase))
                    return x.GetAttribute("Executable") is { } exe && exe.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) ? exe : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or XmlException) { }
        return null;
    }
    /// <summary>이 사용자에게 깔린 패키지의 폴더</summary>
    private static List<string> Folders(string family)
    {
        var all = new List<string>(); uint n = 0, size = 0;
        fixed (char* f = family)
        {
            if (PInvoke.GetPackagesByPackageFamily(f, &n, null, &size, null) != WIN32_ERROR.ERROR_INSUFFICIENT_BUFFER) return all;
            var names = new PWSTR[n]; var text = new char[size]; var path = new char[1024];
            fixed (PWSTR* name = names) fixed (char* t = text, p = path)
            {
                if (PInvoke.GetPackagesByPackageFamily(f, &n, name, &size, t) != WIN32_ERROR.ERROR_SUCCESS) return all;
                for (var i = 0; i < n; i++) { var m = (uint)path.Length; if (PInvoke.GetPackagePathByFullName(name[i], &m, p) == WIN32_ERROR.ERROR_SUCCESS && m > 1) all.Add(new string(p, 0, (int)m - 1)); }
            }
        }
        return all;
    }

    /// <summary>시작 메뉴에 있는 모든 것(shell:AppsFolder)</summary>
    private static List<(string Name, string Id, string Target, string Arguments)> Entries()
    {
        var all = new List<(string, string, string, string)>();
        try
        {
            var folder = PInvoke.FOLDERID_AppsFolder; var iid = typeof(IShellItem).GUID;
            PInvoke.SHGetKnownFolderItem(&folder, KNOWN_FOLDER_FLAG.KF_FLAG_DONT_VERIFY, default, &iid, out var root).ThrowOnFailure();
            var how = PInvoke.BHID_EnumItems; var want = typeof(IEnumShellItems).GUID; void* p;
            ((IShellItem)root).BindToHandler(null!, &how, &want, out p);
            var items = (IEnumShellItems)Marshal.GetObjectForIUnknown((nint)p); Marshal.Release((nint)p);
            var one = new IShellItem[1];
            while (true)
            {
                uint n = 0; items.Next(1, one, &n);
                if (n == 0) break;
                try
                {
                    var i = (IShellItem2)one[0]; var name = Named(one[0], SIGDN.SIGDN_NORMALDISPLAY); var id = Named(one[0], SIGDN.SIGDN_PARENTRELATIVEPARSING);
                    if (name.Length > 0 && id.Length > 0) all.Add((name, id, Text(i, Target), Text(i, Arguments)));
                }
                catch (COMException) { }                                               // 막 지워진 바로 가기
                finally { Marshal.FinalReleaseComObject(one[0]); }
            }
            Marshal.FinalReleaseComObject(items); Marshal.FinalReleaseComObject(root);
        }
        catch (Exception e) when (e is COMException or InvalidCastException) { }       // 셸이 다시 켜지는 중이다. 켜진 앱만으로 이어 간다.
        return all;
    }
    private static string Named(IShellItem i, SIGDN how) { PWSTR p; i.GetDisplayName(how, &p); return Take(p); }
    private static string Text(IShellItem2 i, PROPERTYKEY key) { try { PWSTR p; i.GetString(&key, &p); return Take(p); } catch (COMException) { return ""; } }
    private static string Take(PWSTR p) { var s = p.ToString(); Marshal.FreeCoTaskMem((nint)p.Value); return s ?? ""; }

    // ── 켜져 있는 앱 ──

    /// <summary>시험에서만 바꾼다. 시작 메뉴에 있는 것, 패키지 앱의 실행 파일, 창이 있는 프로그램</summary>
    internal Func<List<(string Name, string Id, string Target, string Arguments)>> Listing { private get; init; } = Entries;
    internal Func<string, string, byte[]?> ReadIcon { private get; init; } = Icons.Of;
    internal Func<string, string> Within { private get; init; } = ExeOf;
    internal Func<Processes, IReadOnlyList<Process>> Shown { private get; init; } = processes => [.. Open(processes).Select(w => w.Process)];

    /// <summary>사용자가 앱이라고 여기는 창. 앞에 있는 것부터 나온다.</summary>
    private static List<(HWND Window, Process Process)> Open(Processes processes)
    {
        var all = new List<(HWND, Process)>(); var own = PInvoke.GetCurrentProcessId();
        PInvoke.EnumWindows((h, unused) =>
        {
            if (!PInvoke.IsWindowVisible(h) || PInvoke.GetWindowTextLength(h) == 0) return true;
            var style = (WINDOW_EX_STYLE)PInvoke.GetWindowLong(h, WINDOW_LONG_PTR_INDEX.GWL_EXSTYLE);
            if ((style & WINDOW_EX_STYLE.WS_EX_TOOLWINDOW) != 0 || !PInvoke.GetWindow(h, GET_WINDOW_CMD.GW_OWNER).IsNull && (style & WINDOW_EX_STYLE.WS_EX_APPWINDOW) == 0) return true;
            uint cloaked = 0; if (PInvoke.DwmGetWindowAttribute(h, DWMWINDOWATTRIBUTE.DWMWA_CLOAKED, &cloaked, 4).Succeeded && cloaked != 0 && cloaked != 2) return true;
            uint pid; _ = PInvoke.GetWindowThreadProcessId(h, &pid);
            var cls = Foreground.ClassOf(h);
            if (cls is "Progman" or "WorkerW") return true;                            // 바탕 화면
            if (cls == "ApplicationFrameWindow") { var core = PInvoke.FindWindowEx(h, default, "Windows.UI.Core.CoreWindow", null); if (core.IsNull) return true; _ = PInvoke.GetWindowThreadProcessId(core, &pid); }
            if (pid != own && processes.Of(pid) is { Path.Length: > 0 } p && !Foreground.PassingPrograms.Contains(Path.GetFileName(p.Path))) all.Add((h, p));
            return true;
        }, default);
        return all;
    }

    // ── 열기 ──

    /// <summary>부탁받은 때부터 이만큼(ms) 안에 답한다. 태블릿은 3초가 지나면 되었는지 모르는 일로 친다.</summary>
    private const int Patience = 2000;
    /// <summary>시험에서만 바꾼다.</summary>
    internal Func<string, bool> Launch { private get; init; } = Shell.Run;
    /// <summary>
    /// 전용 스레드에서 일하고 제때 한 번만 답한다. done은 아무 스레드에서나 부른다. work는 준 때(<see cref="Environment.TickCount64"/>)까지 끝낸다.
    /// Windows가 앱을 켜면서 그보다 오래 붙들고 있으면 켜는 중이라고 먼저 답한다. 앞의 일에 막혀 시작도 못 했으면 하지 않는다. 뒤늦게 열면 그사이에 쓰던 창을 가린다.
    /// </summary>
    private void Soon(Action<Done> done, Func<long, Done> work)
    {
        const int Waiting = 0, Doing = 1, Said = 2; var at = Waiting; var until = Environment.TickCount64 + Patience;
        void Say(int from, Done d) { if (Interlocked.CompareExchange(ref at, Said, from) == from) done(d); }
        var limit = new Timer(_ => { Say(Waiting, new Done("cancelled", "expired")); Say(Doing, new Done("sent")); }, null, Patience + 200, Timeout.Infinite);
        opener.Post(() =>
        {
            if (Interlocked.CompareExchange(ref at, Doing, Waiting) != Waiting) return;
            var r = new Done("failed", "app_refused"); try { r = work(until); } finally { limit.Dispose(); Say(Doing, r); }
        });
    }

    /// <summary>켜져 있으면 앞으로 가져오고 아니면 켠다. 앞에 나온 것을 보고 끝났다고 한다.</summary>
    public void Open(string app, Action<Done> done) => Soon(done, until => Bring(app, until, launch: true));
    public void Focus(string app, Action<Done> done) => Soon(done, until => Bring(app, until, launch: false));
    private Done Bring(string app, long until, bool launch)
    {
        if (!table.ByRef.TryGetValue(app, out var p)) return new Done("failed", "app_refused");
        bool Mine(Process x) => Find(table.Known, table.Menu, IdentityOf(x), x)?.Ref == app;
        var windows = Open(opening).Where(w => Mine(w.Process)).Select(w => w.Window).ToList();
        if (windows.Count > 0) Activate(windows.FirstOrDefault(w => !PInvoke.IsIconic(w), windows[0]));
        else if (!launch) return new Done("cancelled", "app_closed");
        else if (!Launch(p.Listed ? @"shell:AppsFolder\" + p.Launch : p.Launch)) return new Done("failed", "app_refused");
        for (; Environment.TickCount64 < until; Thread.Sleep(15))
        {
            uint pid; var front = PInvoke.GetForegroundWindow(); _ = PInvoke.GetWindowThreadProcessId(front, &pid);
            if (Foreground.ClassOf(front) == "ApplicationFrameWindow" && PInvoke.FindWindowEx(front, default, "Windows.UI.Core.CoreWindow", null) is { IsNull: false } core) _ = PInvoke.GetWindowThreadProcessId(core, &pid);
            if (opening.Of(pid) is { } x && Mine(x)) return new Done("done");
        }
        return launch ? new Done("sent") : new Done("failed", "app_refused");
    }
    /// <summary>바로 앞에 쓰던 창으로 돌아간다. trail은 앞에 있던 창들(새것부터)이고, 그 가운데 남은 창이 없으면 지금 창 바로 뒤에 있는 창이다.</summary>
    public void Back(IReadOnlyList<Foreground.Key> trail, Action<Done> done) => Soon(done, until => Return(trail, until));
    private Done Return(IReadOnlyList<Foreground.Key> trail, long until)
    {
        // 앞의 앱이 띄운 대화상자가 앞에 있어도 그 앱에 있는 것이다.
        var now = PInvoke.GetAncestor(PInvoke.GetForegroundWindow(), GET_ANCESTOR_FLAGS.GA_ROOTOWNER);
        var windows = Open(opening).Select(w => w.Window).Where(w => w != now).ToList();
        uint Owner(HWND h) { uint pid; _ = PInvoke.GetWindowThreadProcessId(h, &pid); return pid; }
        var to = trail.Select(k => windows.FirstOrDefault(w => (nint)w.Value == k.Window && Owner(w) == k.Process)).Append(windows.FirstOrDefault(w => !PInvoke.IsIconic(w))).FirstOrDefault(w => !w.IsNull);
        if (to.IsNull) return new Done("cancelled", "no_window");
        Activate(to);
        for (; Environment.TickCount64 < until; Thread.Sleep(5))
            if (PInvoke.GetAncestor(PInvoke.GetForegroundWindow(), GET_ANCESTOR_FLAGS.GA_ROOTOWNER) == to) return new Done("done");
        return new Done("failed", "app_refused");
    }
    private static void Activate(HWND h)
    {
        if (PInvoke.IsIconic(h)) PInvoke.ShowWindowAsync(h, SHOW_WINDOW_CMD.SW_RESTORE);
        var top = PInvoke.GetLastActivePopup(h); Typist.Nudge();                      // 대화상자가 떠 있으면 그것이 앞에 와야 한다.
        PInvoke.SetForegroundWindow(top.IsNull || !PInvoke.IsWindowVisible(top) ? h : top);
    }

    /// <summary>앱이 아닌 것 열기(폴더, 설정, 화면 잘라내기). 꺼진 NAS의 폴더라면 Windows가 수십 초를 붙들고 있기도 한다.</summary>
    public void Run(string what, Action<Done> done) => Soon(done, _ => Launch(what) ? new Done("done") : new Done("failed", "app_refused"));
}

internal static unsafe class Shell
{
    /// <summary>탐색기에서 두 번 누른 것과 같다. 오류 창을 띄우지 않는다. 셸을 쓰는 스레드에서 부른다.</summary>
    public static bool Run(string what)
    {
        Typist.Nudge();
        fixed (char* f = what)
        {
            var i = new SHELLEXECUTEINFOW { cbSize = (uint)sizeof(SHELLEXECUTEINFOW), fMask = PInvoke.SEE_MASK_FLAG_NO_UI | PInvoke.SEE_MASK_NOASYNC, lpFile = f, nShow = (int)SHOW_WINDOW_CMD.SW_SHOWNORMAL };
            return PInvoke.ShellExecuteEx(ref i);
        }
    }
}
