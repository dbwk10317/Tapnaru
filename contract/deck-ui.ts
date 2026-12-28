/**
 * Tapnaru · 태블릿 화면 계약 v1
 *
 * 태블릿은 두 층으로 나뉜다.
 *   engine  네이티브 계층. 연결, 자격, 제어권 판정, 프로필 조합, 저장을 맡는다.
 *   ui      WebView. DeckState를 그리고 DeckIntent를 보낸다. 판정을 하지 않는다.
 *
 * 규칙
 *  1. ui는 상태를 추측하지 않는다. 보낸 의도가 받아들여졌는지는 다음 상태로 안다.
 *     예외는 손가락을 따라가야 하는 두 가지뿐이다. 눌린 모양과 끌고 있는 슬라이더 값.
 *  2. engine은 최상위 구획 단위로 통째로 교체한다(StatePatch). 구획 안의 일부만 오지 않는다.
 *     deck 구획이 바뀌면 이름·키·사용 가능 여부가 한 프레임에 함께 바뀐다.
 *  3. 앱 키의 입력 판정은 ui/src/touch.ts(판정기 guard.ts)가 한다. 화면 코드는 판정을 다시 만들지 않는다.
 *  4. 시간은 모두 ms. ageMs, elapsedMs는 메시지를 보낸 순간의 값이며 ui가 받은 뒤부터 이어서 센다.
 *     벽시계와 비교하지 않는다. at은 표시용 벽시계(epoch ms)다.
 *  5. 모르는 필드와 모르는 코드는 무시한다. 모르는 reason은 reasons.json의 "unknown"으로 표시한다.
 */

import type presentation from './presentation.json';

export type HostId = string;
export type AppRef = string;
export type ActionId = string;
export type Lang = keyof typeof presentation.languages;
export type Skin = keyof typeof presentation.skins;
/** preset은 테마에 맞는 밝기, auto는 기기 설정(meta.dark)을 따른다. */
export type ThemeId = 'preset' | 'auto' | 'light' | 'dark';
/** 앱의 색. 밝은 화면과 어두운 화면마다 이 이름에 맞는 색을 정해 둔다. */
export type Palette = 'amber' | 'coral' | 'rose' | 'violet' | 'blue' | 'cyan' | 'green' | 'silver';
/** 키의 갈래. 0은 어느 앱에서나 같은 동작, 1은 그 앱의 주된 일, 2와 3은 곁들이는 묶음 */
export type Tone = 0 | 1 | 2 | 3;

/** 구버전과 공유하는 두 언어와 추가 번역. 사용자가 직접 쓴 이름은 ko와 en이 같다. */
export interface Text { ko: string; en: string; extra?: Record<string, string> }

/** code는 contract/reasons.json의 키. params는 문구의 {host}, {app}, {key} 자리에 들어간다. */
export interface Reason { code: string; params?: Record<string, string> }

// ───────────────────────────── 상태 ─────────────────────────────

export interface DeckState {
  meta: Meta;
  prefs: Prefs;
  hosts: HostView[];          // 등록 순서로 고정. 0~2개.
  route: Route;
  deck: Deck;
  run: Run | null;            // 하고 있거나 방금 끝난 연속 동작
  audio: Audio;
  monitor: Monitor;
  jobs: Job[];                // 최근 순. 다른 컴퓨터의 작업도 섞여 있다. hostId를 항상 표시한다.
  agents: AgentUsage[];       // 코딩 에이전트의 사용량. 언제나 Claude, Codex, Gemini 차례. 읽을 곳이 없으면 빈 배열
  library: Library;
  edit: Edit;
  setup: Setup;
  incoming: Incoming | null;  // 가져오려고 고른 파일. null이 아니면 무엇이 바뀌는지 보여 주고 넣을지 묻는다.
  log: LogEntry[];            // 최근 명령 50개. 새 항목이 앞.
  notice: Notice | null;      // 되돌리기 같은 한 줄 알림. 하나만 유지한다.
}

export type StatePatch = Partial<DeckState>;

export interface Meta {
  product: string;            // 화면에 제품명을 쓸 때는 반드시 이 값을 쓴다. 판매 명칭은 바뀔 수 있다.
  version: string;
  mode: 'live' | 'demo';      // demo면 체험 중임을 항상 표시한다.
  device: string;             // 태블릿 이름
  hasVibrator: boolean;       // false면 진동 설정을 숨긴다.
  /** 화면 가장자리에서 피해야 할 폭(CSS px). env(safe-area-inset-*)와 비교해 큰 쪽을 쓴다. */
  insets: { top: number; right: number; bottom: number; left: number };
  /**
   * 화면 읽기 프로그램으로 짚어 가며 듣는 중(TalkBack). 이때 오는 손가락 사건은 그 프로그램이 대신 낸 것이다.
   * 읽던 것이 단추가 아니면 그 한가운데를 짚으므로 사용자가 고른 것으로 보지 않는다. 고른 단추는 마우스의 누름으로 온다. 없으면 false
   */
  explore?: boolean;
  /** 기기가 어두운 화면으로 쓰이고 있다. prefs.theme이 auto일 때 따른다. */
  dark: boolean;
}

