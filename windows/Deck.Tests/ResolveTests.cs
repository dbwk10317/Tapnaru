using System.Diagnostics;
using Deck.Pc;

namespace Deck.Tests;

/// <summary>켜져 있는 DaVinci Resolve에 붙어 본다. 빈 시험 프로젝트에서 페이지만 옮기고 짧은 색 막대를 렌더링한다. DECK_QUIT=1이면 끝에 프로젝트를 지우고 Resolve를 닫는다.</summary>
[TestClass, TestCategory("resolve"), DoNotParallelize]
public sealed class ResolveTests
{
    private static readonly string Exe = Environment.GetEnvironmentVariable("RESOLVE_EXE")
        ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Blackmagic Design", "DaVinci Resolve", "Resolve.exe");
    private const string Project = "deck-link-test";
    private static bool Until(int ms, Func<bool> ok) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(5); } return true; }
    private static string Lua(string code)
    {
        using var p = System.Diagnostics.Process.Start(new ProcessStartInfo(Path.Combine(Path.GetDirectoryName(Exe)!, "fuscript.exe"), ["-q", "-l", "lua", "-x", "local r = bmd.scriptapp('Resolve'); local pm = r:GetProjectManager(); local p = pm:GetCurrentProject(); " + code]) { CreateNoWindow = true, UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true })!;
        var text = p.StandardOutput.ReadToEnd().Trim(); p.WaitForExit(); return text;
    }

    [TestMethod(DisplayName = "Resolve의 페이지와 렌더링을 듣는다"), Timeout(240_000)]
    public void Whole()
    {
        if (System.Diagnostics.Process.GetProcessesByName("Resolve") is not [{ } resolve, ..]) { Assert.Inconclusive("Resolve가 꺼져 있다"); return; }
        var folder = Directory.CreateTempSubdirectory("deck-resolve-").FullName; using var vault = new Vault(folder); var setup = new Setup(vault, "시험");
        using var loop = new Loop("시험", ApartmentState.MTA, ThreadPriority.Highest).Start(); int linked = 0, jobs = 0;
        T On<T>(Func<T> work) { T r = default!; using var done = new ManualResetEventSlim(); loop.Post(() => { r = work(); done.Set(); }); Assert.IsTrue(done.Wait(5000)); return r; }
        using var link = new ResolveLink(folder, () => [Exe], setup); On(() => { link.Begin(new Ears(loop.Post, () => linked++, () => jobs++, () => { }, () => { })); return 0; });
        Assert.IsTrue(Until(3000, () => link.Card.State == "installed"), link.Card.ToString()); Assert.IsFalse(link.Up); Assert.AreEqual(("none", null), On(() => link.Of(1)));
        Lua($"if not pm:LoadProject('{Project}') then pm:CreateProject('{Project}') end"); Lua("r:OpenPage('edit')");

        var t = Stopwatch.StartNew(); On(() => { link.Watch(true, null); return 0; }); Assert.IsTrue(Until(8000, () => link.Up)); Console.WriteLine($"이어지기까지 {t.ElapsedMilliseconds} ms · {link.Card}");
        Assert.IsTrue(Until(1000, () => On(() => link.Of(1)) == ("on", "edit"))); Assert.AreEqual("connected", link.Card.State); Assert.IsNotNull(link.Card.AppVersion);
        var took = new List<double>();
        foreach (var page in new[] { "color", "deliver", "media", "cut", "fairlight", "edit" })
        {
            t.Restart(); Lua($"r:OpenPage('{page}')"); var moved = t.Elapsed.TotalMilliseconds; Assert.IsTrue(Until(4000, () => On(() => link.Of(1)).Mode == page), page); took.Add(Math.Max(0, t.Elapsed.TotalMilliseconds - moved));
        }
        Console.WriteLine($"페이지가 바뀐 뒤 알기까지 {string.Join(" · ", took.Select(x => $"{x:0}"))} ms");

        // 렌더링. 하는 동안에도 페이지는 그대로다.
        var id = Lua($"local tl = p:GetCurrentTimeline() or p:GetMediaPool():CreateEmptyTimeline('t'); if (tl:GetEndFrame() - tl:GetStartFrame()) < 2000 then for i = 1, 40 do tl:InsertGeneratorIntoTimeline('SMPTE Color Bar') end end; p:SetCurrentRenderFormatAndCodec('mp4', 'H264'); p:SetRenderSettings({{SelectAllFrames = true, TargetDir = [[{folder.Replace('\\', '/')}]], CustomName = 'x', FormatWidth = 1280, FormatHeight = 720}}); r:OpenPage('deliver'); local j = p:AddRenderJob(); print(p:StartRendering(j), j)");
        Console.WriteLine("렌더링 " + id); var seen = new HashSet<string>(); var pages = new HashSet<string?>();
        Assert.IsTrue(Until(90000, () => { var j = On(() => link.Jobs); if (j.Count > 0) { seen.Add(j[0].State); pages.Add(On(() => link.Of(1)).Mode); } return j is [{ State: "done" }]; })); var job = On(() => link.Jobs)[0]; Console.WriteLine($"{job} · 알림 {jobs}");
        Assert.IsTrue(job is { App: "DaVinci Resolve", Kind: "export", Unit: "percent", Done: 100, Total: 100, ElapsedMs: > 0, AgeMs: < 1000 }); Assert.Contains("running", seen); Assert.HasCount(1, pages); Assert.Contains("deliver", pages);

        // 도구가 갑자기 꺼지면 다시 켠다.
        var before = System.Diagnostics.Process.GetProcessesByName("fuscript").MaxBy(p => p.StartTime)!; before.Kill(); Assert.IsTrue(Until(2000, () => !link.Up)); Assert.AreEqual(("lost", null), On(() => link.Of(1))); Assert.IsTrue(Until(8000, () => link.Up));
        Assert.IsTrue(Until(1000, () => On(() => link.Of(1)) == ("on", "deliver")));

        // 끄고 켜기
        Assert.AreEqual("disable", link.Card.Action); link.Do("disable"); Assert.IsTrue(Until(1000, () => link.Card is { State: "off", Action: "enable" } && !link.Up)); Assert.AreEqual(("none", null), On(() => link.Of(1))); Assert.Contains("resolve", setup.Now.Unlinked);
        Thread.Sleep(3500); Assert.IsFalse(link.Up); link.Do("enable"); Assert.IsTrue(Until(8000, () => link.Up), link.Card.ToString()); Assert.IsEmpty(setup.Now.Unlinked);

        if (Environment.GetEnvironmentVariable("DECK_QUIT") == "1")
        {
            Lua($"for _, j in ipairs(p:GetRenderJobList()) do p:DeleteRenderJob(j.JobId) end; pm:CloseProject(p); print(pm:DeleteProject('{Project}'))");
            Lua("r:Quit()"); Assert.IsTrue(Until(60000, () => !link.Up)); Assert.IsTrue(resolve.WaitForExit(60000)); link.Look(); Assert.IsTrue(Until(15000, () => link.Card.State == "installed" && On(() => link.Of(1)) == ("none", null)), link.Card.ToString());
            Thread.Sleep(4000); Assert.IsNull(link.Card.Steps);
        }
        link.Dispose(); vault.Dispose(); try { Directory.Delete(folder, true); } catch (IOException) { }
    }
}
