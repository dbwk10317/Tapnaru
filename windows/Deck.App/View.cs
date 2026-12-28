using System.ComponentModel;
using System.Drawing;
using System.Globalization;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;
using Microsoft.Web.WebView2.Core;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.Graphics.Dwm;
using Windows.Win32.Graphics.Gdi;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>
/// 화면을 담는 창 하나. 화면은 프로그램 안에 든 ui/dist/host이고 인터넷에는 나가지 않는다. 화면 스레드에서만 쓴다.
/// main은 보통 창이고, overlay는 앞에 있는 앱의 초점을 빼앗지 않고 맨 위에 뜨는 작은 창이다.
/// </summary>
internal sealed class View : IDisposable
{
    private const string Origin = "https://deck.invalid", Page = Origin + "/index.html";
    /// <summary>화면이 정한 크기(96dpi 기준). contract/host-ui.ts와 같다.</summary>
    private const int MinW = 720, MaxW = 1100, MinH = 560, MaxH = 800, StartW = 980, StartH = 700, Small = 460, SmallMax = 420;
    private static readonly JsonSerializerOptions Loose = new() { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping };
    private static readonly Dictionary<string, string> Kinds = new() { [".html"] = "text/html; charset=utf-8", [".js"] = "text/javascript; charset=utf-8", [".css"] = "text/css; charset=utf-8", [".otf"] = "font/otf", [".webp"] = "image/webp", [".txt"] = "text/plain; charset=utf-8" };

    private readonly Pane pane;
    private CoreWebView2Controller? controller;
    private Theme theme;
    private HBRUSH paper;
    /// <summary>화면을 부른 뒤로 이만큼(ms) 지나도 말이 없으면 죽은 것으로 본다. 읽히지 않은 화면은 아무 알림도 없이 빈 창으로 남는다.</summary>
    private const int Patience = 10_000;
    private bool gone, placed, awake;
    /// <summary>우리가 정한 크기로 옮기는 중이다. 배율이 다른 모니터로 가면 그 도중에 크기를 바꾸라는 말이 오는데, 이미 그 모니터에 맞춘 크기다.</summary>
    private bool placing;

    public bool Overlay { get; }
    /// <summary>첫 상태를 보냈다. 이때부터 달라진 구획을 보낸다.</summary>
    public bool Live { get; set; }
    public HWND Handle => pane.Handle;
    /// <summary>시험에서 들여다본다.</summary>
    internal CoreWebView2? Web => controller?.CoreWebView2;
    /// <summary>화면에서 온 뜻</summary>
    public Action<View, JsonElement>? Heard { get; set; }
    /// <summary>사용자가 창을 닫았다.</summary>
    public Action<View>? Shut { get; set; }
    /// <summary>다른 창을 쓰다가 이 창으로 돌아왔다.</summary>
    public Action? Back { get; set; }
    /// <summary>화면을 그리는 프로세스가 죽었거나 켜지지 않았다. 이 창은 더 쓸 수 없다.</summary>
    public Action<View, Exception>? Fell { get; set; }

    public View(bool overlay, Theme theme, string title, int[]? place, Task<CoreWebView2Environment> from)
    {
        Overlay = overlay; this.theme = theme;
        pane = new Pane(Hear, title,
            overlay ? WINDOW_STYLE.WS_POPUP | WINDOW_STYLE.WS_CLIPCHILDREN : (WINDOW_STYLE.WS_OVERLAPPEDWINDOW & ~WINDOW_STYLE.WS_MAXIMIZEBOX) | WINDOW_STYLE.WS_CLIPCHILDREN,
            overlay ? WINDOW_EX_STYLE.WS_EX_TOPMOST | WINDOW_EX_STYLE.WS_EX_TOOLWINDOW | WINDOW_EX_STYLE.WS_EX_NOACTIVATE : 0);
        Paint();
        if (!overlay) { Place(place); Front(); }
        _ = Load(from);
    }
    public unsafe void Dispose()
    {
        if (gone) return;
        gone = true; Live = false;
        // 닫는 동안에도 초점이 돌아왔다는 메시지가 온다. 닫힌 화면을 건드리지 않게 먼저 놓는다.
        var c = controller; controller = null; c?.Close();
        pane.Dispose();
        if (!paper.IsNull) PInvoke.DeleteObject((HGDIOBJ)paper.Value);
    }