export interface Prefs {
  lang: Lang;
  theme: ThemeId;
  keyLayout: 'auto' | 'grid'; // 팩의 쪽별 배치 또는 고정 격자
  dock: boolean;
  railView?: 'auto' | 'performance' | 'tools';
  skin: Skin;
  legends: boolean;           // 키에 단축키를 함께 적는다. 꺼도 키 편집과 화면 읽기에서는 알 수 있다.
  textScale: 1 | 1.15 | 1.3 | 1.5;  // 가로로 놓은 태블릿에서는 글자가 커져도 키의 자리와 수가 그대로다.
  motion: 'system' | 'reduced';
  haptics: boolean;
  clickSound: boolean;        // 안드로이드 기본 클릭음. 재생은 engine이 한다.
  dimAfterMin: 0 | 5 | 15 | 30;     // 연결 중 밝기를 낮추기까지 걸리는 시간. 0이면 밝기 유지(기본값).
}

export interface HostView {
  id: HostId;
  name: string;               // 사용자 별칭. 기본값은 Windows, MacBook.
  os: 'windows' | 'macos';
  form: 'desktop' | 'laptop';
  mark: 1 | 2;                // 테마와 무관하게 두 컴퓨터를 구별하는 고정 표식 번호
  link: 'up' | 'connecting' | 'down';
  control: boolean;           // 이 태블릿에서 해당 컴퓨터를 제어할 수 있음
  version: string | null;
  outdated: 'none' | 'host' | 'tablet';   // 어느 쪽을 업데이트하면 잠긴 키가 열리는지
}

// ── 제어권 ──

/**
 * unpaired     등록한 컴퓨터가 없다. setup 화면으로 간다.
 * observing    상태를 처음부터 다시 읽는 중. 입력 잠금.
 * controlling  target이 입력을 받는다.
 * delayed      연결 갱신이 늦다. 배열을 유지한 채 입력을 잠근다.
 * switching    이전 컴퓨터의 제어가 끝날 때까지 잠깐 기다린다.
 * waiting      컴퓨터의 연결, 잠금 또는 일시정지가 풀리기를 기다린다.
 */
export type Phase =
  | 'unpaired' | 'observing' | 'controlling' | 'delayed'
  | 'switching' | 'waiting';

export interface Route {
  phase: Phase;
  epoch: number;
  /** 지금 입력을 받는 컴퓨터. controlling에서만 값이 있다. null이면 어떤 이름도 '제어 중'처럼 보이면 안 된다. */
  target: HostId | null;
  /** 확인 중이거나 기다리는 컴퓨터. '제어 중'이 아니라 '확인 중'으로 표시한다. */
  expected: HostId | null;
  /** 마지막으로 제어하던 컴퓨터. 앱을 켠 뒤로 아직 없었으면 null이다. */
  from: HostId | null;
  reason: Reason | null;
  elapsedMs: number;
}

// ── 키 배열 ──

export interface Deck {
  revision: number;
  /** asked는 사용자가 태블릿에서 모드·쪽을 넘기거나 편집해 생긴 배열, followed는 컴퓨터를 따라간 배열. touch.ts가 쓴다. */
  cause: 'asked' | 'followed';
  hostId: HostId | null;
  app: DeckApp | null;        // null이면 보여 줄 배열이 없다(observing 등).
  /** 창이나 모드가 바뀌었다는 통지를 받았고 새 배열을 준비 중이다. 키는 새 접촉을 받지 않는다. 깜박이지 않게 100ms 넘을 때만 흐리게 한다. */
  pending: boolean;
  pinned: boolean;
  /**
   * 고정한 앱이 아닌 다른 앱이 앞에 있을 때 그 앱. 그 앱으로 가는 키는 잠기고 '돌아가기'를 제공한다. 앞의 앱과 상관없는 키는 ready로 온다.
   * 앞에 앱이 없으면(바탕 화면) 이름이 비어 있다.
   * 떨어져서 조종하는 모드를 고정했으면 다른 앱이 앞에 있어도 키를 그대로 쓰므로 null이다. 그때는 그 모드만 보이고 탭이 없다.
   */
  away: { name: string; canReturn: boolean } | null;
  /**
   * 기본 덱이 보이는 중이다. null이면 앱의 전용 배열이 보인다.
   * 앞에 앱이 없거나 그 앱에 전용 배열이 없으면 저절로 보인다. 이때 back은 null이다.
   * 앱의 배열 대신 사용자가 펼친 것이면 back은 돌아갈 앱의 이름이다. 접거나 앞의 앱이 바뀌면 그 앱의 배열이 돌아온다.
   */
  home: { back: string | null } | null;
  /** 등록되지 않은 앱이 앞에 있다. 앱 이름 자리에 그 이름과 '이 앱 추가'를 둔다. 키는 기본 덱이다. */
  unregistered: { appRef: AppRef; name: string } | null;
  /** 이 앱에는 아무것도 보내지 않기로 했다. */
  blocked: boolean;
  modes: ModeTab[];           // 하나뿐이면 빈 배열
  modeId: string | null;
  page: number;               // 0부터
  pages: number;              // 1~3
  shape?: KeyShape;           // 팩에 정의한 쪽 배치. 키 번호와 편집·저장 순서는 같다.
  slots: Slot[];              // 항상 12개. cell 1~12 순서
}

