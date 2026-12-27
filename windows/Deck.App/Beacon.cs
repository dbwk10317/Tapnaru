using System.Globalization;
using Windows.Win32;
using Windows.Win32.NetworkManagement.Dns;

namespace Deck.Pc;

/// <summary>같은 네트워크의 태블릿이 이 컴퓨터를 찾을 수 있게 이름과 포트를 알린다(mDNS). Windows가 대신 답한다.</summary>
internal sealed unsafe class Beacon : IDisposable
{
    private const string Service = "_deckhost._tcp.local";
    private static readonly PDNS_SERVICE_REGISTER_COMPLETE Told = (_, _, instance) => { if (instance is not null) PInvoke.DnsServiceFreeInstance(instance); };
    private readonly Lock gate = new();
    private (string Id, string Name, int Port)? now;
    private DNS_SERVICE_INSTANCE* instance;

    /// <summary>알린다. 앞에 알린 것과 다르면 그것을 거둔다. null이면 거두기만 한다.</summary>
    public void Set((string Id, string Name, int Port)? what)
    {
        lock (gate)
        {
            if (now == what) return;
            if (instance is not null) { PInvoke.DnsServiceDeRegister(Ask(), null); PInvoke.DnsServiceFreeInstance(instance); instance = null; }
            now = what;
            if (what is not { } w) return;
            ReadOnlySpan<string> keys = ["v", "h", "n", "o"], values = [Host.Version[0].ToString(CultureInfo.InvariantCulture), w.Id, w.Name, "windows"];
            instance = PInvoke.DnsServiceConstructInstance($"{w.Id}.{Service}", $"{Environment.MachineName}.local", null, null, (ushort)w.Port, 0, 0, keys, values);
            if (instance is not null) PInvoke.DnsServiceRegister(Ask(), null);
        }
    }
    private DNS_SERVICE_REGISTER_REQUEST Ask() => new() { Version = 1, InterfaceIndex = 0, pServiceInstance = instance, pRegisterCompletionCallback = Told };
    public void Dispose() => Set(null);
}
