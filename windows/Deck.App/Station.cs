using System.Runtime.InteropServices;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.System.Power;
using Windows.Win32.System.RemoteDesktop;
using Windows.Win32.UI.Input.KeyboardAndMouse;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>이 컴퓨터의 시계, 잠금, 화면, 전원</summary>
internal static unsafe class Station
{
    /// <summary>절전한 시간까지 흐르는 단조 시계(ms)</summary>
    public static long Now() { PInvoke.QueryInterruptTimePrecise(out var t); return (long)(t / 10_000); }

    /// <summary>desktop 또는 laptop. 배터리가 있으면 노트북이다.</summary>
    public static string Form { get; } = PInvoke.GetSystemPowerStatus(out var s) && s.BatteryFlag != 255 && (s.BatteryFlag & 128) == 0 ? "laptop" : "desktop";

    private static readonly uint Session = PInvoke.ProcessIdToSessionId(PInvoke.GetCurrentProcessId(), out var s) ? s : 0;
    /// <summary>화면이 잠겼거나, 다른 사용자나 원격 접속에 넘어가 이 컴퓨터의 화면과 키보드가 우리 것이 아니다. 0.4ms쯤 걸린다.</summary>
    public static bool Locked()
    {
        const int Lock = 0;                                                              // WTS_SESSIONSTATE_LOCK. 문서와 달리 Windows 8부터 0이 잠김이다.
        if (PInvoke.WTSGetActiveConsoleSessionId() != Session) return true;
        PWSTR p; uint n;
        if (!PInvoke.WTSQuerySessionInformation(default, PInvoke.WTS_CURRENT_SESSION, WTS_INFO_CLASS.WTSSessionInfoEx, &p, &n)) return false;
        try
        {
            if (n < sizeof(WTSINFOEXW)) return false;
            var i = &((WTSINFOEXW*)p.Value)->Data.WTSInfoExLevel1;
            return i->SessionFlags == Lock || i->SessionState != WTS_CONNECTSTATE_CLASS.WTSActive;
        }
        finally { PInvoke.WTSFreeMemory(p.Value); }
    }

    /// <summary>화면이 꺼지고 켜지는 것을 이 창에 알려 달라고 한다. 부탁하자마자 지금 상태가 한 번 온다.</summary>
    public static IDisposable PowerOf(HWND window) => PInvoke.RegisterPowerSettingNotification(new Borrowed((nint)window.Value), PInvoke.GUID_CONSOLE_DISPLAY_STATE, REGISTER_NOTIFICATION_FLAGS.DEVICE_NOTIFY_WINDOW_HANDLE);
    private sealed class Borrowed : SafeHandle { public Borrowed(nint h) : base(0, false) => handle = h; public override bool IsInvalid => handle == 0; protected override bool ReleaseHandle() => true; }
    /// <summary>WM_POWERBROADCAST의 값에서 화면이 켜졌는지 읽는다. 다른 알림이면 null</summary>
    public static bool? Display(nint setting) => ((POWERBROADCAST_SETTING*)setting) is var s && s->PowerSetting == PInvoke.GUID_CONSOLE_DISPLAY_STATE ? s->Data[0] != 0 : null;

    /// <summary>마지막으로 입력이 있었던 때(GetTickCount와 같은 시계)</summary>
    public static uint LastInput() { var i = new LASTINPUTINFO { cbSize = (uint)sizeof(LASTINPUTINFO) }; return PInvoke.GetLastInputInfo(ref i) ? i.dwTime : 0; }
}