export type KeyShape = 'player' | 'scenes' | 'navigation' | 'list' | 'timeline' | 'focus';

export interface DeckApp {
  ref: AppRef;
  pack?: string | null;       // 전용 팩 ID. ref는 설치마다 달라질 수 있다.
  name: Text;
  /**
   * linked  앱 안의 연동이 응답한다. 모드가 실제 상태다.
   * keys    단축키만 보낸다. 모드 탭은 사용자가 넘기는 페이지다. '수동'이라고 표시한다.
   * lost    연동이 있었는데 응답이 끊겼다. 모드에 의존하는 키는 잠긴다.
   * 떨어져서 조종하는 앱(OBS)도 이어져 있으면 linked다. 모드가 앱의 상태를 따르지 않으므로 탭은 모두 열려 있다.
   */
  link: 'linked' | 'keys' | 'lost';
  /** 컴퓨터가 보낸 그 앱의 그림. LibraryApp.icon과 같은 모양이다. 아직 오지 않았거나 공통 배열이면 null */
  icon: string | null;
  /** 팩이 정한 앱의 색. 모르는 앱이면 null이고, 그때는 화면이 앱 그림에서 가장 가까운 색을 고른다. */
  palette: Palette | null;
}

/**
 * open이면 지금 눌러서 펼칠 수 있다. 연동 중에는 탭이 앱의 상태를 보여 줄 뿐이라 대개 거짓이다.
 * 상태와 상관없는 모드만 열리고, 그것을 펼친 동안에는 앱의 지금 상태를 보이는 탭도 열려 돌아갈 길이 된다.
 */
export interface ModeTab { id: string; label: Text; open: boolean }

export interface Slot {
  cell: number;                       // 1~12. 1~4가 첫 줄
  /** 이 칸이 가리키는 대상 전체(컴퓨터·세션·창·모드·배열·동작)의 식별자. 값이 같으면 같은 상태다. guard에 그대로 넘긴다. */
  token: string;
  /** 칸의 뜻(컴퓨터·창·동작·인자). 배열이 바뀌어도 이 값이 같으면 계속 누를 수 있다. guard에 그대로 넘긴다. */
  meaning: string;
  /**
   * null이면 빈 칸. 'deck.add'는 기본 덱에 놓을 앱을 고르는 키다. 누르면 press를 보내지 않고 화면이 보관함을 연다.
   * 'agent:claude'처럼 시작하면 그 에이전트의 사용량을 보이는 칸이다. 누르면 press를 보내지 않고 화면이 자세한 창을 연다.
   * 컴퓨터로 가는 것이 없으므로 제어권과 상관없이 언제나 ready다.
   * 'deck.steps'는 연속 동작이다. 보통 키처럼 press를 보낸다. 무엇을 차례로 하는지는 steps에 있다.
   */
  actionId: ActionId | null;
  label: Text;
  icon: string;                       // 기호 이름. contract/icons.json의 전체를 지원한다. 모르는 이름은 'key'로 그린다.
  tone: Tone;
  /** 앱을 여는 키면 그 앱의 그림. 모양은 LibraryApp.icon과 같고, 있으면 기호 대신 그린다. */
  picture: string | null;
  /**
   * 고르는 장면의 모습. 가로로 긴 JPEG이고 img의 주소로 그대로 쓴다. 실시간 영상이 아니라 마지막으로 찍은 한 장이며, 새로 찍으면 주소가 바뀐다.
   * 없으면(아직 못 받았거나 까맣게 찍힘) 기호로 그린다. 화면의 비율은 사용자가 정한 대로라 16:9가 아닐 수 있다.
   */
  view: string | null;
  legend: Legend;
  emphasis: boolean;                  // 한 쪽에 최대 하나. 프로필이 정한다.
  /**
   * 앱이 알려 준 지금의 상태. on은 켜져 있거나 지금 나가고 있는 것(녹화 중, 방송되는 장면), next는 다음에 내보내려고 올려 둔 것이다.
   * null이면 꺼져 있거나 상태가 없는 동작이다. label과 icon에는 이미 이 상태가 담겨 있다.
   */
  lit: 'on' | 'next' | null;
  gesture: Gesture;
  /** gesture가 'hold'면 hold와 double은 언제나 null */
  /** action이 'deck:'으로 시작하면 컴퓨터로 보내지 않는다. 그 앱을 앞으로 부르지 않고 배열만 펼쳐 고정한다. */
  hold: { kind: 'secondary'; action: ActionId; label: Text } | { kind: 'repeat' } | null;
  double: { action: ActionId; label: Text } | null;     // 사용자가 지정한 키에만 있다.
  state: SlotState;
  reason: Reason | null;              // ready가 아니면 이유가 있다.
  /**
   * 연속 동작이면 그 단계(1~10개). 다른 키에는 없다. 아이콘은 사용자가 고르기 전까지 'sequence'다.
   * 무거운 단계가 하나라도 있으면 gesture가 'hold'다. 하는 중에는 멈추는 키가 되어 'tap'이고 언제나 ready다. 얼마나 했는지는 DeckState.run에 있다.
   */
  steps?: Step[];
  /** 고칠 때만 온다. 사용자가 직접 정한 이름과 기호이고, 없는 것은 동작이 정한 것이다. 동작이 정한 것과 같은 기호라도 직접 골랐으면 온다. */
  own?: { label?: Text; icon?: string };
}

