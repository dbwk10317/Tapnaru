using System.Diagnostics;
using Deck.Pc;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Lab;

/// <summary>
/// 키를 받아 적는 작은 창. 진짜 키 입력을 시험할 때 다른 프로그램이 되어 앞에 선다. Deck.Lab target &lt;제목&gt; &lt;왼쪽&gt; &lt;위&gt;
/// 한 줄에 하나씩 적는다. k 누름(1)/뗌(0) 가상키 스캔 확장 Alt와함께 때 / a 앞에섬(1)/물러남(0) 때
/// own &lt;창&gt;이라고 하면 그 창에 딸린 창을 하나 더 띄우고 o &lt;창&gt;이라고 적는다. 0이면 숨긴 창에 딸리게 한다.
/// </summary>
internal static unsafe class Target
{
    public static int Run(string title, int x, int y)
    {
        using var loop = new Loop("과녁", ApartmentState.STA, ThreadPriority.AboveNormal).Start(); using var done = new ManualResetEventSlim(); Pane? pane = null; var more = new Stack<Pane>();
        loop.Post(() =>
        {
            pane = new Pane(Hear, title, WINDOW_STYLE.WS_OVERLAPPEDWINDOW);
            PInvoke.SetWindowPos(pane.Handle, default, x, y, 420, 220, SET_WINDOW_POS_FLAGS.SWP_NOZORDER | SET_WINDOW_POS_FLAGS.SWP_NOACTIVATE | SET_WINDOW_POS_FLAGS.SWP_SHOWWINDOW);
            Console.WriteLine($"w {(nint)pane.Handle.Value} {Environment.ProcessId}");
        });
        new Thread(() => { while (Console.ReadLine() is { } l && l != "quit") if (l.Split(' ') is ["own", var to]) loop.Post(() => Own((HWND)nint.Parse(to))); done.Set(); }) { IsBackground = true }.Start();
        done.Wait(); loop.Post(() => { while (more.TryPop(out var p)) p.Dispose(); pane?.Dispose(); }); return 0;

        void Own(HWND to)
        {
            if (to.IsNull) { more.Push(new Pane(Hear, "", WINDOW_STYLE.WS_OVERLAPPED)); to = more.Peek().Handle; }
            var p = new Pane(Hear, title + " 딸린 창", WINDOW_STYLE.WS_POPUP | WINDOW_STYLE.WS_CAPTION | WINDOW_STYLE.WS_SYSMENU, parent: to); more.Push(p);
            PInvoke.SetWindowPos(p.Handle, default, x + 40, y + 40, 260, 120, SET_WINDOW_POS_FLAGS.SWP_NOZORDER | SET_WINDOW_POS_FLAGS.SWP_NOACTIVATE | SET_WINDOW_POS_FLAGS.SWP_SHOWWINDOW); Console.WriteLine($"o {(nint)p.Handle.Value}");
        }

        nint? Hear(uint message, nuint w, nint l)
        {
            switch (message)
            {
                case PInvoke.WM_KEYDOWN or PInvoke.WM_KEYUP or PInvoke.WM_SYSKEYDOWN or PInvoke.WM_SYSKEYUP:
                    Console.WriteLine($"k {(message is PInvoke.WM_KEYDOWN or PInvoke.WM_SYSKEYDOWN ? 1 : 0)} {w} {l >> 16 & 0xFF} {l >> 24 & 1} {(message is PInvoke.WM_SYSKEYDOWN or PInvoke.WM_SYSKEYUP ? 1 : 0)} {Stopwatch.GetTimestamp()}");
                    // Alt가 메뉴를 열거나 창을 닫지 않게 한다. 한글로 조합되는 키(229)는 입력기에 넘겨야 진짜와 같다.
                    return message is PInvoke.WM_SYSKEYDOWN or PInvoke.WM_SYSKEYUP ? 0 : null;
                case PInvoke.WM_SYSCOMMAND when (w & 0xFFF0) is 0xF100: return 0;
                case PInvoke.WM_ACTIVATE: Console.WriteLine($"a {((w & 0xFFFF) != 0 ? 1 : 0)} {Stopwatch.GetTimestamp()}"); return null;
                case PInvoke.WM_CLOSE: done.Set(); return 0;
            }
            return null;
        }
    }
}
