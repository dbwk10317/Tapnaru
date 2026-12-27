using System.Runtime.InteropServices;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.Input.KeyboardAndMouse;

namespace Deck.Pc;

/// <summary>키를 넣는다. 한 조합을 한 번에 넣으므로 사이에 다른 입력이 끼어들지 않고, 눌린 채 남지 않는다.</summary>
internal static unsafe class Typist
{
    /// <summary>우리가 넣은 입력이라는 표시. 기록 창과 활동 감지가 이것을 보고 건너뛴다.</summary>
    public static readonly nuint Mark = 0x4445434B;
    private static readonly (string Name, int[] Keys)[] Modifiers =
        [("Ctrl", [(int)VIRTUAL_KEY.VK_CONTROL]), ("Alt", [(int)VIRTUAL_KEY.VK_MENU]), ("Shift", [(int)VIRTUAL_KEY.VK_SHIFT]), ("Win", [(int)VIRTUAL_KEY.VK_LWIN, (int)VIRTUAL_KEY.VK_RWIN])];

    /// <summary>우리가 마지막으로 입력을 넣은 때(GetTickCount와 같은 시계). 실제 키보드의 입력과 구별하는 데 쓴다.</summary>
    public static uint LastAt { get; private set; }

    /// <summary>실제로 눌려 있는 수정 키</summary>
    public static IReadOnlyList<string> Held() => [.. Modifiers.Where(m => m.Keys.Any(k => PInvoke.GetAsyncKeyState(k) < 0)).Select(m => m.Name)];

    private static readonly Lock Trying = new();
    /// <summary>
    /// 다른 프로그램이 전역 단축키로 등록해 둔 조합인가. 그런 조합은 앞에 있는 앱에 닿지 않고 그 프로그램이 받는다(그래픽 카드의 오버레이가 가져가는 Alt+Z처럼).
    /// 등록해 보고 곧바로 거두는 것이 알아내는 유일한 길이다. 백만분의 2초쯤 걸린다. Win이 든 조합은 Windows가 받으라고 누르는 것이므로 보지 않는다.
    /// </summary>
    public static bool Taken(Chord c)
    {
        var key = Keys.Of(c.Key); var function = key.Vk is >= (ushort)VIRTUAL_KEY.VK_F1 and <= (ushort)VIRTUAL_KEY.VK_F24; HOT_KEY_MODIFIERS mods = 0;
        foreach (var m in c.Mods) switch (m) { case "Ctrl": mods |= HOT_KEY_MODIFIERS.MOD_CONTROL; break; case "Alt": mods |= HOT_KEY_MODIFIERS.MOD_ALT; break; case "Shift": mods |= HOT_KEY_MODIFIERS.MOD_SHIFT; break; default: return false; }
        // 글자는 Shift와 함께라도 아무도 등록하지 않는다. 등록하면 글을 쓸 수 없다. F12와 Shift+F12는 디버거의 몫으로 늘 등록되어 있지만 앱에 그대로 닿는다.
        if ((mods & ~HOT_KEY_MODIFIERS.MOD_SHIFT) == 0 && (!function || key.Vk == (ushort)VIRTUAL_KEY.VK_F12)) return false;
        // 등록은 스레드마다 따로라서, 두 스레드가 함께 해 보면 서로를 다른 프로그램으로 안다.
        lock (Trying)
        {
            if (PInvoke.RegisterHotKey(default, 1, mods | HOT_KEY_MODIFIERS.MOD_NOREPEAT, key.Vk)) { PInvoke.UnregisterHotKey(default, 1); return false; }
            return Marshal.GetLastPInvokeError() == (int)WIN32_ERROR.ERROR_HOTKEY_ALREADY_REGISTERED;
        }
    }

