/**
 * Tapnaru · 태블릿과 컴퓨터 사이의 통신 규약 v1
 *
 * 연결   태블릿이 등록된 컴퓨터마다 하나씩 wss://<주소>:<포트>/v1 에 붙는다. 하위 규약 이름은 'deck.1'.
 *        컴퓨터의 인증서는 스스로 만든 P-256 인증서이고, 태블릿은 등록할 때 받은 공개키 지문(SPKI의 SHA-256)과 비교한다.
 *        Origin 머리글이 있으면(웹 브라우저) 연결을 거절한다.
 * 형식   한 메시지는 JSON 객체 하나, UTF-8로 64KiB 이하의 텍스트 프레임. 이진 프레임은 받지 않는다.
 *        모르는 t와 모르는 필드는 무시한다. 필수 필드가 없거나 형식이 다르면 그 연결을 끊는다. 값이 null인 필드는 적지 않아도 된다.
 * 버전   v는 [major, minor]. major가 다르면 연결하지 않는다. minor 차이는 features로 구별한다.
 * 시간   어떤 필드도 상대의 시계를 전제로 하지 않는다. 기한은 받은 순간부터의 ms이거나, 발급한 쪽만 아는 nonce다.
 *        기한을 재는 시계는 절전 시간까지 흐르는 단조 시계다.
 *        (Windows QueryInterruptTime, macOS mach_continuous_time, Android elapsedRealtime)
 * 순서   하나의 연결 안에서는 순서가 보장된다. 연결이 끊기면 그 세션의 모든 것(자격, 기다리던 명령, 순번)은 끝난다.
 *        끊긴 뒤 다시 보내는 명령은 없다.
 * 역할   컴퓨터 한 대를 제어하는 태블릿은 하나다. 나머지(observe)는 상태를 보기만 한다. 자격 요청은 observe_only로 거절하고,
 *        app.set, record, shortcut.*, cal.*은 답 없이 버린다. 역할이 바뀌면 컴퓨터가 bye(replaced)로 끊고 태블릿이 다시 인사한다.
 * 문턱   인사를 마치지 않은 연결은 helloMs 안에 끊고, strangers개를 넘으면 오래된 것부터 끊는다. 그동안의 메시지는 helloBytes 이하만 받는다.
 *        여섯 자리를 견주고 있는 연결은 인사한 연결처럼 다룬다. 밀어내지 않고, 양쪽이 beat로 살아 있는지 본다.
 */

import type { ActionId, AppRef, Result } from './deck-ui.ts';

export const LIMITS = {
  messageBytes: 65536,
  /** 제어 자격: 컴퓨터가 nonce를 낸 순간부터 이 시간까지만 유효하다. 답이 늦게 와도 늘어나지 않는다. */
  leaseMs: 900,
  /** 제어 번호(epoch)의 상한. 이보다 큰 값은 잘못된 것이다. 받아들이면 그 뒤의 올바른 번호가 모두 막힌다. */
  epochs: 1000000000,
  /** 다음 nonce까지의 간격. 답하지 않은 nonce는 한 번에 하나뿐이다. */
  renewMs: 250,
  /** 태블릿이 이전 컴퓨터의 자격이 끝났다고 보는 여유. nonce를 받은 순간 + leaseMs + marginMs */
  marginMs: 100,
  /** 아무것도 보내지 않은 채 이 시간이 지나면 beat를 보낸다. */
  beatMs: 1000,
  /** 아무것도 받지 못한 채 이 시간이 지나면 끊긴 것으로 본다. */
  silentMs: 3000,
  /** 등록 창이 열려 있는 시간과 여섯 자리 비교 시간 */
  pairMs: 120000,
  /** 직접 고르기 확인을 기다리는 시간 */
  confirmMs: 20000,
  /** 단축키 기록을 기다리는 시간 */
  recordMs: 20000,
  /** 결과를 기다리는 시간. 지나면 '확인 못 함'이다. 다시 보내지 않는다. */
  resultMs: 3000,
  /** 1초에 받아들이는 명령 수. 음량처럼 이어지는 조절을 포함한다. */
  actionsPerSecond: 40,
  /** 이 개수만큼 최근 결과를 기억한다. 같은 번호의 명령이 다시 오면 실행하지 않고 그 결과를 돌려준다. */
  results: 64,
  /** 컴퓨터 한 대에 저장하는 사용자 단축키의 수. 승인을 기다리는 것까지 센다. 동작표(map)가 messageBytes를 넘지 않게 한다. */
  shortcuts: 200,

  // 인사하기 전의 연결
  helloBytes: 4096,
  helloMs: 5000,
  strangers: 8,

  /** 허브가 온 뒤 공유 스피커를 기다리는 시간. 지나면 보이지 않는다고 말한다. */
  speakerMs: 8000,

  // 교정
  /** 마지막 장치 변화 뒤 이만큼 조용하면 다 옮겨 왔다고 본다. */
  settleMs: 700,
  /** 끝났다는 말을 듣지 못한 교정을 버리는 시간 */
  calMs: 900000,

  /** 앞에 왔던 창을 이만큼 기억한다. 잊은 창이 다시 오면 처음 온 창으로 친다. */
  windows: 32,
} as const;

