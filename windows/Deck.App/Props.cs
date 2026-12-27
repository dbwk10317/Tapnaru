using System.Runtime.InteropServices;
using Windows.Win32.Foundation;

namespace Deck.Pc;

/// <summary>셸과 소리 장치의 속성 읽기. 글자와 수만 쓴다.</summary>
[ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
internal interface IProps
{
    [PreserveSig] int GetCount(out uint count);
    [PreserveSig] int GetAt(uint index, out PROPERTYKEY key);
    [PreserveSig] int GetValue(in PROPERTYKEY key, out Prop value);
    [PreserveSig] int SetValue(in PROPERTYKEY key, in Prop value);
    [PreserveSig] int Commit();
}

/// <summary>PROPVARIANT. 받은 쪽이 <see cref="Clear"/>로 놓아준다.</summary>
[StructLayout(LayoutKind.Sequential)]
internal partial struct Prop
{
    private const ushort Ui4 = 19, Wide = 31;
    private ushort type, r1, r2, r3;
    private nint value, more;

    public readonly string? Text => type == Wide ? Marshal.PtrToStringUni(value) : null;
    public readonly uint? Number => type == Ui4 ? (uint)(value & 0xFFFFFFFF) : null;
    public void Clear() => _ = PropVariantClear(ref this);
    public static Prop Of(string text) => new() { type = Wide, value = Marshal.StringToCoTaskMemUni(text) };

    [LibraryImport("ole32.dll")] private static partial int PropVariantClear(ref Prop p);
}

internal static class Props
{
    private static PROPERTYKEY Key(string id, uint pid) => new() { fmtid = new Guid(id), pid = pid };
    /// <summary>장치가 하는 일의 이름(‘스피커’). 모니터의 소리면 모니터의 이름이다.</summary>
    public static readonly PROPERTYKEY Role = Key("a45c254e-df1c-4efd-8020-67d146a850e0", 2);
    /// <summary>하는 일과 장치의 이름을 함께 쓴 것</summary>
    public static readonly PROPERTYKEY Full = Key("a45c254e-df1c-4efd-8020-67d146a850e0", 14);
    /// <summary>장치의 이름</summary>
    public static readonly PROPERTYKEY Device = Key("026e516e-b814-414b-83cd-856d6fef4822", 2);
    /// <summary>바로 가기가 여는 프로그램의 이름. 작업 표시줄이 창을 묶을 때 쓴다.</summary>
    public static readonly PROPERTYKEY App = Key("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3", 5);
    /// <summary>스피커, 헤드폰, 모니터</summary>
    public static readonly PROPERTYKEY Form = Key("1da5d803-d492-4edd-8c23-e0c0ffee7f0e", 0);

    public static string? Text(this IProps p, in PROPERTYKEY key) { if (p.GetValue(key, out var v) < 0) return null; try { return v.Text; } finally { v.Clear(); } }
    public static uint? Number(this IProps p, in PROPERTYKEY key) { if (p.GetValue(key, out var v) < 0) return null; try { return v.Number; } finally { v.Clear(); } }
}