/** tap: 손을 뗄 때 실행. hold: 500ms 눌러야만 실행(렌더처럼 무거운 동작). */
export type Gesture = 'tap' | 'hold';

export type SlotState =
  | 'ready'
  | 'locked'          // 지금은 보낼 수 없다. reason 참고
  | 'unsupported'     // 이 컴퓨터나 앱 버전에서 쓸 수 없다.
  | 'approval'        // 컴퓨터에서 새 단축키 승인을 기다린다.
  | 'empty';

export type Legend =
  | { kind: 'keys'; keys: string[] }  // 이미 그 컴퓨터의 표기로 바뀐 기호. ['Ctrl','Z'], ['⇧','⌘','Z']
  | { kind: 'linked'; keys?: string[] }  // 앱 연동이 직접 실행한다. keys는 그 앱에서 같은 일을 하는 단축키(참고 표기)
  | { kind: 'host' }                  // 컴퓨터 자체 동작(캡처, 앱 열기)
  | { kind: 'none' };

// ── 연속 동작 ──

/** 키 하나가 차례로 하는 일의 한 단계 */
export interface Step {
  id: ActionId;                       // Edit.actions의 id. 고칠 때 edit.steps에 그대로 넣는다.
  label: Text;                        // '녹화 시작', '3초 기다리기', 'Blender 열기'
  icon: string;
  tone: Tone;
  picture: string | null;             // Slot.picture와 같다.
  view: string | null;                // Slot.view와 같다.
  legend: Legend;
  /** 이 컴퓨터에서 이 차례로는 할 수 없는 까닭. 앱이 없거나, 그 앱을 여는 단계가 앞에 없다. 있으면 키 전체가 잠긴다. */
  reason: Reason | null;
}

/**
 * 한 번에 하나만 한다. 끝난 뒤 1.6초쯤 결과를 보이고 null이 된다.
 * 단계가 앱을 열면 배열이 그 앱의 것으로 바뀌므로 누른 키가 화면에서 사라질 수 있다. 그때도 무엇을 하고 있는지 보이고 멈출 수 있어야 한다.
 */
export interface Run {
  id: string;                         // 누를 때마다 새 값
  hostId: HostId;
  label: Text;
  icon: string;
  tone: Tone;
  picture: string | null;
  /** 누른 키가 지금 화면에 있으면 그 칸. 다른 배열이 보이면 null */
  cell: number | null;
  steps: Step[];
  /** 하고 있는 단계(0부터). done이면 steps의 길이, stopped면 멈춘 단계. 그 앞의 단계는 모두 했다. */
  step: number;
  state: 'running' | 'done' | 'stopped';
  /** running이면 지금 기다리는 것(대개 null), stopped면 멈춘 까닭. 사용자가 멈췄으면 run_stopped */
  reason: Reason | null;
  /** 기다리기 단계의 남은 시간. 다른 단계면 null */
  leftMs: number | null;
}

