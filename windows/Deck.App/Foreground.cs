using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.System.StationsAndDesktops;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>
/// 앞에 있는 앱의 창. 물을 때마다 Windows에 새로 묻는다.
/// 작업 표시줄이나 시작 메뉴, 이 프로그램의 창이 잠깐 앞에 나온 것은 앱이 바뀐 것이 아니다. 앞의 앱을 그대로 두고 입력만 잠근다.
/// 바탕 화면이 앞이거나 쓰던 창이 닫히고 내려간 뒤에 다른 창이 앞에 나오지 않으면 앞에 앱이 없다.
/// </summary>
internal sealed unsafe class Foreground(Processes processes)
{
    /// <summary>창 하나. 값이 같으면 같은 창이다.</summary>
    public sealed record Key(nint Window, uint Process);
    /// <param name="Root">대화상자나 도구 상자면 그것이 딸린 창, 아니면 Key와 같다.</param>
    /// <param name="Inside">글자를 받는 창. 스토어 앱이면 창틀 안쪽의 창이고, 보통은 Window와 같다.</param>
    /// <param name="Thread">Inside를 만든 스레드</param>
    public sealed record Ahead(Key Key, Key Root, HWND Window, HWND Inside, uint Thread, string Class, Process? Process, bool Settled);

    /// <summary>앞에 앱의 창이 없는 상태가 이만큼 이어져야 그렇다고 한다. 창을 바꾸는 사이에는 잠깐 비어 있는 것이 정상이다.</summary>
    private const int Between = 200;
    private static readonly uint Own = PInvoke.GetCurrentProcessId();
    /// <summary>앞에 있는 창. 시험에서만 바꾼다.</summary>
    internal Func<HWND> Top { private get; init; } = PInvoke.GetForegroundWindow;
    /// <summary>셸이 잠깐 띄우는 창</summary>
    private static readonly HashSet<string> Passing =
    [
        "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland", "XamlExplorerHostIslandWindow",
        "MultitaskingViewFrame", "TaskSwitcherWnd", "ForegroundStaging", "Shell_InputSwitchTopLevelWindow", "SysDragImage",
    ];
    internal static readonly HashSet<string> PassingPrograms = new(StringComparer.OrdinalIgnoreCase)
    {
        "StartMenuExperienceHost.exe", "SearchHost.exe", "SearchApp.exe", "ShellExperienceHost.exe", "ShellHost.exe", "TextInputHost.exe", "LockApp.exe", "ScreenClippingHost.exe",
    };
    private const GUITHREADINFO_FLAGS Menu = GUITHREADINFO_FLAGS.GUI_INMENUMODE | GUITHREADINFO_FLAGS.GUI_POPUPMENUMODE | GUITHREADINFO_FLAGS.GUI_SYSTEMMENUMODE | GUITHREADINFO_FLAGS.GUI_INMOVESIZE;

    /// <summary>기억해 두는 창의 수</summary>
    private const int Steps = 8;
    private readonly List<Key> trail = [];
    /// <summary>앞에 있던 앱의 창. 지금 앞에 있는 것부터 거슬러 올라간다.</summary>
    public IReadOnlyList<Key> Trail => [.. trail];

    private long? empty;
    /// <summary>앞에 있거나, 셸이 가리기 전까지 앞에 있던 앱의 창. 앞에 앱이 없으면 null</summary>
    public Ahead? App { get; private set; }
    /// <summary>지금 그 앱에 키를 보내면 안 되는 이유</summary>
    public string? Lock { get; private set; }

