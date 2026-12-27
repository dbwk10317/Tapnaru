using System.Collections.Concurrent;
using System.Diagnostics;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.Json;
using Deck.Pc;

namespace Deck.Tests;

/// <summary>에이전트의 사용량을 언제 묻고 무엇을 전하는가. Orca의 명령은 이 시험 프로그램이 흉내 낸다.</summary>
[TestClass]
public sealed class QuotaTests
{
    private const string Script = "DECK_TEST_ORCA";

    /// <summary>같은 실행 파일을 Orca의 명령처럼 부르면 시험 대신 여기서 답하고 끝난다. 답할 폴더는 실행 파일이 있는 자리가 아니라 환경 변수로 받는다.</summary>
    [ModuleInitializer]
    internal static void Act()
    {
        if (Environment.GetCommandLineArgs() is not [_, "account", "list", "--json"] || Environment.GetEnvironmentVariable(Script) is not { } file) return;
        var say = File.ReadAllText(file); using var to = Console.OpenStandardOutput();
        if (say == "멈춤") Thread.Sleep(60_000);
        else if (say == "끝없음") { var b = new byte[65_536]; Array.Fill(b, (byte)' '); try { while (true) to.Write(b); } catch (IOException) { } }
        else to.Write(Encoding.UTF8.GetBytes(say));
        Environment.Exit(say == "실패" ? 3 : 0);
    }