// ───────────────────────────── 등록과 인사 ─────────────────────────────
//
// 서명과 지문에 쓰는 글자열은 아래 함수 그대로다. 줄바꿈(\n)으로 잇고 UTF-8로 바꾼다.
//   hello 증명   sign("deck.1 hello", host, tablet, nonce, spki)
//   등록 증명    sign("deck.1 pair", host, tablet, nonce, spki, token 또는 빈 문자열)
//   비교 약속    sha256("deck.1 commit", spki, keyHash, hostNonce)
//   여섯 자리    sha256("deck.1 code", spki, keyHash, tabletNonce, hostNonce)의 앞 4바이트(big endian) % 1000000
// spki는 태블릿이 이 TLS 연결에서 실제로 본 인증서의 지문, keyHash는 태블릿 공개키(SPKI DER)의 SHA-256.
// 바이트 값은 모두 덧붙임 없는 base64url. 서명은 SHA-256 ECDSA(P-256)의 DER 형식.
//
// 여섯 자리 비교는 컴퓨터가 먼저 약속(commit)을 내고 태블릿의 nonce를 받은 뒤 자기 nonce를 밝힌다.
// 가운데서 가로챈 쪽이 숫자를 맞출 때까지 값을 고르지 못하게 하는 절차다.
//
// QR    deck://pair?v=1&h=<host>&n=<이름>&o=<windows|macos>&a=<주소:포트>,<주소:포트>&k=<spki>&t=<token>
//       token은 한 번만 쓸 수 있고 등록 창이 닫히면 사라진다. QR로 등록하면 비교 단계가 없다.
// mDNS  _deckhost._tcp  TXT v=1, h=<host>, n=<이름>, o=<os>. 찾는 데만 쓰고 신원 확인에는 쓰지 않는다.

export type Version = [number, number];

/** 실제로 오가는 모양. 아래 형식에서 값이 null일 수 있는 필드는 빠져 있을 수 있다. */
export type Sent<T> = T extends readonly unknown[] ? { [K in keyof T]: Sent<T[K]> }
  : T extends object ? { [K in keyof T as null extends T[K] ? never : K]: Sent<T[K]> } & { [K in keyof T as null extends T[K] ? K : never]?: Sent<T[K]> }
  : T;

export interface HostCard {
  id: string;                 // 설치할 때 만든 무작위 값
  name: string;
  os: 'windows' | 'macos';
  form: 'desktop' | 'laptop';
  version: string;
}

// ───────────────────────────── 컴퓨터 → 태블릿 ─────────────────────────────