// ── 소리 ──

export interface Audio {
  mixer?: import('./protocol.ts').AudioReport['mixer'];
  spotify?: import('./protocol.ts').AudioReport['spotify'];
  hostId: HostId | null;
  /** 음량 조절의 식별자. 끌고 있는 도중 바뀌면 조절을 취소하고 새 값을 보여 준다. */
  token: string;
  output: {
    state: 'ready' | 'connecting' | 'absent' | 'unsupported' | 'locked';
    reason: Reason | null;
    name: string | null;
    kind: 'speaker' | 'headphones' | 'display' | 'other';
    shared: boolean;                  // 이전 버전의 공유 스피커 표시
    volume: number | null;            // 0~100. 읽기 전에는 null. null이면 이전 숫자를 남기지 않는다.
    muted: boolean | null;
    canVolume: boolean;
    canMute: boolean;
    /** 다른 출력 목록. switchable이 false면 목록 대신 '컴퓨터의 소리 설정 열기'를 제공한다. */
    choices: { ref: string; name: string; kind: Audio['output']['kind']; current: boolean }[];
    switchable: boolean;
  };
  /**
   * 이어진 컴퓨터마다 하나. 어느 컴퓨터의 마이크인지 항상 이름을 붙인다.
   * 컴퓨터는 달라질 때만 알리고 연결이 끊기면 여기서 빠진다. 그래서 얼마나 오래된 말이든 여기에 있으면 지금 값이다.
   */
  mics: {
    hostId: HostId;
    token: string;
    name: string | null;
    live: boolean | null;             // true=소리가 들어간다, false=음소거, null=확인 불가
    controllable: boolean;            // 지금 제어 중인 컴퓨터의 마이크만 true
    reason: Reason | null;
  }[];
}

// ── 관찰 ──

export interface Monitor {
  hosts: Record<HostId, HostMetrics>;
  nodes: RemoteNode[];
}

export interface HostMetrics {
  ageMs: number | null;               // 3000 이상이면 회색과 경과 시간
  lead: 'gpu' | 'cpu';                // 크게 보여 줄 값
  cpu: number | null;                 // 0~100. null은 미지원이며 '—'로 표시한다. 0과 다르다.
  gpu: number | null;
  ramUsed: number | null;             // GB
  ramTotal: number | null;
  vramUsed: number | null;
  vramTotal: number | null;
  temp: number | null;                // °C
  diskUsed: number | null;            // 0~100
  history: Record<'cpu' | 'gpu', (number | null)[]>; // 각각 60초. null 구간은 선을 잇지 않는다.
}

/** 사용자가 등록한 원격 장비(서버, NAS). 읽기 전용이다. */
export interface RemoteNode {
  id: string;
  name: string;                       // 사용자 별칭
  state: 'ok' | 'warn' | 'down' | 'unknown';
  storageUsed: number | null;         // 0~100
  detail: Text | null;
  ageMs: number | null;               // 45000 이상이면 갱신 지연
}

export interface Job {
  id: string;
  hostId: HostId;
  app: string;
  kind: 'render' | 'export' | 'record' | 'stream' | 'other';
  state: 'queued' | 'running' | 'reconnecting' | 'paused' | 'done' | 'cancelled' | 'failed' | 'stale';   // reconnecting: 방송 서버에 다시 붙어 보는 중
  done: number | null;
  total: number | null;               // null이면 막대 대신 경과 시간만 보여 준다.
  unit: 'frame' | 'percent';
  elapsedMs: number | null;
  etaMs: number | null;               // 추정치임을 밝힌다.
  ageMs: number;
}

// ── 에이전트 사용량 ──

/**
 * 코딩 에이전트의 사용량과 한도. 컴퓨터에 깔린 Orca가 아는 값이다. 제어하는 컴퓨터의 값을 보이고, 거기서 읽을 수 없거나 다른 컴퓨터의 값이 훨씬 새로우면 그것을 보인다.
 * 어느 컴퓨터에서 왔는지는 가리지 않는다. 한 주 동안 아무 데서도 읽지 못한 에이전트는 없는 것으로 보고 그 자리에 다른 키를 놓는다.
 * 누구의 계정인지는 어느 층에서도 싣지 않는다.
 */
export interface AgentUsage {
  hostId?: HostId | null;     // 측정값을 보낸 컴퓨터. 예시 데이터에는 없다.
  id: string;                         // contract/agents.json의 이름. Slot.actionId에서 'agent:' 뒤에 붙는다.
  name: string;
  /** 서비스에서 값을 마지막으로 받은 뒤. null이면 알 수 없다(아직 받지 못했거나 로그인이 풀렸다). 1800000(30분) 이상이면 지난 값으로 보인다. */
  ageMs: number | null;
  limits: AgentLimit[];               // 짧은 주기부터. 모델 하나에만 걸리는 것은 맨 뒤. 알 수 없으면 빈 배열
}

