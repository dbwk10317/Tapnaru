using System.Buffers.Text;
using System.Security.Cryptography;
using System.Text;

namespace Deck;

/// <summary>등록과 인사에 쓰는 지문과 서명. 글자열은 contract/protocol.ts 그대로이고 contract/vectors/pairing.json이 기준이다.</summary>
public static class Proof
{
    public static string Encode(ReadOnlySpan<byte> bytes) => Base64Url.EncodeToString(bytes);
    public static byte[] Decode(string text) => Base64Url.DecodeFromChars(text);
    public static string Hash(ReadOnlySpan<byte> bytes) => Encode(SHA256.HashData(bytes));
    private static byte[] Digest(params ReadOnlySpan<string> lines) => SHA256.HashData(Encoding.UTF8.GetBytes(string.Join('\n', lines)));

    public static string Commit(string spki, string keyHash, string hostNonce) => Encode(Digest("deck.1 commit", spki, keyHash, hostNonce));
    public static string Code(string spki, string keyHash, string tabletNonce, string hostNonce)
    {
        var d = Digest("deck.1 code", spki, keyHash, tabletNonce, hostNonce);
        var n = System.Buffers.Binary.BinaryPrimitives.ReadUInt32BigEndian(d);
        return (n % 1_000_000).ToString("D6", System.Globalization.CultureInfo.InvariantCulture);
    }
    /// <summary>줄바꿈으로 잇는 글자열에 끼어들 수 없는 이름인가</summary>
    public static bool Plain(string text) => text.Length is >= 3 and <= 64 && text.All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '_');

    /// <summary>P-256 공개키(SPKI DER)의 앞부분. 이 뒤에 눌러 적지 않은 점 64바이트가 온다. 다른 곡선이나 다른 표기는 받지 않는다.</summary>
    private static readonly byte[] P256 = Decode("MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE");

    public static bool Verify(string key, string proof, params ReadOnlySpan<string> lines)
    {
        try
        {
            var der = Decode(key);
            if (der.Length != P256.Length + 64 || !der.AsSpan().StartsWith(P256)) return false;
            using var k = ECDsa.Create();
            k.ImportSubjectPublicKeyInfo(der, out _);
            return k.VerifyData(Encoding.UTF8.GetBytes(string.Join('\n', lines)), Decode(proof), HashAlgorithmName.SHA256, DSASignatureFormat.Rfc3279DerSequence);
        }
        catch (Exception e) when (e is CryptographicException or FormatException) { return false; }
    }
    public static bool Same(string a, string b) => CryptographicOperations.FixedTimeEquals(Encoding.UTF8.GetBytes(a), Encoding.UTF8.GetBytes(b));
}