export type FromHost =
  // 연결 직후. 누구에게든 보낸다.
  | { t: 'challenge'; v: Version; host: string; nonce: string }
  | { t: 'reject'; code: string }                       // 보낸 뒤 연결을 닫는다. code는 reasons.json
  // 등록
  | { t: 'pair.commit'; commit: string }
  | { t: 'pair.reveal'; nonce: string }
  | { t: 'paired' }                                     // 등록을 마쳤다. 연결을 닫고 새로 걸어 hello로 인사한다.
  // 인사가 끝났다. 이어서 떨어져서 조종하는 앱마다 live, 공통 단축키 표, 앞에 있는 앱의 표, full context, 앱 목록, info가 이 순서로 온다.
  /** epoch: 이 태블릿에게서 본 가장 큰 제어 번호. 태블릿은 이보다 큰 번호만 쓴다. */
  | { t: 'welcome'; session: string; role: 'control' | 'observe'; epoch: number; host: HostCard; addresses: string[]; features: string[] }
  | Context
  | Map
  | Info
  | Live
  | Apps
  | { t: 'icon'; ref: AppRef; png: string | null }      // base64 PNG 96×96. 45,000자 이하
  /** 장면의 지금 모습 한 장. base64 JPEG, 높이 LIVE_LIMITS.shotHeight. 찍을 수 없거나 한 가지 색뿐이면(소스가 쉬는 장면) null */
  | { t: 'shot'; pack: string; ref: string; jpg: string | null }
  // 제어 자격
  | { t: 'lease.confirm'; epoch: number; key: string; ms: number }        // 직접 고르기: 이 키를 누르길 기다린다.
  | { t: 'lease.challenge'; epoch: number; nonce: string }
  | { t: 'lease.refused'; epoch: number; code: string }
  /** 이 epoch의 자격은 끝났다. 요청에 대한 답일 수도, 컴퓨터가 스스로 끝낸 것일 수도 있다. 이후 이 epoch의 명령은 모두 거절한다. */
  | { t: 'lease.ended'; epoch: number; code: string }
  // 명령
  /** key: code가 modifiers_held일 때 눌려 있는 수정 키. us: 받아서 보낼 때까지 */
  | { t: 'result'; id: number; state: Exclude<Result, 'pending' | 'unknown'>; code: string | null; key?: string; us?: number }
  // 단축키 기록
  | { t: 'record.state'; req: number; state: 'waiting' | 'saved' | 'denied' | 'failed'; chord: string | null; action: ActionId | null; code: string | null }
  // 교정
  | CalibrationReport
  // 직접 고르기 중에 이 컴퓨터에서 사용자가 입력했다(watch로 요청한 동안만, 1초에 한 번 이하).
  | { t: 'activity' }
  | { t: 'beat' }
  | { t: 'bye'; code: string };                         // unpaired, replaced, shutdown, asleep

/**
 * 제어 판단에 쓰는 상태. 바뀐 구획만 통째로 보낸다. welcome 뒤 첫 메시지와 resync의 답은 모든 구획을 담고 full이 true다.
 * seq는 세션에서 1부터 1씩 오른다. 건너뛰면 태블릿은 잠그고 resync를 보낸다. 컴퓨터는 이 세션에서 보낸 표를 모두 다시 보낸 뒤 full context로 답한다.
 */
export interface Context {
  t: 'context';
  seq: number;
  full: boolean;
  probe?: string;             // 이 확인 요청을 받고 장치를 새로 읽은 결과다. usb와 screen이 반드시 들어 있다.
  usb?: Usb;
  screen?: 'ready' | 'locked' | 'asleep';
  paused?: boolean;           // 컴퓨터에서 태블릿 입력을 잠시 막았다.
  focus?: Focus;
  input?: Input;
  audio?: AudioReport;
}

/** 이 컴퓨터가 지금 본 공유 장치. 이름·일련번호·경로는 보내지 않는다. */
export interface Usb {
  cal: string | null;         // 마지막으로 통과한 교정의 식별자. 태블릿의 것과 다르면 판정에 쓰지 않는다.
  /** 교정한 기준 장치가 붙거나 떨어질 때마다 1씩 오른다. 교정하기 전에는 허브나 키보드 종류의 USB 장치가 하나라도 바뀌면 오른다. */
  gen: number;
  hub: 'present' | 'absent' | 'unknown';
  keyboard: 'on_path' | 'off_path' | 'absent' | 'unknown';
}

