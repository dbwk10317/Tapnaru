using System.Text;

namespace Deck.Pc;

/// <summary>등록 QR. 바이트 방식, 오류 정정 M(15%). 등록 주소에 넉넉한 20판까지만 만든다(ISO/IEC 18004).</summary>
internal static class Qr
{
    private const int Largest = 20;
    // M 단계에서 판마다 정해진 값. 0번은 쓰지 않는다.
    private static readonly int[] Correction = [0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26];
    private static readonly int[] Blocks = [0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16];

    /// <summary>한 변의 칸 수와 행 순서로 이은 0/1. 여백은 넣지 않는다.</summary>
    public static (int Size, string Cells) Encode(string text)
    {
        var data = Encoding.UTF8.GetBytes(text); var version = 1;
        while (4 + CountBits(version) + 8 * data.Length > 8 * Room(version)) if (++version > Largest) throw new ArgumentException("QR에 담기에 너무 길다", nameof(text));
        var g = new Grid(version, Weave(version, Pack(version, data)));
        return (g.Size, string.Concat(g.Cells.Select(c => c ? '1' : '0')));
    }
    private static int CountBits(int version) => version < 10 ? 8 : 16;
    /// <summary>무늬를 뺀 자리에 들어가는 바이트 수</summary>
    private static int Whole(int version)
    {
        var bits = (16 * version + 128) * version + 64;
        if (version >= 2) { var n = version / 7 + 2; bits -= (25 * n - 10) * n - 55; if (version >= 7) bits -= 36; }
        return bits / 8;
    }
    private static int Room(int version) => Whole(version) - Correction[version] * Blocks[version];

    private static byte[] Pack(int version, byte[] data)
    {
        var bits = new List<bool>(); void Add(int value, int n) { for (var i = n - 1; i >= 0; i--) bits.Add((value >> i & 1) != 0); }
        Add(4, 4); Add(data.Length, CountBits(version)); foreach (var b in data) Add(b, 8);
        var room = 8 * Room(version); Add(0, Math.Min(4, room - bits.Count)); Add(0, (8 - bits.Count % 8) % 8);
        for (var pad = 0xEC; bits.Count < room; pad ^= 0xEC ^ 0x11) Add(pad, 8);
        var r = new byte[bits.Count / 8]; for (var i = 0; i < bits.Count; i++) if (bits[i]) r[i / 8] |= (byte)(0x80 >> i % 8);
        return r;
    }
    /// <summary>덩이마다 정정 바이트를 붙이고 한 바이트씩 번갈아 놓는다.</summary>
    private static byte[] Weave(int version, byte[] data)
    {
        int blocks = Blocks[version], fix = Correction[version], all = Whole(version), brief = all / blocks - fix, few = blocks - all % blocks;
        var by = Divisor(fix); var parts = new List<(byte[] Data, byte[] Fix)>();
        for (int i = 0, at = 0; i < blocks; i++) { var d = data[at..(at + brief + (i < few ? 0 : 1))]; at += d.Length; parts.Add((d, Remainder(d, by))); }
        var r = new List<byte>(all);
        for (var i = 0; i <= brief; i++) foreach (var p in parts) if (i < p.Data.Length) r.Add(p.Data[i]);
        for (var i = 0; i < fix; i++) foreach (var p in parts) r.Add(p.Fix[i]);
        return [.. r];
    }
    private static byte Times(byte a, byte b) { var z = 0; for (var i = 7; i >= 0; i--) { z = z << 1 ^ (z >> 7) * 0x11D; z ^= (b >> i & 1) * a; } return (byte)z; }
    private static byte[] Divisor(int degree)
    {
        var r = new byte[degree]; r[^1] = 1; byte root = 1;
        for (var i = 0; i < degree; i++) { for (var j = 0; j < degree; j++) { r[j] = Times(r[j], root); if (j + 1 < degree) r[j] ^= r[j + 1]; } root = Times(root, 2); }
        return r;
    }
    private static byte[] Remainder(byte[] data, byte[] by)
    {
        var r = new byte[by.Length];
        foreach (var b in data) { var f = (byte)(b ^ r[0]); Array.Copy(r, 1, r, 0, r.Length - 1); r[^1] = 0; for (var i = 0; i < r.Length; i++) r[i] ^= Times(by[i], f); }
        return r;
    }

    private sealed class Grid
    {
        public readonly int Size; public bool[] Cells; private readonly bool[] taken; private readonly int version;

