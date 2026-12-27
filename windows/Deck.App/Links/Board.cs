namespace Deck.Pc;

/// <summary>앱이 알려 온 작업. 진행은 모아서 알리고 시작과 끝은 곧바로 알린다. 끝난 것은 한동안 보여 둔다. 판단하는 스레드에서만 쓴다.</summary>
internal sealed class Board(Func<Ears> ears)
{
    /// <summary>진행을 알리는 간격</summary>
    private const int Step = 250;
    /// <summary>끝난 작업을 보여 두는 시간</summary>
    public const int Keep = 3_600_000;
    /// <summary>줄이 끊긴 앱이 다시 이어 오기를 기다리는 시간</summary>
    private const int Back = 3000;

    private readonly SortedDictionary<uint, (Job Job, long At)> all = [];
    private long told = long.MinValue / 2;
    private bool telling;

    /// <summary>최근 것부터. AgeMs는 부른 순간의 값이다.</summary>
    public IReadOnlyList<Job> List { get { var now = Environment.TickCount64; return [.. all.Values.OrderByDescending(j => j.At).Select(j => j.Job with { AgeMs = now - j.At })]; } }

    /// <summary>프로세스 하나의 마지막 작업</summary>
    /// <param name="age">끝난 뒤로 지난 시간. 줄이 다시 이어지면 앱은 오래전에 끝난 작업도 알려 온다.</param>
    public void Put(uint process, Job job, long age = 0)
    {
        var before = all.TryGetValue(process, out var j) ? j.Job : null;
        if (age >= Keep) { if (all.Remove(process)) Tell(true); return; }
        all[process] = (job, Environment.TickCount64 - (job.State == "running" ? 0 : age));
        if (job.State != "running") ears().After((int)(Keep - age), () => { if (all.TryGetValue(process, out var last) && last.Job == job) { all.Remove(process); Tell(true); } });
        Tell(before?.Id != job.Id || before.State != job.State);
    }
    /// <summary>앱과의 줄이 끊겼다. 하던 작업이 있었는데 앱이 사라졌으면 끝까지 하지 못한 것이다.</summary>
    /// <param name="back">다시 이어졌는가</param>
    public void Lost(uint process, Func<bool> back)
    {
        if (!all.TryGetValue(process, out var j) || j.Job.State != "running") return;
        ears().After(Back, () =>
        {
            if (back() || !all.TryGetValue(process, out var last) || last.Job.State != "running") return;
            if (Alive(process)) { all.Remove(process); Tell(true); } else Put(process, last.Job with { State = "failed", ElapsedMs = last.Job.ElapsedMs + Environment.TickCount64 - last.At });
        });
    }
    private static bool Alive(uint process) { try { using var p = System.Diagnostics.Process.GetProcessById((int)process); return !p.HasExited; } catch (Exception e) when (e is ArgumentException or InvalidOperationException or System.ComponentModel.Win32Exception) { return false; } }
    private void Tell(bool now)
    {
        var tick = Environment.TickCount64;
        if (now || tick - told >= Step) { told = tick; ears().Jobs(); }
        else if (!telling) { telling = true; ears().After((int)(told + Step - tick), () => { telling = false; told = Environment.TickCount64; ears().Jobs(); }); }
    }
}
