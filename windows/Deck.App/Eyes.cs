using System.Runtime.InteropServices;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.System.Com;
using Windows.Win32.UI.Accessibility;
using Windows.Win32.UI.Input.KeyboardAndMouse;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>앞에 있는 앱에 글자를 쓰는 중인지, 한글 상태인지</summary>
/// <param name="Ime">입력기가 문자 키를 가로챈다.</param>
/// <param name="Known">앱이 답했다. 아니면 앱이 바쁘거나 멈춘 것이다.</param>
/// <param name="Hangul">가로채는 것이 한글 입력기다. 한영 키로 잠깐 영문으로 바꿀 수 있다.</param>
internal readonly record struct Sight(bool Text, bool Ime, bool Known, bool Hangul = false)
{
    public static readonly Sight Mute = new(true, false, false);
}

/// <summary>
/// 글자 칸에 있는지 알아내는 방법은 앱마다 다르다.
///
/// Blender와 Resolve는 글자 칸이 열린 동안에만 창에 입력기를 붙인다. 입력기가 붙은 창은 문장 모드가 0이 아니다.
/// 이름 바꾸기, 검색, 3D 글자 편집, 텍스트 편집기, 콘솔에서 모두 그렇다. 숫자 칸과 펼친 메뉴는 구별하지 못한다.
/// 입력기가 하나도 없는 컴퓨터(영문 자판만 쓴다)에서는 문장 모드가 늘 0이다. 그때 Resolve는 접근성 정보로 안다. Blender는 아무것도 알려 주지 않아 알 수 없다.
///
/// 다른 앱은 커서와 창의 종류를 보고, 그래도 모르면 접근성 정보에 묻는다. 접근성 정보는 앱이 답을 만드느라 느릴 수 있다.
/// 끝내 모르면 모른다고 한다. 문자 키는 아는 때에만 누른다.
/// </summary>
internal sealed unsafe class Eyes : IDisposable
{
    /// <summary>누르기 직전에 기다리는 시간. 뒤에서 살필 때는 답이 느린 앱도 알 수 있도록 넉넉히 기다린다.</summary>
    private const int Patience = 150;
    public const int Calm = 1000;
    private const nuint SentenceMode = 3, ConversionMode = 1;
    /// <summary>한국어 자판의 언어 번호(LANGID)</summary>
    private const nuint Korean = 0x0412;
    private static readonly HashSet<string> Detaching = ["blender", "resolve"];
    private readonly Loop asker = new Loop("접근성", ApartmentState.MTA).Start();
    private IUIAutomation? automation;
    private IUIAutomationCacheRequest? wanted;
    /// <summary>지금 묻고 있는 것. 앱이 바쁘면 물음이 쌓이므로 한 번에 하나만 묻는다.</summary>
    private Answer? asking;

    public void Dispose() => asker.Dispose();

    /// <summary>지금 물어본다. 앱이 바쁘면 정해 둔 만큼만 기다린다. 어느 스레드에서나 부를 수 있다.</summary>
    public Sight Look(Foreground.Ahead a, string? pack, int patience = Patience)
    {
        var until = Environment.TickCount64 + patience;
        var g = new GUITHREADINFO { cbSize = (uint)sizeof(GUITHREADINFO) };
        if (!PInvoke.GetGUIThreadInfo(a.Thread, &g)) return Sight.Mute;
        var focus = g.hwndFocus.IsNull ? a.Inside : g.hwndFocus;
        var editor = PInvoke.ImmGetDefaultIMEWnd(focus);
        var text = !g.hwndCaret.IsNull || Writes(Foreground.ClassOf(focus));
        if (pack is not null && Detaching.Contains(pack))
        {
            if (Ask(editor, SentenceMode, until) is not { } mode) return Sight.Mute;
            text |= mode != 0;
            // 입력기가 붙지 않은 창에서는 한글 상태여도 키가 그대로 들어간다.
            if (!text) return pack != "resolve" || Composes() ? new Sight(false, false, true) : Focused(a.Process?.Id ?? a.Key.Process, focus, until) is { } open ? new Sight(open, false, true) : Sight.Mute;
        }
        if (Ask(editor, ConversionMode, until) is not { } conversion) return Sight.Mute;
        if (!text && (pack is null || !Detaching.Contains(pack)))
        {
            if (Focused(a.Process?.Id ?? a.Key.Process, focus, until) is not { } writes) return Sight.Mute;
            text = writes;
        }
        var ime = (conversion & 1) != 0;
        return new Sight(text, ime, true, ime && ((nuint)(nint)PInvoke.GetKeyboardLayout(PInvoke.GetWindowThreadProcessId(focus, null)).Value & 0xFFFF) == Korean);
    }

