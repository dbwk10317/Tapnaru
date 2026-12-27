using System.Diagnostics;
using Child = System.Diagnostics.Process;

namespace Deck.Pc;

/// <summary>
/// 코딩 에이전트의 사용량. 이 컴퓨터에 Orca가 깔려 있고 켜져 있을 때 거기에 딸린 명령에 묻는다. 태블릿이 보고 있는 동안에만 가끔 묻고, Orca를 켜거나 계정을 건드리지 않는다.
/// 답에는 계정의 주소도 들어 있다. 한도의 숫자만 꺼내고(<see cref="Usage"/>) 그 자리에서 버린다.
/// </summary>
/// <param name="tell">새로 읽은 값. 이 컴퓨터에서 읽을 수 없으면 빈 목록이다. 다른 스레드에서 부른다.</param>
internal sealed class Quota(Action<IReadOnlyList<Agent>> tell) : IDisposable
{
    /// <summary>Orca도 몇 분에 한 번 새로 알아본다. 이보다 자주 물을 까닭이 없다.</summary>
    private const int Every = 90_000;
    /// <summary>깔렸는지는 가끔만 다시 본다.</summary>
    private const int Absent = 300_000;
    private const int Most = 1 << 20;
    private static readonly string[] Words = ["account", "list", "--json"];

    /// <summary>명령의 자리와 그 앱이 켜져 있는가. 깔리지 않았으면 null</summary>
    internal Func<(string Tool, bool Open)?> Place { get; init; } = Find;
    internal int Patience { get; init; } = 20_000;

    private readonly Lock gate = new();
    private bool asking, allowed = true, none, over;
    private int misses;
    private long dueAt = long.MinValue / 2;

    public void Dispose() { lock (gate) over = true; }

    /// <summary>물을 때가 됐으면 묻는다. 자주 불러도 된다.</summary>
    /// <param name="wanted">보고 있는 태블릿이 있는가</param>
    /// <param name="allow">이 컴퓨터의 부하와 사용량을 보내도록 해 두었는가</param>
    public void Look(bool wanted, bool allow)
    {
        lock (gate)
        {
            if (over) return;
            // 보내지 않기로 했으면 앞서 보낸 것도 거둔다. 다시 허락하면 곧바로 묻는다.
            if (allow != allowed) { allowed = allow; dueAt = long.MinValue / 2; }
            if (!allow) { if (!none) { none = true; tell([]); } return; }
            if (!wanted || asking || Environment.TickCount64 < dueAt) return;
            asking = true;
        }
        _ = Aside.Run(() => { Told(Ask()); return 0; });
    }

    private (bool Here, IReadOnlyList<Agent>? Agents) Ask()
    {
        try { return Place() is not { } p ? (false, []) : (true, p.Open && Run(p.Tool) is { } text ? Usage.Read(text, DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()) : null); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception or InvalidOperationException) { return (true, null); }
    }
    private void Told((bool Here, IReadOnlyList<Agent>? Agents) seen)
    {
        lock (gate)
        {
            asking = false; var now = Environment.TickCount64;
            if (over || !allowed) return;
            // Orca가 꺼져 있거나 답하지 않는다. 앞서 보낸 값은 낡아 갈 뿐 지워지지 않는다.
            if (seen.Agents is not { } agents) { dueAt = now + Math.Min(15_000 << misses, Absent); misses = Math.Min(misses + 1, 5); return; }
            misses = 0;
            // 한도가 다시 찰 때는 바로 이어서 읽는다.
            dueAt = now + (seen.Here ? Math.Clamp(agents.SelectMany(a => a.Limits).Min(l => l.LeftMs) + 5000 ?? Every, 15_000, Every) : Absent);
            if (agents.Count == 0 && none) return;
            none = agents.Count == 0; tell(agents);
        }
    }

    /// <summary>명령이 적은 글. 끝내 답하지 않거나 잘못됐으면 null</summary>
    private byte[]? Run(string tool)
    {
        using var p = Child.Start(new ProcessStartInfo(tool, Words) { CreateNoWindow = true, UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardInput = true, WorkingDirectory = Path.GetDirectoryName(tool) });
        if (p is null) return null;
        void Stop() { try { p.Kill(entireProcessTree: true); } catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception or AggregateException) { } }
        using var guard = new Timer(_ => Stop(), null, Patience, Timeout.Infinite);
        p.StandardInput.Close();
        var from = p.StandardOutput.BaseStream; var text = new MemoryStream(); var b = new byte[16_384];
        for (int n; (n = from.Read(b)) > 0;) { text.Write(b, 0, n); if (text.Length > Most) { Stop(); return null; } }
        return p.WaitForExit(Patience) && p.ExitCode == 0 ? text.ToArray() : null;
    }

    /// <summary>
    /// 깔린 Orca를 찾는다. 기본으로 깔리는 자리를 먼저 보고, 다음으로 PATH에 완전한 경로로 적힌 자리를 본다. 이름만 같은 다른 프로그램이 있으므로 앱까지 함께 있는 자리만 받는다.
    /// </summary>
    private static (string Tool, bool Open)? Find()
    {
        const string bin = @"resources\bin";
        var usual = new[] { Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs"), Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles) }.Select(d => Path.Combine(d, "orca"));
        var listed = (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';').Select(d => d.Trim(' ', '"').TrimEnd('\\')).Where(d => d.EndsWith(bin, StringComparison.OrdinalIgnoreCase) && Path.IsPathFullyQualified(d) && !d.StartsWith(@"\\", StringComparison.Ordinal))
            .Select(d => d[..^bin.Length].TrimEnd('\\'));
        foreach (var home in usual.Concat(listed))
        {
            var tool = Path.Combine(home, bin, "orca.exe"); var app = Path.Combine(home, "Orca.exe");
            if (File.Exists(tool) && File.Exists(app)) return (tool, Running(app));
        }
        return null;
    }
    private static bool Running(string app)
    {
        using var open = new Processes(); var found = false;
        foreach (var p in Child.GetProcessesByName(Path.GetFileNameWithoutExtension(app))) { found |= string.Equals(open.Of((uint)p.Id)?.Path, app, StringComparison.OrdinalIgnoreCase); p.Dispose(); }
        return found;
    }
}
