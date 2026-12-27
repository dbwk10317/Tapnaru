using System.Diagnostics;
using System.IO.Compression;
using System.Text;
using System.Text.RegularExpressions;
using Child = System.Diagnostics.Process;

namespace Deck.Pc;

/// <summary>
/// Blender에 애드온을 넣고 지운다. Blender의 명령줄이 하므로 사용자의 다른 설정은 그대로다.
/// 켜져 있는 Blender는 끝날 때 자기가 아는 설정을 덮어써서 방금 켠 애드온을 다시 끌 수 있다. 모두 닫힐 때까지 기다렸다가 한다.
/// </summary>
internal sealed partial class BlenderAddon : IDisposable
{
    private const string Id = "deck_link", Manifest = "blender_manifest.toml";
    private const int Patience = 60_000;
    /// <summary>켜진 지 이만큼 지나도 애드온이 이어 오지 않으면 꺼 둔 것으로 본다.</summary>
    private const int Settling = 15_000;
    private static readonly Version Oldest = new(4, 2);
    /// <summary>이 프로그램에 든 애드온. 파일 이름 → 내용</summary>
    private static readonly IReadOnlyDictionary<string, byte[]> Files = typeof(BlenderAddon).Assembly.GetManifestResourceNames().Where(n => n.StartsWith("blender/", StringComparison.Ordinal))
        .ToDictionary(n => n[8..], App.Read);
    public static readonly string Newest = VersionIn(Encoding.UTF8.GetString(Files[Manifest])) ?? "0";

    /// <summary>깔린 Blender 하나</summary>
    /// <param name="Has">들어 있는 애드온의 판</param>
    /// <param name="Used">한 번이라도 켰다. 설정 폴더가 있다.</param>
    private sealed record Place(string Exe, Version Version, string Home, string? Has, bool Used);

    private readonly string folder;
    private readonly Func<IReadOnlyList<string>> places;
    private readonly Action changed;
    private readonly Loop worker = new Loop("Blender 애드온", ApartmentState.MTA, ThreadPriority.BelowNormal).Start();
    private readonly CancellationTokenSource stop = new();
    private volatile IReadOnlyList<Place> found = [];
    private volatile bool old, open;
    /// <summary>하기로 한 일. true는 넣기, false는 지우기</summary>
    private volatile object? wish;
    private volatile string? note;
    private int looking;
    /// <summary>Blender가 닫히기를 기다리고 있다. 일하는 스레드에서만 쓴다.</summary>
    private bool waiting;

    /// <param name="changed">상태가 달라졌다. 다른 스레드에서 부른다.</param>
    public BlenderAddon(string folder, Func<IReadOnlyList<string>> places, Action changed) { this.folder = folder; this.places = places; this.changed = changed; }
    public void Dispose() { stop.Cancel(); worker.Dispose(); }

    /// <param name="addon">이어져 있는 애드온의 판. 없으면 null</param>
    /// <param name="app">이어져 있는 Blender의 판</param>
    /// <param name="waited">켜져 있는 Blender가 이어 올 만큼 기다렸다.</param>
    public LinkCard Card(string? addon, string? app, bool waited)
    {
        var all = found; var newest = all.MaxBy(p => p.Version);
        // 한 번도 켜지 않은 Blender에는 넣지 않는다(Put). 되지 않을 단추를 보이지 않고, 먼저 할 일을 말한다.
        if (addon is null && newest is not null && !all.Any(p => p.Used)) return new LinkCard("", "", "not_installed", null, app ?? newest.Version.ToString(), App.Say("blenderFirst"), null);
        var has = addon ?? all.Select(p => p.Has).OfType<string>().Min(Order);
        // Blender는 판마다 설정이 따로다. 새 판을 깔면 애드온도 다시 넣어야 한다. 이어져 있는 동안에는 말하지 않는다.
        var lacking = addon is null && all.Any(p => p is { Used: true, Has: null });
        var state = note == "blenderFailed" ? "failed"
            : addon is not null ? Older(addon) ? "outdated" : "connected"
            : newest is null ? "not_found" : has is null ? "not_installed" : Older(has) || lacking ? "outdated" : "installed";
        var steps = note ?? (newest is null && addon is null ? old ? "blenderOld" : null : state == "outdated" && lacking ? "blenderMore" : state == "installed" && open && waited ? "blenderOff" : null);
        var act = note switch
        {
            "blenderClose" or "blenderCloseRemove" => "cancel",
            "blenderInstalling" or "blenderRemoving" => null,
            _ => state switch { "not_installed" or "failed" => "install", "outdated" => "update", "installed" or "connected" => "remove", _ => null },
        };
        return new LinkCard("", "", state, has, app ?? newest?.Version.ToString(), steps is null ? null : App.Say(steps), act);
    }
    private static bool Older(string has) => Version.TryParse(has, out var v) && v < Version.Parse(Newest);
    private static readonly Comparer<string> Order = Comparer<string>.Create((a, b) => Comparer<Version>.Default.Compare(Version.TryParse(a, out var x) ? x : new(), Version.TryParse(b, out var y) ? y : new()));

    // ── 살피기 ──

