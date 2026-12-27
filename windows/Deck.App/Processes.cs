using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.Security;
using Windows.Win32.System.Threading;

namespace Deck.Pc;

/// <summary>켜져 있는 프로그램 하나</summary>
/// <param name="Path">실행 파일. 알 수 없으면 빈 문자열</param>
/// <param name="Package">패키지 앱의 이름(AUMID). 보통 프로그램이면 null</param>
/// <param name="Higher">우리보다 높은 권한으로 돈다. Windows가 우리의 입력을 막는다.</param>
internal sealed record Process(uint Id, string Path, string? Package, bool Higher);

/// <summary>프로세스 번호 → 프로그램. 손잡이를 쥐고 있는 동안에는 번호가 다른 프로그램에 다시 쓰이지 않는다. 스레드마다 하나씩 쓴다.</summary>
internal sealed unsafe class Processes : IDisposable
{
    private const int Most = 256;
    private static readonly uint Mine = Level(PInvoke.GetCurrentProcess()) ?? 0;
    private readonly Dictionary<uint, (HANDLE Handle, Process Is)> open = [];

    public Process? Of(uint id)
    {
        if (id == 0) return null;
        if (open.TryGetValue(id, out var known))
        {
            if (PInvoke.WaitForSingleObject(known.Handle, 0) == WAIT_EVENT.WAIT_TIMEOUT) return known.Is;
            PInvoke.CloseHandle(known.Handle); open.Remove(id);
        }
        var h = PInvoke.OpenProcess(PROCESS_ACCESS_RIGHTS.PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_ACCESS_RIGHTS.PROCESS_SYNCHRONIZE, false, id);
        if (h.IsNull) return new Process(id, "", null, true);                          // 열어 볼 수도 없는 프로그램에는 보내지 않는다.
        var p = new Process(id, PathOf(h), PackageOf(h), Level(h) is not { } level || level > Mine);
        if (open.Count >= Most) Trim();
        open[id] = (h, p);
        return p;
    }
    /// <summary>끝난 프로그램부터 놓는다. 그래도 많으면 모두 놓고 다시 연다.</summary>
    private void Trim()
    {
        foreach (var (id, x) in open.ToList()) if (PInvoke.WaitForSingleObject(x.Handle, 0) != WAIT_EVENT.WAIT_TIMEOUT) { PInvoke.CloseHandle(x.Handle); open.Remove(id); }
        if (open.Count >= Most) Dispose();
    }
    public void Dispose() { foreach (var x in open.Values) PInvoke.CloseHandle(x.Handle); open.Clear(); }

    private static string PathOf(HANDLE h)
    {
        var b = stackalloc char[1024]; var n = 1024u;
        return PInvoke.QueryFullProcessImageName(h, PROCESS_NAME_FORMAT.PROCESS_NAME_WIN32, b, &n) ? new string(b, 0, (int)n) : "";
    }
    private static string? PackageOf(HANDLE h)
    {
        var b = stackalloc char[256]; var n = 256u;
        return PInvoke.GetApplicationUserModelId(h, &n, b) == WIN32_ERROR.ERROR_SUCCESS && n > 1 ? new string(b, 0, (int)n - 1) : null;
    }
    /// <summary>권한의 높이. 읽을 수 없으면 null</summary>
    private static uint? Level(HANDLE process)
    {
        HANDLE token;
        if (!PInvoke.OpenProcessToken(process, TOKEN_ACCESS_MASK.TOKEN_QUERY, &token)) return null;
        try
        {
            var b = stackalloc byte[128]; uint n;
            if (!PInvoke.GetTokenInformation(token, TOKEN_INFORMATION_CLASS.TokenIntegrityLevel, b, 128, &n)) return null;
            var sid = ((TOKEN_MANDATORY_LABEL*)b)->Label.Sid;
            return *PInvoke.GetSidSubAuthority(sid, (uint)(*PInvoke.GetSidSubAuthorityCount(sid) - 1));
        }
        finally { PInvoke.CloseHandle(token); }
    }
}
