using System.Buffers.Binary;
using System.IO.Compression;

namespace Deck.Pc;

/// <summary>PNG 쓰기. 앱 아이콘에만 쓴다.</summary>
internal static class Png
{
    private static readonly uint[] Table = [.. Enumerable.Range(0, 256).Select(n => { var c = (uint)n; for (var k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xEDB88320 ^ (c >> 1) : c >> 1; return c; })];

    /// <param name="pixels">위에서 아래로, 한 점에 R G B A. 투명도를 미리 곱하지 않은 값</param>
    public static byte[] Encode(ReadOnlySpan<byte> pixels, int width, int height)
    {
        var stride = width * 4; var raw = new MemoryStream();
        using (var z = new ZLibStream(raw, CompressionLevel.SmallestSize, leaveOpen: true))
        {
            Span<byte> best = new byte[stride + 1], one = new byte[stride + 1]; ReadOnlySpan<byte> above = new byte[stride];
            for (var y = 0; y < height; y++)
            {
                var row = pixels.Slice(y * stride, stride); var least = int.MaxValue;
                // 줄마다 가장 작아질 만한 방식을 고른다. 차이의 절댓값 합이 작을수록 잘 줄어든다.
                for (byte f = 0; f <= 4; f++)
                {
                    one[0] = f; var sum = 0;
                    for (var x = 0; x < stride; x++)
                    {
                        int a = x >= 4 ? row[x - 4] : 0, b = above[x], c = x >= 4 ? above[x - 4] : 0;
                        var v = (byte)(row[x] - f switch { 0 => 0, 1 => a, 2 => b, 3 => (a + b) / 2, _ => Paeth(a, b, c) });
                        one[x + 1] = v; sum += Math.Abs((int)(sbyte)v);
                    }
                    if (sum < least) { least = sum; one.CopyTo(best); }
                }
                z.Write(best); above = row;
            }
        }
        var o = new MemoryStream(); o.Write([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);
        Span<byte> head = stackalloc byte[13]; BinaryPrimitives.WriteInt32BigEndian(head, width); BinaryPrimitives.WriteInt32BigEndian(head[4..], height); head[8] = 8; head[9] = 6;
        Chunk(o, "IHDR"u8, head); Chunk(o, "IDAT"u8, raw.ToArray()); Chunk(o, "IEND"u8, []);
        return o.ToArray();
    }
    private static int Paeth(int a, int b, int c) { int p = a + b - c, pa = Math.Abs(p - a), pb = Math.Abs(p - b), pc = Math.Abs(p - c); return pa <= pb && pa <= pc ? a : pb <= pc ? b : c; }
    private static void Chunk(Stream o, ReadOnlySpan<byte> type, ReadOnlySpan<byte> data)
    {
        Span<byte> n = stackalloc byte[4]; BinaryPrimitives.WriteInt32BigEndian(n, data.Length); o.Write(n); o.Write(type); o.Write(data);
        var crc = 0xFFFFFFFFu; foreach (var b in type) crc = Table[(crc ^ b) & 255] ^ (crc >> 8); foreach (var b in data) crc = Table[(crc ^ b) & 255] ^ (crc >> 8);
        BinaryPrimitives.WriteUInt32BigEndian(n, ~crc); o.Write(n);
    }
}
