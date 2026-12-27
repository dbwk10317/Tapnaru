# SPDX-License-Identifier: GPL-3.0-or-later
"""시험을 보이지 않는 바탕 화면에서 돌린다. 블렌더의 창이 사용자의 화면과 작업 표시줄에 나타나지 않고 초점도 가져가지 않는다. Windows에서만 쓴다.

    python tests/blender/quiet.py [-k 이름 …]        pytest에 그대로 넘긴다
    python tests/blender/quiet.py --run 프로그램 …    블렌더를 켜는 다른 시험을 같은 곳에서 돌린다
"""
import ctypes
import subprocess
import sys
from ctypes import wintypes as w
from pathlib import Path

HERE = Path(__file__).parent


class Startup(ctypes.Structure):
    _fields_ = [('cb', w.DWORD), ('reserved', w.LPWSTR), ('desktop', w.LPWSTR), ('title', w.LPWSTR), *[(n, w.DWORD) for n in ('x', 'y', 'width', 'height', 'columns', 'rows', 'fill', 'flags')],
                ('show', w.WORD), ('more', w.WORD), ('bytes', ctypes.c_void_p), ('input', w.HANDLE), ('output', w.HANDLE), ('error', w.HANDLE)]


class Child(ctypes.Structure): _fields_ = [('process', w.HANDLE), ('thread', w.HANDLE), ('pid', w.DWORD), ('tid', w.DWORD)]


def main():
    user, kernel = ctypes.WinDLL('user32', use_last_error=True), ctypes.WinDLL('kernel32', use_last_error=True)
    user.CreateDesktopW.restype = w.HANDLE; user.CreateDesktopW.argtypes = [w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p]
    kernel.GetStdHandle.restype = w.HANDLE; kernel.GetStdHandle.argtypes = [w.DWORD]
    kernel.SetHandleInformation.argtypes = [w.HANDLE, w.DWORD, w.DWORD]; kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]; kernel.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    kernel.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL, w.DWORD, ctypes.c_void_p, w.LPCWSTR, ctypes.POINTER(Startup), ctypes.POINTER(Child)]
    # 마지막으로 쓰는 프로그램이 끝나면 저절로 없어진다. 켠 것은 모두 그 바탕 화면을 물려받는다.
    if not user.CreateDesktopW('deck-blender-tests', None, None, 0, 0x01FF, None): raise ctypes.WinError(ctypes.get_last_error())
    start = Startup(); start.cb = ctypes.sizeof(start); start.desktop = 'deck-blender-tests'; start.flags = 0x100
    start.input, start.output, start.error = (kernel.GetStdHandle(n & 0xFFFFFFFF) for n in (-10, -11, -12))
    for h in (start.input, start.output, start.error): kernel.SetHandleInformation(h, 1, 1)
    # 사용자의 일을 늦추지 않게 우선순위를 낮춘다. 부른 쪽의 콘솔을 그대로 쓰고, 없으면 새 콘솔도 이 바탕 화면에 생긴다.
    rest = sys.argv[1:]
    line = subprocess.list2cmdline(rest[1:] if rest[:1] == ['--run'] else [sys.executable, '-X', 'utf8', '-m', 'pytest', '-p', 'no:cacheprovider', str(HERE), *rest]); child = Child()
    if not kernel.CreateProcessW(None, ctypes.create_unicode_buffer(line), None, None, True, 0x4000, None, None, ctypes.byref(start), ctypes.byref(child)): raise ctypes.WinError(ctypes.get_last_error())
    kernel.WaitForSingleObject(child.process, 0xFFFFFFFF); code = w.DWORD(); kernel.GetExitCodeProcess(child.process, ctypes.byref(code))
    return code.value


if __name__ == '__main__': sys.exit(main())
