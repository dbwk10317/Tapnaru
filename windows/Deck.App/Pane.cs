using System.ComponentModel;
using System.Runtime.InteropServices;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>창 하나. 만든 스레드에서만 쓴다. 모르는 메시지는 null을 돌려주면 Windows가 처리한다.</summary>
internal sealed unsafe class Pane : IDisposable
{
    public delegate nint? Hear(uint message, nuint w, nint l);
    private const string Class = "DeckPane";
    private static readonly Dictionary<nint, Pane> All = [];
    private static readonly WNDPROC Proc = Route;
    [ThreadStatic] private static Pane? born;
    private static bool known;
    private readonly Hear hear;
    public HWND Handle { get; private set; }

    public Pane(Hear hear, string title = "", WINDOW_STYLE style = WINDOW_STYLE.WS_POPUP, WINDOW_EX_STYLE more = 0, HWND parent = default)
    {
        this.hear = hear;
        lock (All)
        {
            if (!known)
                fixed (char* name = Class)
                {
                    var c = new WNDCLASSEXW
                    {
                        cbSize = (uint)Marshal.SizeOf<WNDCLASSEXW>(), lpszClassName = name, lpfnWndProc = Proc, hInstance = (HINSTANCE)NativeLibrary.GetMainProgramHandle(),
                        hCursor = PInvoke.LoadCursor(default, PInvoke.IDC_ARROW), hIcon = PInvoke.LoadIcon((HINSTANCE)NativeLibrary.GetMainProgramHandle(), (PCWSTR)(char*)32512),
                    };
                    if (PInvoke.RegisterClassEx(c) == 0) throw new Win32Exception();
                    known = true;
                }
        }
        born = this;
        var h = PInvoke.CreateWindowEx(more, Class, title, style, PInvoke.CW_USEDEFAULT, PInvoke.CW_USEDEFAULT, 0, 0, parent, null, null, null);
        born = null;
        if (h.IsNull) throw new Win32Exception();
    }
    public void Dispose() { if (!Handle.IsNull) PInvoke.DestroyWindow(Handle); }

    private static LRESULT Route(HWND h, uint message, WPARAM w, LPARAM l)
    {
        Pane? p;
        lock (All) { if (!All.TryGetValue(h, out p) && born is { } b) { b.Handle = h; All[h] = p = b; } }
        // 여기서 나간 예외는 Windows를 지나 돌아오지 못한다. 그 자리에서 알리고 넘어간다.
        nint? r = null;
        try { r = p?.hear(message, w.Value, l.Value); } catch (Exception e) { Broke?.Invoke(e); }
        if (message == PInvoke.WM_NCDESTROY) { lock (All) All.Remove(h); if (p is not null) p.Handle = default; }
        return r is { } done ? new LRESULT(done) : PInvoke.DefWindowProc(h, message, w, l);
    }
    /// <summary>창의 일을 하다가 난 오류</summary>
    public static Action<Exception>? Broke { get; set; }
}