export interface AgentLimit {
  minutes: number;                    // 다시 차는 주기(분). 300은 5시간, 10080은 한 주
  model: string | null;               // 이 모델에만 걸리는 한도면 그 이름. 큰 눈금에는 쓰지 않는다.
  used: number;                       // 0~100. 100이면 막혔다.
  /** 다시 찰 때까지. 이 시간이 지나면 새 값이 올 때까지 used를 0으로 본다. null이면 정해지지 않았다(아직 쓰지 않은 한도). */
  leftMs: number | null;
}

// ── 앱 보관함 ──

export interface AppDock {
  hostId: HostId;
  foreground: AppRef | null;
  apps: Pick<LibraryApp, 'ref' | 'name' | 'icon'>[];
}

export interface Library {
  /** 보관함에서 다른 컴퓨터를 보고 있어도 독은 제어 중인 컴퓨터만 따른다. */
  dock?: AppDock | null;
  home?: { cell: number; ref: AppRef | null; locked: boolean }[];
  hostId: HostId | null;              // 보관함은 컴퓨터별이다. 기본은 지금 보고 있는 컴퓨터
  foreground: AppRef | null;          // 지금 앞에 있는 앱
  apps: LibraryApp[];
}

export interface LibraryApp {
  ref: AppRef;
  name: string;
  /** 컴퓨터가 보낸 앱 그림. 'data:image/png;base64,…'이거나 같은 출처의 'icon/<이름>.png'이다. 없으면 글자 표식을 그린다. */
  icon: string | null;
  /**
   * active    전용 배열을 쓴다.
   * excluded  전용 배열만 껐다. 배열은 보관한다. 공통 배열을 쓴다.
   * blocked   이 앱이 앞에 있으면 아무 키도 보내지 않는다.
   * available 등록하지 않은 앱(설치되어 있거나 열려 있음). 배열이 준비된 앱이면 기본 덱에 미리 놓이고, 그 키로 처음 열 때 등록된다.
   */
  state: 'active' | 'excluded' | 'blocked' | 'available';
  running: boolean;
  support: 'linked' | 'keys' | 'template';  // 연동 · 검증한 단축키 배열 · 공통 배열에서 시작
  linkState: 'on' | 'wait' | 'off' | 'setup' | null; // support가 linked일 때. 뜻은 protocol.ts의 Apps와 같다.
  customKeys: number;                 // 사용자가 바꾼 키 수. 보관 중인 앱을 구별할 때 쓴다.
  modes: number;
  savedAt: number | null;
}

// ── 편집 ──

export interface Starter { id: string; changes: { cell: number; action: string }[] }
export interface Edit {
  starters?: Starter[];
  active: boolean;                    // true면 앱 키는 명령을 보내지 않는다. 모드 탭과 쪽을 넘겨도 유지된다.
  canUndo: boolean;
  canRedo: boolean;
  dirty: boolean;
  versions: { id: string; at: number; summary: Text; current: boolean }[];  // 최근 10개
  /**
   * 지금 앱·모드에 넣을 수 있는 동작. only가 key면 키에만, step이면 연속 동작의 단계로만 넣는다. 없으면 어디에나 넣는다.
   * 단계에 앱을 여는 동작을 넣으면 그 앱의 동작도 step으로 나온다. 그래서 단계를 바꿀 때마다 목록이 달라질 수 있다.
   */
  actions: { id: ActionId; label: Text; icon: string; tone: Tone; picture: string | null; legend: Legend; group: Text; gesture: Gesture; state: SlotState; reason: Reason | null; only?: 'key' | 'step' }[];
  /** 컴퓨터에서 실제 키보드로 단축키를 기록하는 중 */
  recording: { cell: number; hostId: HostId; state: 'opening' | 'waiting' | 'done' | 'denied' | 'failed'; legend: Legend | null; reason: Reason | null } | null;
}

// ── 가져오기 ──

/** 고른 파일에 든 것과, 넣으면 달라지는 것. 사용자가 고르기 전에는 아무것도 바뀌지 않는다. 컴퓨터가 이어지거나 끊기면 다시 정해진다. */
export interface Incoming {
  layouts: IncomingLayout[];          // 넣을 수 있고, 넣으면 달라지는 배열
  same: number;                       // 지금 것과 같아 넣을 것이 없는 배열의 수
  left: { name: Text; os: 'windows' | 'macos'; reason: Reason }[];   // 넣을 수 없는 배열과 그 까닭
  prefs: Partial<Prefs>;              // 파일의 화면 설정 가운데 지금과 다른 것. 언어는 가져오지 않는다.
}

