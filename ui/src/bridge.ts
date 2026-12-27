/**
 * 화면과 네이티브를 잇는 통로. 어디에서 열렸는지 여기서만 구별한다.
 *
 *   안드로이드   window.deckNative   WebViewCompat.addWebMessageListener가 넣는 객체
 *                window.deckFast     그리기를 기다리지 않는 길(Page.kt의 Ear). 앱이 화면을 알게 된 뒤부터 쓴다
 *   Windows      window.chrome.webview
 *   macOS        window.webkit.messageHandlers.host
 *   개발         ?dev=<포트>          JVM에서 도는 실제 엔진에 웹소켓으로 붙는다
 *   그 밖        체험 엔진(simulator)
 */

import type { DeckBridge, EngineMessage } from '../../contract/deck-ui.ts';
import type { HostBridge, HostPatch } from '../../contract/host-ui.ts';

interface Port { post(text: string): void; listen(receive: (text: string) => void): void }

function wrap<Out, In>(port: Port): { post(value: Out): void; onmessage: ((message: In) => void) | null } {
  const early: In[] = [];
  let handler: ((message: In) => void) | null = null;
  port.listen((text) => {
    const message = JSON.parse(text) as In;
    if (handler) handler(message); else early.push(message);
  });
  return {
    post: (value) => port.post(JSON.stringify(value)),
    get onmessage() { return handler; },
    set onmessage(next) {
      handler = next;
      if (next) for (const message of early.splice(0)) next(message);
    },
  };
}

function devPort(path: string): Port | null {
  if (!__DEV__) return null;
  const port = Number(new URLSearchParams(location.search).get('dev'));
  if (!Number.isInteger(port) || port < 1024 || port > 65535) return null;
  const socket = new WebSocket(`ws://127.0.0.1:${port}/${path}`);
  const queue: string[] = [];
  socket.addEventListener('open', () => { for (const text of queue.splice(0)) socket.send(text); });
  return {
    post: (text) => { if (socket.readyState === WebSocket.OPEN) socket.send(text); else queue.push(text); },
    listen: (receive) => socket.addEventListener('message', (e) => receive(String(e.data))),
  };
}

/** 태블릿 화면. demo는 네이티브가 없을 때 쓸 체험 엔진을 만든다. */
export function connectDeck(demo: () => DeckBridge): DeckBridge {
  const native = window.deckNative;
  if (native) {
    // 앱은 deckNative로 온 첫 말에서 답할 길을 안다. 답이 한 번 왔으면 그 말은 이미 닿은 것이라, 길을 바꾸어도 말의 차례가 뒤집히지 않는다.
    let out: { postMessage(text: string): void } = native;
    return wrap({
      post: (text) => out.postMessage(text),
      listen: (receive) => { native.onmessage = (e) => { out = window.deckFast ?? native; receive(String(e.data)); }; },
    }) as DeckBridge;
  }
  const dev = devPort('deck');
  return dev ? wrap<never, EngineMessage>(dev) as DeckBridge : demo();
}

/** 컴퓨터 화면. */
export function connectHost(demo: () => HostBridge): HostBridge {
  const edge = window.chrome?.webview;
  if (edge) {
    return wrap({
      post: (text) => edge.postMessage(text),
      listen: (receive) => edge.addEventListener('message', (e) => receive(String(e.data))),
    }) as HostBridge;
  }
  const apple = window.webkit?.messageHandlers?.host;
  if (apple) {
    return wrap({
      post: (text) => apple.postMessage(text),
      listen: (receive) => { window.hostReceive = receive; },
    }) as HostBridge;
  }
  const dev = devPort('host');
  return dev ? wrap<never, { m: 'state'; patch: HostPatch }>(dev) as HostBridge : demo();
}

declare global {
  /** 빌드 때 정해진다. 배포본에서는 개발용 통로가 코드에서 사라진다. */
  const __DEV__: boolean;
  interface Window {
    deckNative?: { postMessage(text: string): void; onmessage: ((e: { data: unknown }) => void) | null };
    deckFast?: { postMessage(text: string): void; trail?(finger: number, lasted: number, x: number, y: number): string };
    chrome?: { webview?: { postMessage(text: string): void; addEventListener(type: 'message', fn: (e: { data: unknown }) => void): void } };
    webkit?: { messageHandlers?: { host?: { postMessage(text: string): void } } };
    hostReceive?: (text: string) => void;
  }
}