    /// <summary>입력기 창에 묻는다. 답이 없으면 null</summary>
    private static nuint? Ask(HWND ime, nuint what, long until)
    {
        if (ime.IsNull) return 0;
        nuint r; var left = until - Environment.TickCount64;
        if (left <= 0) return null;
        return PInvoke.SendMessageTimeout(ime, PInvoke.WM_IME_CONTROL, what, 0, SEND_MESSAGE_TIMEOUT_FLAGS.SMTO_ABORTIFHUNG | SMTO_BLOCK, (uint)left, &r) == 0 ? null : r;
    }
    private const SEND_MESSAGE_TIMEOUT_FLAGS SMTO_BLOCK = SEND_MESSAGE_TIMEOUT_FLAGS.SMTO_BLOCK;

    /// <summary>글자를 조합하는 입력기(한국어, 일본어, 중국어)가 하나라도 깔려 있는가. ImmIsIME은 Windows 11에서 영문 자판에도 참이라고 한다.</summary>
    internal static bool Composes()
    {
        var all = new HKL[PInvoke.GetKeyboardLayoutList(0, null)]; int n; fixed (HKL* p = all) n = PInvoke.GetKeyboardLayoutList(all.Length, p);
        return all.AsSpan(0, n).ToArray().Any(k => ((nint)k.Value & 0x3FF) is 0x12 or 0x11 or 0x04);
    }

    private static bool Writes(string c) => c.Equals("Edit", StringComparison.OrdinalIgnoreCase) || c.StartsWith("RichEdit", StringComparison.OrdinalIgnoreCase) || c.StartsWith("RICHEDIT", StringComparison.OrdinalIgnoreCase) || c is "Scintilla" or "_WwG";

    /// <summary>접근성 정보로 초점이 글자 칸에 있는지 본다. 제때 답하지 않으면 null</summary>
    private bool? Focused(uint process, HWND focus, long until)
    {
        var mine = new Answer();
        // 뒤에서 미리 살피는 물음과 겹칠 수 있다. 그 답은 지금 것이 아니므로 끝나기를 기다렸다가 새로 묻는다.
        while (Interlocked.CompareExchange(ref asking, mine, null) is { } other)
            if (until - Environment.TickCount64 is not (> 0 and var left) || !other.Done.Wait((int)left)) return null;
        asker.Post(() => { try { mine.Value = Writing(process, focus); } catch (Exception e) when (e is COMException or InvalidCastException or UnauthorizedAccessException) { } finally { Volatile.Write(ref asking, null); mine.Done.Set(); } });
        return mine.Done.Wait((int)Math.Max(1, until - Environment.TickCount64)) ? mine.Value : null;
    }
    private sealed class Answer { public bool? Value; public readonly ManualResetEventSlim Done = new(); }

    private bool? Writing(uint process, HWND focus)
    {
        // 앱 안에 띄운 웹 화면은 다른 프로세스가 맡는다. 그때는 키를 받는 창의 프로세스가 답한다.
        uint owner; PInvoke.GetWindowThreadProcessId(focus, &owner);
        if (Read(a => a.GetFocusedElementBuildCache(wanted!)) is { } f) return f.Process == process || f.Process == owner ? f.Writes : null;
        // 초점을 알려 주지 않는 앱이면 키를 받는 창 자체를 본다.
        return Of(focus);
    }
    /// <summary>그 창이 글자를 받는가. 알 수 없으면 null</summary>
    internal bool? Of(HWND window) => window.IsNull ? null : Read(a => a.ElementFromHandleBuildCache(window, wanted!))?.Writes;

    /// <summary>필요한 것을 한 번에 받아 온다. 하나씩 물으면 그때마다 앱이 하던 일을 멈춘다.</summary>
    private (uint Process, bool Writes)? Read(Func<IUIAutomation, IUIAutomationElement?> find)
    {
        if (automation is null)
        {
            var a = (IUIAutomation)new CUIAutomation(); wanted = a.CreateCacheRequest(); wanted.AutomationElementMode = AutomationElementMode.AutomationElementMode_None;
            foreach (var p in (ReadOnlySpan<UIA_PROPERTY_ID>)[UIA_PROPERTY_ID.UIA_ProcessIdPropertyId, UIA_PROPERTY_ID.UIA_ControlTypePropertyId, UIA_PROPERTY_ID.UIA_FrameworkIdPropertyId, UIA_PROPERTY_ID.UIA_IsTextPatternAvailablePropertyId, UIA_PROPERTY_ID.UIA_IsTextEditPatternAvailablePropertyId, UIA_PROPERTY_ID.UIA_IsValuePatternAvailablePropertyId, UIA_PROPERTY_ID.UIA_ValueIsReadOnlyPropertyId]) wanted.AddProperty(p);
            automation = a;
        }
        if (find(automation) is not { } e) return null;
        try
        {
            bool Is(UIA_PROPERTY_ID p) => e.GetCachedPropertyValue(p) is true;
            return ((uint)(e.GetCachedPropertyValue(UIA_PROPERTY_ID.UIA_ProcessIdPropertyId) as int? ?? 0), Writes((UIA_CONTROLTYPE_ID)(e.GetCachedPropertyValue(UIA_PROPERTY_ID.UIA_ControlTypePropertyId) as int? ?? 0), e.GetCachedPropertyValue(UIA_PROPERTY_ID.UIA_FrameworkIdPropertyId) as string,
                Is(UIA_PROPERTY_ID.UIA_IsTextPatternAvailablePropertyId), Is(UIA_PROPERTY_ID.UIA_IsTextEditPatternAvailablePropertyId), Is(UIA_PROPERTY_ID.UIA_IsValuePatternAvailablePropertyId) ? Is(UIA_PROPERTY_ID.UIA_ValueIsReadOnlyPropertyId) : null));
        }
        finally { Marshal.FinalReleaseComObject(e); }                                    // 1초에 여덟 번 묻는다. 앱 쪽의 자료를 쌓아 두지 않는다.
    }

