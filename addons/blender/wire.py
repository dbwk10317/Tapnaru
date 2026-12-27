# SPDX-License-Identifier: GPL-3.0-or-later
"""같은 컴퓨터에서 도는 Deck 프로그램과 잇는 줄. 한 줄에 JSON 하나씩 주고받는다.

프로그램은 켜질 때마다 사용자 폴더의 파일에 포트와 열쇠를 적어 둔다. 서로 그 열쇠를 안다는 것만 보이고 열쇠는 보내지 않는다.

프로그램 → 애드온
  watch   on: 태블릿이 붙어 있다. ahead: 이 블렌더가 앞에 있다. 아래의 셋은 앞에 있는 창을 가리키고, 모르면 null이다.
          frame: [왼쪽, 너비, 높이]. child: 다른 창에 딸린 창인가. nth: [위에서 몇 번째(0부터), 위의 둘이 같은 창의 수]
  run     id, action, by: 이때(UTC, ms)까지 시작하지 못하면 하지 않는다.
애드온 → 프로그램
  start   id: 시작했다.
  result  id, why: 하지 않은 까닭. 했으면 null, 지금은 단축키로 보내야 하면 key
  state   mode: 앞에 있는 창의 모드. 모르면 null
  keys    keys: 동작 → 사용자의 키맵에 적힌 단축키
  job     id, state, done, total, elapsed, age: 렌더링
"""
import base64
import hashlib
import hmac
import json
import os
import queue
import secrets
import socket
import sys
import threading

VERSION = 1
RETRY = 2.0         # 프로그램이 꺼져 있으면 이 간격으로 다시 찾는다.
PATIENCE = 3.0      # 이어 붙이는 동안 기다리는 시간
LONGEST = 65536     # 한 줄의 최대 길이


def place():
    """포트와 열쇠가 적힌 파일"""
    if path := os.environ.get('DECK_LINK'):
        return path
    if sys.platform == 'darwin':
        return os.path.expanduser('~/Library/Application Support/app.deck.host/link.json')
    return os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Deck', 'link.json')


def proof(key, who, first, second):
    """열쇠를 안다는 증거. who가 달라서 받은 증거를 되돌려 보낼 수 없다."""
    mac = hmac.new(key.encode(), '\n'.join(('deck.link.1', who, first, second)).encode(), hashlib.sha256)
    return base64.urlsafe_b64encode(mac.digest()).rstrip(b'=').decode()


class Line:
    """줄 하나. 끊기면 스스로 다시 잇는다. 블렌더의 스레드는 [received]와 [send]만 부르고 기다리지 않는다."""

    def __init__(self, hello):
        self.hello = hello
        self.up = False
        self._inbox = queue.SimpleQueue()
        self._outbox = None
        self._socket = None
        self._stop = threading.Event()
        threading.Thread(target=self._run, name='Deck', daemon=True).start()

    def close(self):
        self._stop.set()
        self._drop(self._socket)

    def received(self):
        """그동안 온 말. 새로 이어졌으면 {'t': 'up'}, 끊겼으면 {'t': 'down'}이 섞여 있다."""
        while True:
            try:
                yield self._inbox.get_nowait()
            except queue.Empty:
                return

    def send(self, message):
        if self.up and (out := self._outbox):
            out.put(json.dumps(message, ensure_ascii=False, separators=(',', ':')).encode() + b'\n')

    def _run(self):
        while not self._stop.is_set():
            try:
                self._talk()
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass            # 프로그램이 없거나, 켜지는 중이거나, 우리가 아는 프로그램이 아니다.
            if self.up:
                self.up = False
                self._inbox.put({'t': 'down'})
            self._stop.wait(RETRY)

    def _talk(self):
        with open(place(), encoding='utf-8') as f:
            where = json.load(f)
        key = where['key']
        s = self._socket = socket.create_connection(('127.0.0.1', int(where['port'])), timeout=PATIENCE)
        out = queue.SimpleQueue()
        try:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            lines = self._lines(s)
            theirs, mine = next(lines)['n'], secrets.token_urlsafe(18)
            me = {'t': 'hello', 'v': VERSION, 'n': mine, 'pid': os.getpid(), **self.hello, 'proof': proof(key, 'addon', theirs, mine)}
            s.sendall(json.dumps(me).encode() + b'\n')
            if not hmac.compare_digest(next(lines)['proof'], proof(key, 'host', mine, theirs)):
                return
            s.settimeout(None)
            self._outbox = out
            threading.Thread(target=self._write, args=(s, out), name='Deck out', daemon=True).start()
            self.up = True
            self._inbox.put({'t': 'up'})
            for m in lines:
                self._inbox.put(m)
        except StopIteration:
            pass
        finally:
            out.put(None)
            self._drop(s)

    @staticmethod
    def _lines(s):
        rest = b''
        while chunk := s.recv(LONGEST):
            *lines, rest = (rest + chunk).split(b'\n')
            for line in lines:
                if isinstance(m := json.loads(line), dict):
                    yield m
            if len(rest) > LONGEST:
                return

    @staticmethod
    def _write(s, out):
        try:
            while (data := out.get()) is not None:
                s.sendall(data)
        except OSError:
            Line._drop(s)

    @staticmethod
    def _drop(s):
        if s is not None:
            try:
                s.shutdown(socket.SHUT_RDWR)        # 받기를 기다리는 스레드를 깨운다.
            except OSError:
                pass
            s.close()