    private static bool Until(Func<bool> ok, int ms = Vectors.Ample) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(5); } return true; }
    private static string Answer(int used, long left = 9_000_000)
    {
        var now = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        return "{\"result\":{\"accounts\":[{\"email\":\"someone@example.com\"}],\"rateLimits\":{\"claude\":{\"status\":\"ok\",\"updatedAt\":" + (now - 1000) + ",\"session\":{\"usedPercent\":" + used + ",\"windowMinutes\":300,\"resetsAt\":" + (now + left) + "}}}}}";
    }
    /// <summary>때가 될 때까지 기다리지 않고 다음 물음을 앞당긴다.</summary>
    [UnsafeAccessor(UnsafeAccessorKind.Field, Name = "dueAt")] private static extern ref long Due(Quota q);
    [UnsafeAccessor(UnsafeAccessorKind.Field, Name = "gate")] private static extern ref Lock Gate(Quota q);
    [UnsafeAccessor(UnsafeAccessorKind.Field, Name = "asking")] private static extern ref bool AskingField(Quota q);
    // Told는 먼저 asking을 내리고 같은 잠금 안에서 다음 시각과 결과를 기록한다. 기록까지 마친 뒤 읽는다.
    private static bool Asking(Quota q) { lock (Gate(q)) return AskingField(q); }
    private static long Wait(Quota q) => Due(q) - Environment.TickCount64;

    [TestMethod(DisplayName = "보고 있을 때만 묻고, 허락을 거두면 보낸 것도 거둔다")]
    public void When()
    {
        var told = new ConcurrentQueue<IReadOnlyList<Agent>>(); var asked = 0; (string, bool)? place = null;
        using var q = new Quota(told.Enqueue) { Place = () => { Interlocked.Increment(ref asked); return place; } };
        for (var i = 0; i < 3; i++) q.Look(false, true); Thread.Sleep(50); Assert.AreEqual(0, asked); Assert.IsEmpty(told);
        // 깔려 있지 않으면 없다고 한 번 말하고 한참 뒤에 다시 본다.
        q.Look(true, true); Assert.IsTrue(Until(() => told.Count == 1 && !Asking(q))); Assert.IsEmpty(told.Single()); Assert.IsTrue(Wait(q) is > 290_000 and <= 300_000); q.Look(true, true); Thread.Sleep(50); Assert.AreEqual(1, asked);
        Due(q) = 0; q.Look(true, true); Assert.IsTrue(Until(() => asked == 2 && !Asking(q))); Assert.HasCount(1, told, "없다는 말은 되풀이하지 않는다");
        q.Look(true, false); q.Look(true, false); Thread.Sleep(50); Assert.HasCount(1, told); Assert.AreEqual(2, asked); q.Look(true, true); Assert.IsTrue(Until(() => asked == 3 && !Asking(q)), "다시 허락하면 곧바로 묻는다");
        // 깔렸지만 꺼져 있으면 아무 말도 하지 않고 점점 드물게 본다.
        place = ("없는 파일.exe", false); var waits = new List<long>();
        for (var i = 0; i < 7; i++) { Due(q) = 0; var n = asked; q.Look(true, true); Assert.IsTrue(Until(() => asked == n + 1 && !Asking(q))); waits.Add((long)Math.Round(Wait(q) / 1000.0)); }
        CollectionAssert.AreEqual(new long[] { 15, 30, 60, 120, 240, 300, 300 }, waits); Assert.HasCount(1, told);
        // 켜져 있다는데 실행할 수 없어도 같다.
        place = (@"C:\없는 자리\orca.exe", true); Due(q) = 0; q.Look(true, true); Assert.IsTrue(Until(() => asked == 11 && !Asking(q))); Assert.HasCount(1, told);
    }

    [TestMethod(DisplayName = "명령의 답에서 숫자만 전하고, 멈추거나 잘못된 답은 버린다")]
    public void Command()
    {
        var file = Path.Combine(Path.GetTempPath(), "deck-lab-orca-" + Guid.NewGuid()); var told = new ConcurrentQueue<IReadOnlyList<Agent>>(); Environment.SetEnvironmentVariable(Script, file);
        try
        {
            using var q = new Quota(told.Enqueue) { Place = () => (Environment.ProcessPath!, true), Patience = Vectors.Ample };
            using var hasty = new Quota(told.Enqueue) { Place = () => (Environment.ProcessPath!, true), Patience = 1500 };
            void Ask(string say, Quota? by = null) { by ??= q; File.WriteAllText(file, say); Due(by) = 0; by.Look(true, true); Assert.IsTrue(Until(() => !Asking(by)), say); }
            Ask(Answer(41)); var seen = JsonSerializer.Serialize(told.Single()); Assert.IsFalse(seen.Contains("example", StringComparison.Ordinal)); var a = told.Single().Single(); Assert.AreEqual(("claude", 41, 300), (a.Id, a.Limits[0].Used, a.Limits[0].Minutes)); Assert.IsTrue(a.AgeMs is >= 1000 and < Vectors.Ample);
            Assert.IsTrue(Wait(q) is > 80_000 and <= 90_000); Ask(Answer(97, 30_000)); Assert.HasCount(2, told); Assert.IsTrue(Wait(q) is > 15_000 and <= 35_000, "다시 찰 때를 놓치지 않는다");
            foreach (var bad in new[] { "실패", "", "orca: runtime_unavailable", "{\"result\":{}}" }) { Ask(bad); Assert.HasCount(2, told, bad); }
            foreach (var stuck in new[] { "멈춤", "끝없음" }) { var t = Stopwatch.StartNew(); Ask(stuck, hasty); Assert.IsTrue(t.ElapsedMilliseconds < Vectors.Ample); Assert.HasCount(2, told, stuck); }
            // 답을 기다리는 동안 허락을 거두면 그 답은 전하지 않는다.
            File.WriteAllText(file, Answer(55)); Due(q) = 0; q.Look(true, true); q.Look(true, false); Assert.IsTrue(Until(() => !Asking(q))); Assert.HasCount(3, told); Assert.IsEmpty(told.Last());
            Ask(Answer(56)); Assert.AreEqual(56, told.Last().Single().Limits[0].Used);
        }
        finally { Environment.SetEnvironmentVariable(Script, null); File.Delete(file); }
    }

    [TestMethod(DisplayName = "이 PC의 Orca에서 실제 사용량을 읽는다"), TestCategory("pc")]
    public void Real()
    {
        var told = new ConcurrentQueue<IReadOnlyList<Agent>>(); using var q = new Quota(told.Enqueue); q.Look(true, true); Assert.IsTrue(Until(() => !Asking(q), 30_000));
        if (told.IsEmpty) Assert.Inconclusive("Orca가 꺼져 있다."); if (told.Single().Count == 0) Assert.Inconclusive("Orca가 없거나 읽을 수 있는 에이전트가 없다.");
        foreach (var a in told.Single()) { Console.WriteLine($"{a.Id} 나이 {a.AgeMs / 1000}초 " + string.Join(" · ", a.Limits.Select(l => $"{l.Minutes / 60}시간{(l.Model is null ? "" : " " + l.Model)} {l.Used}% 남은 {l.LeftMs / 60_000}분"))); Assert.IsTrue(a.Limits.All(l => l.Used is >= 0 and <= 100 && l.LeftMs is null or > 0)); }
        Assert.IsFalse(JsonSerializer.Serialize(told.Single()).Contains('@'));
    }
}
