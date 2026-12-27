using System.Runtime.InteropServices;
using Deck.Pc;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.Accessibility;
using Windows.Win32.UI.Input.KeyboardAndMouse;
using Windows.Win32.UI.WindowsAndMessaging;
using static Windows.Win32.UI.Accessibility.UIA_CONTROLTYPE_ID;

namespace Deck.Tests;

/// <summary>문자 키가 글자로 들어가는 자리를 알아내는 규칙. 창은 보이지 않게 만들고 초점도 옮기지 않는다.</summary>
[TestClass]
public sealed unsafe class EyesTests
{
    [TestMethod(DisplayName = "접근성 정보로 글자를 받는 자리를 가린다")]
    public void Kinds()
    {
        // 고치는 틀이 있으면 읽는 틀도 있다.
        void Is(bool want, UIA_CONTROLTYPE_ID kind, string? made, bool edit, bool? locked, string what, bool text = false) => Assert.AreEqual(want, Eyes.Writes(kind, made, text || edit, edit, locked), what);
        // Chromium: ax_platform_node_win.cc, ax_platform_node_delegate_utils_win.cc
        Is(false, UIA_DocumentControlTypeId, "Chrome", true, true, "읽기만 하는 웹 문서"); Is(true, UIA_DocumentControlTypeId, "Chrome", true, false, "통째로 고치는 웹 문서"); Is(true, UIA_EditControlTypeId, "Chrome", true, false, "입력 칸");
        Is(true, UIA_GroupControlTypeId, "Chrome", true, null, "글을 고칠 수 있게 한 구역"); Is(true, UIA_ComboBoxControlTypeId, "Chrome", true, false, "검색어를 고르는 입력 칸"); Is(true, UIA_ComboBoxControlTypeId, "Chrome", false, false, "펼침 목록은 글자로 고른다");
        Is(false, UIA_SliderControlTypeId, "Chrome", false, false, "막대"); Is(false, UIA_CheckBoxControlTypeId, "Chrome", false, false, "확인란"); Is(false, UIA_ButtonControlTypeId, "Chrome", false, false, "값이 있는 단추"); Is(false, UIA_TextControlTypeId, "Chrome", false, null, "그냥 글"); Is(true, UIA_TextControlTypeId, "Chrome", true, null, "글을 고칠 수 있게 한 제목"); Is(true, UIA_ListItemControlTypeId, "Chrome", true, null, "글을 고칠 수 있게 한 목록의 줄"); Is(false, UIA_ListItemControlTypeId, "Chrome", false, null, "목록의 줄"); Is(false, UIA_HyperlinkControlTypeId, "Chrome", false, true, "링크");
        // Qt: qwindowsuiamainprovider.cpp. 글자가 아닌 모든 것에 고칠 수 있는 값이 있다.
        foreach (var k in new[] { UIA_GroupControlTypeId, UIA_CustomControlTypeId, UIA_PaneControlTypeId, UIA_WindowControlTypeId, UIA_TreeItemControlTypeId, UIA_ButtonControlTypeId, UIA_SliderControlTypeId, UIA_ImageControlTypeId, UIA_TableControlTypeId }) Is(false, k, "Qt", false, false, $"Qt {k}");
        foreach (var k in new[] { UIA_EditControlTypeId, UIA_SpinnerControlTypeId, UIA_ComboBoxControlTypeId, UIA_DataItemControlTypeId }) Is(true, k, "Qt", false, false, $"Qt {k}");
        // 그 밖의 앱. 표의 칸처럼 바로 쓸 수 있는 자리도 글자 칸이고, 무엇인지 모르는 자리는 고칠 수 있다고 하면 믿는다.
        Is(true, UIA_DataItemControlTypeId, "Win32", false, false, "표의 칸"); Is(false, UIA_DataItemControlTypeId, "Win32", false, true, "읽기만 하는 표의 칸"); Is(true, UIA_CustomControlTypeId, "WPF", false, false, "모르는 자리"); Is(false, UIA_CustomControlTypeId, "WPF", false, null, "그림판");
        Is(false, UIA_PaneControlTypeId, "Win32", false, null, "그냥 창"); Is(true, UIA_DocumentControlTypeId, "Win32", true, null, "값을 알려 주지 않는 문서"); Is(true, UIA_DocumentControlTypeId, "WPF", false, null, "WPF의 글 상자", text: true); Is(false, UIA_DocumentControlTypeId, "WPF", false, null, "글을 알려 주지 않는 문서"); Is(false, UIA_TextControlTypeId, "XAML", false, null, "고를 수만 있는 글", text: true); Is(false, default, null, false, null, "아무것도 알려 주지 않는 것");
    }

