using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;

namespace Deck.Pc;

/// <summary>
/// 이 컴퓨터의 신원. 개인키는 Windows의 키 저장소가 만들고 꺼내 주지 않는다. 태블릿은 공개키의 지문을 기억한다.
/// 인증서는 그 키를 담는 봉투일 뿐이라 켤 때마다 새로 만든다. 지문은 키가 같으면 같다.
/// </summary>
internal sealed class Identity : IDisposable
{
    private static readonly CngProvider Store = CngProvider.MicrosoftSoftwareKeyStorageProvider;
    /// <summary>
    /// 저장된 키가 망가졌거나, 풀 수 있는 열쇠가 없어졌다(NTE_BAD_KEY, BAD_DATA, BAD_KEY_STATE, EXISTS, BAD_KEYSET). 다시 해도 같다.
    /// 관리자가 사용자의 암호를 새로 정했을 때도 이렇게 된다.
    /// </summary>
    private static readonly HashSet<int> Ruined = [unchecked((int)0x80090003), unchecked((int)0x80090005), unchecked((int)0x8009000B), unchecked((int)0x8009000F), unchecked((int)0x80090016)];
    private const int Tries = 4, Pause = 300;
    private readonly CngKey key;
    public X509Certificate2 Certificate { get; }
    /// <summary>공개키(SPKI DER)의 SHA-256</summary>
    public string Spki { get; }

    /// <param name="name">키 저장소에서의 이름</param>
    /// <remarks>
    /// 신원이 바뀌면 태블릿을 모두 다시 등록해야 한다. 키 저장소가 잠깐 답하지 못한 것일 수 있으므로 몇 번 더 해 보고, 망가진 것이 분명할 때만 새로 만든다.
    /// 그 밖의 까닭이면 예외를 낸다.
    /// </remarks>
    public Identity(string name)
    {
        for (var n = 1; ; n++)
            try { (key, Certificate, Spki) = Make(name, n > Tries); return; }
            catch (CryptographicException e) when (n < Tries || n == Tries && Ruined.Contains(e.HResult)) { Thread.Sleep(Pause); }
    }
    private static (CngKey, X509Certificate2, string) Make(string name, bool anew)
    {
        var key = !anew && CngKey.Exists(name, Store) ? CngKey.Open(name, Store)
            : CngKey.Create(CngAlgorithm.ECDsaP256, name, new CngKeyCreationParameters { Provider = Store, ExportPolicy = CngExportPolicies.None, KeyUsage = CngKeyUsages.Signing, KeyCreationOptions = anew ? CngKeyCreationOptions.OverwriteExistingKey : CngKeyCreationOptions.None });
        try { var (certificate, spki) = Wrap(key); return (key, certificate, spki); } catch { key.Dispose(); throw; }
    }
    private static (X509Certificate2, string) Wrap(CngKey key)
    {
        using var sign = new ECDsaCng(key);
        var ask = new CertificateRequest("CN=deck", sign, HashAlgorithmName.SHA256);
        ask.CertificateExtensions.Add(new X509BasicConstraintsExtension(false, false, 0, true));
        ask.CertificateExtensions.Add(new X509KeyUsageExtension(X509KeyUsageFlags.DigitalSignature, true));
        ask.CertificateExtensions.Add(new X509EnhancedKeyUsageExtension([new Oid("1.3.6.1.5.5.7.3.1")], false));
        return (ask.CreateSelfSigned(DateTimeOffset.UtcNow.AddDays(-2), DateTimeOffset.UtcNow.AddYears(10)), Proof.Hash(sign.ExportSubjectPublicKeyInfo()));
    }
    public void Dispose() { Certificate.Dispose(); key.Dispose(); }
    /// <summary>키를 지운다. 등록한 태블릿은 모두 새로 등록해야 한다.</summary>
    public static void Forget(string name) { if (CngKey.Exists(name, Store)) { using var k = CngKey.Open(name, Store); k.Delete(); } }
}