    /// <summary>false면 Windows가 받지 않았다.</summary>
    /// <param name="hangul">한글 상태다. 글자로 조합되지 않고 단축키로 들어가도록 영문으로 바꿨다가 되돌린다. 셋을 한 번에 넣으므로 그 사이에 다른 입력이 끼지 않는다.</param>
    public static bool Press(Chord c, bool hangul = false) => Press([.. c.Mods.Append(c.Key).Select(Keys.Of)], hangul);

    public static bool Press(ReadOnlySpan<Keys.Code> keys, bool hangul = false)
    {
        var all = Plan(keys, hangul); var sent = Send(all);
        if (sent == all.Length) return true;
        // 일부만 들어갔다. 눌린 채 남은 것을 떼고 바꿔 둔 것을 되돌린다.
        if (Rest(all, sent) is { Length: > 0 } rest) _ = Send(rest);
        return false;
    }
    private static int Send(Step[] steps)
    {
        Span<INPUT> all = stackalloc INPUT[steps.Length];
        for (var i = 0; i < all.Length; i++) all[i] = Key(steps[i].Key, steps[i].Up);
        var sent = PInvoke.SendInput(all, sizeof(INPUT)); LastAt = unchecked((uint)Environment.TickCount);
        return (int)sent;
    }
    /// <summary>키 하나를 누르거나 뗀다.</summary>
    internal readonly record struct Step(Keys.Code Key, bool Up);
    private static readonly Keys.Code Hangul = new((ushort)VIRTUAL_KEY.VK_HANGUL, 0x72, false);
    /// <summary>차례로 누르고 거꾸로 뗀다. 한글 상태면 앞뒤로 한영 키를 한 번씩 누른다.</summary>
    internal static Step[] Plan(ReadOnlySpan<Keys.Code> keys, bool hangul)
    {
        var n = keys.Length; var edge = hangul ? 2 : 0; var all = new Step[2 * n + 2 * edge];
        for (var i = 0; i < n; i++) { all[edge + i] = new Step(keys[i], false); all[edge + 2 * n - 1 - i] = new Step(keys[i], true); }
        if (hangul) { all[0] = all[^2] = new Step(Hangul, false); all[1] = all[^1] = new Step(Hangul, true); }
        return all;
    }
    /// <summary>앞의 sent개만 들어갔을 때 이어서 넣어야 하는 것. 눌린 채 남은 키를 떼고, 영문으로 바꿔 두었으면 한글로 되돌린다.</summary>
    internal static Step[] Rest(Step[] all, int sent)
    {
        var down = new List<Keys.Code>();
        foreach (var s in all.AsSpan(0, sent)) if (s.Up) down.Remove(s.Key); else down.Add(s.Key);
        var rest = Enumerable.Reverse(down).Select(k => new Step(k, true));
        return [.. sent > 0 && all[0].Key == Hangul && sent <= all.Length - 2 ? rest.Concat(all[^2..]) : rest];
    }
    private static INPUT Key(Keys.Code k, bool up)
    {
        var i = new INPUT { type = INPUT_TYPE.INPUT_KEYBOARD };
        i.Anonymous.ki = new KEYBDINPUT
        {
            wVk = (VIRTUAL_KEY)k.Vk, wScan = k.Scan, dwExtraInfo = Mark,
            dwFlags = (k.Extended ? KEYBD_EVENT_FLAGS.KEYEVENTF_EXTENDEDKEY : 0) | (up ? KEYBD_EVENT_FLAGS.KEYEVENTF_KEYUP : 0),
        };
        return i;
    }

    /// <summary>아무 일도 하지 않는 입력. 이것을 넣은 프로그램에는 다른 창을 앞으로 가져올 자격이 생긴다.</summary>
    public static void Nudge()
    {
        Span<INPUT> none = [new INPUT { type = INPUT_TYPE.INPUT_MOUSE }]; none[0].Anonymous.mi.dwExtraInfo = Mark;
        _ = PInvoke.SendInput(none, sizeof(INPUT)); LastAt = unchecked((uint)Environment.TickCount);
    }
}