export interface IncomingLayout {
  id: string;                         // import.apply에 그대로 넣는다.
  hostId: HostId;                     // 넣을 컴퓨터
  name: Text;                         // 앱의 이름. 기본 덱이면 그 이름
  icon: string | null;                // LibraryApp.icon과 같다.
  palette: Palette | null;
  changed: number;                    // 달라지는 칸의 수
  /** 새로 놓이거나 바뀌는 키. 앞에서 12개까지. 비게 되는 칸은 세기만 한다. */
  keys: { label: Text; icon: string; tone: Tone; picture: string | null }[];
  replaces: boolean;                  // 사용자가 고쳐 둔 배열이 이미 있어 그것이 바뀐다. 앞의 것은 저장 기록에 남는다.
  adds: boolean;                      // 아직 추가하지 않은 앱이라 함께 추가된다.
  shortcuts: { label: string; legend: Legend }[];   // 컴퓨터에서 승인해야 쓸 수 있는 새 단축키
}

// ── 등록과 교정 ──

export interface Setup {
  pairing: {
    /**
     * scanning: 네이티브가 화면 뒤에 카메라 영상을 가득 깐다. 켜지기 전에는 어두운 바탕이다. 화면은 자기 바탕을 비우고 안내와 취소만 얹는다.
     * 네이티브는 영상 전체에서 QR을 찾으므로 코드가 안내 자리에 꼭 맞지 않아도 된다. 그만두기는 pair.open(고르기로 돌아감) 또는 pair.cancel
     */
    step: 'idle' | 'choose' | 'scanning' | 'connecting' | 'compare' | 'done' | 'failed';
    nearby: { key: string; name: string; os: 'windows' | 'macos' }[];
    /** 지금 등록하는 컴퓨터. 끝난 뒤에는 방금 등록했거나 실패한 컴퓨터다. 이름은 서로 같을 수 있으니 hosts에서 찾을 때는 hostId를 쓴다. */
    hostId: HostId | null;
    hostName: string | null;
    hostOs: 'windows' | 'macos' | null;
    code: string | null;              // 여섯 자리. 컴퓨터 화면의 숫자와 같은지 사용자가 확인한다.
    accepted: boolean;                // compare에서 이 태블릿은 같다고 했다. 컴퓨터에서도 같다고 해야 끝난다.
    reason: Reason | null;
  };

}

export interface LogEntry {
  id: string;
  at: number;
  hostId: HostId;
  app: string | null;
  label: Text;
  result: Result;
  reason: Reason | null;
}

/** sent: 운영체제가 받음. done: 앱이 결과를 확인함. unknown: 응답 전에 끊김. 'sent'를 '완료'라고 쓰지 않는다. */
export type Result = 'pending' | 'sent' | 'done' | 'cancelled' | 'failed' | 'unknown';

export interface Notice {
  id: string;
  text: Text;                                   // 까닭이나 남은 일이 따로 있으면 둘째 줄(\n)이다
  action: { id: string; label: Text } | null;   // 예: 되돌리기
  tone: 'info' | 'warn';
  ttlMs: number;                                // 0이면 사용자가 닫을 때까지
}

// ───────────────────────────── 의도 ─────────────────────────────

