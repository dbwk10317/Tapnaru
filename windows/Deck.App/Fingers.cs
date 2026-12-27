using System.Runtime.InteropServices;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.Input.KeyboardAndMouse;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>
/// 기록 창이 떠 있는 동안 누른 조합을 받는다. 그동안 누른 키는 앱에 가지 않는다.
/// 훅은 모든 키 입력이 지나는 길목이라 따로 스레드를 두고 아주 짧게만 머문다.
/// </summary>
internal sealed unsafe class Recorder : IDisposable
{
    private readonly Loop loop = new Loop("기록", ApartmentState.MTA, ThreadPriority.Highest).Start();
    private readonly HOOKPROC hook;
    private readonly Action<string> captured;
    private readonly Combination keys = new();
    private HHOOK handle;

    /// <param name="captured">누른 조합. 훅의 스레드에서 부르므로 곧바로 돌아와야 한다.</param>
    public Recorder(Action<string> captured) { this.captured = captured; hook = Pressed; }
    public void Dispose() { Listen(false); loop.Dispose(); }

    public void Listen(bool on) => loop.Post(() =>
    {
        if (on == (handle != default)) return;
        if (!on) { PInvoke.UnhookWindowsHookEx(handle); handle = default; return; }
        keys.Reset(Typist.Held());
        handle = PInvoke.SetWindowsHookEx(WINDOWS_HOOK_ID.WH_KEYBOARD_LL, hook, (HINSTANCE)NativeLibrary.GetMainProgramHandle(), 0);
    });

    private LRESULT Pressed(int code, WPARAM w, LPARAM l)
    {
        if (code < 0) return PInvoke.CallNextHookEx(handle, code, w, l);
        var k = (KBDLLHOOKSTRUCT*)l.Value;
        if (k->dwExtraInfo == Typist.Mark) return PInvoke.CallNextHookEx(handle, code, w, l);
        var up = (k->flags & KBDLLHOOKSTRUCT_FLAGS.LLKHF_UP) != 0;
        // 기록하기 전부터 눌려 있던 키를 떼는 것은 앱도 알아야 한다. 막으면 앱에는 눌린 채로 남는다.
        var (swallow, chord) = keys.Feed((ushort)k->vkCode, (k->flags & KBDLLHOOKSTRUCT_FLAGS.LLKHF_EXTENDED) != 0, up);
        if (chord is not null) captured(chord);
        return swallow ? new LRESULT(1) : PInvoke.CallNextHookEx(handle, code, w, l);
    }
}

/// <summary>눌린 키들을 조합 하나로 읽는다.</summary>
internal sealed class Combination
{
    private static readonly string[] Order = ["Ctrl", "Alt", "Shift", "Win"];
    private readonly HashSet<string> held = [];
    /// <summary>기록하기 전부터 눌려 있던 수정 키</summary>
    private readonly HashSet<string> before = [];
    private readonly HashSet<ushort> down = [];
    private bool alone;

    public void Reset(IEnumerable<string> already) { held.Clear(); before.Clear(); down.Clear(); alone = false; before.UnionWith(already); }

    /// <summary>Swallow면 앱에 보내지 않는다. Chord는 막 완성된 조합. 수정 키만 눌렀다 떼면 그 이름들이다.</summary>
    public (bool Swallow, string? Chord) Feed(ushort vk, bool extended, bool up)
    {
        if (Modifier(vk) is { } m)
        {
            if (!up) { if (before.Contains(m)) return (true, null); held.Add(m); alone = true; return (true, null); }
            if (before.Remove(m)) return (false, null);
            var only = alone && held.Contains(m) ? string.Join('+', Order.Where(held.Contains)) : null;
            held.Remove(m); alone = false;
            return (true, only);
        }
        if (up) return (down.Remove(vk), null);
        alone = false;
        if (!down.Add(vk)) return (true, null);                                          // 누르고 있어 되풀이됐다.
        // 이름이 없는 키(한/영, 음량 같은 것)는 기록하지 않고 그대로 보낸다.
        if (Keys.Name(vk, extended) is not { } key) { down.Remove(vk); return (false, null); }
        return (true, string.Join('+', Order.Where(held.Contains).Append(key)));
    }
    private static string? Modifier(ushort vk) => (VIRTUAL_KEY)vk switch
    {
        VIRTUAL_KEY.VK_CONTROL or VIRTUAL_KEY.VK_LCONTROL or VIRTUAL_KEY.VK_RCONTROL => "Ctrl", VIRTUAL_KEY.VK_MENU or VIRTUAL_KEY.VK_LMENU or VIRTUAL_KEY.VK_RMENU => "Alt",
        VIRTUAL_KEY.VK_SHIFT or VIRTUAL_KEY.VK_LSHIFT or VIRTUAL_KEY.VK_RSHIFT => "Shift", VIRTUAL_KEY.VK_LWIN or VIRTUAL_KEY.VK_RWIN => "Win", _ => null,
    };
}