    // ── 화면 ──

    private async Task Load(Task<CoreWebView2Environment> from)
    {
        try
        {
            var environment = await from;
            if (gone) return;
            var o = environment.CreateCoreWebView2ControllerOptions(); o.IsInPrivateModeEnabled = true;               // 남길 것이 없다.
            var c = await environment.CreateCoreWebView2ControllerAsync(pane.Handle, o);
            if (gone) { c.Close(); return; }
            controller = c; var w = c.CoreWebView2; var s = w.Settings;
            s.AreDevToolsEnabled = s.AreDefaultContextMenusEnabled = s.AreDefaultScriptDialogsEnabled = s.IsStatusBarEnabled = s.IsZoomControlEnabled = s.IsPinchZoomEnabled = s.IsSwipeNavigationEnabled = false;
            s.AreBrowserAcceleratorKeysEnabled = s.IsPasswordAutosaveEnabled = s.IsGeneralAutofillEnabled = s.AreHostObjectsAllowed = s.IsBuiltInErrorPageEnabled = s.IsReputationCheckingRequired = false;
            c.DefaultBackgroundColor = Under; c.AllowExternalDrop = false; Fill(); c.IsVisible = true;
            w.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            w.WebResourceRequested += (_, e) => e.Response = Answer(environment, e.Request.Method == "GET" ? e.Request.Uri : "");
            w.NavigationStarting += (_, e) => e.Cancel = e.Uri != Page;
            w.FrameNavigationStarting += (_, e) => e.Cancel = true;
            w.NewWindowRequested += (_, e) => e.Handled = true;
            w.PermissionRequested += (_, e) => e.State = CoreWebView2PermissionState.Deny;
            w.DownloadStarting += (_, e) => e.Cancel = true;
            w.WebMessageReceived += (_, e) => { if (!gone && e.Source == Page && w.Source == Page && Read(e) is { } m) { awake = true; Heard?.Invoke(this, m); } };
            w.ProcessFailed += (_, e) =>
            {
                if (!gone && e.ProcessFailedKind is CoreWebView2ProcessFailedKind.BrowserProcessExited or CoreWebView2ProcessFailedKind.RenderProcessExited or CoreWebView2ProcessFailedKind.RenderProcessUnresponsive)
                    Fell?.Invoke(this, new InvalidOperationException("화면이 멈췄다: " + e.ProcessFailedKind));
            };
            w.Navigate(Page);
            await Task.Delay(Patience); if (!awake) throw new TimeoutException("화면이 준비되지 않는다");
        }
        catch (Exception e) when (!gone) { Fell?.Invoke(this, e); }
        catch (Exception) { }                                                            // 켜지는 동안에 닫았다.
    }
    private static JsonElement? Read(CoreWebView2WebMessageReceivedEventArgs e)
    {
        try { return ReadMessage(e.TryGetWebMessageAsString()); }
        catch (Exception x) when (x is ArgumentException or InvalidOperationException) { return null; }
    }
    internal static JsonElement? ReadMessage(string? text)
    {
        // 내보낼 기록에는 JSON 이스케이프(한 글자당 최대 6자)와 파일 이름이 더해진다.
        if (text is null || text.Length is 0 or > HostLimits.Log * 6 + 2048) return null;
        try
        {
            using var d = JsonDocument.Parse(text, new JsonDocumentOptions { MaxDepth = 16 });
            var root = d.RootElement;
            if (root.ValueKind != JsonValueKind.Object || !root.TryGetProperty("t", out var key) || key.ValueKind != JsonValueKind.String) return null;
            if (key.ValueEquals("log.export"))
            {
                if (!root.TryGetProperty("text", out var log) || log.ValueKind != JsonValueKind.String ||
                    log.GetString() is not { Length: > 0 and <= HostLimits.Log }) return null;
            }
            else if (text.Length > 65536) return null;
            return root.Clone();
        }
        catch (JsonException) { return null; }
    }
    private static CoreWebView2WebResourceResponse Answer(CoreWebView2Environment environment, string uri)
    {
        var name = uri.StartsWith(Origin + "/", StringComparison.Ordinal) ? uri[(Origin.Length + 1)..] : "";
        return Kinds.TryGetValue(Path.GetExtension(name), out var kind) && App.Open("ui/" + name) is { } s
            ? environment.CreateWebResourceResponse(s, 200, "OK", $"Content-Type: {kind}\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff")
            : environment.CreateWebResourceResponse(null, 404, "Not Found", "");
    }
    /// <summary>구획을 보낸다.</summary>
    public void Post(JsonObject patch) => controller?.CoreWebView2.PostWebMessageAsString(new JsonObject { ["m"] = "state", ["patch"] = patch }.ToJsonString(Loose));