export type DeckIntent =
  // 화면이 준비됐다. engine은 전체 상태를 보낸다.
  | { t: 'ready' }
  // 첫 모습이 정해졌다. 유리가 켜졌거나 평면으로 남는다. 한 번만 보내고, 네이티브는 이때 시작 화면을 걷는다.
  | { t: 'drawn' }
  // 키. ref는 ui가 1부터 올리는 번호. engine은 같은 ref로 결과를 돌려준다.
  | { t: 'press'; ref: number; cell: number; token: string; gesture: 'tap' | 'hold' | 'double' | 'repeat' }
  | { t: 'run.stop' }                            // 하고 있는 연속 동작을 멈춘다. 이미 보낸 단계는 되돌리지 않는다.
  /** 연동 중(app.link === 'linked')에는 모드가 앱의 실제 상태라 탭은 표시일 뿐이다. 대상이 없고 편집 중도 아니면 모드와 쪽 모두 바뀌지 않는다. */
  | { t: 'mode'; id: string }
  | { t: 'page'; page: number }
  /** 앱의 배열 대신 기본 덱을 펼치거나(true) 접는다(false). 저절로 보이는 기본 덱(home.back이 null)은 접을 수 없다. */
  | { t: 'home'; on: boolean }
  | { t: 'pin'; on: boolean }
  | { t: 'pin.return' }                          // 고정한 앱을 컴퓨터에서 앞으로 가져온다
  // 제어 대상
  | { t: 'route.pick'; hostId: HostId }
  | { t: 'route.refresh' }
  // 소리. token은 audio.token 또는 mics[].token
  | { t: 'channel.volume'; token: string; ref: string; value: number }
  | { t: 'channel.mute'; token: string; ref: string; on: boolean }
  | { t: 'spotify'; token: string; gen: number; command: 'previous' | 'play' | 'next'; on?: boolean }
  | { t: 'volume'; token: string; value: number; final: boolean }   // 끄는 동안 30Hz 이하, 손을 떼면 final
  | { t: 'mute'; token: string; on: boolean }
  | { t: 'mic'; token: string; live: boolean }
  | { t: 'output'; token: string; ref: string }
  | { t: 'output.settings' }
  | { t: 'capture' }
  // 보관함
  | { t: 'library.host'; hostId: HostId }
  | { t: 'app.focus'; hostId: HostId; epoch: number; ref: AppRef }
  | { t: 'app.open'; hostId: HostId; ref: AppRef }
  | { t: 'app.place'; hostId: HostId; ref: AppRef; cell: number; before: AppRef; from: number }
  | { t: 'app.add'; hostId: HostId; ref: AppRef }
  | { t: 'app.exclude'; hostId: HostId; ref: AppRef }
  | { t: 'app.block'; hostId: HostId; ref: AppRef }
  | { t: 'app.restore'; hostId: HostId; ref: AppRef }
  | { t: 'app.purge'; hostId: HostId; ref: AppRef }                 // 고급. 확인을 받은 뒤에만 보낸다
  // 편집
  | { t: 'edit.begin' }
  | { t: 'edit.commit' }
  | { t: 'edit.discard' }
  | { t: 'edit.starter'; starter: Starter }
  | { t: 'edit.undo' }
  | { t: 'edit.redo' }
  | { t: 'edit.swap'; a: number; b: number }
  | { t: 'edit.assign'; cell: number; actionId: ActionId | null }
  /** 칸을 연속 동작으로 바꾸거나 단계를 고친다. 언제나 전체 차례를 보낸다(1~10개). 이름과 기호는 그대로 남고, 빈 목록이면 빈 칸이 된다. */
  | { t: 'edit.steps'; cell: number; steps: ActionId[] }
  /** label이 빈 글자면 기본 이름(두 언어)으로, icon이 빈 글자면 동작이 정한 그림(기호, 앱의 그림, 장면의 모습)으로 돌아간다. 바꾸지 않은 값은 보내지 않는다. */
  | { t: 'edit.style'; cell: number; label?: string; icon?: string }
  | { t: 'edit.gesture'; cell: number; hold: 'none' | 'repeat' | ActionId; double: ActionId | null }
  | { t: 'edit.record'; cell: number; label: string }
  | { t: 'edit.record.cancel' }
  | { t: 'edit.reset' }
  | { t: 'edit.restore'; version: string }
  // 설정
  | { t: 'pref'; key: keyof Prefs; value: unknown }
  | { t: 'host.rename'; hostId: HostId; name: string }
  | { t: 'host.forget'; hostId: HostId }                            // 확인을 받은 뒤에만 보낸다
  | { t: 'export' } | { t: 'import' }                               // 파일 선택은 engine이 연다. 읽은 것은 incoming으로 온다.
  | { t: 'import.apply'; layouts: string[]; prefs: boolean }        // 고른 것만 넣는다
  | { t: 'import.cancel' }
  // 등록과 교정
  | { t: 'pair.open' } | { t: 'pair.scan' } | { t: 'pair.nearby'; key: string }
  | { t: 'pair.accept' } | { t: 'pair.cancel' }
  // 알림
  | { t: 'notice.action'; id: string } | { t: 'notice.close'; id: string }
  // 손가락이 닿은 순간. 진동과 클릭음은 engine이 낸다. 명령이 아니다.
  | { t: 'feel'; kind: 'down' | 'fire' | 'deny' };

// ───────────────────────────── 통로 ─────────────────────────────

export type EngineMessage =
  | { m: 'state'; patch: StatePatch }
  | { m: 'result'; ref: number; result: Result; reason: Reason | null };

/**
 * ui/src/bridge.ts의 connect()가 돌려준다. 안드로이드에서는 네이티브 통로를, 브라우저에서는 체험 엔진을 감싼다.
 * onmessage를 지정한 뒤 { t: 'ready' }를 보낸다.
 */
export interface DeckBridge {
  post(intent: DeckIntent): void;
  onmessage: ((message: EngineMessage) => void) | null;
}