        public Grid(int version, byte[] code)
        {
            this.version = version; Size = 17 + 4 * version; Cells = new bool[Size * Size]; taken = new bool[Size * Size];
            for (var i = 0; i < Size; i++) { Fix(6, i, i % 2 == 0); Fix(i, 6, i % 2 == 0); }
            Finder(3, 3); Finder(Size - 4, 3); Finder(3, Size - 4);
            var at = Alignments();
            for (var i = 0; i < at.Length; i++) for (var j = 0; j < at.Length; j++)
                if (!(i == 0 && j == 0 || i == 0 && j == at.Length - 1 || i == at.Length - 1 && j == 0))
                    for (var y = -2; y <= 2; y++) for (var x = -2; x <= 2; x++) Fix(at[i] + x, at[j] + y, Math.Max(Math.Abs(x), Math.Abs(y)) != 1);
            Format(0); Version(); Fill(code);
            // 여덟 가지 무늬를 씌워 보고 가장 고르게 섞인 것을 쓴다.
            var plain = Cells; var (best, least) = (plain, int.MaxValue);
            for (var m = 0; m < 8; m++) { Cells = (bool[])plain.Clone(); Mask(m); Format(m); var p = Penalty(); if (p < least) (best, least) = (Cells, p); }
            Cells = best;
        }
        private void Fix(int x, int y, bool dark) { Cells[y * Size + x] = dark; taken[y * Size + x] = true; }
        private void Finder(int cx, int cy)
        {
            for (var y = -4; y <= 4; y++) for (var x = -4; x <= 4; x++)
                if (cx + x >= 0 && cx + x < Size && cy + y >= 0 && cy + y < Size) Fix(cx + x, cy + y, Math.Max(Math.Abs(x), Math.Abs(y)) is not (2 or 4));
        }
        private int[] Alignments()
        {
            if (version == 1) return [];
            var n = version / 7 + 2; var step = (version * 4 + n * 2 + 1) / (n * 2 - 2) * 2; var r = new int[n]; r[0] = 6;
            for (int i = n - 1, p = Size - 7; i >= 1; i--, p -= step) r[i] = p;
            return r;
        }
        private void Format(int mask)
        {
            int data = mask, rest = data;                                                // M 단계의 표시는 00이다.
            for (var i = 0; i < 10; i++) rest = rest << 1 ^ (rest >> 9) * 0x537;
            var bits = (data << 10 | rest) ^ 0x5412; bool Bit(int i) => (bits >> i & 1) != 0;
            for (var i = 0; i <= 5; i++) Fix(8, i, Bit(i));
            Fix(8, 7, Bit(6)); Fix(8, 8, Bit(7)); Fix(7, 8, Bit(8));
            for (var i = 9; i < 15; i++) Fix(14 - i, 8, Bit(i));
            for (var i = 0; i < 8; i++) Fix(Size - 1 - i, 8, Bit(i));
            for (var i = 8; i < 15; i++) Fix(8, Size - 15 + i, Bit(i));
            Fix(8, Size - 8, true);
        }
        private void Version()
        {
            if (version < 7) return;
            var rest = version; for (var i = 0; i < 12; i++) rest = rest << 1 ^ (rest >> 11) * 0x1F25;
            var bits = version << 12 | rest;
            for (var i = 0; i < 18; i++) { var dark = (bits >> i & 1) != 0; int a = Size - 11 + i % 3, b = i / 3; Fix(a, b, dark); Fix(b, a, dark); }
        }
        private void Fill(byte[] code)
        {
            var i = 0;
            for (var right = Size - 1; right >= 1; right -= 2)
            {
                if (right == 6) right = 5;
                for (var v = 0; v < Size; v++) for (var j = 0; j < 2; j++)
                {
                    var x = right - j; var y = (right + 1 & 2) == 0 ? Size - 1 - v : v;
                    if (!taken[y * Size + x] && i < code.Length * 8) { Cells[y * Size + x] = (code[i >> 3] >> 7 - (i & 7) & 1) != 0; i++; }
                }
            }
        }
        private void Mask(int m)
        {
            for (var y = 0; y < Size; y++) for (var x = 0; x < Size; x++)
            {
                var flip = m switch { 0 => (x + y) % 2 == 0, 1 => y % 2 == 0, 2 => x % 3 == 0, 3 => (x + y) % 3 == 0, 4 => (x / 3 + y / 2) % 2 == 0, 5 => x * y % 2 + x * y % 3 == 0, 6 => (x * y % 2 + x * y % 3) % 2 == 0, _ => ((x + y) % 2 + x * y % 3) % 2 == 0 };
                if (flip && !taken[y * Size + x]) Cells[y * Size + x] ^= true;
            }
        }
        private int Penalty()
        {
            bool At(int a, int b, bool turned) => turned ? Cells[a * Size + b] : Cells[b * Size + a];
            var p = 0; var dark = Cells.Count(c => c);
            foreach (var turned in new[] { false, true })
                for (var a = 0; a < Size; a++)
                {
                    var run = 1; var line = 0;
                    for (var b = 0; b < Size; b++)
                    {
                        if (b > 0) { if (At(a, b, turned) == At(a, b - 1, turned)) { if (++run == 5) p += 3; else if (run > 5) p++; } else run = 1; }
                        // 찾기 무늬와 헷갈리는 모양: 1011101의 앞이나 뒤에 밝은 칸 넷
                        line = (line << 1 | (At(a, b, turned) ? 1 : 0)) & 0x7FF;
                        if (b >= 10 && line is 0x05D or 0x5D0) p += 40;
                    }
                }
            for (var y = 0; y + 1 < Size; y++) for (var x = 0; x + 1 < Size; x++)
            {
                var c = Cells[y * Size + x]; if (c == Cells[y * Size + x + 1] && c == Cells[(y + 1) * Size + x] && c == Cells[(y + 1) * Size + x + 1]) p += 3;
            }
            return p + Math.Abs(dark * 20 - Size * Size * 10) / (Size * Size) * 10;
        }
    }
}