    public void Look()
    {
        var h = Top(); uint pid = 0;
        var thread = h.IsNull ? 0 : PInvoke.GetWindowThreadProcessId(h, &pid);
        if (thread == 0) { Cover(null); return; }
        if (App is { Settled: true } a && a.Window == h && a.Key.Process == pid) { empty = null; Lock = Why(a); return; }
        if (pid == Own) { Cover("dialog_open"); return; }
        var cls = ClassOf(h); var p = processes.Of(pid);
        if (Passing.Contains(cls) || p is not null && Path.GetFileName(p.Path) is var file && (PassingPrograms.Contains(file) || file.Equals("SnippingTool.exe", StringComparison.OrdinalIgnoreCase) && Bare(h))) { Cover("dialog_open"); return; }
        // 파일을 고르는 창처럼 다른 프로그램이 앱의 창에 붙여 띄운 것이다. 앱은 그대로다.
        var root = RootOf(h, pid);
        if (root.Process != pid && App is { } on && on.Key.Process == root.Process) { Cover("dialog_open"); return; }
        empty = null;
        if (cls is "Progman" or "WorkerW" && Shell == pid) { App = null; Lock = null; return; }
        var settled = true; var inside = h;
        if (cls == "ApplicationFrameWindow")
        {
            // 스토어 앱의 창틀은 다른 프로그램이 그린다. 안쪽 창의 주인이 그 앱이다. 막 켜진 앱이면 안쪽 창이 조금 늦게 붙는다.
            uint inner = 0; var core = PInvoke.FindWindowEx(h, default, "Windows.UI.Core.CoreWindow", null);
            if (!core.IsNull && PInvoke.GetWindowThreadProcessId(core, &inner) is > 0 and var its) (inside, thread) = (core, its);
            settled = inner != 0; p = processes.Of(inner);
        }
        App = new Ahead(new Key((nint)h.Value, pid), root, h, inside, thread, cls, p, settled);
        Lock = settled ? Why(App) : "app_busy";
        if (!settled) return;
        trail.Remove(App.Key); trail.Insert(0, App.Key);
        if (trail.Count > Steps) trail.RemoveAt(Steps);
    }
    /// <summary>이 창이 딸린 창. 주인이 보이지 않으면 딸린 것이 아니다. 숨긴 창 하나를 모든 창의 주인으로 두는 앱이 있다.</summary>
    internal static Key RootOf(HWND h, uint pid)
    {
        for (var i = 0; i < Steps; i++)
        {
            var owner = PInvoke.GetWindow(h, GET_WINDOW_CMD.GW_OWNER); uint its = 0;
            if (owner.IsNull || !PInvoke.IsWindowVisible(owner) || PInvoke.GetWindowThreadProcessId(owner, &its) == 0) break;
            (h, pid) = (owner, its);
        }
        return new Key((nint)h.Value, pid);
    }
    /// <summary>제목 줄이 없는 창. 화면을 어둡게 덮고 자를 곳을 고르게 하는 창이 그렇다. 같은 프로그램의 편집 창은 보통 앱이다.</summary>
    private static bool Bare(HWND h) => ((WINDOW_STYLE)PInvoke.GetWindowLong(h, WINDOW_LONG_PTR_INDEX.GWL_STYLE) & WINDOW_STYLE.WS_CAPTION) != WINDOW_STYLE.WS_CAPTION;

    /// <summary>
    /// 앱의 창이 아닌 것이 앞에 있거나 앞 창이 없다. 쓰던 창이 화면에 남아 있으면 그 앱을 그대로 두고 why로 잠근다.
    /// 닫히거나 내려간 채로 다른 창이 나오지 않으면 앞에 앱이 없는 것이다.
    /// </summary>
    private void Cover(string? why)
    {
        empty ??= Environment.TickCount64;
        var late = Environment.TickCount64 - empty >= Between;
        if (late && App is { } a && (!PInvoke.IsWindowVisible(a.Window) || PInvoke.IsIconic(a.Window))) App = null;
        if (App is null) Lock = null; else if (why is not null) Lock = why; else if (late) Lock = "app_busy";
    }
    /// <summary>바탕 화면을 그리는 프로세스</summary>
    private static uint Shell { get { uint pid = 0; var h = PInvoke.GetShellWindow(); if (!h.IsNull) _ = PInvoke.GetWindowThreadProcessId(h, &pid); return pid; } }

    /// <summary>보내기 바로 전에 다시 본다.</summary>
    public bool Still => App is { } a && Top() == a.Window;

    private static string? Why(Ahead a)
    {
        if (a.Process is not { Higher: false }) return "elevated_window";
        if (PInvoke.IsHungAppWindow(a.Window)) return "app_busy";
        if (a.Class == "#32770") return "dialog_open";
        var owner = PInvoke.GetWindow(a.Window, GET_WINDOW_CMD.GW_OWNER);
        if (!owner.IsNull && PInvoke.IsWindowVisible(owner) && !PInvoke.IsWindowEnabled(owner)) return "dialog_open";
        var g = new GUITHREADINFO { cbSize = (uint)sizeof(GUITHREADINFO) };
        if (!PInvoke.GetGUIThreadInfo(a.Thread, &g)) return null;
        if ((g.flags & Menu) != 0) return "dialog_open";
        if (!g.hwndFocus.IsNull && Password(g.hwndFocus)) return "secure_input";
        return null;
    }
    private static bool Password(HWND focus) => ((uint)PInvoke.GetWindowLong(focus, WINDOW_LONG_PTR_INDEX.GWL_STYLE) & PInvoke.ES_PASSWORD) != 0 && ClassOf(focus).Equals("Edit", StringComparison.OrdinalIgnoreCase);

    public static string ClassOf(HWND h) { var b = stackalloc char[128]; return new string(b, 0, Math.Max(0, PInvoke.GetClassName(h, b, 128))); }

    /// <summary>지금 입력을 받는 화면이 평소의 바탕 화면인가. 잠금 화면이나 관리자 승인 창이면 아니다.</summary>
    public static bool Reachable()
    {
        var d = PInvoke.OpenInputDesktop(0, false, DESKTOP_ACCESS_FLAGS.DESKTOP_READOBJECTS);
        if (d.IsNull) return false;
        try
        {
            var name = stackalloc char[32]; uint n;
            return PInvoke.GetUserObjectInformation((HANDLE)(nint)d.Value, USER_OBJECT_INFORMATION_INDEX.UOI_NAME, name, 64, &n) && new string(name) == "Default";
        }
        finally { PInvoke.CloseDesktop(d); }
    }
}