    public void Look() { if (Interlocked.Exchange(ref looking, 1) == 0) worker.Post(() => { Volatile.Write(ref looking, 0); See(); }); }
    private void See()
    {
        var next = new Dictionary<string, Place>(StringComparer.OrdinalIgnoreCase); var tooOld = false;
        foreach (var exe in places())
        {
            if (!File.Exists(exe) || VersionOf(exe) is not { } v) continue;
            if (v < Oldest) { tooOld = true; continue; }
            // 설정 폴더가 같은 Blender끼리는 애드온도 함께 쓴다.
            var home = HomeOf(exe, v); if (!next.TryGetValue(home, out var p) || p.Version < v) next[home] = new Place(exe, v, home, Has(home), Directory.Exists(home));
        }
        var list = next.Values.OrderBy(p => p.Home, StringComparer.OrdinalIgnoreCase).ToList(); var running = Running(Settling);
        if (!running && Running()) After(Settling, Look);
        if (list.SequenceEqual(found) && tooOld == old && running == open) return;
        (found, old, open) = (list, tooOld, running); changed();
    }
    private static Version? VersionOf(string exe)
    {
        try { var i = FileVersionInfo.GetVersionInfo(exe); return i.FileMajorPart > 0 ? new Version(i.FileMajorPart, i.FileMinorPart, i.FileBuildPart) : null; } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }
    /// <summary>이 Blender가 사용자의 설정을 두는 곳</summary>
    private static string HomeOf(string exe, Version v)
    {
        if (Environment.GetEnvironmentVariable("BLENDER_USER_RESOURCES") is { Length: > 0 } own) return own;
        var beside = Path.Combine(Path.GetDirectoryName(exe)!, "portable");
        return Directory.Exists(beside) ? beside : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Blender Foundation", "Blender", $"{v.Major}.{v.Minor}");
    }
    private static string? Has(string home)
    {
        try { return VersionIn(File.ReadAllText(Path.Combine(home, "extensions", "user_default", Id, Manifest))); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }
    private static string? VersionIn(string manifest) => VersionLine().Match(manifest) is { Success: true } m ? m.Groups[1].Value : null;
    [GeneratedRegex("^version\\s*=\\s*\"([0-9.]+)\"", RegexOptions.Multiline)] private static partial Regex VersionLine();
    private static readonly int Session = Child.GetCurrentProcess().SessionId;
    /// <summary>이 사용자가 Blender를 켜 두었다. 다른 사용자의 것은 설정이 따로라 상관없다.</summary>
    /// <param name="age">켜진 지 이만큼(ms) 지난 것만 센다.</param>
    private static bool Running(int age = 0)
    {
        var any = false;
        foreach (var p in Child.GetProcessesByName("blender")) using (p) try { any |= p.SessionId == Session && (age == 0 || (DateTime.Now - p.StartTime).TotalMilliseconds >= age); } catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException) { }
        return any;
    }
    private void After(int ms, Action work) => _ = Task.Delay(ms, stop.Token).ContinueWith(_ => work(), stop.Token, TaskContinuationOptions.OnlyOnRanToCompletion, TaskScheduler.Default);

    // ── 넣고 지우기 ──

    /// <summary>넣거나(install, update) 지운다(remove). Blender가 닫히기를 기다리던 것은 그만둘 수 있다(cancel).</summary>
    public void Do(string action) { wish = action switch { "install" or "update" => true, "remove" => false, _ => null }; worker.Post(Work); }
    private void Work()
    {
        if (stop.IsCancellationRequested) return;
        if (wish is not bool on) { if (note is "blenderClose" or "blenderCloseRemove") Say(null); return; }
        if (Running())
        {
            Say(on ? "blenderClose" : "blenderCloseRemove");
            if (!waiting) { waiting = true; After(1500, () => worker.Post(() => { waiting = false; Work(); })); }
            return;
        }
        Say(on ? "blenderInstalling" : "blenderRemoving"); See();
        // 넣을 Blender가 그사이 없어졌거나 켜진 적이 없으면 실패가 아니다. 카드가 지금의 모습을 말한다.
        var good = on ? !found.Any(p => p.Used) || Put() : found.Count > 0 && found.Where(p => p.Has is not null).ToList().All(p => Do(p, "remove", Id) && Has(p.Home) is null);
        See();
        // 하는 동안 마음을 바꿨으면 그 일을 이어서 한다.
        if (wish is bool next && next != on) { Work(); return; }
        wish = null; Say(good ? null : on ? "blenderFailed" : "blenderFailedRemove");
    }
    /// <summary>프로그램을 제거할 때 넣어 둔 애드온을 지운다. 그 자리에서 하고 돌아온다. Blender가 켜져 있으면 지우지 못한다.</summary>
    public bool Clear() { See(); return found.All(p => p.Has is null) || !Running() && found.Where(p => p.Has is not null).ToList().All(p => Do(p, "remove", Id) && Has(p.Home) is null); }
    private void Say(string? id) { if (note == id) return; note = id; changed(); }

    private bool Put()
    {
        var zip = Path.Combine(folder, Id + ".zip");
        try
        {
            using (var z = new ZipArchive(File.Create(zip), ZipArchiveMode.Create)) foreach (var (name, bytes) in Files) { using var s = z.CreateEntry(name).Open(); s.Write(bytes); }
            // 한 번도 켜지 않은 Blender는 처음 켤 때 앞 판의 설정을 가져오겠느냐고 묻는다. 우리가 먼저 설정을 만들면 그 물음이 사라진다.
            var used = found.Where(p => p.Used).ToList();
            return used.Count > 0 && used.All(p => Do(p, "install-file", "-r", "user_default", "-e", zip) && Has(p.Home) == Newest);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
        finally { try { File.Delete(zip); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { } }
    }
    private bool Do(Place at, params string[] what)
    {
        try
        {
            using var p = new Child { StartInfo = new ProcessStartInfo(at.Exe, ["--command", "extension", .. what]) { CreateNoWindow = true, UseShellExecute = false, WorkingDirectory = folder } };
            if (!p.Start()) return false;
            for (var t = Stopwatch.StartNew(); !p.WaitForExit(100);) if (t.ElapsedMilliseconds > Patience || stop.IsCancellationRequested) { p.Kill(true); return false; }
            return p.ExitCode == 0;
        }
        catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException) { return false; }
    }
}
