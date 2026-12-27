using System.ComponentModel;
using System.Runtime.InteropServices;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.Graphics.Gdi;
using Windows.Win32.UI.Shell;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>알림 영역의 아이콘과 메뉴. 모양은 세 가지(기다림, 제어 중, 멈춤)이고 색은 작업 표시줄의 밝기를 따른다.</summary>
internal sealed unsafe class Tray : IDisposable
{
    public enum Look { Idle, Control, Paused }
    private const uint Id = 1, Message = PInvoke.WM_APP + 1;
    /// <summary>모양마다 크기별 알파값. 첫 바이트가 크기의 수, 그 뒤로 크기들, 이어서 크기 순서대로 size×size 바이트</summary>
    private static readonly Dictionary<Look, byte[]> Masks = new[] { (Look.Idle, "tray-idle"), (Look.Control, "tray-control"), (Look.Paused, "tray-paused") }.ToDictionary(x => x.Item1, x => { using var s = App.Open(x.Item2)!; var b = new byte[s.Length]; s.ReadExactly(b); return b; });
    private static readonly uint Reborn = PInvoke.RegisterWindowMessage("TaskbarCreated");

    private readonly HWND window;
    private HICON icon;
    private (Look Look, bool Dark, int Size)? drawn;
    private (Look Look, bool Dark, string Tip) want;
    private bool shown, wanted, version4;

    /// <summary>왼쪽 단추나 Enter로 골랐다.</summary>
    public Action? Chosen { get; set; }
    /// <summary>메뉴를 열 자리(화면 픽셀)</summary>
    public Action<int, int>? Menu { get; set; }

    public Tray(HWND window) => this.window = window;
    public void Dispose() { Show(false); if (!icon.IsNull) PInvoke.DestroyIcon(icon); icon = default; }

    /// <summary>창이 받은 메시지를 넘긴다. 이 아이콘의 것이면 true</summary>
    public bool Hear(uint message, nuint w, nint l)
    {
        if (message == Reborn) { shown = false; drawn = null; if (wanted) Show(true); return false; }        // 탐색기가 다시 켜졌다.
        if (message != Message) return false;
        var x = (short)(w & 0xFFFF); var y = (short)(w >> 16 & 0xFFFF);
        switch ((uint)(l & 0xFFFF))
        {
            case PInvoke.NIN_SELECT or PInvoke.NIN_SELECT + 1 or PInvoke.NIN_BALLOONUSERCLICK:
            case PInvoke.WM_LBUTTONUP when !version4:
                Chosen?.Invoke(); break;
            case PInvoke.WM_CONTEXTMENU: Menu?.Invoke(x, y); break;
            case PInvoke.WM_RBUTTONUP when !version4:
                if (PInvoke.GetCursorPos(out var at)) Menu?.Invoke(at.X, at.Y);
                break;
        }
        return true;
    }
    public void Set(Look look, bool dark, string tip) { if (want == (look, dark, tip)) return; want = (look, dark, tip); if (wanted) Show(true); }
    /// <summary>화면의 배율이 달라졌을 수 있다.</summary>
    public void Refresh() { if (wanted) Show(true); }

    public void Show(bool on)
    {
        wanted = on;
        if (!on) { if (shown) { var d = Data(0); PInvoke.Shell_NotifyIcon(NOTIFY_ICON_MESSAGE.NIM_DELETE, &d); shown = false; } return; }
        Draw();
        var n = Data(NOTIFY_ICON_DATA_FLAGS.NIF_ICON | NOTIFY_ICON_DATA_FLAGS.NIF_MESSAGE | NOTIFY_ICON_DATA_FLAGS.NIF_TIP | NOTIFY_ICON_DATA_FLAGS.NIF_SHOWTIP);
        if (shown && PInvoke.Shell_NotifyIcon(NOTIFY_ICON_MESSAGE.NIM_MODIFY, &n)) return;
        // 로그인한 직후에는 탐색기가 아직 준비되지 않았을 수 있다. 준비되면 TaskbarCreated가 온다.
        PInvoke.Shell_NotifyIcon(NOTIFY_ICON_MESSAGE.NIM_DELETE, &n);
        shown = PInvoke.Shell_NotifyIcon(NOTIFY_ICON_MESSAGE.NIM_ADD, &n);
        n.uVersion = PInvoke.NOTIFYICON_VERSION_4;
        version4 = shown && PInvoke.Shell_NotifyIcon(NOTIFY_ICON_MESSAGE.NIM_SETVERSION, &n);
    }
    /// <summary>창이 닫혀 있을 때 꼭 알아야 하는 일을 알린다.</summary>
    public bool Say(string text, bool warning = true)
    {
        if (!shown) return false;
        var n = Data(NOTIFY_ICON_DATA_FLAGS.NIF_INFO); n.szInfoTitle = App.Name; n.szInfo = text.Length > 255 ? text[..255] : text;
        n.dwInfoFlags = (warning ? NOTIFY_ICON_INFOTIP_FLAGS.NIIF_WARNING : NOTIFY_ICON_INFOTIP_FLAGS.NIIF_INFO) | NOTIFY_ICON_INFOTIP_FLAGS.NIIF_NOSOUND;
        return PInvoke.Shell_NotifyIcon(NOTIFY_ICON_MESSAGE.NIM_MODIFY, &n);
    }
    private NOTIFYICONDATAW Data(NOTIFY_ICON_DATA_FLAGS flags)
    {
        var tip = App.Name + " · " + want.Tip;
        return new NOTIFYICONDATAW { cbSize = (uint)sizeof(NOTIFYICONDATAW), hWnd = window, uID = Id, uFlags = flags, uCallbackMessage = Message, hIcon = icon, szTip = tip.Length > 127 ? tip[..127] : tip };
    }

