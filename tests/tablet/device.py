"""가상 태블릿, 그 안의 앱, 흉내 낸 두 컴퓨터를 이 PC에서 다룬다.

- 태블릿은 창 없이 뜬다. 여기서 켠 것만 여기서 끈다. 화면 크기와 배율은 tablet.ini에서 정한다.
- 앱은 배포용 APK 그대로다. 화면이 듣는 통로를 함께 들어서 상태를 모으고, 손가락은 커널의 터치스크린으로 낸다.
- 컴퓨터는 기준 구현이 흉내 낸다(android/dev). 이 PC에는 아무 키도 들어가지 않는다.
"""
import base64
import json
import os
import re
import socket
import struct
import subprocess
import tempfile
import threading
import queue
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SDK = Path(os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT') or Path.home() / 'AppData/Local/Android/Sdk')
JAVA = Path(os.environ['JAVA_HOME']) / 'bin/java.exe' if os.environ.get('JAVA_HOME') else 'java'
HOME = Path(os.environ.get('DECK_TABLET') or Path.home() / '.cache/tapnaru/avd').resolve()      # 가상 태블릿이 사는 곳
APP = json.loads((ROOT / 'contract/product.json').read_text('utf-8'))['id']['android']
PORT = 5580                                                              # 다른 에뮬레이터가 흔히 쓰는 5554를 비켜 간다
IMAGE = 'system-images/android-36/google_apis_tablet/x86_64'
ENV = {**os.environ, 'ANDROID_HOME': str(SDK), 'ANDROID_SDK_ROOT': str(SDK), 'ANDROID_AVD_HOME': str(HOME)}


def adb(*args, raw=False, limit=60):
    out = subprocess.run([SDK / 'platform-tools/adb.exe', '-s', f'emulator-{PORT}', *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=limit, env=ENV).stdout
    return out if raw else out.decode('utf-8', 'replace').replace('\r\n', '\n').strip()


def sh(command, limit=60): return adb('shell', command, limit=limit)


def until(what, done, limit=15.0, step=.05):
    """done()이 참 같은 값을 낼 때까지 기다려 그 값을 준다."""
    end = time.monotonic() + limit
    while True:
        if value := done(): return value
        assert time.monotonic() < end, f'{what}: {limit:g}초를 기다려도 되지 않았다'
        time.sleep(step)


# ── 태블릿 ──────────────────────────────────────────────────────────────

def awake(): return sh('getprop sys.boot_completed') == '1'


def is_deck():
    # 이름과 포트가 우연히 같아도 다른 AVD를 초기화하거나 끄지 않는다.
    if adb('emu', 'avd', 'name').splitlines()[:1] != ['deck']: return False
    paths = adb('emu', 'avd', 'path').splitlines()
    return bool(paths) and Path(paths[0]) == HOME / 'deck.avd'


def boot():
    """태블릿을 켠다. 없으면 만든다. 이미 켜져 있으면 그대로 쓰고 False를 준다."""
    if awake():
        if not is_deck(): raise RuntimeError('시험 포트에 다른 가상 기기가 있습니다. 그대로 둡니다.')
        return False
    assert (SDK / IMAGE).is_dir(), '가상 태블릿이 없습니다. scripts\\setup-toolchain.ps1 -Tablet 으로 받으세요.'
    place = HOME / 'deck.avd'
    if not (place / 'config.ini').exists():
        place.mkdir(parents=True, exist_ok=True)
        (place / 'config.ini').write_text((Path(__file__).parent / 'tablet.ini').read_text('utf-8'), 'utf-8')
        (HOME / 'deck.ini').write_text(f'avd.ini.encoding=UTF-8\npath={place}\ntarget=android-36\n', 'utf-8')
    with open(HOME / 'log.txt', 'wb') as log:
        subprocess.Popen([SDK / 'emulator/emulator.exe', '-avd', 'deck', '-port', str(PORT), '-no-window', '-no-audio', '-no-metrics', '-no-snapshot', '-no-boot-anim', '-netfast', '-gpu', 'host'],
                         stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=ENV, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)
    until('태블릿 켜기', awake, 240, 1)
    if not is_deck(): raise RuntimeError('Tapnaru 시험용 가상 기기가 아닙니다.')
    return True


def settle():
    """시험이 기대는 것을 맞춘다. 화면은 가로로 붙이고 잠그지 않는다."""
    adb('root'); until('관리자 권한', lambda: sh('id -u') == '0', 20, .3)
    sh('wm size reset; wm density reset; wm user-rotation lock 0; settings put system accelerometer_rotation 0; settings put system screen_off_timeout 1800000; svc wifi enable; input keyevent 224; wm dismiss-keyguard')


def off():
    if not is_deck(): raise RuntimeError('다른 가상 기기는 끄지 않습니다.')
    adb('emu', 'kill')
    until('태블릿 끄기', lambda: 'not found' in adb('get-state') or 'error' in adb('get-state'), 40, .5)


def poster(text, folder):
    """뒤 카메라가 보는 가상의 방에 QR을 붙이고 그 앞까지 걸어간다."""
    code = cv2.QRCodeEncoder.create().encode(text)
    size = 1024 // (code.shape[0] + 8)
    code = np.kron(np.pad(code, 4, constant_values=255), np.ones((size, size), np.uint8)); edge = 1024 - code.shape[0]
    code = np.pad(code, (edge // 2, edge - edge // 2), constant_values=255)
    file = Path(folder) / f'deck-wall-{time.time_ns()}.png'      # 이름이 같으면 에뮬레이터가 다시 읽지 않는다
    cv2.imwrite(str(file), cv2.cvtColor(code, cv2.COLOR_GRAY2BGR))
    for wall in ('wall', 'table'): assert 'OK' in adb('emu', 'virtualscene-image', wall, str(file))
    adb('emu', 'automation', 'stop-play'); assert 'OK' in adb('emu', 'automation', 'play', str(SDK / 'emulator/resources/macros/Walk_to_image_room'))


# ── 앱의 화면 ────────────────────────────────────────────────────────────

class Page:
    """웹뷰의 개발자 통로. 가상 태블릿은 개발용 안드로이드라 배포용 앱에서도 열린다."""

    def __init__(self, url):
        host, port, path = re.match(r'ws://([^:/]+):(\d+)(/.*)', url).groups()
        self.s = socket.create_connection((host, int(port)), timeout=15); self.buffer = b''; self.n = 0
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(f'GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n'.encode())
        while b'\r\n\r\n' not in self.buffer: self.buffer += self.s.recv(4096)
        head, self.buffer = self.buffer.split(b'\r\n\r\n', 1); assert b' 101 ' in head, head

    def _take(self, n):
        while len(self.buffer) < n:
            more = self.s.recv(65536)
            if not more: raise ConnectionError('화면과 끊겼다')
            self.buffer += more
        out, self.buffer = self.buffer[:n], self.buffer[n:]
        return out

    def _message(self):
        whole = b''
        while True:
            a, b = self._take(2); n = b & 127
            if n == 126: n = struct.unpack('>H', self._take(2))[0]
            elif n == 127: n = struct.unpack('>Q', self._take(8))[0]
            data = self._take(n)
            if a & 15 == 8: raise ConnectionError('화면이 닫혔다')
            if a & 15 in (9, 10): continue
            whole += data
            if a & 128: return json.loads(whole)

    def call(self, method, **params):
        self.n += 1; data = json.dumps({'id': self.n, 'method': method, 'params': params}).encode(); mask = os.urandom(4); n = len(data)
        size = bytes([128 | n]) if n < 126 else b'\xfe' + struct.pack('>H', n) if n < 65536 else b'\xff' + struct.pack('>Q', n)
        self.s.sendall(b'\x81' + size + mask + bytes(c ^ mask[i & 3] for i, c in enumerate(data)))
        while True:
            answer = self._message()
            if answer.get('id') != self.n: continue
            if 'error' in answer: raise RuntimeError(answer['error'])
            return answer['result']

    def close(self): self.s.close()


# 엔진의 말을 화면과 함께 듣는다. now는 지금 상태, said는 결과와 상태가 바뀐 차례다.
HOOK = '''(()=>{if(window.lab)return;const l=window.lab={now:{},said:[],errors:[]};
deckNative.addEventListener('message',e=>{const at=performance.now(),m=JSON.parse(e.data);if(m.m==='state')Object.assign(l.now,m.patch);l.said.push({at,...m});if(l.said.length>4000)l.said.splice(0,1000)});
addEventListener('error',e=>l.errors.push(String(e.message)));addEventListener('unhandledrejection',e=>l.errors.push(String(e.reason)));deckNative.postMessage('{"t":"ready"}')})()'''
SCALE = 1.5     # 화면의 1px은 유리의 1.5px이다(배율 240)


class App:
    page = None
    port = None

    def install(self, apk):
        out = adb('install', '-r', str(apk), limit=180)
        if 'INSTALL_FAILED_UPDATE_INCOMPATIBLE' in out or 'SIGNATURE' in out: adb('uninstall', APP); out = adb('install', str(apk), limit=180)
        assert 'Success' in out, out

    def clear(self):
        """처음 설치한 것처럼 비운다. 카메라는 사용자가 허용한 것으로 둔다."""
        self.stop(); sh(f'pm clear {APP}'); sh(f'cmd locale set-app-locales {APP} --locales ko-KR; pm grant {APP} android.permission.CAMERA')

    def disconnect(self):
        if self.page: self.page.close(); self.page = None
        if self.port: adb('forward', '--remove', f'tcp:{self.port}'); self.port = None

    def stop(self): self.disconnect(); sh(f'am force-stop {APP}')

    def start(self): sh(f'am start -W -n {APP}/deck.app.MainActivity'); self.connect()

    @property
    def pid(self): return sh(f'pidof {APP}')

    def connect(self, limit=15):
        """지금 떠 있는 화면에 붙는다. 앱이나 그리는 프로세스가 다시 뜬 뒤에도 부른다."""
        def open_():
            self.disconnect()
            try:
                port = adb('forward', 'tcp:0', f'localabstract:webview_devtools_remote_{self.pid}')
                if not port.isdecimal(): return None
                self.port = port
                pages = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=3))
                return Page(next(p for p in pages if 'index.html' in p['url'])['webSocketDebuggerUrl'])
            except (OSError, ValueError, StopIteration, AssertionError): return None
        self.page = until('앱의 화면', open_, limit, .2)
        self.js(HOOK); until('첫 상태', lambda: self.now('meta'))

    def js(self, code):
        out = self.page.call('Runtime.evaluate', expression=code, returnByValue=True, awaitPromise=True, userGesture=True)
        if 'exceptionDetails' in out: raise RuntimeError(out['exceptionDetails'].get('exception', {}).get('description') or out['exceptionDetails'])
        return out['result'].get('value')

    def now(self, part): return self.js(f'lab.now[{json.dumps(part)}]')

    def slot(self, cell): return self.now('deck')['slots'][cell - 1]

    def say(self, t, **more): self.js(f"deckNative.postMessage({json.dumps(json.dumps({'t': t, **more}, ensure_ascii=False))})")

    @property
    def phase(self): return (self.now('route') or {}).get('phase')

    def ready(self, limit=30): until('제어', lambda: self.phase == 'controlling', limit)

    def select_pc(self, os_):
        host = until('컴퓨터가 연결됨', lambda: next((h for h in self.now('hosts') if h['os'] == os_ and h['link']=='up'), None), 20)
        here = lambda: self.phase == 'controlling' and self.now('route')['target'] == host['id']
        if not here(): self.press(host['name'], '.ports')
        until('컴퓨터 선택', here)
        until('선택한 덱 표시', lambda: self.now('deck')['hostId']==host['id'] and not self.now('deck')['pending'])

    # 보이는 것을 찾아 손가락으로 누른다. 가려진 것은 찾지 못한다.
    def find(self, name, inside='body'):
        return f'''(()=>{{const t={json.dumps(name)},all=[...document.querySelectorAll({json.dumps(inside + ' button')})].filter(b=>{{const r=b.getBoundingClientRect();
if(!r.width)return false;const h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return h&&b.contains(h)}});
return all.find(b=>b.textContent.trim()===t)??all.find(b=>b.ariaLabel===t)??all.find(b=>b.textContent.includes(t))}})()'''

    def sees(self, name, inside='body'): return self.js(f'!!{self.find(name, inside)}')

    def spot(self, where):
        """요소의 가운데와 크기. 유리의 px이다. 움직이는 중이면 자리를 잡을 때까지 기다린다."""
        code = f'(()=>{{const e={where};if(!e)return null;const r=e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2,r.width,r.height]}})()'
        last = []

        def still():
            last.append(self.js(code)); assert last[-1], f'보이지 않는다: {where}'
            return last[-1] in last[-3:-1]
        until('자리를 잡음', still, 3, .04)
        # 접근성 배율을 바꾸는 시험도 있으므로 현재 웹뷰 배율로 화면 좌표를 구한다.
        ratio = self.js('devicePixelRatio')
        return [v * ratio for v in last[-1]]

    def tap(self, where): x, y, _, _ = self.spot(where); sh(f'input tap {round(x)} {round(y)}')

    def press(self, name, inside='body'):
        # 스스로 나타난 단추는 0.28초 동안 눌리지 않는다. 사람처럼 본 다음에 누른다.
        until(f"'{name}' 단추", lambda: self.sees(name, inside), 5); time.sleep(.3); self.tap(self.find(name, inside))

    def cap(self, cell): return self.spot(f'''document.querySelector('[data-cell="{cell}"]')''')

    def key(self, cell): x, y, _, _ = self.cap(cell); sh(f'input tap {round(x)} {round(y)}')

    def back(self): sh('input keyevent 4')

    def sheet(self): return self.js("(()=>{const s=document.querySelector('.sheet');return s&&!s.hidden&&s.dataset.page||''})()")


# ── 손가락 ──────────────────────────────────────────────────────────────

class Finger:
    """가상 터치스크린. 한 프로세스가 모두 내므로 누를 때마다 부하가 생기지 않고, 여러 손가락과 닿은 넓이도 낼 수 있다."""
    WIDE, HIGH = 1920, 1200

    def __init__(self):
        self.p = subprocess.Popen([SDK / 'platform-tools/adb.exe', '-s', f'emulator-{PORT}', 'shell', 'uinput', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV, encoding='utf-8')
        self.n = 0; self.on = set(); self.time = 0
        axes = {'ABS_MT_SLOT': 9, 'ABS_MT_TRACKING_ID': 65535, 'ABS_MT_POSITION_X': self.WIDE - 1, 'ABS_MT_POSITION_Y': self.HIGH - 1, 'ABS_MT_TOUCH_MAJOR': 255, 'ABS_MT_TOOL_TYPE': 2}
        self._put(command='register', name='Deck Finger', vid=0x18d1, pid=0x2d01, bus='usb', configuration=[
            {'type': 'UI_SET_EVBIT', 'data': ['EV_KEY', 'EV_ABS']}, {'type': 'UI_SET_KEYBIT', 'data': ['BTN_TOUCH']}, {'type': 'UI_SET_ABSBIT', 'data': list(axes)}, {'type': 'UI_SET_PROPBIT', 'data': ['INPUT_PROP_DIRECT']},
        ], abs_info=[{'code': k, 'info': {'value': 0, 'minimum': 0, 'maximum': v, 'fuzz': 0, 'flat': 0, 'resolution': 0}} for k, v in axes.items()])
        self.play(lambda f: f.wait(900), 0)

    def play(self, how, after=900):
        """손짓 하나를 하고, 끝난 뒤 after만큼 지날 때까지 기다린다(ms)."""
        # 도구는 앞의 손짓이 끝난 때부터 시각을 센다. 지금부터 세게 하지 않으면 그 사이에 쉰 만큼 기다리기를 건너뛴다.
        self.time = 0; self._put(command='updateTimeBase'); self.wait(60); how(self); self.wait(after); self.p.stdin.flush()
        time.sleep(self.time / 1000 + .12)

    def _put(self, **what): self.p.stdin.write(json.dumps({'id': 1, **what}) + '\n')
    def _send(self, *events): self._put(command='inject', events=[*events, 'EV_SYN', 'SYN_REPORT', 0])
    def wait(self, ms):
        if ms: self.time += ms; self._put(command='delay', duration=int(ms))       # 0을 주면 도구가 끝나 버린다

    def down(self, x, y, slot=0, size=60):
        self.n += 1
        self._send('EV_ABS', 'ABS_MT_SLOT', slot, 'EV_ABS', 'ABS_MT_TRACKING_ID', self.n, 'EV_ABS', 'ABS_MT_POSITION_X', int(x), 'EV_ABS', 'ABS_MT_POSITION_Y', int(y), 'EV_ABS', 'ABS_MT_TOUCH_MAJOR', size, 'EV_ABS', 'ABS_MT_TOOL_TYPE', 0,
                   *([] if self.on else ['EV_KEY', 'BTN_TOUCH', 1]))
        self.on.add(slot)

    def up(self, slot=0):
        self.on.discard(slot)
        self._send('EV_ABS', 'ABS_MT_SLOT', slot, 'EV_ABS', 'ABS_MT_TRACKING_ID', -1, *([] if self.on else ['EV_KEY', 'BTN_TOUCH', 0]))

    def move(self, x, y, slot=0): self._send('EV_ABS', 'ABS_MT_SLOT', slot, 'EV_ABS', 'ABS_MT_POSITION_X', int(x), 'EV_ABS', 'ABS_MT_POSITION_Y', int(y))
    def size(self, size, slot=0): self._send('EV_ABS', 'ABS_MT_SLOT', slot, 'EV_ABS', 'ABS_MT_TOUCH_MAJOR', size)     # 닿은 넓이만 달라진다
    def palm(self, slot=0): self._send('EV_ABS', 'ABS_MT_SLOT', slot, 'EV_ABS', 'ABS_MT_TOOL_TYPE', 2)                  # 터치 칩이 손바닥이라고 알린다
    def tap(self, x, y, hold=70, gap=180, size=60): self.down(x, y, size=size); self.wait(hold); self.up(); self.wait(gap)

    def close(self): self.p.stdin.close(); self.p.wait(20)


# ── 흉내 낸 컴퓨터 ────────────────────────────────────────────────────────

class Computers:
    """두 컴퓨터를 흉내 내는 프로그램(android/dev). 부탁 한 줄에 답 한 줄이다."""

    def __init__(self):
        lib = ROOT / 'android/dev/build/install/dev/lib'
        assert lib.is_dir(), '흉내 낸 컴퓨터가 없습니다. scripts\\test.ps1 tablet 으로 부르면 만들어 줍니다.'
        self.folder = tempfile.TemporaryDirectory(prefix='deck-sim-', ignore_cleanup_errors=True); self.said = queue.Queue(); self.lock = threading.Lock()
        utf8 = [f'-D{k}=UTF-8' for k in ('file.encoding', 'stdout.encoding', 'stderr.encoding', 'stdin.encoding')]
        self.p = subprocess.Popen([JAVA, '-Ddeck.local=true', *utf8, '-cp', f'{lib}/*', 'deck.dev.MainKt', self.folder.name, '0', 'sim'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW)
        threading.Thread(target=lambda: [self.said.put(line) for line in self.p.stdout], daemon=True).start()
        self.said.get(timeout=30)

    def ask(self, do, **more):
        with self.lock:
            self.p.stdin.write(json.dumps({'do': do, **more}, ensure_ascii=False) + '\n'); self.p.stdin.flush()
            return json.loads(self.said.get(timeout=20))['r']

    def invite(self, os_): return self.ask('invite', os=os_).replace('127.0.0.1', '10.0.2.2')      # 태블릿에서 이 PC를 부르는 주소
    def sent(self, os_='windows'): return [e['action'] for e in self.ask('sent', os=os_)]

    def front(self, name, mode=None, os_='windows', window=None):
        """맨 앞의 앱을 바꾼다. 모드를 주면 연동이 이어진 것이다. window로 이름을 붙이면 다시 부를 때 그 창이 다시 온다. 붙이지 않으면 언제나 새 창이다."""
        title, pack = {'blender': ('Blender', 'blender'), 'resolve': ('DaVinci Resolve', 'resolve'), 'chrome': ('Chrome', 'chrome'), 'notes': ('Notes', None)}[name]
        self.ask('app', os=os_, ref=f'{os_}:{name}', name=title, **({'pack': pack} if pack else {}), **({'link': 'on', 'mode': mode} if mode else {}), **({'window': window} if window else {}))

    def close(self):
        self.p.stdin.close()
        try: self.p.wait(10)
        except subprocess.TimeoutExpired: self.p.kill()
        self.folder.cleanup()


def bring(app, pcs, name, mode=None):
    """그 앱을 앞에 놓고 배열의 첫 쪽을 누를 수 있을 때까지 기다린다. 처음 보는 앱이면 덱에 더한다."""
    ref = f'windows:{name}'; pcs.front(name, mode)
    until(f'{name}의 배열', lambda: (app.now('deck')['app'] or {}).get('ref') == ref and (not mode or app.now('deck')['modeId']))
    if (app.now('deck').get('unregistered') or {}).get('appRef') == ref:
        app.say('app.add', hostId=app.now('deck')['hostId'], ref=ref); until(f'{name} 더하기', lambda: not app.now('deck').get('unregistered'))
    if app.now('deck')['page']: app.say('page', page=0)
    until('누를 수 있음', lambda: app.js("document.querySelectorAll('[data-cell][data-phase=ready]').length>8")); time.sleep(.3)


def menu(app, name):
    """설정을 열고 맨 아래에 있는 단추를 누른다."""
    if not app.sheet(): app.press('설정'); time.sleep(.5)
    app.js("document.querySelector('.sheet-body').scrollTo(0,99999)"); time.sleep(.2); app.press(name, '.sheet')