    /// <summary>
    /// 접근성 정보가 말하는 그 자리에 문자 키가 글자로 들어가는가. 고를 것을 바꾸는 펼침 목록과 숫자 칸도 글자 칸으로 본다.
    ///
    /// 웹 화면(Chromium)은 읽기만 하는 문서에도 글자를 고치는 틀을 붙이고, 막대와 단추에도 고칠 수 있는 값이 있다고 한다. 글을 고칠 수 있게 한 제목과 목록의 줄에는 고치는 틀만 있다.
    /// WPF의 글 상자(RichTextBox)는 읽는 틀만 알려 준다. 읽기만 하는 글과 구별할 수 없으므로 글자를 받는 것으로 본다.
    /// Qt는 글자가 아닌 모든 것에 고칠 수 있는 값이 있다고 한다. 그림을 그리는 자리도 그렇다. 그래서 종류를 함께 본다.
    /// </summary>
    /// <param name="framework">화면을 만든 도구의 이름</param>
    /// <param name="text">글자를 읽는 틀이 있는가</param>
    /// <param name="edit">글자를 고치는 틀이 있는가</param>
    /// <param name="locked">값이 있으면 읽기만 하는 값인가. 값이 없으면 null</param>
    internal static bool Writes(UIA_CONTROLTYPE_ID kind, string? framework, bool text, bool edit, bool? locked) => kind switch
    {
        UIA_CONTROLTYPE_ID.UIA_EditControlTypeId => true,
        UIA_CONTROLTYPE_ID.UIA_DocumentControlTypeId => locked is { } fixedText ? !fixedText : edit || text,
        _ when framework == "Qt" => edit || locked == false && kind is UIA_CONTROLTYPE_ID.UIA_ComboBoxControlTypeId or UIA_CONTROLTYPE_ID.UIA_SpinnerControlTypeId or UIA_CONTROLTYPE_ID.UIA_DataItemControlTypeId,
        _ when Mute.Contains(kind) => edit,
        _ => edit || locked == false,
    };
    /// <summary>고칠 수 있는 값이 있어도 글자를 받지 않는 것. 글자를 고치는 틀이 있으면 받는다.</summary>
    private static readonly HashSet<UIA_CONTROLTYPE_ID> Mute =
    [
        UIA_CONTROLTYPE_ID.UIA_ButtonControlTypeId, UIA_CONTROLTYPE_ID.UIA_SplitButtonControlTypeId, UIA_CONTROLTYPE_ID.UIA_CheckBoxControlTypeId, UIA_CONTROLTYPE_ID.UIA_RadioButtonControlTypeId, UIA_CONTROLTYPE_ID.UIA_HyperlinkControlTypeId, UIA_CONTROLTYPE_ID.UIA_ImageControlTypeId, UIA_CONTROLTYPE_ID.UIA_TextControlTypeId,
        UIA_CONTROLTYPE_ID.UIA_SliderControlTypeId, UIA_CONTROLTYPE_ID.UIA_ScrollBarControlTypeId, UIA_CONTROLTYPE_ID.UIA_ProgressBarControlTypeId, UIA_CONTROLTYPE_ID.UIA_ThumbControlTypeId, UIA_CONTROLTYPE_ID.UIA_SeparatorControlTypeId, UIA_CONTROLTYPE_ID.UIA_ToolTipControlTypeId,
        UIA_CONTROLTYPE_ID.UIA_ListControlTypeId, UIA_CONTROLTYPE_ID.UIA_ListItemControlTypeId, UIA_CONTROLTYPE_ID.UIA_TreeControlTypeId, UIA_CONTROLTYPE_ID.UIA_TreeItemControlTypeId, UIA_CONTROLTYPE_ID.UIA_TabControlTypeId, UIA_CONTROLTYPE_ID.UIA_TabItemControlTypeId,
        UIA_CONTROLTYPE_ID.UIA_MenuControlTypeId, UIA_CONTROLTYPE_ID.UIA_MenuBarControlTypeId, UIA_CONTROLTYPE_ID.UIA_MenuItemControlTypeId, UIA_CONTROLTYPE_ID.UIA_ToolBarControlTypeId, UIA_CONTROLTYPE_ID.UIA_StatusBarControlTypeId, UIA_CONTROLTYPE_ID.UIA_TitleBarControlTypeId, UIA_CONTROLTYPE_ID.UIA_WindowControlTypeId,
    ];
}