export interface Focus {
  epoch: number;              // 앞에 있는 창이 바뀔 때마다 1씩 오른다.
  /** 앞에 있는 창이 처음 앞에 왔던 때의 epoch. 창을 구별하는 번호다. 다른 창에 갔다 와도 그대로이고, 창에 딸린 대화상자는 그 창으로 친다. 앞에 창이 없으면 0 */
  window: number;
  app: { ref: AppRef; name: string; pack: string | null; state: 'active' | 'excluded' | 'blocked' | 'available' } | null;
  link: 'none' | 'on' | 'lost';                         // 앱 연동의 상태
  mode: string | null;        // 연동이 알려 준 상태 이름(OBJECT, color …)
  modeEpoch: number;          // mode나 link가 바뀔 때마다 1씩 오른다.
  map: number;                // 지금 쓰는 단축키 표의 번호. 같은 번호의 map 메시지가 먼저 온다.
}

/** 앞에 있는 창이 키 입력을 받을 수 있는지. 문자 키는 text나 ime가 true면 보내지 않는다. */
export interface Input {
  text: boolean;              // 글자를 입력하는 칸에 있다.
  ime: boolean;               // 한글 입력 상태
  /** app_busy: 앞에 있는 앱이 응답하지 않는다. 지금 보내면 언제 처리될지 모른다. */
  lock: null | 'elevated_window' | 'secure_input' | 'dialog_open' | 'app_busy' | 'permission_denied';
}

/**
 * 이 앱에서 각 동작이 실제로 보낼 단축키. 화면의 키 표기는 이 값으로 그리고, 컴퓨터도 실행할 때 같은 표를 쓴다.
 * 그 번호를 쓰는 context보다 먼저 온다. 세션에서 한 번 보낸 표는 내용이 바뀔 때만 다시 보낸다.
 * 등록하지 않은(active가 아닌) 앱은 공통 표(ref null)를 쓴다. 공통 동작의 조합이 다른 앱(팩의 common)만 등록 전에도 제 표를 쓴다.
 */
export interface Map {
  t: 'map';
  ref: AppRef | null;         // null이면 공통 동작만 있다.
  rev: number;
  items: Record<ActionId, MapItem>;
}
export interface MapItem {
  /** 보낼 단축키. link나 host, none이면 참고 표기이고 null일 수 있다. */
  chord: string | null;
  via: 'keys' | 'link' | 'host' | 'none';               // none이면 이 컴퓨터에서 쓸 수 없다.
  code?: string;              // none이거나 지금 막힌 이유
  /** 사용자가 이 컴퓨터에서 기록한 단축키 */
  label?: string;
}

export interface AudioReport {
  mixer?: { ref: string; name: string; volume: number; muted: boolean }[] | null;
  spotify?: {
    gen: number; title: string; artist: string; playing: boolean; previous: boolean; toggle: boolean; next: boolean;
    /** Windows가 길이와 위치를 모두 알려 준 경우에만 보낸다. 일시 정지 중에도 표시는 유지한다. */
    elapsedSec?: number | null; durationSec?: number | null;
  } | null;
  output: {
    ref: string;              // 세션 안에서만 쓰는 별칭
    gen: number;              // 붙거나 떨어지거나 기본 장치가 바뀔 때마다 오른다.
    name: string;
    kind: 'speaker' | 'headphones' | 'display' | 'other';
    shared: boolean;
    volume: number | null;    // 0~100
    muted: boolean | null;
    canVolume: boolean;
    canMute: boolean;
  } | null;
  /**
   * 공유 스피커. none: 교정에서 찾지 못했거나 공유 장치가 이 컴퓨터에 없다. here: 쓸 수 있다.
   * pending: 이 컴퓨터에 있어야 하는데 아직 보이지 않는다. absent: speakerMs가 지나도록 보이지 않는다.
   */
  speaker: 'none' | 'here' | 'pending' | 'absent';
  choices: { ref: string; name: string; kind: 'speaker' | 'headphones' | 'display' | 'other' }[];
  switchable: boolean;
  mic: { ref: string; gen: number; name: string; live: boolean | null; canMute: boolean } | null;
}

