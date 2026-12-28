using Microsoft.Win32;
using Windows.Win32;
using Windows.Win32.Graphics.Gdi;
using Windows.Win32.UI.Accessibility;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>사용자가 Windows에 정해 둔 모양</summary>
/// <param name="Dark">앱의 밝기</param>
/// <param name="DarkBar">작업 표시줄의 밝기. 알림 영역 아이콘은 이것을 따른다.</param>
internal sealed record Theme(bool Dark, bool DarkBar, bool Contrast, bool Still)
{
    public int Paper { get; init; }
    private Theme WithPaper(string id) => Contrast ? this : this with { Paper = Presentation.Paper(id, Dark) };

    // Windows 고대비와 작업 표시줄은 사용자가 지정한 시스템 색을 유지한다.
    public Theme ForApp(string appearance) => Contrast || appearance is not ("light" or "dark")
        ? this : this with { Dark = appearance == "dark" };

    // 동기화는 연결이 유지되는 동안 화면에만 적용한다. 설정 파일과 시스템 고대비는 바꾸지 않는다.
    public (string Skin, bool Synced, Theme Window) Resolve(Settings settings, string? remote, bool? dark)
    {
        if (settings.Skin == "tablet" && Presentation.HasSkin(remote) && dark is { } shade)
            return (remote!, true, ForApp(shade ? "dark" : "light").WithPaper(remote!));
        var mode = settings.Appearance;
        if (mode == "preset" && settings.Skin != "tablet") mode = Presentation.IsDark(settings.Skin) ? "dark" : "light";
        var window = ForApp(mode);
        var id = settings.Skin == "tablet" ? (window.Dark ? "space" : "silver") : settings.Skin;
        return (id, false, window.WithPaper(id));
    }

    public static unsafe Theme Read()
    {
        using var k = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize");
        bool Light(string name) => k?.GetValue(name) is not int v || v != 0;
        var c = new HIGHCONTRASTW { cbSize = (uint)sizeof(HIGHCONTRASTW) }; Windows.Win32.Foundation.BOOL moves = true;
        var contrast = PInvoke.SystemParametersInfo(SYSTEM_PARAMETERS_INFO_ACTION.SPI_GETHIGHCONTRAST, c.cbSize, &c, 0) && (c.dwFlags & HIGHCONTRASTW_FLAGS.HCF_HIGHCONTRASTON) != 0;
        if (!PInvoke.SystemParametersInfo(SYSTEM_PARAMETERS_INFO_ACTION.SPI_GETCLIENTAREAANIMATION, 0, &moves, 0)) moves = true;
        // 고대비에서는 밝기 설정이 아니라 고른 색이 바탕을 정한다.
        if (contrast) { var c1 = PInvoke.GetSysColor(SYS_COLOR_INDEX.COLOR_WINDOW); var dark = (c1 & 0xFF) * 3 + (c1 >> 8 & 0xFF) * 6 + (c1 >> 16 & 0xFF) < 1280; return new Theme(dark, dark, true, !moves); }
        return new Theme(!Light("AppsUseLightTheme"), !Light("SystemUsesLightTheme"), false, !moves);
    }
}

/// <summary>로그인할 때 시작하기. 사용자 자신의 시작 목록에만 적는다.</summary>
/// <param name="root">사용자의 레지스트리에서 Windows의 설정이 있는 자리</param>
/// <param name="exe">시작할 때 켤 파일</param>
internal sealed class Startup(string root, string exe)
{
    /// <summary>지금 돌고 있는 이 파일</summary>
    public static readonly Startup Mine = new(@"Software\Microsoft\Windows\CurrentVersion", Environment.ProcessPath!);
    private string Run => root + @"\Run";
    private string Allowed => root + @"\Explorer\StartupApproved\Run";
    private string Command => $"\"{exe}\" --background";

    /// <summary>시작 목록에 이 실행 파일이 있고, 작업 관리자에서 꺼 두지도 않았다.</summary>
    public bool On
    {
        get
        {
            using var k = Registry.CurrentUser.OpenSubKey(Run);
            if (k?.GetValue(App.Id) is not string s || !s.Equals(Command, StringComparison.OrdinalIgnoreCase)) return false;
            using var a = Registry.CurrentUser.OpenSubKey(Allowed);
            return a?.GetValue(App.Id) is not byte[] { Length: > 0 } b || (b[0] & 1) == 0;
        }
        set
        {
            using var k = Registry.CurrentUser.CreateSubKey(Run);
            if (value) k.SetValue(App.Id, Command); else k.DeleteValue(App.Id, false);
            using var a = Registry.CurrentUser.OpenSubKey(Allowed, writable: true);
            a?.DeleteValue(App.Id, false);
        }
    }
}
