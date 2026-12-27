using System.Buffers.Binary;
using System.Runtime.InteropServices;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.Graphics.Gdi;
using Windows.Win32.System.LibraryLoader;
using Windows.Win32.UI.Shell;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>
/// 앱의 그림. 태블릿은 가로세로 96화소에 한 화소도 다시 셈하지 않고 그리므로 꼭 그 크기로 만든다. 여기서 다루는 그림은 위에서 아래로, 한 점에 R G B A이고 투명도를 곱하지 않은 값이다.
/// 셸은 256화소 그림이 없는 앱이면 48화소짜리를 옅은 상자 가운데에 놓아 준다. 그런 앱은 실행 파일에 든 더 큰 그림을 꺼내 쓰고, 그것도 없으면 48화소짜리를 키운다.
/// </summary>
internal static unsafe class Icons
{
    internal const int Side = 96, Small = 48;

    /// <param name="name">셸이 아는 이름. 앱 폴더의 것이거나 실행 파일</param>
    /// <param name="file">앱의 실행 파일. 모르면 빈 글자</param>
    /// <returns>PNG. 그림이 없으면 null</returns>
    public static byte[]? Of(string name, string file)
    {
        // 셸이 설치 중인 바로 가기의 그림을 아직 모르면 로컬 실행 파일에서 직접 읽는다.
        if (Ask(name, Side) is not { } seen)
        {
            if (name == file || !Path.IsPathFullyQualified(file) || file.StartsWith(@"\\", StringComparison.Ordinal) ||
                !file.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) || !File.Exists(file)) return null;
            name = file;
            if (Ask(file, Side) is not { } fallback) return null;
            seen = fallback;
        }
        if (Boxed(seen) && Ask(name, Small) is { } small) seen = Inside(file, small) ?? Fit(small, Small, Side);
        return Encode(seen);
    }
    /// <summary>태블릿이 받는 한도는 base64 45,000자다. 아주 복잡한 그림만 한 단계 줄인다.</summary>
    internal static byte[] Encode(byte[] pixels)
    {
        var png = Png.Encode(pixels, Side, Side);
        const int smaller = 88;
        return png.Length <= 33_750 ? png : Png.Encode(Fit(pixels, Side, smaller), smaller, smaller);
    }

    // ── 셸 ──

    internal static byte[]? Ask(string name, int side)
    {
        HBITMAP bitmap = default;
        try
        {
            var iid = typeof(IShellItemImageFactory).GUID;
            fixed (char* n = name) if (PInvoke.SHCreateItemFromParsingName(n, null!, &iid, out var o).Succeeded) { ((IShellItemImageFactory)o).GetImage(new SIZE(side, side), SIIGBF.SIIGBF_ICONONLY | SIIGBF.SIIGBF_RESIZETOFIT, &bitmap); Marshal.FinalReleaseComObject(o); }
            if (!bitmap.IsNull && Read(bitmap, side) is { } dots)
                for (var i = 3; i < dots.Length; i += 4) if (dots[i] != 0) return dots;
            return null;
        }
        catch (Exception e) when (e is COMException or InvalidCastException or FileNotFoundException) { return null; }
        finally { if (!bitmap.IsNull) PInvoke.DeleteObject((HGDIOBJ)(nint)bitmap.Value); }
    }
    /// <summary>셸이 둘러 준 상자인가. 네 변이 저마다 한 가지 옅은 색이다. 모서리는 둥글어서 보지 않는다. 드물게 그런 앱 그림이 있어도 같은 그림을 파일에서 꺼낼 뿐이다.</summary>
    internal static bool Boxed(ReadOnlySpan<byte> dots)
    {
        const int Corner = 4; var p = MemoryMarshal.Cast<byte, uint>(dots);
        foreach (var (from, step) in new[] { (0, 1), ((Side - 1) * Side, 1), (0, Side), (Side - 1, Side) })
        {
            var line = p[from + Corner * step]; if (line >> 24 is 0 or > 128) return false;
            for (var i = Corner; i < Side - Corner; i++) if (p[from + i * step] != line) return false;
        }
        return true;
    }

    // ── 실행 파일 ──

    /// <summary>
    /// 실행 파일에 든 그림. 96화소보다 작지 않은 것 가운데 가장 작은 것부터, 없으면 48화소보다 큰 것 가운데 가장 큰 것부터 본다.
    /// 바로 가기에 다른 그림을 정해 둔 앱도 있어, 셸이 보여 준 그림과 닮았을 때만 쓴다.
    /// </summary>
    internal static byte[]? Inside(string file, byte[] small)
    {
        if (file.Length == 0) return null;
        HMODULE m; fixed (char* f = file) m = PInvoke.LoadLibraryEx(f, default, LOAD_LIBRARY_FLAGS.LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_FLAGS.LOAD_LIBRARY_AS_IMAGE_RESOURCE);
        if (m.IsNull) return null;
        try
        {
            var all = new List<(nint At, int Length, int Side)>();
            // 앱의 그림은 첫 묶음이다. 묶음에는 크기마다 하나씩 그림의 번호가 적혀 있다.
            ENUMRESNAMEPROCW first = (_, _, name, _) =>
            {
                var group = Resource(m, name, 14);
                for (var i = 6; i + 14 <= group.Length; i += 14)
                {
                    var d = Resource(m, (char*)(nint)BinaryPrimitives.ReadUInt16LittleEndian(group[(i + 12)..]), 3);
                    if (SideOf(d) is > Small and <= 1024 and var side) fixed (byte* at = d) all.Add(((nint)at, d.Length, side));
                }
                return false;
            };
            PInvoke.EnumResourceNames(m, (char*)14, first, 0);
            foreach (var (at, length, side) in all.OrderBy(x => x.Side < Side).ThenBy(x => Math.Abs(x.Side - Side)))
                if (Draw((byte*)at, length) is { } dots && Alike(dots, small)) return dots;
            return null;
        }
        finally { PInvoke.FreeLibrary(m); }
    }
    private static ReadOnlySpan<byte> Resource(HMODULE m, char* name, int kind)
    {
        var r = PInvoke.FindResource(m, name, (char*)kind); if (r.IsNull) return default;
        var at = PInvoke.LockResource(PInvoke.LoadResource(m, r)); return at is null ? default : new(at, (int)PInvoke.SizeofResource(m, r));
    }
    /// <summary>그림의 크기. PNG이거나 한 점에 32비트인 그림만 투명도를 가진다. 그 밖의 것은 0</summary>
    private static int SideOf(ReadOnlySpan<byte> d)
    {
        if (d.Length < 40) return 0;
        if (d[0] == 0x89 && d[1..4].SequenceEqual("PNG"u8)) { var w = BinaryPrimitives.ReadInt32BigEndian(d[16..]); return w == BinaryPrimitives.ReadInt32BigEndian(d[20..]) ? w : 0; }
        var side = BinaryPrimitives.ReadInt32LittleEndian(d[4..]); return BinaryPrimitives.ReadInt32LittleEndian(d) == 40 && BinaryPrimitives.ReadInt32LittleEndian(d[8..]) == side * 2 && BinaryPrimitives.ReadInt16LittleEndian(d[14..]) == 32 ? side : 0;
    }
    private static byte[]? Draw(byte* at, int length)
    {
        var icon = PInvoke.CreateIconFromResourceEx(at, (uint)length, true, 0x00030000, 0, 0, 0); if (icon.IsNull) return null;
        try
        {
            ICONINFO i; if (!PInvoke.GetIconInfo(icon, &i)) return null;
            try { return Read(i.hbmColor, Side); } finally { PInvoke.DeleteObject((HGDIOBJ)(nint)i.hbmColor.Value); PInvoke.DeleteObject((HGDIOBJ)(nint)i.hbmMask.Value); }
        }
        finally { PInvoke.DestroyIcon(icon); }
    }
    /// <summary>크기만 다른 같은 그림인가. 이 PC의 앱 78개에서 같은 앱은 가운데가 6, 다른 앱끼리는 거의 모두 30을 넘었다.</summary>
    internal static bool Alike(byte[] dots, byte[] small)
    {
        var b = Fit(dots, Side, Small); long gap = 0;
        for (var i = 0; i < b.Length; i += 4) { int a = b[i + 3], s = small[i + 3]; gap += Math.Abs(a - s); for (var c = i; c < i + 3; c++) gap += Math.Abs(b[c] * a - small[c] * s) / 255; }
        return gap <= 16L * b.Length;
    }

    // ── 셈 ──

    /// <summary>비트맵을 읽어 side에 맞춘다. 정사각이 아니면 null</summary>
    private static byte[]? Read(HBITMAP bitmap, int side)
    {
        var info = new BITMAPINFO(); info.bmiHeader.biSize = (uint)sizeof(BITMAPINFOHEADER); var dc = PInvoke.GetDC(default);
        try
        {
            // 셸이 바란 크기보다 작은 것을 줄 수도 있다. 크기부터 묻는다.
            if (PInvoke.GetDIBits(dc, bitmap, 0, 0, null, &info, DIB_USAGE.DIB_RGB_COLORS) == 0) return null;
            var n = info.bmiHeader.biWidth; if (n is <= 0 or > 1024 || Math.Abs(info.bmiHeader.biHeight) != n) return null;
            var b = new byte[n * n * 4]; info = new BITMAPINFO(); info.bmiHeader = new BITMAPINFOHEADER { biSize = (uint)sizeof(BITMAPINFOHEADER), biWidth = n, biHeight = -n, biPlanes = 1, biBitCount = 32 };
            fixed (byte* p = b) if (PInvoke.GetDIBits(dc, bitmap, 0, (uint)n, p, &info, DIB_USAGE.DIB_RGB_COLORS) == 0) return null;
            Straighten(b); return Fit(b, n, side);
        }
        finally { _ = PInvoke.ReleaseDC(default, dc); }
    }
    /// <summary>
    /// B G R A를 R G B A로 바꾸고, 투명도가 곱해진 색이면 되돌린다. Windows는 어느 쪽으로 주는지 알려 주지 않는다. 곱한 그림에서는 어느 색도 투명도보다 클 수 없으니, 그런 점이 하나라도 있으면 곱하지 않은 그림이다.
    /// 곱하지 않은 것을 되돌리면 둘레가 하얗게 번진다.
    /// </summary>
    internal static void Straighten(Span<byte> b)
    {
        var multiplied = true;
        for (var i = 0; i < b.Length; i += 4) { (b[i], b[i + 2]) = (b[i + 2], b[i]); multiplied &= Math.Max(b[i], Math.Max(b[i + 1], b[i + 2])) <= b[i + 3]; }
        if (!multiplied) return;
        for (var i = 0; i < b.Length; i += 4) { int a = b[i + 3]; if (a is not (0 or 255)) for (var c = i; c < i + 3; c++) b[c] = (byte)((b[c] * 255 + a / 2) / a); }
    }
    /// <summary>정사각 그림의 크기를 바꾼다(Catmull–Rom). 투명한 점의 색이 섞여 들지 않게 투명도를 곱해서 셈한다.</summary>
    internal static byte[] Fit(byte[] dots, int side, int to)
    {
        if (side == to) return dots;
        var from = new float[dots.Length]; for (var i = 0; i < dots.Length; i += 4) { float a = dots[i + 3]; from[i + 3] = a; for (var c = i; c < i + 3; c++) from[c] = dots[c] * a / 255; }
        // 한 방향으로 줄이면서 가로세로를 뒤집는다. 두 번 하면 제자리다.
        var half = Turn(from, side, side, to); var all = Turn(half, side, to, to); var b = new byte[to * to * 4];
        // 또렷하게 하느라 가장자리에서 투명도가 255를 조금 넘기도 한다. 색도 같은 만큼 넘쳐 있으므로 넘친 값으로 나눈다.
        for (var i = 0; i < b.Length; i += 4) { var a = all[i + 3]; b[i + 3] = (byte)MathF.Round(Math.Clamp(a, 0, 255)); if (b[i + 3] > 0) for (var c = i; c < i + 3; c++) b[c] = (byte)MathF.Round(Math.Clamp(all[c] * 255 / a, 0, 255)); }
        return b;
    }
    /// <param name="wide">한 줄의 점. 이것을 to로 바꾼다.</param>
    /// <param name="rows">줄의 수</param>
    private static float[] Turn(float[] from, int wide, int rows, int to)
    {
        var next = new float[to * rows * 4]; var reach = Math.Max(1f, (float)wide / to); Span<float> share = stackalloc float[(int)(4 * reach) + 2];
        for (var x = 0; x < to; x++)
        {
            var centre = (x + .5f) * wide / to - .5f; int a = Math.Max(0, (int)MathF.Ceiling(centre - 2 * reach)), b = Math.Min(wide - 1, (int)MathF.Floor(centre + 2 * reach)); var sum = 0f;
            for (var k = a; k <= b; k++) sum += share[k - a] = Weight((k - centre) / reach);
            for (var y = 0; y < rows; y++) for (var k = a; k <= b; k++) for (var c = 0; c < 4; c++) next[(x * rows + y) * 4 + c] += from[(y * wide + k) * 4 + c] * share[k - a] / sum;
        }
        return next;
    }
    private static float Weight(float x) => MathF.Abs(x) switch { < 1 and var d => (1.5f * d - 2.5f) * d * d + 1, < 2 and var d => ((-.5f * d + 2.5f) * d - 4) * d + 2, _ => 0 };
}
