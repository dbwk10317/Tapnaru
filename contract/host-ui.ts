/**
 * Tapnaru · 컴퓨터 화면 계약 v1
 *
 * Windows(WebView2)와 macOS(WKWebView)가 같은 화면을 쓴다. 창은 두 가지다.
 *   main     알림 영역 아이콘에서 여는 창. 폭 720~1100, 높이 560~800
 *   overlay  사용자가 지금 답해야 하는 작은 창. 폭 460, 높이는 내용에 맞춤(최대 420). 항상 위에 뜬다.
 *            confirm(직접 고르기 확인), recorder(단축키 기록), compare(등록 숫자 비교)에 쓴다.
 *
 * 규칙은 deck-ui.ts와 같다. 상태를 추측하지 않고, 구획 단위로 통째로 받고, 시간은 경과 ms로 받는다.
 * 연결 상대와 권한에 관한 판단은 모두 네이티브 쪽이 한다. 화면은 사용자의 뜻만 전한다.
 */

import type { AgentUsage, AppRef, Lang, Skin, Legend, Reason, Result, Text } from './deck-ui.ts';

export interface HostState {
  meta: HostMeta;
  status: HostStatus;
  permissions: Permission[];       // 비어 있으면 필요한 권한이 모두 있다.
  devices?: SharedDevice[];        // 이전 호스트의 호환 필드. 화면은 사용하지 않는다.
  pairing: HostPairing;
  tablets: Tablet[];
  apps: HostApp[];
  links: AppLink[];
  approvals: Approval[];
  shortcuts: Shortcut[];
  recorder: Recorder | null;
  confirm: Confirm | null;
  monitor: MonitorSettings;
  agents: Omit<AgentUsage, 'hostId' | 'name'>[]; // 이 컴퓨터가 공유 중인 값. 계정 정보는 없다.
  settings: HostSettings;
  log: HostLogEntry[];             // 최근 50개. 창 제목·입력 내용·경로는 들어 있지 않다.
  notice: { id: string; text: Text; tone: 'info' | 'warn' } | null;
}

export type HostPatch = Partial<HostState>;

export type HostView = 'overview' | 'tablets' | 'apps' | 'monitor' | 'settings' | 'log';

export interface HostMeta {
  product: string;                 // 화면에 제품명을 쓸 때는 반드시 이 값을 쓴다.
  version: string;
  os: 'windows' | 'macos';
  window: 'main' | 'overlay';
  view: HostView;                  // 네이티브가 먼저 보여 달라고 한 화면
  lang: Lang;
  skin?: Skin;                     // 화면에 반영할 테마
  synced?: boolean;                // 제어용 태블릿의 테마를 적용 중
  dark: boolean;                   // 창에 실제로 적용한 밝기
  contrast: boolean;               // 고대비 설정
  /** 창 뒤에 운영체제의 반투명 재질이 깔려 있다(Windows의 Mica와 아크릴, macOS의 vibrancy). 참이면 옆 목록과 덮개 창의 바탕을 칠하지 않는다. 고대비에서는 거짓이다. */
  material: boolean;
  motion: 'full' | 'reduced';
}

export interface HostStatus {
  computer: string;                // 태블릿에 보이는 이 컴퓨터의 이름
  /** 지금 태블릿이 이 컴퓨터를 제어하는지. elsewhere: 태블릿은 이어져 있지만 이 컴퓨터를 제어하지 않는다. 다른 컴퓨터를 제어하는지는 알지 못한다. */
  control: 'none' | 'here' | 'manual' | 'elsewhere' | 'paused';
  reason: Reason | null;
  tablet: { name: string; link: 'up' | 'down'; skin?: Skin; dark?: boolean } | null;   // 등록한 태블릿이 없으면 null
  /** 이전 호스트의 호환 필드 */
  hub?: 'here' | 'away' | 'unknown';
  network: 'ready' | 'offline' | 'blocked';                // blocked: 방화벽이 태블릿의 연결을 막고 있다.
}

export interface Permission {
  id: 'accessibility' | 'input' | 'firewall';   // accessibility: 다른 앱에 묻고 키를 넣는 허용. 맥의 설정에서 부르는 이름은 판마다 달라서 title이 말한다.
  state: 'missing' | 'restart';    // missing: 허용하지 않았거나 일부만 허용했다. restart: 허용했지만 프로그램을 다시 켜야 적용된다.
  title: Text;
  why: Text;                       // 왜 필요한지, 거절하면 무엇이 안 되는지
  required: boolean;               // 거짓이면 없어도 단축키를 쓸 수 있다.
}

