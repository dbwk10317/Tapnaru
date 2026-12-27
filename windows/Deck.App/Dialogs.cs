using System.Runtime.ExceptionServices;
using System.Runtime.InteropServices;
using System.Text;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.Controls;
using Windows.Win32.UI.Shell;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>Windows가 그리는 대화상자. 자기 스레드에서 떠서 그동안에도 창과 알림 영역이 움직인다. 한 번에 하나만 연다. 답은 그 스레드에서 알린다.</summary>
internal sealed unsafe class Dialogs : IDisposable
{
    private readonly Loop loop = new Loop("대화상자", ApartmentState.STA).Start();
    private int open;

    public void Dispose() => loop.Dispose();

    private void One(Action show) { if (Interlocked.CompareExchange(ref open, 1, 0) == 0) loop.Post(() => { try { show(); } finally { Volatile.Write(ref open, 0); } }); }

    // ── 폴더와 파일 ──

    public void Folder(HWND owner, Text title, string lang, Action<string> chosen) => One(() =>
    {
        var d = (IFileOpenDialog)new FileOpenDialog();
        d.SetOptions(FILEOPENDIALOGOPTIONS.FOS_PICKFOLDERS | FILEOPENDIALOGOPTIONS.FOS_FORCEFILESYSTEM | FILEOPENDIALOGOPTIONS.FOS_PATHMUSTEXIST | FILEOPENDIALOGOPTIONS.FOS_NOCHANGEDIR | FILEOPENDIALOGOPTIONS.FOS_DONTADDTORECENT);
        fixed (char* t = title.Of(lang)) d.SetTitle(t);
        if (Shown(() => d.Show(Alive(owner)))) { d.GetResult(out var item); chosen(PathOf(item)); }
    });
    /// <summary>저장할 곳을 묻고 받은 글을 그대로 쓴다. 쓰지 못했으면 failed</summary>
    public void Save(HWND owner, string name, string text, Action failed) => One(() =>
    {
        var d = (IFileSaveDialog)new FileSaveDialog();
        d.SetOptions(FILEOPENDIALOGOPTIONS.FOS_OVERWRITEPROMPT | FILEOPENDIALOGOPTIONS.FOS_FORCEFILESYSTEM | FILEOPENDIALOGOPTIONS.FOS_PATHMUSTEXIST | FILEOPENDIALOGOPTIONS.FOS_NOCHANGEDIR | FILEOPENDIALOGOPTIONS.FOS_DONTADDTORECENT);
        fixed (char* kind = "TXT", all = "*.txt", extension = "txt", file = name)
        {
            var filter = new Windows.Win32.UI.Shell.Common.COMDLG_FILTERSPEC { pszName = kind, pszSpec = all };
            d.SetFileTypes(1, &filter); d.SetDefaultExtension(extension); d.SetFileName(file);
        }
        if (!Shown(() => d.Show(Alive(owner)))) return;
        d.GetResult(out var item);
        try { File.WriteAllText(PathOf(item), text, new UTF8Encoding(false)); } catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Security.SecurityException or ArgumentException or NotSupportedException) { failed(); }
    });
    private static string PathOf(IShellItem item) { PWSTR p; item.GetDisplayName(SIGDN.SIGDN_FILESYSPATH, &p); var s = p.ToString(); Marshal.FreeCoTaskMem((nint)p.Value); return s; }
    /// <summary>고르지 않고 닫았거나 Windows가 창을 띄우지 못했으면 false</summary>
    private static bool Shown(Action show) { try { show(); return true; } catch (COMException) { return false; } }
    /// <summary>차례를 기다리는 사이에 닫힌 창을 주인으로 삼으면 대화상자가 뜨지 않는다.</summary>
    private static HWND Alive(HWND owner) => PInvoke.IsWindow(owner) ? owner : default;

    // ── 알림 ──

    /// <summary>한 문장을 알리고 닫기를 기다린다.</summary>
    public void Tell(HWND owner, string lang, Text text) => loop.Post(() => Tell(owner, text.Of(lang), App.Say("close").Of(lang)));
    /// <summary>할지 말지 묻는다. 하겠다고 하면 true</summary>
    public static bool Choose(string title, string text, string yes, string no) => Choose(title, text, yes, no, null, out _);
    /// <param name="tick">함께 묻는 네모 칸. 처음에는 비어 있다.</param>
    public static bool Choose(string title, string text, string yes, string no, string? tick, out bool ticked)
    {
        const int Yes = 100;
        fixed (char* window = App.Name, main = title, content = text, first = yes, second = no, box = tick)
        {
            var b = stackalloc TASKDIALOG_BUTTON[] { new() { nButtonID = Yes, pszButtonText = first }, new() { nButtonID = (int)MESSAGEBOX_RESULT.IDCANCEL, pszButtonText = second } };
            var c = new TASKDIALOGCONFIG
            {
                cbSize = (uint)Marshal.SizeOf<TASKDIALOGCONFIG>(), dwFlags = TASKDIALOG_FLAGS.TDF_ALLOW_DIALOG_CANCELLATION | TASKDIALOG_FLAGS.TDF_SIZE_TO_CONTENT | TASKDIALOG_FLAGS.TDF_USE_HICON_MAIN,
                pszWindowTitle = window, pszMainInstruction = main, pszContent = content, pszVerificationText = box, cButtons = 2, pButtons = b, nDefaultButton = Yes,
            };
            c.Anonymous1.hMainIcon = PInvoke.LoadIcon((HINSTANCE)NativeLibrary.GetMainProgramHandle(), (PCWSTR)(char*)32512);
            int chosen; BOOL on; PInvoke.TaskDialogIndirect(c, &chosen, null, &on).ThrowOnFailure(); ticked = on;
            return chosen == Yes;
        }
    }
    /// <summary>
    /// 몇 초 걸리는 일을 하는 동안 창을 띄워 둔다. 일은 다른 스레드에서 하고 그동안에는 닫을 수 없다. 알릴 말이 있으면 같은 창에서 알리고, 없으면 저절로 닫힌다.
    /// </summary>
    /// <param name="work">창을 받아 일하고, 했는지와 알릴 제목과 글을 돌려준다. 관리자 승인을 물을 때 이 창을 주인으로 삼으면 묻는 화면이 뒤에 숨지 않는다.</param>
    public static void Busy(string doing, string close, Func<HWND, (bool Done, string Title, string Text)?> work)
    {
        const int Close = (int)MESSAGEBOX_RESULT.IDCANCEL; Exception? fell = null; var over = false;
        void Work(HWND w)
        {
            (bool Done, string Title, string Text)? said = null;
            try { said = work(w); } catch (Exception e) { fell = e; }
            void Set(TASKDIALOG_MESSAGES m, nuint a, nint b) => PInvoke.SendMessage(w, (uint)m, a, b);
            void Say(TASKDIALOG_ELEMENTS what, string text) { fixed (char* t = text) Set(TASKDIALOG_MESSAGES.TDM_SET_ELEMENT_TEXT, (nuint)what, (nint)t); }
            Volatile.Write(ref over, true); Set(TASKDIALOG_MESSAGES.TDM_ENABLE_BUTTON, Close, 1);
            if (said is not var (done, title, text)) { Set(TASKDIALOG_MESSAGES.TDM_CLICK_BUTTON, Close, 0); return; }
            // 다 찬 막대로 끝을 보인다. 하지 못했으면 붉게 한다(PBST_ERROR).
            Set(TASKDIALOG_MESSAGES.TDM_SET_MARQUEE_PROGRESS_BAR, 0, 0); Set(TASKDIALOG_MESSAGES.TDM_SET_PROGRESS_BAR_POS, 100, 0); if (!done) Set(TASKDIALOG_MESSAGES.TDM_SET_PROGRESS_BAR_STATE, 2, 0);
            Say(TASKDIALOG_ELEMENTS.TDE_MAIN_INSTRUCTION, title); Say(TASKDIALOG_ELEMENTS.TDE_CONTENT, text);
        }
        fixed (char* window = App.Name, main = doing, label = close)
        {
            var b = new TASKDIALOG_BUTTON { nButtonID = Close, pszButtonText = label };
            var c = new TASKDIALOGCONFIG
            {
                cbSize = (uint)Marshal.SizeOf<TASKDIALOGCONFIG>(), dwFlags = TASKDIALOG_FLAGS.TDF_SHOW_MARQUEE_PROGRESS_BAR | TASKDIALOG_FLAGS.TDF_SIZE_TO_CONTENT | TASKDIALOG_FLAGS.TDF_USE_HICON_MAIN,
                pszWindowTitle = window, pszMainInstruction = main, cButtons = 1, pButtons = &b,
                pfCallback = (w, message, _, _, _) =>
                {
                    if (message == TASKDIALOG_NOTIFICATIONS.TDN_BUTTON_CLICKED) return (HRESULT)(Volatile.Read(ref over) ? 0 : 1);               // 1이면 닫지 않는다.
                    if (message != TASKDIALOG_NOTIFICATIONS.TDN_CREATED) return default;
                    PInvoke.SendMessage(w, (uint)TASKDIALOG_MESSAGES.TDM_SET_PROGRESS_BAR_MARQUEE, 1, 0); PInvoke.SendMessage(w, (uint)TASKDIALOG_MESSAGES.TDM_ENABLE_BUTTON, Close, 0);
                    var t = new Thread(() => Work(w)) { IsBackground = true, Name = "하는 일" }; t.SetApartmentState(ApartmentState.STA); t.Start();
                    return default;
                },
            };
            c.Anonymous1.hMainIcon = PInvoke.LoadIcon((HINSTANCE)NativeLibrary.GetMainProgramHandle(), (PCWSTR)(char*)32512);
            PInvoke.TaskDialogIndirect(c).ThrowOnFailure();
        }
        if (fell is not null) ExceptionDispatchInfo.Throw(fell);
    }
    /// <summary>창을 열 수 없을 때도 쓴다.</summary>
    public static void Tell(HWND owner, string text, string close)
    {
        fixed (char* title = App.Name, content = text, label = close)
        {
            var b = new TASKDIALOG_BUTTON { nButtonID = (int)MESSAGEBOX_RESULT.IDCANCEL, pszButtonText = label };
            var c = new TASKDIALOGCONFIG { cbSize = (uint)Marshal.SizeOf<TASKDIALOGCONFIG>(), hwndParent = Alive(owner), dwFlags = TASKDIALOG_FLAGS.TDF_ALLOW_DIALOG_CANCELLATION | TASKDIALOG_FLAGS.TDF_POSITION_RELATIVE_TO_WINDOW | TASKDIALOG_FLAGS.TDF_SIZE_TO_CONTENT, pszWindowTitle = title, pszContent = content, cButtons = 1, pButtons = &b };
            PInvoke.TaskDialogIndirect(c);
        }
    }
}