    [TestMethod(DisplayName = "글자를 조합하는 입력기가 깔려 있는지 안다")]
    public void Composes()
    {
        var all = new HKL[PInvoke.GetKeyboardLayoutList(0, null)]; fixed (HKL* p = all) PInvoke.GetKeyboardLayoutList(all.Length, p); var shown = string.Join(' ', all.Select(k => $"{(nint)k.Value & 0xFFFF:X4}")); Console.WriteLine(shown);
        Assert.AreEqual(all.Any(k => ((nint)k.Value & 0xFFFF) is 0x0412 or 0x0411 or 0x0804 or 0x0404 or 0x0C04 or 0x1404 or 0x1004), Eyes.Composes(), shown);
    }

    [TestMethod(DisplayName = "Windows의 컨트롤이 실제로 알려 주는 것으로 글자를 받는지 안다")]
    public void Controls()
    {
        using var loop = new Loop("컨트롤", ApartmentState.STA).Start(); using var ready = new ManualResetEventSlim(); using var eyes = new Eyes(); Pane? pane = null; var made = new Dictionary<string, HWND>();
        loop.Post(() =>
        {
            ((delegate* unmanaged<void>)NativeLibrary.GetExport(NativeLibrary.Load("comctl32.dll"), "InitCommonControls"))();
            pane = new Pane((_, _, _) => null);
            // 고르기만 하는 펼침 목록은 CBS_DROPDOWNLIST(3), 쓸 수 있는 것은 CBS_DROPDOWN(2)
            foreach (var (name, kind, style) in new (string, string, uint)[] { ("글자", "EDIT", 0), ("여러 줄", "EDIT", 4), ("목록", "LISTBOX", 0), ("단추", "BUTTON", 0), ("막대", "msctls_trackbar32", 0), ("진행", "msctls_progress32", 0), ("고르기", "COMBOBOX", 3), ("쓰고 고르기", "COMBOBOX", 2), ("나무", "SysTreeView32", 0) })
                fixed (char* k = kind) made[name] = PInvoke.CreateWindowEx(0, k, null, WINDOW_STYLE.WS_CHILD | (WINDOW_STYLE)style, 0, 0, 80, 20, pane.Handle, default, default, null);
            made["빈 창"] = pane.Handle; ready.Set();
        });
        Assert.IsTrue(ready.Wait(Vectors.Ample)); Assert.IsTrue(made.Values.All(h => !h.IsNull), string.Join(' ', made.Where(m => m.Value.IsNull).Select(m => m.Key)));
        var writes = string.Join(' ', made.Select(m => $"{m.Key}={eyes.Of(m.Value) switch { true => "예", false => "아니요", null => "모름" }}")); Console.WriteLine(writes);
        foreach (var (name, want) in new[] { ("글자", true), ("여러 줄", true), ("목록", false), ("단추", false), ("막대", false), ("진행", false), ("나무", false), ("빈 창", false) }) Assert.AreEqual(want, eyes.Of(made[name]), $"{name}: {writes}");
        Assert.IsNull(eyes.Of(default)); using var gone = new ManualResetEventSlim(); loop.Post(() => { pane!.Dispose(); gone.Set(); }); Assert.IsTrue(gone.Wait(Vectors.Ample));
    }
}
