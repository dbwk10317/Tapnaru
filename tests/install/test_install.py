"""만든 설치 파일을 이 PC에 정말로 설치하고, 새 판으로 바꾸고, 지운다. scripts/test.ps1 install 로 부른다.

창은 보이지 않는 바탕 화면에 뜬다(tests/blender/quiet.py). 이미 설치돼 있으면 건드리지 않고 그만둔다. 끝나면 이 시험이 만든 것을 모두 지운다.
연결 통로 넷을 먼저 잡아 두어, 시험하는 동안 프로그램이 네트워크에 문을 열거나 자기를 알리지 못하게 한다.
"""
import ctypes
import json
import os
import shutil
import socket
import subprocess
import time
import winreg
from ctypes import wintypes as w
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = json.loads((ROOT / 'contract/product.json').read_text('utf-8'))
ID, NAME, VERSION = PRODUCT['id']['windows'], PRODUCT['name'], PRODUCT['version']
LOCAL = Path(os.environ['LOCALAPPDATA'])
HOME, DATA = LOCAL / 'Programs' / ID, LOCAL / ID
EXE = HOME / 'Deck.exe'
WINDOWS = r'Software\Microsoft\Windows\CurrentVersion'
ENTRY = rf'{WINDOWS}\Uninstall\{ID}'
CENTER = f'{ID}.Center'                              # 켜져 있는 동안 늘 있는, 보이지 않는 창

user, kernel, crypt = (ctypes.WinDLL(n, use_last_error=True) for n in ('user32', 'kernel32', 'ncrypt'))
user.FindWindowW.restype = w.HWND; user.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
kernel.OpenProcess.restype = w.HANDLE; kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
kernel.CloseHandle.argtypes = [w.HANDLE]


def value(key, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k: return winreg.QueryValueEx(k, name)[0]
    except FileNotFoundError: return None


def until(what, seconds=15):
    """참이 될 때까지 기다렸다가 그 값을 돌려준다."""
    end = time.monotonic() + seconds
    while not (got := what()) and time.monotonic() < end: time.sleep(.01)
    return got


def window(title): return user.FindWindowW('DeckPane', title)


def running():
    """켜져 있는 프로그램의 번호와 파일"""
    if not (h := window(CENTER)): return None
    pid = w.DWORD(); user.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if not (p := kernel.OpenProcess(0x1000, False, pid.value)): return None
    try:
        path, size = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
        return (pid.value, Path(path.value)) if kernel.QueryFullProcessImageNameW(p, 0, path, ctypes.byref(size)) else None
    finally: kernel.CloseHandle(p)


def key(drop=False):
    """이 컴퓨터의 신원으로 쓰는 키가 있는가. drop이면 지운다."""
    store, found = ctypes.c_void_p(), ctypes.c_void_p()
    assert crypt.NCryptOpenStorageProvider(ctypes.byref(store), 'Microsoft Software Key Storage Provider', 0) == 0
    try:
        if crypt.NCryptOpenKey(store, ctypes.byref(found), ctypes.c_wchar_p(ID), 0, 0): return False
        if drop: assert crypt.NCryptDeleteKey(found, 0) == 0             # 손잡이도 함께 닫힌다.
        else: crypt.NCryptFreeObject(found)
        return True
    finally: crypt.NCryptFreeObject(store)


def run(exe, *args): return subprocess.run([str(exe), *args], timeout=60).returncode


@pytest.fixture(scope='module')
def packs(tmp_path_factory):
    """지금의 설치 파일과, 길이가 한 글자 다른 앞의 판"""
    here = [str(p) for p in (HOME, DATA) if p.exists()] + [n for n, there in (('설치된 앱의 목록', value(ENTRY, 'DisplayName')), ('자동 시작', value(rf'{WINDOWS}\Run', ID)), ('신원 키', key())) if there]
    if here: pytest.exit(f'이미 설치돼 있어 시험하지 않습니다: {", ".join(here)}', 1)
    new = ROOT / 'dist' / f'{NAME}-{VERSION}-Windows.exe'
    if not new.exists(): pytest.exit(r'설치 파일이 없습니다. scripts\build.ps1을 먼저 돌리세요.', 1)
    old = shutil.copyfile(new, tmp_path_factory.mktemp('old') / new.name)
    with old.open('ab') as f: f.write(b'\0')
    held = []
    for port in PRODUCT['ports']:                    # 자리만 잡고 듣지는 않는다. 들으면 방화벽이 사용자에게 묻는다.
        s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1); s.bind(('0.0.0.0', port)); held.append(s)
    try: yield old, new
    finally:
        for s in held: s.close()
        if EXE.exists(): run(EXE, '--uninstall', '--quiet'); until(lambda: not HOME.exists(), 40)
        shutil.rmtree(DATA, ignore_errors=True); key(drop=True)


def test_install(packs):
    assert run(packs[0], '--install') == 0
    assert until(running) and running()[1] == EXE
    link = value(ENTRY, 'Shortcut')
    assert link and Path(link).exists()
    assert (value(ENTRY, 'DisplayName'), value(ENTRY, 'DisplayVersion')) == (NAME, VERSION)
    assert abs(value(ENTRY, 'EstimatedSize') - EXE.stat().st_size / 1024) < 2
    assert value(rf'{WINDOWS}\Run', ID) == f'"{EXE}" --background'


def test_second_start(packs):
    """받은 파일을 또 켜면 설치된 것의 창만 연다."""
    first = running()
    assert not window(NAME)
    assert run(packs[0]) == 0
    assert until(lambda: window(NAME))
    assert running() == first


def test_update(packs):
    first = running()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf'{WINDOWS}\Run', 0, winreg.KEY_SET_VALUE) as k: winreg.DeleteValue(k, ID)
    assert run(packs[1], '--install') == 0
    assert until(lambda: running() and running() != first) and running()[1] == EXE
    assert EXE.read_bytes() == packs[1].read_bytes()
    assert value(rf'{WINDOWS}\Run', ID) is None      # 사용자가 끈 자동 시작은 끈 채로 둔다.
    assert until(lambda: [f.name for f in HOME.iterdir()] == [EXE.name]), [f.name for f in HOME.iterdir()]


def test_uninstall(packs):
    link = Path(value(ENTRY, 'Shortcut'))
    assert run(EXE, '--uninstall', '--quiet') == 0
    assert until(lambda: not HOME.exists(), 40)
    assert not window(CENTER) and not link.exists() and value(ENTRY, 'DisplayName') is None
    # 묻지 않고 지우면 설정은 남긴다. 화면이 쓰던 임시 자료는 지운다.
    assert (DATA / 'settings.json').exists() and not (DATA / 'view').exists()
    trouble = DATA / 'errors.txt'
    assert not trouble.exists(), trouble.read_text('utf-8')