    // ── 모양 ──

    /// <summary>재질이 없을 때의 바탕. 화면과 같은 테마 정보에서 읽는다.</summary>
    private Color Paper => theme.Contrast ? theme.Dark ? Color.Black : Color.White : Color.FromArgb(theme.Paper | unchecked((int)0xff000000));
    /// <summary>
    /// 창 뒤에 Windows의 반투명 재질을 깔았다(큰 창은 Mica, 작은 창은 아크릴). 왼쪽 탐색 영역은 이때 반투명한 테마색만 입힌다.
    /// 투명 효과를 꺼 두었거나 절전 중이면 Windows가 스스로 한 가지 색을 깐다.
    /// </summary>
    public bool Material { get; private set; }
    /// <summary>화면이 칠하지 않은 자리에 보일 색</summary>
    private Color Under => Material ? Color.Transparent : Paper;
    public void Wear(Theme next) { theme = next; Paint(); }
    /// <summary>창의 재질과 제목 줄을 화면에 맞춘다. 화면이 그려지기 전에도 흰 창이 번쩍이지 않는다.</summary>
    private unsafe void Paint()
    {
        BOOL dark = theme.Dark; var sheet = theme.Contrast ? DWM_SYSTEMBACKDROP_TYPE.DWMSBT_NONE : Overlay ? DWM_SYSTEMBACKDROP_TYPE.DWMSBT_TRANSIENTWINDOW : DWM_SYSTEMBACKDROP_TYPE.DWMSBT_MAINWINDOW;
        PInvoke.DwmSetWindowAttribute(pane.Handle, DWMWINDOWATTRIBUTE.DWMWA_USE_IMMERSIVE_DARK_MODE, &dark, (uint)sizeof(BOOL));
        // 재질은 Windows 11 22H2부터 있다. 그보다 앞이면 모르는 속성이라고 답하고, 그때는 한 가지 색으로 칠한다.
        var known = PInvoke.DwmSetWindowAttribute(pane.Handle, DWMWINDOWATTRIBUTE.DWMWA_SYSTEMBACKDROP_TYPE, &sheet, sizeof(DWM_SYSTEMBACKDROP_TYPE)).Succeeded && !theme.Contrast;
        var whole = known ? -1 : 0;
        Material = PInvoke.DwmExtendFrameIntoClientArea(pane.Handle, new() { cxLeftWidth = whole, cxRightWidth = whole, cyTopHeight = whole, cyBottomHeight = whole }).Succeeded && known;
        // 재질이 비칠 자리는 검게 칠한다. DWM은 그 검은색을 빈 곳으로 본다.
        var c = Material ? Color.Black : Paper; var rgb = (uint)(c.R | c.G << 8 | c.B << 16); var caption = theme.Contrast || Material ? 0xFFFFFFFF : rgb;   // DWMWA_COLOR_DEFAULT
        if (Overlay) { var round = DWM_WINDOW_CORNER_PREFERENCE.DWMWCP_ROUND; PInvoke.DwmSetWindowAttribute(pane.Handle, DWMWINDOWATTRIBUTE.DWMWA_WINDOW_CORNER_PREFERENCE, &round, sizeof(uint)); }
        else PInvoke.DwmSetWindowAttribute(pane.Handle, DWMWINDOWATTRIBUTE.DWMWA_CAPTION_COLOR, &caption, sizeof(uint));
        var old = paper; paper = PInvoke.CreateSolidBrush(new COLORREF(rgb));
        if (!old.IsNull) PInvoke.DeleteObject((HGDIOBJ)old.Value);
        if (controller is { } w) w.DefaultBackgroundColor = Under;
        PInvoke.InvalidateRect(pane.Handle, null, true);
    }
    private void Fill() { if (controller is { } c && PInvoke.GetClientRect(pane.Handle, out var r)) c.Bounds = new Rectangle(0, 0, r.Width, r.Height); }

