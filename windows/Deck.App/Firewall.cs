using System.Collections;
using System.Globalization;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.Networking.NetworkListManager;
using Windows.Win32.NetworkManagement.WindowsFirewall;
using Windows.Win32.UI.Shell;

namespace Deck.Pc;

/// <summary>
/// Windows 방화벽. 막혀 있는지는 권한 없이 읽는다. 바꾸는 일은 관리자 승인을 받은 짧은 실행(`--firewall`)이 한다.
/// 이 실행 파일 하나에, 같은 네트워크의 기기만, 정해진 포트로만 들어오게 한다.
/// </summary>
internal static unsafe class Firewall
{
    /// <summary>들어오는 연결에 관한 규칙 하나</summary>
    /// <param name="Program">비어 있으면 모든 프로그램</param>
    internal sealed record Rule(bool Allow, string Program, int Protocol, string Ports, string From, string To, int Profiles, bool Everywhere);
    /// <summary>방화벽의 상태</summary>
    /// <param name="Active">태블릿이 들어올 네트워크의 종류(1 도메인, 2 개인, 4 공용). 읽은 그대로는 지금 켜져 있는 종류 모두다.</param>
    /// <param name="Walled">방화벽이 켜져 있는 종류</param>
    /// <param name="Sealed">규칙이 있어도 모두 막는 종류</param>
    /// <param name="Loose">규칙이 없어도 들어오는 종류</param>
    internal sealed record Wall(int Active, int Walled, int Sealed, int Loose, IReadOnlyList<Rule> Rules);

    private const int Tcp = 6, Any = 256, Domain = 1, Private = 2, Public = 4;

    /// <summary>길마다 같은 네트워크의 태블릿이 들어올 수 있는가. 알 수 없으면 null. 규칙을 모두 읽으므로 수십 ms 걸린다.</summary>
    /// <param name="kinds"><see cref="Kinds"/>가 답한 것</param>
    public static IReadOnlyList<bool>? Open(string exe, IReadOnlyList<int> ports, IReadOnlyList<Lane> lanes, IReadOnlyList<int?> kinds)
    {
        try { return Read() is { } w ? Judge(w, exe, ports, lanes, kinds) : null; }
        catch (Exception e) when (e is COMException or InvalidCastException or UnauthorizedAccessException or FileNotFoundException) { return null; }
    }

    /// <summary>
    /// 방화벽은 연결이 들어온 어댑터의 네트워크만 따진다. 그래서 길마다 따로 본다. 카페의 와이파이가 막혔다고 집의 유선까지 막힌 것이 아니다.
    /// 종류를 모르는 길은 지금 켜져 있는 종류에서 모두 들어올 수 있어야 열렸다고 한다. 아직 길이 없으면 앞으로 생길 길 하나로 본다.
    /// </summary>
    internal static IReadOnlyList<bool> Judge(Wall w, string exe, IReadOnlyList<int> ports, IReadOnlyList<Lane> lanes, IReadOnlyList<int?> kinds) =>
        lanes.Count == 0 ? [Judge(w, exe, ports, [])] : [.. lanes.Zip(kinds, (x, kind) => Judge(kind is { } k ? w with { Active = k } : w, exe, ports, x.At))];