/** 관찰 정보. 밀리면 마지막 값만 보낸다. 명령의 근거로 쓰지 않는다. */
export interface Info {
  t: 'info';
  metrics?: {
    cpu: number | null; gpu: number | null;
    ram: [number, number] | null; vram: [number, number] | null;   // [쓴 양, 전체] GB
    temp: number | null; disk: number | null;
  } | null;                                                         // null이면 이 컴퓨터가 보내지 않기로 했다.
  jobs?: {
    id: string; app: string; kind: 'render' | 'export' | 'record' | 'stream' | 'other';
    /** reconnecting: 방송 서버와 끊겨 다시 붙어 보는 중이다. 이때도 시간은 흐르고 멈출 수 있다. */
    state: 'queued' | 'running' | 'reconnecting' | 'paused' | 'done' | 'cancelled' | 'failed' | 'stale';
    done: number | null; total: number | null; unit: 'frame' | 'percent';
    elapsedMs: number | null; ageMs: number;
  }[];
  nodes?: { id: string; name: string; state: 'ok' | 'warn' | 'down' | 'unknown'; storage: number | null; detail: { ko: string; en: string } | null; ageMs: number | null }[];
  tablet?: { firewall: boolean | null };
  /**
   * 코딩 에이전트의 사용량. 이 컴퓨터의 Orca가 아는 값이고, 태블릿이 metrics를 보고 싶어 하는 동안만 읽는다.
   * 빈 배열이면 이 컴퓨터에서는 읽을 수 없다. id는 contract/agents.json의 이름이다.
   * 계정의 이름, 주소, 요금제는 싣지 않고 기록하지도 않는다. 시각은 이 컴퓨터의 시계로 셈해 남은 시간으로만 보낸다.
   * ageMs가 null이면 limits는 비어 있다. 언제 읽은 값인지 모르면 그 값도 쓰지 않는다.
   */
  agents?: { id: string; ageMs: number | null; limits: { minutes: number; model: string | null; used: number; leftMs: number | null }[] }[];
}

/**
 * 떨어져서 조종하는 앱(팩에 scope가 host인 link 동작이 있는 앱. OBS)의 지금 모습. 달라질 때마다 통째로 보낸다.
 * 그 앱이 앞에 있는지와는 상관없고, 연동을 켜지 않았어도 인사한 뒤에 한 번은 보낸다.
 * 이름은 사용자가 앱에 지은 것이라 다듬어 보내고(LIVE_LIMITS), 앱의 암호나 파일의 자리는 어디에도 싣지 않는다.
 */
export interface Live {
  t: 'live';
  pack: string;
  /** none: 이 컴퓨터에서 연동을 켜지 않았다. lost: 켰지만 지금은 이어지지 않았다. */
  link: 'none' | 'on' | 'lost';
  /** 이어지지 않은 까닭. on이면 null */
  code: string | null;
  /** 동작의 지금. 이름은 팩 안의 이름. on은 켜고 끄는 동작(팩의 lit)의 상태이고 code는 지금 할 수 없는 까닭이다. 고르는 동작(팩의 list)의 code는 내보낼 수 없는 까닭이고, 올려 두는 것은 그래도 된다. 적지 않은 동작은 할 수 있다. */
  items: Record<string, { on: boolean | null; code: string | null }>;
  /** 사용자가 앱에서 만든 것(팩의 list). 앱에 보이는 차례대로. ref는 이름을 바꿔도 그대로인 값이고 영문자, 숫자, -, _ 3~64자다. 그렇지 않은 것은 태블릿이 버린다. */
  list: { ref: string; name: string }[];
  /** list에서 지금 나가고 있는 것 */
  now: string | null;
  /** 다음에 내보내려고 올려 둔 것. 고르면 곧바로 나가는 때(스튜디오 모드가 꺼짐)에는 null */
  next: string | null;
}
/** shot은 그림의 글자 수, blank는 한 가지 색으로 찍힌 그림의 글자 수(실제로 재면 3,908). 그보다 크지 않으면 보낼 것이 없다. */
export const LIVE_LIMITS = { list: 100, name: 48, shot: 45_000, blank: 4_400, shotHeight: 288, shotQuality: 60 } as const;

