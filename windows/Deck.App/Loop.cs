using System.Collections.Concurrent;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>오래 막힐 수 있는 일은 스레드를 따로 두고 한다. 함께 쓰는 작업 스레드가 막히면 태블릿의 말까지 기다린다.</summary>
internal static class Aside
{
    public static Task<T> Run<T>(Func<T> work) => Task.Factory.StartNew(work, CancellationToken.None, TaskCreationOptions.LongRunning | TaskCreationOptions.DenyChildAttach, TaskScheduler.Default);
}

/// <summary>Windows의 메시지를 받으면서 맡긴 일을 차례로 하는 스레드. 창, 알림, 셸은 모두 이런 스레드가 있어야 한다.</summary>
internal sealed unsafe class Loop : IDisposable
{
    private readonly ConcurrentQueue<Action> work = [];
    private readonly AutoResetEvent signal = new(false);
    private readonly Thread thread;
    private volatile bool stop;

    /// <summary>한 번에 하는 일의 수. 일이 끊임없이 밀려와도 이만큼마다 <see cref="Idle"/>을 부른다.</summary>
    private const int Batch = 64;
    /// <summary>한 차례의 일이 끝날 때마다 부른다. 돌려주는 값은 아무 일이 없어도 다시 부를 때까지의 ms</summary>
    public Func<uint>? Idle { get; set; }
    /// <summary>맡긴 일이 예외로 끝났다. 정하지 않으면 <see cref="Broke"/>에 알리고 다음 일을 한다.</summary>
    public Action<Exception>? Failed { get; set; }
    /// <summary>따로 정하지 않은 스레드에서 난 오류. 이것도 정하지 않으면 프로그램이 죽는다. 시험에서는 그래야 드러난다.</summary>
    public static Action<Exception>? Broke { get; set; }

    public Loop(string name, ApartmentState apartment, ThreadPriority priority = ThreadPriority.Normal)
    {
        thread = new Thread(Run) { IsBackground = true, Name = name, Priority = priority };
        thread.SetApartmentState(apartment);
    }
    public Loop Start() { thread.Start(); return this; }
    public bool Here => Thread.CurrentThread == thread;
    public void Post(Action action) { work.Enqueue(action); signal.Set(); }
    /// <summary>하던 일을 마치고 끝낸다.</summary>
    public void Dispose() { stop = true; signal.Set(); if (!Here && thread.IsAlive) thread.Join(2000); }

    private void Run()
    {
        var h = (HANDLE)signal.SafeWaitHandle.DangerousGetHandle();
        while (!stop)
        {
            for (var n = 0; !stop && n < Batch && work.TryDequeue(out var w); n++) Do(w);
            for (var n = 0; !stop && n < Batch && PInvoke.PeekMessage(out var m, default, 0, 0, PEEK_MESSAGE_REMOVE_TYPE.PM_REMOVE); n++) Do(() => { PInvoke.TranslateMessage(m); PInvoke.DispatchMessage(m); });
            if (stop) return;
            var wait = PInvoke.INFINITE;
            if (Idle is { } idle) { wait = 0; Do(() => wait = idle()); }                 // 도중에 넘어졌으면 곧바로 다시 한다.
            if (stop || !work.IsEmpty) continue;
            PInvoke.MsgWaitForMultipleObjectsEx(1, &h, wait, QUEUE_STATUS_FLAGS.QS_ALLINPUT, MSG_WAIT_FOR_MULTIPLE_OBJECTS_EX_FLAGS.MWMO_INPUTAVAILABLE);
        }
    }
    private void Do(Action action)
    {
        if ((Failed ?? Broke) is not { } failed) { action(); return; }
        try { action(); } catch (Exception e) { failed(e); }
    }
}