    /// <param name="own">이 컴퓨터의 주소. 규칙이 이 근처에 해당하는지 볼 때 쓴다.</param>
    internal static bool Judge(Wall w, string exe, IReadOnlyList<int> ports, IReadOnlyList<IPAddress> own)
    {
        var need = w.Active & w.Walled;
        if ((need & w.Sealed) != 0) return false;
        bool Mine(Rule r) => r.Protocol is Tcp or Any && (r.Program.Length == 0 || Environment.ExpandEnvironmentVariables(r.Program).Equals(exe, StringComparison.OrdinalIgnoreCase));
        foreach (var r in w.Rules) if (!r.Allow && Mine(r) && Near(r.From, own, false) && Near(r.To, own, false) && ports.Any(p => Holds(r.Ports, p)) && (r.Profiles & need) != 0) return false;
        need &= ~w.Loose;
        foreach (var r in w.Rules) if (r.Allow && r.Everywhere && Mine(r) && Near(r.From, own, true) && Near(r.To, own, true) && ports.All(p => Holds(r.Ports, p))) need &= ~r.Profiles;
        return need == 0;
    }
    private static bool Open(string s) => s is "" or "*";
    /// <summary>이 컴퓨터와 같은 네트워크의 주소가 이 범위에 드는가. 주소가 여럿이면 all은 모두, 아니면 하나라도</summary>
    private static bool Near(string addresses, IReadOnlyList<IPAddress> own, bool all)
    {
        if (Open(addresses) || addresses.Split(',').Any(a => a.Trim().StartsWith("LocalSubnet", StringComparison.OrdinalIgnoreCase))) return true;
        var ranges = addresses.Split(',').Select(Range).OfType<(uint From, uint To)>().ToList();
        bool In(IPAddress a) => Number(a) is { } n && ranges.Any(r => n >= r.From && n <= r.To);
        return own.Count > 0 && (all ? own.All(In) : own.Any(In));
    }
    /// <summary>한 주소, 시작-끝, 주소/마스크. IPv4가 아니거나 이름으로 적은 것이면 null</summary>
    private static (uint From, uint To)? Range(string s)
    {
        static uint? At(string s) => IPAddress.TryParse(s.Trim(), out var a) ? Number(a) : null;
        if (s.Split('-') is [var from, var to]) return At(from) is { } f && At(to) is { } t ? (f, t) : null;
        var parts = s.Split('/');
        if (At(parts[0]) is not { } one) return null;
        if (parts.Length == 1) return (one, one);
        var mask = int.TryParse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture, out var bits) ? bits is >= 0 and <= 32 ? bits == 0 ? 0u : uint.MaxValue << (32 - bits) : null : At(parts[1]);
        return mask is { } m ? (one & m, one & m | ~m) : null;
    }
    private static uint? Number(IPAddress a) { if (a.AddressFamily != AddressFamily.InterNetwork) return null; var b = a.GetAddressBytes(); return (uint)(b[0] << 24 | b[1] << 16 | b[2] << 8 | b[3]); }
    private static bool Holds(string ports, int port) => Open(ports) || ports.Split(',').Any(p =>
    {
        var ends = p.Trim().Split('-');
        return int.TryParse(ends[0], NumberStyles.None, CultureInfo.InvariantCulture, out var from) && int.TryParse(ends[^1], NumberStyles.None, CultureInfo.InvariantCulture, out var to) && port >= from && port <= to;
    });

    /// <summary>길마다 이어진 네트워크의 종류. 알 수 없는 것은 null. 1ms쯤 걸린다.</summary>
    public static IReadOnlyList<int?> Kinds(IReadOnlyList<Lane> lanes)
    {
        var made = new List<object>(); T Made<T>(T o) where T : class { made.Add(o); return o; }
        var kinds = new int?[lanes.Count]; if (kinds.Length == 0) return kinds;
        try
        {
            var all = Made(Made((INetworkListManager)new NetworkListManager()).GetNetworkConnections()); var one = new INetworkConnection[1]; uint n;
            while (true)
            {
                all.Next(1, one, &n); if (n == 0) break;
                var c = Made(one[0]); var id = c.GetAdapterId();
                for (var i = 0; i < kinds.Length; i++) if (Guid.TryParse(lanes[i].Adapter, out var adapter) && adapter == id) kinds[i] = Made(c.GetNetwork()).GetCategory() switch { NLM_NETWORK_CATEGORY.NLM_NETWORK_CATEGORY_PRIVATE => Private, NLM_NETWORK_CATEGORY.NLM_NETWORK_CATEGORY_DOMAIN_AUTHENTICATED => Domain, _ => Public };
            }
        }
        catch (Exception e) when (e is COMException or InvalidCastException or UnauthorizedAccessException) { Array.Clear(kinds); }
        finally { foreach (var o in made) Marshal.FinalReleaseComObject(o); }
        return kinds;
    }
    /// <summary>지금의 방화벽. 다른 회사의 방화벽이 대신하고 있으면 읽어도 소용이 없으므로 null</summary>
    internal static Wall? Read()
    {
        if (((INetFwProducts)new NetFwProducts()).Count > 0) return null;
        var p = (INetFwPolicy2)new NetFwPolicy2(); int walled = 0, shut = 0, loose = 0;
        foreach (var kind in new[] { 1, 2, 4 })
        {
            var t = (NET_FW_PROFILE_TYPE2)kind;
            if (p.get_FirewallEnabled(t)) walled |= kind;
            if (p.get_BlockAllInboundTraffic(t)) shut |= kind;
            if (p.get_DefaultInboundAction(t) == NET_FW_ACTION.NET_FW_ACTION_ALLOW) loose |= kind;
        }
        var rules = new List<Rule>();
        foreach (var r in All(p.Rules))
            try
            {
                if (r.Enabled && r.Direction == NET_FW_RULE_DIRECTION.NET_FW_RULE_DIR_IN && r.Protocol is Tcp or Any && Take(r.ServiceName).Length == 0 && !Boxed(r))
                    rules.Add(new Rule(r.Action == NET_FW_ACTION.NET_FW_ACTION_ALLOW, Take(r.ApplicationName), r.Protocol, r.Protocol == Tcp ? Take(r.LocalPorts) : "", Take(r.RemoteAddresses), Take(r.LocalAddresses), r.Profiles, Take(r.InterfaceTypes) is "" or "All"));
            }
            finally { Marshal.FinalReleaseComObject(r); }                                // 규칙은 수백 개다. 읽을 때마다 쌓아 두지 않는다.
        return new Wall(p.CurrentProfileTypes, walled, shut, loose, rules);
    }
    /// <summary>스토어 앱 하나나 정해진 사용자에게만 해당하는 규칙. 프로그램 칸이 비어 있어도 모두에게 해당하지 않는다. 스토어 앱의 규칙에는 언제나 임자가 적혀 있다.</summary>
    private static bool Boxed(INetFwRule r) => r is INetFwRule3 x && (Take(x.LocalUserOwner).Length > 0 || Take(x.LocalAppPackageId).Length > 0 || Take(x.LocalUserAuthorizedList).Length > 0 || Take(x.RemoteMachineAuthorizedList).Length > 0 || Take(x.RemoteUserAuthorizedList).Length > 0);
    private static IEnumerable<INetFwRule> All(INetFwRules rules)
    {
        var e = (System.Runtime.InteropServices.ComTypes.IEnumVARIANT)rules._NewEnum; var one = new object[1];
        while (e.Next(1, one, 0) == 0) if (one[0] is INetFwRule r) yield return r;
    }
    private static string Take(BSTR b) { var s = b.ToString(); Marshal.FreeBSTR((nint)b.Value); return s ?? ""; }

    // ── 바꾸기 ──

    private static bool Mine(INetFwRule r, string exe) => r.Direction == NET_FW_RULE_DIRECTION.NET_FW_RULE_DIR_IN && Take(r.ApplicationName).Equals(exe, StringComparison.OrdinalIgnoreCase);
    /// <summary>이 실행 파일로 들어오는 연결에 관한 규칙이 있다.</summary>
    public static bool Knows(string exe)
    {
        try { return All(((INetFwPolicy2)new NetFwPolicy2()).Rules).Any(r => Mine(r, exe)); }
        catch (Exception e) when (e is COMException or InvalidCastException or UnauthorizedAccessException or FileNotFoundException) { return false; }
    }
    /// <summary>관리자 승인을 묻고 이 실행 파일로 태블릿이 들어오게 한다. 사용자가 거절했으면 null, 바꾸지 못했으면 false. 대답을 기다리므로 뒤에서 부른다.</summary>
    public static bool? Allow(HWND owner) => Ask(owner, "--firewall add");
    /// <summary>관리자 승인을 묻고 이 실행 파일의 규칙을 치운다. 설치된 것이 아닌 다른 파일로 제거할 때도 있어 어느 것의 규칙인지 함께 보낸다.</summary>
    public static bool? Forget(HWND owner, string exe) => Ask(owner, $"--firewall remove \"{exe}\"");
    /// <param name="owner">묻는 화면이 이 창 앞에 뜬다. 없으면 작업 표시줄에서 깜박이기만 할 수 있다.</param>
    private static bool? Ask(HWND owner, string args)
    {
        fixed (char* file = Environment.ProcessPath, verb = "runas", what = args)
        {
            var i = new SHELLEXECUTEINFOW { cbSize = (uint)sizeof(SHELLEXECUTEINFOW), hwnd = owner, lpFile = file, lpVerb = verb, lpParameters = what, fMask = PInvoke.SEE_MASK_NOCLOSEPROCESS | PInvoke.SEE_MASK_NOASYNC | PInvoke.SEE_MASK_FLAG_NO_UI };
            if (!PInvoke.ShellExecuteEx(ref i)) return Marshal.GetLastPInvokeError() == (int)WIN32_ERROR.ERROR_CANCELLED ? null : false;
            PInvoke.WaitForSingleObject(i.hProcess, 30_000);
            uint code = 1; var done = PInvoke.GetExitCodeProcess(i.hProcess, &code) && code == 0;
            PInvoke.CloseHandle(i.hProcess);
            return done;
        }
    }
    /// <summary>관리자 권한으로 켜진 짧은 실행이 부른다. 프로그램이 끝나며 돌려줄 값. 0이면 바꾸었다.</summary>
    public static int Change(bool add, string exe, IReadOnlyList<int> ports)
    {
        try
        {
            var p = (INetFwPolicy2)new NetFwPolicy2(); var rules = p.Rules;
            // 예전에 만든 규칙과, Windows의 물음에서 취소를 눌러 생긴 막는 규칙을 치운다. 같은 이름의 규칙이 여럿일 수 있어 이름을 바꾼 뒤 지운다.
            foreach (var old in All(rules).Where(r => Mine(r, exe)).ToList())
            {
                var gone = "deck-" + Guid.NewGuid().ToString("N");
                Give(gone, b => old.Name = b); Give(gone, rules.Remove);
            }
            if (!add) return 0;
            // 지금 이어진 네트워크의 종류에서 모두 들어오게 한다. 종류를 모르는 길이 있으면 켜져 있는 종류를 모두 넣는다.
            var lanes = Net.Find(); var kinds = Kinds(lanes); var on = kinds.Count == 0 || kinds.Contains(null) ? p.CurrentProfileTypes : 0; foreach (var k in kinds) on |= k ?? 0;
            var r = (INetFwRule)new NetFwRule();
            Give(App.Name, b => r.Name = b); Give(App.Say("firewallRule").Of(App.Lang("system")), b => r.Description = b); Give(exe, b => r.ApplicationName = b);
            r.Protocol = Tcp; Give($"{ports.Min()}-{ports.Max()}", b => r.LocalPorts = b); Give("LocalSubnet", b => r.RemoteAddresses = b);
            r.Direction = NET_FW_RULE_DIRECTION.NET_FW_RULE_DIR_IN; r.Action = NET_FW_ACTION.NET_FW_ACTION_ALLOW; r.Profiles = on | Private; r.EdgeTraversal = false; r.Enabled = true;
            rules.Add(r);
            return Open(exe, ports, lanes, kinds)?.Contains(true) == false ? 2 : 0;
        }
        catch (Exception e) when (e is COMException or InvalidCastException or UnauthorizedAccessException or FileNotFoundException) { return 1; }
    }
    private static void Give(string text, Action<BSTR> to) { var b = (BSTR)Marshal.StringToBSTR(text); try { to(b); } finally { Marshal.FreeBSTR((nint)b.Value); } }
}