    private void Draw()
    {
        var bar = PInvoke.FindWindow("Shell_TrayWnd", null); var dpi = bar.IsNull ? 96 : PInvoke.GetDpiForWindow(bar);
        var size = PInvoke.GetSystemMetricsForDpi(SYSTEM_METRICS_INDEX.SM_CXSMICON, dpi);
        if (drawn == (want.Look, want.Dark, size) && !icon.IsNull) return;
        var next = Make(Masks[want.Look], size, want.Dark); var old = icon;
        icon = next; drawn = (want.Look, want.Dark, size);
        if (!old.IsNull) PInvoke.DestroyIcon(old);
    }
    internal static HICON Make(byte[] mask, int size, bool dark)
    {
        var sizes = mask.AsSpan(1, mask[0]); int from = 1 + mask[0], best = 0;
        for (var i = 0; i < sizes.Length; i++) if (sizes[i] <= size) best = i;                               // 꼭 맞는 크기가 없으면 바로 아래 크기를 가운데에 그린다. 늘리면 흐려진다.
        for (var i = 0; i < best; i++) from += sizes[i] * sizes[i];
        int own = sizes[best], pad = (size - own) / 2; var ink = dark ? 0xFFu : 0x1Cu;
        var info = new BITMAPINFO { bmiHeader = new BITMAPINFOHEADER { biSize = (uint)sizeof(BITMAPINFOHEADER), biWidth = size, biHeight = -size, biPlanes = 1, biBitCount = 32 } };
        void* bits; var color = PInvoke.CreateDIBSection(default, &info, DIB_USAGE.DIB_RGB_COLORS, &bits, default, 0);
        if (color.IsNull) throw new Win32Exception();
        new Span<uint>(bits, size * size).Clear();
        // 알파를 모르는 곳에서도 모양이 남도록 빈 자리를 구멍으로 함께 준다. 한 줄은 16비트 단위로 채운다.
        var row = (size + 15) / 16 * 2; var holes = new byte[row * size]; holes.AsSpan().Fill(0xFF);
        for (var y = 0; y < own; y++) for (var x = 0; x < own; x++)
            if (y + pad is var r && r >= 0 && r < size && x + pad is var c && c >= 0 && c < size && mask[from + y * own + x] is var a and > 0)
            {
                ((uint*)bits)[r * size + c] = (uint)a << 24 | ink << 16 | ink << 8 | ink;
                holes[r * row + c / 8] &= (byte)~(0x80 >> c % 8);
            }
        HBITMAP hole; fixed (byte* h1 = holes) hole = PInvoke.CreateBitmap(size, size, 1, 1, h1);
        var i2 = new ICONINFO { fIcon = true, hbmColor = color, hbmMask = hole };
        var h = PInvoke.CreateIconIndirect(&i2);
        PInvoke.DeleteObject((HGDIOBJ)color.Value); PInvoke.DeleteObject((HGDIOBJ)hole.Value);
        return h.IsNull ? throw new Win32Exception() : h;
    }

    // ── 메뉴 ──

    // 화면 순서를 바꿔도 다른 명령(특히 종료)이 실행되지 않도록 명령 자체를 메뉴 ID로 쓴다.
    internal enum Command { None, Open, Apps, Log, Settings, Pause, Resume, Pair, Quit }
    internal readonly record struct Item(Command Action, string Text, bool Off = false);
    internal static Item?[] Items(string lang, bool paused, bool stopped)
    {
        string S(string id) => App.Say(id).Of(lang);
        return [
            new(Command.Open, S("trayOpen")), new(Command.Apps, S("trayApps")),
            new(Command.Log, S("trayLog")), new(Command.Settings, S("traySettings")),
            null,
            paused ? new(Command.Resume, S("resume"), stopped) : new(Command.Pause, S("pause"), stopped),
            new(Command.Pair, S("pair"), stopped),
            null,
            new(Command.Quit, S("trayQuit")),
        ];
    }

    internal Command Ask(int x, int y, IReadOnlyList<Item?> items)
    {
        var menu = PInvoke.CreatePopupMenu();
        try
        {
            foreach (var item in items)
            {
                if (item is not { } m) { PInvoke.AppendMenu(menu, MENU_ITEM_FLAGS.MF_SEPARATOR, 0, default); continue; }
                var flags = m.Off ? MENU_ITEM_FLAGS.MF_STRING | MENU_ITEM_FLAGS.MF_GRAYED : MENU_ITEM_FLAGS.MF_STRING;
                fixed (char* text = m.Text) PInvoke.AppendMenu(menu, flags, (nuint)m.Action, text);
            }
            PInvoke.SetMenuDefaultItem(menu, (uint)Command.Open, 0);
            // 창이 앞에 있지 않으면 바깥을 눌러도 메뉴가 닫히지 않는다.
            PInvoke.SetForegroundWindow(window);
            var chosen = PInvoke.TrackPopupMenuEx(menu, (uint)(TRACK_POPUP_MENU_FLAGS.TPM_RETURNCMD | TRACK_POPUP_MENU_FLAGS.TPM_NONOTIFY | TRACK_POPUP_MENU_FLAGS.TPM_RIGHTBUTTON), x, y, window, null);
            PInvoke.PostMessage(window, PInvoke.WM_NULL, 0, 0);
            // TPM_RETURNCMD일 때는 BOOL의 원래 정수 값이 메뉴 ID다.
            return (Command)chosen.Value;
        }
        finally { PInvoke.DestroyMenu(menu); }
    }
}
