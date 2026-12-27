using System.Runtime;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.System.Threading;

namespace Deck.Pc;

internal static class Entry
{
    /// <summary>
    /// Deck.exe               켜고 창을 연다. 이미 켜져 있으면 그 창을 연다.
    /// Deck.exe --background  켜기만 한다. 로그인할 때 쓴다.
    /// Deck.exe --firewall add | remove &lt;실행 파일&gt;   관리자 권한으로 방화벽만 바꾸고 끝난다.
    /// Deck.exe --install     묻지 않고 설치하고 켜 둔다. 배포본을 그냥 켜면 설치할지 묻는다. 하지 못했으면 1을 돌려준다.
    /// Deck.exe --uninstall [--quiet]   제거한다. 지우지 못하고 남긴 것이 있으면 2를 돌려준다.
    /// </summary>
    [STAThread]
    private static int Main(string[] args)
    {
        if (args is ["--firewall", "add"]) return Firewall.Change(true, Environment.ProcessPath!, App.Ports);
        // 이 프로그램의 규칙만 지운다.
        if (args is ["--firewall", "remove", var exe]) return Path.GetFileName(exe).Equals(App.Exe, StringComparison.OrdinalIgnoreCase) ? Firewall.Change(false, exe, App.Ports) : 1;
        var lang = App.Lang("system");
        if (!OperatingSystem.IsWindowsVersionAtLeast(10, 0, 19041)) { Dialogs.Tell(default, App.Say("tooOld").Of(lang), App.Say("close").Of(lang)); return 1; }
        PInvoke.SetCurrentProcessExplicitAppUserModelID(App.Id);
        var folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), App.Id);
        if (args.Contains("--uninstall")) return Home.Mine.Remove(folder, !args.Contains("--quiet"), lang);
        if (Home.Packed && !Home.Mine.Here && !args.Contains("--background")) return Home.Mine.Offer(Environment.ProcessPath!, !args.Contains("--install"), lang);

        using var alone = new Mutex(true, Home.Running, out var first);
        if (!first) { if (!args.Contains("--background")) Call(); return 0; }

        Tune(); if (Home.Mine.Here) Home.Mine.Sweep();
        AppDomain.CurrentDomain.UnhandledException += (_, e) => Trouble.Note(folder, (Exception)e.ExceptionObject);
        TaskScheduler.UnobservedTaskException += (_, e) => { Trouble.Note(folder, e.Exception); e.SetObserved(); };
        Pane.Broke = Loop.Broke = e => Trouble.Note(folder, e);

        using var done = new ManualResetEventSlim();
        Center? center = null; Exception? bad = null;
        using var ui = new Loop("화면", ApartmentState.STA) { Failed = e => Trouble.Note(folder, e) }.Start();
        ui.Post(() =>
        {
            SynchronizationContext.SetSynchronizationContext(new Turn(ui));
            try { center = new Center(ui, new Body(folder, App.Id), folder, done.Set); if (!args.Contains("--background")) center.Open(); }
            catch (Exception e) { bad = e; done.Set(); }
        });
        done.Wait();
        if (bad is not null) { Trouble.Note(folder, bad); Dialogs.Tell(default, App.Say("ended").Of(lang), App.Say("close").Of(lang)); return 1; }
        using var closed = new ManualResetEventSlim();
        ui.Post(() => { try { center?.Dispose(); } finally { closed.Set(); } });
        closed.Wait(8000);
        return 0;
    }

    /// <summary>먼저 켜진 프로그램에 창을 열어 달라고 한다. 아직 켜지는 중이면 잠깐 기다린다.</summary>
    private static unsafe void Call()
    {
        for (var i = 0; i < 40; i++, Thread.Sleep(100))
        {
            var h = PInvoke.FindWindow("DeckPane", Center.Title);
            if (h.IsNull) continue;
            uint owner; PInvoke.GetWindowThreadProcessId(h, &owner); PInvoke.AllowSetForegroundWindow(owner);
            PInvoke.PostMessage(h, Center.Call, 0, 0);
            return;
        }
    }
    /// <summary>다른 프로그램이 바쁠 때도 누른 것이 늦지 않게 한다.</summary>
    private static unsafe void Tune()
    {
        var me = PInvoke.GetCurrentProcess();
        PInvoke.SetPriorityClass(me, PROCESS_CREATION_FLAGS.ABOVE_NORMAL_PRIORITY_CLASS);
        var p = new PROCESS_POWER_THROTTLING_STATE { Version = 1, ControlMask = 1 | 4, StateMask = 0 };                     // 절전 속도와 뭉툭한 타이머를 쓰지 않는다.
        PInvoke.SetProcessInformation(me, PROCESS_INFORMATION_CLASS.ProcessPowerThrottling, &p, (uint)sizeof(PROCESS_POWER_THROTTLING_STATE));
        GCSettings.LatencyMode = GCLatencyMode.SustainedLowLatency;
        // 코어가 적은 컴퓨터에서 뒤에서 하는 일 몇 개가 한꺼번에 막혀도 태블릿의 말이 기다리지 않는다.
        ThreadPool.GetMinThreads(out var workers, out var ports); ThreadPool.SetMinThreads(Math.Max(workers, 16), Math.Max(ports, 16));
    }
}

/// <summary>기다렸던 일을 화면 스레드에서 이어 한다.</summary>
internal sealed class Turn(Loop loop) : SynchronizationContext
{
    public override void Post(SendOrPostCallback d, object? state) => loop.Post(() => d(state));
    public override void Send(SendOrPostCallback d, object? state) { if (loop.Here) d(state); else throw new NotSupportedException(); }
    public override SynchronizationContext CreateCopy() => this;
}