export interface SharedDevice {
  role: 'hub' | 'keyboard' | 'mouse' | 'speaker' | 'tablet';
  present: boolean | null;         // null이면 아직 구별하지 못했다.
  basis: boolean;                  // 전환 판정에 쓰는 장치
}

export interface HostPairing {
  /**
   * closed   평소
   * open     QR을 보여 주는 중
   * compare  태블릿이 연결했다. 여섯 자리가 같은지 사람이 확인한다.
   * done / failed
   */
  step: 'closed' | 'open' | 'compare' | 'done' | 'failed';
  /** QR 칸. size×size개의 0/1을 행 순서로 이어 붙인 문자열. 여백 4칸은 화면이 붙인다. */
  qr: { size: number; cells: string } | null;
  expiresInMs: number | null;
  tablet: string | null;
  code: string | null;             // '482 913'처럼 끊어 보여 준다. 값은 숫자 여섯 자리
  matched: boolean;                // compare에서 이 컴퓨터는 같다고 했다. 태블릿에서도 같다고 해야 끝난다.
  reason: Reason | null;
}

export interface Tablet {
  id: string;
  name: string;
  role: 'control' | 'observe';     // 제어는 한 대만. 나머지는 상태만 본다.
  link: 'up' | 'down';
  pairedAt: number;                // epoch ms
  lastSeenAt: number | null;
}

export interface HostApp {
  conflicts?: { label: { ko: string; en: string }; chord: string }[];
  ref: AppRef;
  name: string;
  icon: string | null;             // PNG data URI
  state: 'active' | 'excluded' | 'blocked' | 'available';
  running: boolean;
  support: 'linked' | 'keys' | 'template';
  customKeys: number;              // 이 컴퓨터에서 승인한 사용자 단축키 수
}

export interface AppLink {
  id: 'blender' | 'resolve' | 'obs';
  name: string;
  state: 'not_found' | 'not_installed' | 'installed' | 'connected' | 'outdated' | 'failed' | 'off';   // off: 사용자가 이 연동을 꺼 두었다.
  version: string | null;          // 연동 모듈의 버전. 모듈을 넣지 않는 연동이면 null
  appVersion: string | null;
  steps: Text | null;              // 지금 하고 있는 일이나 사용자가 직접 해야 하는 일
  /** 지금 누를 수 있는 단추. 상태로 짐작하지 않는다. null이면 단추가 없다. cancel은 앱이 닫히기를 기다리는 설치나 제거를 그만두는 것이다. */
  action: 'install' | 'update' | 'remove' | 'enable' | 'disable' | 'cancel' | null;
}

/** 설정을 가져왔거나 다른 태블릿을 등록해, 이 컴퓨터에서 다시 승인해야 하는 단축키 */
export interface Approval { id: string; app: string; label: string; legend: Legend }

/** 이 컴퓨터에서 기록했거나 승인한 단축키. ref는 apps의 ref이고 모든 앱에서 쓰면 null이다. legend가 null이면 이제는 보낼 수 없는 조합이다. */
export interface Shortcut { id: string; ref: AppRef | null; app: string; label: string; legend: Legend | null }

export interface Recorder {
  app: string;
  label: string;
  state: 'waiting' | 'captured' | 'rejected' | 'saved';
  legend: Legend | null;           // 지금 눌린 조합
  reason: Reason | null;
  expiresInMs: number;
}

/**
 * 태블릿에서 이 컴퓨터를 직접 골랐다. 키보드로 key를 누르면 승인된다. 키 입력은 네이티브가 받는다.
 * shared: 공유 키보드가 이 컴퓨터에 있다. 그 키보드로 눌러야 한다. 거짓이면 이 컴퓨터에 연결된 아무 키보드나 된다.
 */
export interface Confirm { tablet: string; key: string; shared: boolean; expiresInMs: number }

export interface MonitorSettings {
  metrics: boolean;                // 부하와 온도, 에이전트 사용량을 태블릿에 보낸다. 끄면 묻지도 않는다.
  nodes: { id: string; name: string; kind: 'folder' | 'web'; state: 'ok' | 'warn' | 'down' | 'unknown' }[];   // 많아야 HOST_LIMITS.nodes개
}