/** 앱 목록. 1번부터 차례로 나눠 보내고, 같은 rev의 parts개를 모두 받으면 통째로 바꾼다. */
export interface Apps {
  t: 'apps';
  rev: number; part: number; parts: number;
  items: {
    ref: AppRef; name: string; pack: string | null; icon: boolean;
    state: 'active' | 'excluded' | 'blocked' | 'available';
    running: boolean;
    /**
     * 앱 안의 모듈과 어디까지 이어졌는가. 연동이 없는 앱이면 null
     * on 이어져 있다 · wait 켜 두었다. 앱이 켜지면 저절로 이어진다 · off 꺼 두었거나 사용자가 컴퓨터에서 할 일이 남았다 · setup 아직 설치하지 않았다
     */
    link: 'on' | 'wait' | 'off' | 'setup' | null;
  }[];
}

/** 교정 중에 장치가 움직일 때마다, 그리고 cal.mark를 받았을 때 보낸다. 개수만 알린다. */
export interface CalibrationReport {
  t: 'cal.report';
  run: string;
  leg: number;
  settled: boolean;           // 마지막 변화 뒤 충분히 조용하다.
  /** 이 구간에서 새로 붙은 것과 떨어진 것 */
  gained: CalCount; lost: CalCount;
  /** 지금까지의 모든 구간에서 함께 움직인 공유 장치. 아직 모르면 null */
  hub: boolean | null; keyboard: boolean | null; speaker: boolean | null; tablet: boolean | null;
}
/**
 * 교정이 정하는 판정 근거. 세 차례 왕복에서 빠짐없이 함께 움직인 것만 쓴다.
 * hub       키보드 위쪽에서 통째로 움직이는 허브. 수신기가 빠져도 제어를 유지하고 안내만 한다.
 * keyboard  움직이는 허브가 없는 배선. 교정한 자리의 키보드(수신기)를 본다.
 */
export type Basis = 'hub' | 'keyboard';
export interface CalCount { hub: number; keyboard: number; mouse: number; speaker: number; other: number }

// ───────────────────────────── 태블릿 → 컴퓨터 ─────────────────────────────