    // ── 자리 ──

    /// <summary>앞에 저장한 자리에 연다. 그 모니터가 없어졌으면 지금 쓰는 모니터의 가운데에 연다. 값은 왼쪽, 위(화면 픽셀), 폭, 높이(96dpi 기준)</summary>
    private void Place(int[]? at)
    {
        PInvoke.GetCursorPos(out var cursor);
        var saved = at is [_, _, >= MinW and <= MaxW, >= MinH and <= MaxH];
        var monitor = saved ? PInvoke.MonitorFromPoint(new Point(at![0] + 200, at[1] + 20), MONITOR_FROM_FLAGS.MONITOR_DEFAULTTONULL) : default;
        if (monitor.IsNull) { saved = false; monitor = PInvoke.MonitorFromPoint(cursor, MONITOR_FROM_FLAGS.MONITOR_DEFAULTTOPRIMARY); }
        var (work, dpi) = Of(monitor);
        var edge = new RECT(); PInvoke.AdjustWindowRectExForDpi(ref edge, WINDOW_STYLE.WS_OVERLAPPEDWINDOW, false, 0, dpi);
        int w = Math.Min(Scale(saved ? at![2] : StartW, dpi) + edge.Width, work.Width), h = Math.Min(Scale(saved ? at![3] : StartH, dpi) + edge.Height, work.Height);
        var (x, y) = saved ? (Math.Clamp(at![0], work.left, work.right - w), Math.Clamp(at[1], work.top, work.bottom - h)) : (work.left + (work.Width - w) / 2, work.top + (work.Height - h) / 2);
        Move(default, x, y, w, h, SET_WINDOW_POS_FLAGS.SWP_NOZORDER | SET_WINDOW_POS_FLAGS.SWP_NOACTIVATE);
    }
    private void Move(HWND after, int x, int y, int w, int h, SET_WINDOW_POS_FLAGS how) { placing = true; try { PInvoke.SetWindowPos(pane.Handle, after, x, y, w, h, how); } finally { placing = false; } placed = true; }
    /// <summary>다음에 같은 자리에 열도록 저장할 값. 최소화해 두었으면 null</summary>
    public int[]? Spot
    {
        get
        {
            if (Overlay || !placed || PInvoke.IsIconic(pane.Handle) || !PInvoke.GetWindowRect(pane.Handle, out var r) || !PInvoke.GetClientRect(pane.Handle, out var c)) return null;
            var dpi = PInvoke.GetDpiForWindow(pane.Handle);
            return [r.left, r.top, Math.Clamp(c.Width * 96 / (int)dpi, MinW, MaxW), Math.Clamp(c.Height * 96 / (int)dpi, MinH, MaxH)];
        }
    }
    private static int Scale(int v, uint dpi) => (int)(v * dpi / 96);
    private static unsafe (RECT Work, uint Dpi) Of(HMONITOR m)
    {
        var i = new MONITORINFO { cbSize = (uint)sizeof(MONITORINFO) }; PInvoke.GetMonitorInfo(m, ref i);
        return (i.rcWork, PInvoke.GetDpiForMonitor(m, Windows.Win32.UI.HiDpi.MONITOR_DPI_TYPE.MDT_EFFECTIVE_DPI, out var x, out _).Succeeded ? x : 96);
    }
    /// <summary>앞으로 가져온다.</summary>
    public void Front()
    {
        PInvoke.ShowWindow(pane.Handle, PInvoke.IsIconic(pane.Handle) ? SHOW_WINDOW_CMD.SW_RESTORE : SHOW_WINDOW_CMD.SW_SHOW);
        PInvoke.SetForegroundWindow(pane.Handle);
    }
    /// <summary>작은 창을 내용에 맞춰 띄운다. 사용자가 보고 있는 모니터의 위쪽 가운데이고 초점은 가져오지 않는다.</summary>
    public async Task Fit()
    {
        if (controller is not { } c) return;
        var said = await c.CoreWebView2.ExecuteScriptAsync("(()=>{const m=document.querySelector('main');m.style.height='auto';const h=m.scrollHeight;m.style.height='';return h})()");
        if (gone) return;
        var tall = int.TryParse(said, NumberStyles.None, CultureInfo.InvariantCulture, out var n) && n > 0 ? Math.Min(n, SmallMax) : SmallMax;
        if (placed && PInvoke.GetWindowRect(pane.Handle, out var r))
        {
            // 이미 떠 있으면 자리는 그대로 두고 그 모니터의 배율로 크기만 맞춘다.
            var own = PInvoke.GetDpiForWindow(pane.Handle); Move(default, r.left, r.top, Scale(Small, own), Scale(tall, own), SET_WINDOW_POS_FLAGS.SWP_NOACTIVATE | SET_WINDOW_POS_FLAGS.SWP_NOZORDER);
            return;
        }
        var ahead = PInvoke.GetForegroundWindow(); PInvoke.GetCursorPos(out var cursor);
        var (work, dpi) = Of(ahead.IsNull ? PInvoke.MonitorFromPoint(cursor, MONITOR_FROM_FLAGS.MONITOR_DEFAULTTOPRIMARY) : PInvoke.MonitorFromWindow(ahead, MONITOR_FROM_FLAGS.MONITOR_DEFAULTTOPRIMARY));
        int w = Scale(Small, dpi), h = Scale(tall, dpi);
        Move(HWND.HWND_TOPMOST, work.left + (work.Width - w) / 2, work.top + Scale(28, dpi), w, h, SET_WINDOW_POS_FLAGS.SWP_NOACTIVATE | SET_WINDOW_POS_FLAGS.SWP_SHOWWINDOW);
    }