export interface HostSettings {
  autostart: boolean;
  lang: Lang | 'system';
  skin?: Skin | 'tablet';
  appearance?: 'preset' | 'system' | 'light' | 'dark';
  showInTray: boolean;  // Windows에서는 창이 열려 있는 동안의 선택. 창을 닫으면 트레이에 항상 표시한다.
  workFolder: string | null;       // 폴더 이름만. 전체 경로는 화면에 보내지 않는다.
  /** 방화벽이 태블릿을 들여보내는가. partly: 이 컴퓨터가 쓰는 네트워크 가운데 일부에서만 막는다. null이면 확인할 수 없다. */
  firewall: 'open' | 'partly' | 'blocked' | null;
}

export interface HostLogEntry {
  id: string;
  at: number;
  kind: 'command' | 'control' | 'link' | 'security';
  text: Text;
  result: Result | null;
  reason: Reason | null;
}

/** 화면과 네이티브가 함께 지키는 한계 */
export const HOST_LIMITS = {
  /** 이름(컴퓨터, 지켜보는 곳)의 길이 */
  name: 32,
  /** 지켜보는 곳의 수. 다 찼으면 더하는 단추를 막는다. */
  nodes: 32,
  /** 지켜보는 웹 주소의 길이 */
  url: 400,
  /** 내보내는 기록의 길이 */
  log: 65536,
} as const;

/**
 * 사용자가 적은 웹 주소를 다듬는다. 쓸 수 없는 주소면 null. http://를 적지 않았으면 붙인다.
 * http와 https만 받고, 주소에 적은 암호는 받지 않는다. 네이티브도 받은 주소를 같은 규칙으로 다시 본다.
 */
export function webAddress(text: string): string | null {
  const t = text.trim();
  if (!t || /\s/.test(t)) return null;
  let u: URL;
  try { u = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(t) ? t : 'http://' + t); } catch { return null; }
  if ((u.protocol !== 'http:' && u.protocol !== 'https:') || !u.hostname || u.username || u.password) return null;
  return u.href.length <= HOST_LIMITS.url ? u.href : null;
}

export type HostIntent =
  | { t: 'ready' }
  | { t: 'computer.rename'; name: string }
  | { t: 'control.pause'; on: boolean }           // 이 컴퓨터에서 태블릿 입력을 잠시 받지 않는다
  | { t: 'permission.open'; id: Permission['id'] }
  | { t: 'permission.recheck' }
  // 등록
  | { t: 'pair.open' } | { t: 'pair.close' }
  | { t: 'pair.match'; same: boolean }
  | { t: 'tablet.role'; id: string; role: Tablet['role'] }
  | { t: 'tablet.remove'; id: string }             // 확인을 받은 뒤에만 보낸다
  // 앱과 단축키
  | { t: 'app.state'; ref: AppRef; state: Exclude<HostApp['state'], 'available'> }
  | { t: 'link'; id: AppLink['id']; action: NonNullable<AppLink['action']> }   // 누른 단추의 action을 그대로. 그사이 상태가 바뀌었으면 네이티브가 무시한다
  | { t: 'approval'; id: string; allow: boolean } | { t: 'approval.all'; allow: boolean }
  | { t: 'shortcut.remove'; id: string }           // 확인을 받은 뒤에만 보낸다. 태블릿의 단추는 남지만 더는 눌리지 않는다
  | { t: 'recorder.accept' } | { t: 'recorder.retry' } | { t: 'recorder.cancel' }
  | { t: 'confirm.deny' }
  // 상태 표시와 설정
  | { t: 'monitor.metrics'; on: boolean }
  | { t: 'node.add'; kind: 'folder' }              // 네이티브가 폴더 선택 창을 연다
  | { t: 'node.add'; kind: 'web'; url: string }    // webAddress를 지난 주소
  | { t: 'node.rename'; id: string; name: string } | { t: 'node.remove'; id: string }
  | { t: 'setting'; key: 'autostart' | 'lang' | 'skin' | 'appearance' | 'showInTray'; value: unknown }
  | { t: 'folder.choose' } | { t: 'folder.clear' }
  /** 화면이 저장할 내용을 먼저 보여 준 뒤에 보낸다. 네이티브는 저장할 곳만 묻고 받은 글을 그대로 쓴다. name은 확장자(.txt)까지 적은 파일 이름 */
  | { t: 'log.export'; name: string; text: string }
  | { t: 'view'; view: HostView }
  | { t: 'notice.close'; id: string }
  | { t: 'close' } | { t: 'quit' };

export interface HostBridge {
  post(intent: HostIntent): void;
  onmessage: ((message: { m: 'state'; patch: HostPatch }) => void) | null;
}