export type FromTablet =
  | { t: 'hello'; v: Version; tablet: string; name: string; app: string; proof: string }
  | { t: 'pair'; v: Version; tablet: string; name: string; app: string; key: string; token: string | null; proof: string }
  | { t: 'pair.nonce'; nonce: string }
  | { t: 'pair.accept' }                                // 태블릿에서 숫자가 같다고 했다. 컴퓨터에서도 같다고 해야 끝난다.
  // 상태
  | { t: 'resync' }
  | { t: 'probe'; id: string }                          // 장치를 새로 읽어 context로 답한다.
  | { t: 'want'; metrics: boolean; activity: boolean; skin?: string; dark?: boolean }  // 제어용 태블릿의 테마. 구버전은 두 필드를 생략한다.
  | { t: 'beat' }
  // 제어 자격. epoch는 태블릿만 올린다. 컴퓨터는 이미 본 값보다 작거나 끝났거나 LIMITS.epochs보다 큰 epoch를 거절한다. 새 요청은 앞의 자격을 대신한다.
  // auto는 교정한 공유 장치가 그 컴퓨터에 있을 때만 얻는다. single은 등록한 컴퓨터가 하나뿐일 때 쓰며 공유 장치를 보지 않는다.
  // manual은 컴퓨터에서 확인 키를 눌러야 얻는다. 그 허락은 장치가 움직이거나, 입력을 받을 수 없게 되거나, 마지막 번호를 release하거나, 연결이 끊기면 끝난다.
  | { t: 'lease.request'; epoch: number; basis: 'auto' | 'manual' | 'single' }
  | { t: 'lease.answer'; epoch: number; nonce: string }
  | { t: 'lease.release'; epoch: number }               // 답은 lease.ended
  // 명령. nonce는 마지막으로 답한 값이다. 컴퓨터는 그 nonce의 나이로 늦은 명령을 버린다.
  | Action
  // 앱과 단축키. 입력을 보내지 않으므로 자격이 없어도 된다.
  /** available은 지우기다. 그 앱에서 기록한 단축키까지 지운다. */
  | { t: 'app.set'; ref: AppRef; state: 'active' | 'excluded' | 'blocked' | 'available' }
  | { t: 'icon.get'; ref: AppRef }
  | { t: 'shot.get'; pack: string; ref: string }        // live의 list에 있는 것의 그림. 답은 shot이고, 앞의 답을 받은 뒤에 다음 것을 부탁한다.
  | { t: 'record'; req: number; ref: AppRef | null; label: string }
  | { t: 'record.cancel'; req: number }
  /** 가져온 설정에 있던 단축키. 컴퓨터에서 승인해야 쓸 수 있다. */
  | { t: 'shortcut.propose'; items: { action: ActionId; pack: string | null; ref: AppRef | null; chord: string; label: string }[] }
  // 교정. 태블릿이 구간을 세고 컴퓨터는 구간마다 무엇이 오갔는지 알린다.
  // begin 뒤 첫 mark가 구간 1을 연다. 구간은 마지막으로 조용했던 모습에서 다음 mark까지다. 같은 번호의 mark가 다시 오면(다시 이어졌다)
  // 견주는 모습은 그대로 두고 지금 모습만 다시 알린다. 통과했을 때만 end(accept)로 저장하고, 그 밖에는 앞서 쓰던 기준을 그대로 둔다.
  // 한쪽이 끊기거나 잠들면 그 교정은 실패다. 태블릿은 context의 cal이 자기 값과 다르면 end를 한 번 더 보내고 다시 묻는다. 모르는 run이면
  // 컴퓨터가 무시한다. 그래도 다르고 두 컴퓨터의 cal이 서로 같으면 태블릿이 그 값을 따른다.
  | { t: 'cal.begin'; run: string }
  | { t: 'cal.mark'; run: string; leg: number }         // 새 구간을 시작한다.
  | { t: 'cal.end'; run: string; accept: boolean; basis: Basis };

export interface Action {
  t: 'action';
  id: number;                 // 세션에서 1부터 오른다. 같은 번호가 다시 오면 먼저 한 결과를 돌려준다.
  epoch: number;
  nonce: string;
  action: ActionId;           // 팩의 동작, user.<값>(기록한 단축키), 또는 아래 host.*
  /** 화면에 보이던 창과 모드. host 범위의 동작에는 없다. 컴퓨터의 지금 값과 다르면 취소한다. */
  focus?: number;
  mode?: number;
  map?: number;
  args?: ActionArgs;
}

/**
 * host.app.volume   { ref, gen, value }  mixer의 세션 별칭과 output.gen
 * host.app.mute     { ref, gen, on }
 * host.spotify.play { gen, on }          spotify.gen과 재생할지 여부
 * host.spotify.previous / host.spotify.next { gen }
 * host.volume       { ref, gen, value }
 * host.mute         { ref, gen, on }
 * host.mic          { ref, gen, on }     on=true면 소리가 들어간다
 * host.output       { ref }              switchable일 때만
 * host.output.open  소리 설정을 연다
 * host.focus        { ref }              features에 host.focus가 있을 때만. 등록해 둔 실행 중인 앱으로만 전환
 * host.open         { ref }              보관함에 등록한 앱만. 켜져 있으면 앞으로 가져온다
 *
 * 떨어져서 조종하는 동작(obs.record)도 창과 상관없으므로 focus, mode, map이 없다. 지금 상태를 뒤집으라는 말은 없고 언제나 원하는 상태를 적는다.
 * 켜고 끄는 동작      { on }               이미 그 상태면 아무것도 하지 않고 done이다
 * list 동작          { ref, on }          on=true면 곧바로 내보내고, false면 다음에 내보낼 것으로 올려 둔다. 그 자리가 없어졌으면 mode_changed로 거절한다
 */
export interface ActionArgs { ref?: string; gen?: number; value?: number; on?: boolean }