    private unsafe nint? Hear(uint message, nuint w, nint l)
    {
        switch (message)
        {
            case PInvoke.WM_ERASEBKGND: { if (paper.IsNull || !PInvoke.GetClientRect(pane.Handle, out var r)) return null; PInvoke.FillRect((HDC)(nint)w, &r, paper); return 1; }
            case PInvoke.WM_SIZE:
                if (controller is { } c) { if (w == PInvoke.SIZE_MINIMIZED) c.IsVisible = false; else { Fill(); c.IsVisible = true; } }
                return 0;
            case PInvoke.WM_MOVE or PInvoke.WM_MOVING: controller?.NotifyParentWindowPositionChanged(); return null;
            case PInvoke.WM_SETFOCUS: if (!Overlay) { controller?.MoveFocus(CoreWebView2MoveFocusReason.Programmatic); Back?.Invoke(); } return 0;
            case PInvoke.WM_MOUSEACTIVATE when Overlay: return (nint)PInvoke.MA_NOACTIVATE;
            // 작은 창은 초점을 받지 않아 늘 뒤에 있는 창으로 그려진다. 그러면 재질이 꺼지므로 앞에 있는 것처럼 그리게 한다.
            case PInvoke.WM_NCACTIVATE when Overlay: return PInvoke.DefWindowProc(pane.Handle, message, 1, l);
            case PInvoke.WM_DPICHANGED when placing: return 0;
            case PInvoke.WM_DPICHANGED:
            {
                var r = (RECT*)l;
                PInvoke.SetWindowPos(pane.Handle, default, r->left, r->top, r->Width, r->Height, SET_WINDOW_POS_FLAGS.SWP_NOZORDER | SET_WINDOW_POS_FLAGS.SWP_NOACTIVATE);
                return 0;
            }
            case PInvoke.WM_GETMINMAXINFO when !Overlay && placed:
            {
                var i = (MINMAXINFO*)l; var dpi = PInvoke.GetDpiForWindow(pane.Handle); var edge = new RECT(); PInvoke.AdjustWindowRectExForDpi(ref edge, WINDOW_STYLE.WS_OVERLAPPEDWINDOW, false, 0, dpi);
                i->ptMinTrackSize = new Point(Scale(MinW, dpi) + edge.Width, Scale(MinH, dpi) + edge.Height); i->ptMaxTrackSize = new Point(Scale(MaxW, dpi) + edge.Width, Scale(MaxH, dpi) + edge.Height);
                return 0;
            }
            case PInvoke.WM_CLOSE: Shut?.Invoke(this); return 0;
        }
        return null;
    }
}
