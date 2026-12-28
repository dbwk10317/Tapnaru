"""태블릿의 연결 시험을 맥의 서버에 할 때 소켓과 TLS를 맡는다. scripts/test_macos.py --net이 부른다.

    front.py <Trial> <이름표> <os> <이름> <자료 폴더> <키 이름> [포트] [알릴 주소]

맥에서는 운영체제가 하는 일이다. 서버와 판단은 Trial --serve가 하고, 여기서는 암호를 푼 바이트를 표준 입력과 출력으로 넘긴다.
부탁과 답은 windows/Deck.Lab과 같다: 표준 입력의 한 줄이 부탁 하나(JSON), 표준 출력의 한 줄이 답이다. 입력이 닫히면 끝난다."""
import asyncio
import json
import os
import ssl
import struct
import subprocess
import sys
import threading


class Line:
    """태블릿과 이어진 줄 하나. 맥의 연결처럼 이쪽의 말만 먼저 마칠 수 있어야 해서 암호를 직접 푼다."""
    def __init__(self, reader, writer, tls):
        self.reader, self.writer = reader, writer; self.into, self.out = ssl.MemoryBIO(), ssl.MemoryBIO(); self.tls = tls.wrap_bio(self.into, self.out, server_side=True); self.over = False
    def flush(self):
        if self.out.pending and not self.writer.transport.is_closing(): self.writer.write(self.out.read())
    async def _ask(self, what):
        """암호를 맞추거나 푼다. 바이트가 모자라면 더 받는다. 끝났으면 None"""
        while True:
            try: got = what(); self.flush(); return got
            except ssl.SSLWantReadError:
                self.flush(); raw = await self.reader.read(65536)
                if raw: self.into.write(raw)
                else: return None
            except ssl.SSLError: self.flush(); return None
    async def greet(self): return await self._ask(lambda: self.tls.do_handshake() or True)
    async def read(self): return await self._ask(lambda: self.tls.read(65536)) or None
    def write(self, body): self.tls.write(body); self.flush()
    def finish(self):
        """더 보낼 것이 없다고 알린다. 듣는 것은 그대로다."""
        try: self.tls.unwrap()
        except ssl.SSLError: pass
        self.flush()
        if not self.writer.transport.is_closing(): self.writer.write_eof()


async def main():
    exe, id, _, name, folder, key, *rest = sys.argv[1:]; port, at = int(rest[0]) if rest else 0, rest[1] if len(rest) > 1 else '127.0.0.1'
    rig = await asyncio.create_subprocess_exec(exe, '--serve', id, name, folder, key, at, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    loop, tls, lines, last, server, told, spki, jobs = asyncio.get_running_loop(), ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER), {}, 0, None, False, '', set()
    tls.minimum_version = ssl.TLSVersion.TLSv1_2

    def send(kind, id=0, body=b''):
        if not rig.stdin.is_closing(): rig.stdin.write(kind + struct.pack('<II', id, len(body)) + body)
    def later(what): t = loop.create_task(what); jobs.add(t); t.add_done_callback(jobs.discard)
    async def client(reader, writer):
        nonlocal last; last += 1; mine = last; l = lines[mine] = Line(reader, writer, tls); send(b'o', mine)
        try:
            if await l.greet():
                while got := await l.read(): send(b'd', mine, got); await rig.stdin.drain()
        except OSError: pass
        send(b'e', mine)
    async def sent(id, l):
        try: await l.writer.drain(); ok = True
        except OSError: ok = False
        send(b's', id, bytes([ok]))
    def questions():
        for q in sys.stdin.buffer: loop.call_soon_threadsafe(send, b'q', 0, q.strip())
        loop.call_soon_threadsafe(rig.stdin.close)
    try:
        while True:
            kind, id, n = struct.unpack('<cII', await rig.stdout.readexactly(9)); body = await rig.stdout.readexactly(n); l = lines.get(id)
            if kind == b'k':
                me = json.loads(body); spki = me['spki']; file = os.path.join(folder, 'front.pem')
                with open(file, 'w') as f: f.write(me['pem'])
                tls.load_cert_chain(file); os.remove(file)
            elif kind == b'l':
                if server is None:
                    try: server = await asyncio.start_server(client, '127.0.0.1', port); port = server.sockets[0].getsockname()[1]
                    except OSError: pass
                send(b'l', id, str(port).encode() if server else b'')
                if server and not told: told = True; print(json.dumps({'port': port, 'spki': spki}), flush=True); threading.Thread(target=questions, daemon=True).start()
            elif kind == b'u':
                if server: server.close(); server = None
            elif kind == b'd' and l: l.write(body); later(sent(id, l))
            elif kind == b'f' and l: l.finish()
            elif kind == b'c' and l: l.writer.transport.abort(); del lines[id]
            elif kind == b'a': print(body.decode(), flush=True)
    except asyncio.IncompleteReadError: pass            # 서버가 끝났다.
    return await rig.wait()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', newline='\n')
    if sys.argv[2:3] == ['forget']: sys.exit()           # 열쇠는 자료 폴더에 있어서 따로 지울 것이 없다.
    code = asyncio.run(main()); sys.stdout.flush(); os._exit(1 if code else 0)      # Windows의 종료 값은 파이썬이 받는 수보다 클 수 있다.
