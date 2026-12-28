/**
 * 앱별 배열 팩(contract/packs/*.json)의 형식.
 * 태블릿은 이름·기호·배열을, 컴퓨터는 실행할 단축키를 같은 파일에서 읽는다. 태블릿은 동작 이름만 보낸다.
 */

import type { KeyShape, Palette, Text, Tone } from './deck-ui.ts';

export interface Pack {
  format: 1;
  id: string;                      // 영문 소문자와 숫자
  version: string;
  name: Text;
  /**
   * windows는 실행 파일 이름(소문자), macos는 번들 식별자. common은 비워 둔다.
   * store는 Microsoft Store의 바로 가기가 도우미를 가리킬 때 쓰는 전체 앱 ID(AUMID)다. 첫 실행 파일로 연결한다.
   * window는 Windows에서 창 클래스 이름의 앞부분이다. 실행 파일로 팩을 찾지 못한 앱의 창에만 쓴다. 같은 바탕으로 만든 앱은 받는 단축키가 같다.
   */
  match: { windows: string[]; macos: string[]; window?: string[]; store?: string[] };
  /** linked: 앱 안의 연동이 있다. keys: 대조한 단축키 배열. template: 제 배열이 없고 공통 동작의 조합만 안다. */
  support: 'linked' | 'keys' | 'template';
  /** 등록하지 않아도 전용 배열을 쓴다. 운영체제에 딸린 앱(파일 관리자)에만 쓴다. */
  always?: true;
  /**
   * 연동이 이어졌는데 모드를 말하지 않으면 아직 열린 작업이 없는 것이다. Resolve는 프로젝트를 고르기 전까지 그렇다.
   * 그동안 보낸 키는 버려지므로 잠근다. 창이 여럿일 때 모드를 하나로 말하지 못하는 앱(Blender)에는 쓰지 않는다.
   */
  blank?: true;
  /** 이 앱이 앞에 있을 때 화면 전체가 띠는 색 */
  palette: Palette;
  /** 단축키를 무엇과 대조했는지. 대조하지 못했으면 null */
  checked: { windows: string | null; macos: string | null };
  groups: Record<string, PackGroup>;
  actions: Record<string, PackAction>;
  /**
   * 뜻은 같은데 이 앱에서만 조합이 다른 공통 동작. 적지 않은 운영체제에서는 공통 조합 그대로다. null이면 이 앱에 없는 동작이다.
   * 배열이 없는 팩(template)은 이것만 알려 주고, 배열은 기본 덱을 쓴다.
   */
  common?: Record<string, { win?: string; mac?: string } | null>;
  modes: PackMode[];
}

/** 동작을 고르는 목록의 묶음이면서 키 색의 단위. 색만 보고도 하는 일의 갈래를 알 수 있어야 한다. */
export interface PackGroup extends Text { tone: Tone }

export interface PackAction {
  label: Text;
  icon: string;                    // contract/icons.json
  group: string;
  tone?: Tone;                     // 묶음과 색이 다를 때만
  /**
   * app         이 앱의 창이 앞에 있을 때만. 기본값
   * foreground  앞에 있는 창이면 어디든(복사, 저장)
   * host        창과 무관한 컴퓨터 동작(캡처)
   *
   * host이면서 link면 '떨어져서 조종하는 동작'이다. 다른 앱을 쓰는 동안에도 연동으로 실행한다(OBS의 녹화). 지금 상태는 규약의 live가 알려 주고,
   * 단축키 표(map)에는 싣지 않는다. 다른 앱의 배열에도 놓을 수 있다.
   */
  scope?: 'app' | 'foreground' | 'host';
  /** 단축키. 없거나 null이면 그 운영체제에서 쓸 수 없다. 표기는 CHORD */
  win?: string | null;
  mac?: string | null;
  /** 글자 칸에 커서가 있어도 앱이 mac의 조합을 명령으로 받는다. Opt가 든 조합은 보통 특수 문자가 되므로, 앱의 공식 키 표에서 확인한 것에만 적는다. */
  command?: true;
  /** 앱 연동이 이 이름의 동작을 직접 실행할 수 있다. 연동이 살아 있으면 단축키 대신 쓴다. */
  link?: true;
  /**
   * 켜고 끄는 동작. 켜져 있으면 이 이름과 기호로 바뀌고 칸이 밝아진다. 이름은 누르면 할 일이다(녹화 시작 → 녹화 끝내기).
   * 태블릿은 뒤집으라고 하지 않고 보이던 것의 반대로 만들어 달라고 부탁한다. 두 번 닿거나 화면이 늦어도 거꾸로 되지 않는다.
   * gesture는 켜져 있을 때만 길게 눌러야 하는 동작에 적는다. 적지 않으면 꺼져 있을 때와 같다.
   */
  lit?: { label: Text; icon?: string; gesture?: 'hold' };
  /**
   * 사용자가 앱에서 만든 것(장면) 가운데 하나를 고르는 동작. 칸에는 'obs.scene:<ref>'로 놓인다.
   * 배열에 적은 'scene:1'은 앱에 보이는 차례의 첫째가 들어갈 자리다. 그만큼 만들지 않았으면 | 뒤의 동작이 오고, 그것도 없으면 빈 칸이다.
   */
  list?: true;
  /** 컴퓨터 자체 동작. 단축키 대신 운영체제가 마련한 길로 실행한다. */
  host?: HostAct;
  /** 이 운영체제에만 있는 컴퓨터 동작 */
  os?: 'windows' | 'macos';
  /** 이 모드에서만 뜻이 있다. 없으면 모든 모드 */
  modes?: string[];
  gesture?: 'tap' | 'hold';        // hold는 되돌리기 어렵거나 오래 걸리는 동작
  repeat?: true;                   // 길게 누르면 반복
  /**
   * 길게 누르면 실행할 짝. 같은 팩의 동작 이름이거나 'common.redo'처럼 공통 동작이다. 반대이거나 한 걸음 더 나간 동작만 둔다.
   * 칸에 처음 놓일 때 붙는 값이라 편집에서 바꿀 수 있다. repeat와 함께 쓰지 않고, common의 동작에는 두지 않는다.
   */
  pair?: string;
  /**
   * 누르면 앱이 옮겨 가는 상태(연동이 알려 주는 이름). 이미 그 상태면 앱은 아무것도 알리지 않는다.
   * 그때는 태블릿이 펼쳐 둔 모드를 스스로 접는다.
   */
  to?: string;
}

/**
 * Windows는 windows/Deck.App/Desk.cs, macOS는 macos/Sources/DeckHost/MacDesk.swift가 실행한다.
 * folder.work는 사용자가 정한 폴더를 연다. 정하지 않았으면 파일 관리자를 연다. window.last는 바로 전에 쓰던 창을 앞으로 가져온다.
 */
export type HostAct =
  | 'capture.region' | 'capture.video' | 'folder.work'
  | 'windows.overview' | 'windows.desktop' | 'window.last' | 'window.left' | 'window.right' | 'window.maximize' | 'window.minimize' | 'desktop.previous' | 'desktop.next'
  | 'media.toggle' | 'media.previous' | 'media.next'
  | 'screen.lock' | 'search.open' | 'emoji.open' | 'clipboard.history' | 'dictation.start';

export interface PackMode {
  id: string;
  label: Text;
  /**
   * 연동이 알려 주는 상태 이름. 하나라도 같으면 이 모드다.
   * common에서는 태블릿이 기본 덱을 띄운 까닭이다. none은 앞에 앱이 없거나 사용자가 펼쳤거나 그 앱에 아무것도 보내지 않을 때, app은 전용 배열이 없는 앱이 앞에 있을 때 처음 보인다.
   */
  link?: string[];
  /**
   * 연동 중에도 탭을 눌러 펼칠 수 있다. 앱의 상태와 상관없이 쓸 수 있는 동작만 담는다.
   * 앱의 상태가 바뀌면 접히고 그 상태의 모드가 돌아온다.
   */
  open?: true;
  /**
   * lead는 강조할 칸(1~12). cells는 항상 12개이고 null은 빈 칸. 'common.save'처럼 다른 팩의 동작을 가리킬 수 있다.
   * common의 'program:1'부터는 이 컴퓨터에서 쓰는 프로그램이 차례로 들어갈 자리다. 앱을 추가할 첫 자리를 지나면 | 뒤의 공통 동작을 쓴다.
   * common의 'agent:claude|folder'는 그 에이전트의 사용량이 놓일 자리다. 사용량을 읽을 컴퓨터가 없으면 | 뒤의 동작이 대신 온다.
   * 'scene:1|studio'처럼 list 동작의 이름에 차례를 붙인 것은 사용자가 앱에서 만든 것이 들어갈 자리다. 그런 자리만 있는 쪽은 들어갈 것이 하나도 없으면 보이지 않는다.
   *
   * 떨어져서 조종하는 동작(scope가 host인 link)이 있는 모드는 그 앱이 뒤에 있어도 쓸 수 있다. 고정해 두고 다른 앱을 쓸 때 보이는 모드이고,
   * 연동을 켜 두었으면 처음 보이는 모드이기도 하다.
   */
  pages: { shape?: KeyShape; lead: number | null; cells: (string | null)[] }[];
}

const WIN_MODS = ['Ctrl', 'Alt', 'Shift'];
const MAC_MODS = ['Ctrl', 'Opt', 'Shift', 'Cmd'];
export const KEYS = [
  ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ', ...'0123456789',
  ...Array.from({ length: 24 }, (_, i) => `F${i + 1}`), ...Array.from({ length: 10 }, (_, i) => `Num${i}`),
  'NumDot', 'Space', 'Enter', 'Esc', 'Tab', 'Backspace', 'Delete', 'Insert', 'Up', 'Down', 'Left', 'Right', 'Home', 'End', 'PageUp', 'PageDown',
  'Comma', 'Period', 'Slash', 'Semicolon', 'Quote', 'LBracket', 'RBracket', 'Backslash', 'Minus', 'Equal', 'Backquote',
] as const;

/** 조합 표기: 수정 키를 정해진 순서(Ctrl, Alt|Opt, Shift, Cmd)로 앞에 두고 마지막에 키 하나. 예: Ctrl+Shift+Z, Opt+Cmd+G */
export function parseChord(text: string, os: 'windows' | 'macos'): { mods: string[]; key: string } | null {
  const parts = text.split('+');
  const key = parts.pop()!;
  const order = os === 'windows' ? WIN_MODS : MAC_MODS;
  const at = parts.map((m) => order.indexOf(m));
  if (at.some((v, i) => v < 0 || (i > 0 && v <= at[i - 1]!))) return null;
  if (os === 'macos' && /^(F2[1-4]|Insert)$/.test(key)) return null;      // 맥에는 없는 키
  return (KEYS as readonly string[]).includes(key) ? { mods: parts, key } : null;
}

const SHOWN: Record<string, string> = {
  Up: '↑', Down: '↓', Left: '←', Right: '→', Comma: ',', Period: '.', Slash: '/', Semicolon: ';', Quote: "'", LBracket: '[', RBracket: ']',
  Backslash: '\\', Minus: '-', Equal: '=', Backquote: '`', PageUp: 'Page Up', PageDown: 'Page Down', NumDot: 'Num .',
};
const MAC_SHOWN: Record<string, string> = { Ctrl: '⌃', Opt: '⌥', Shift: '⇧', Cmd: '⌘', Enter: 'Return', Backspace: '⌫', Delete: '⌦' };

/** 화면 표기. 각 구현은 contract/keys.json의 표기와 같아야 한다. */
export function legendOf(text: string, os: 'windows' | 'macos'): string[] {
  const c = parseChord(text, os);
  if (!c) return [];
  return [...c.mods, c.key].map((k) => (os === 'macos' && MAC_SHOWN[k]) || SHOWN[k] || k.replace(/^Num(\d)$/, 'Num $1'));
}

/**
 * Ctrl과 함께 눌렀을 때 맥의 글자 칸이 스스로 쓰는 글자. 줄 편집(https://support.apple.com/en-us/102650, Y와 V는 AppKit의 기본값), 탭과 줄바꿈이 되는 I·J·M,
 * 터미널에서 줄과 낱말을 지우는 U·W(https://support.apple.com/guide/terminal/keyboard-shortcuts-trmlshtcts/mac)다. Opt까지 누르면 낱말을 건너는 B와 F만 남는다.
 */
const MAC_LETTERS = 'ABDEFHIJKLMNOPTUVWY', MAC_WORDS = 'BF';
const MAC_EDITING = /^(Enter|Backspace|Delete|Up|Down|Left|Right|Home|End|PageUp|PageDown)$/;

/**
 * 글자를 입력하는 칸에서 문서를 바꾸거나 커서를 옮길 수 있는 조합.
 * Windows는 Ctrl·Alt가 있으면 명령으로 본다. macOS는 Cmd가 있거나, 글자 칸이 쓰지 않는 키를 Ctrl과 함께 눌러야 명령이다. Opt는 특수 문자를 만든다.
 * Shift+Insert는 붙여넣기다.
 */
export function isTyping(text: string, os: 'windows' | 'macos'): boolean {
  const c = parseChord(text, os);
  if (!c) return true;
  const command = os === 'windows' ? c.mods.includes('Ctrl') || c.mods.includes('Alt') || text === 'Shift+Insert'
    : c.mods.includes('Cmd') || c.mods.includes('Ctrl') && !(c.key.length === 1 ? (c.mods.includes('Opt') ? MAC_WORDS : MAC_LETTERS).includes(c.key) : MAC_EDITING.test(c.key));
  return !command && !/^(F\d+|Esc)$/.test(c.key);
}

/** 한글 입력 상태에서 입력기가 가로채는 조합 */
export function isComposing(text: string, os: 'windows' | 'macos'): boolean {
  return isTyping(text, os) && /^[A-Z]$/.test(parseChord(text, os)?.key ?? 'A');
}

/**
 * 운영체제가 쓰거나 되돌릴 수 없는 조합. 팩과 사용자 단축키 모두에서 거절한다. 맥의 Ctrl+방향키는 Mission Control이, Ctrl+Space는 입력 언어 전환이 가로챈다.
 * 컴퓨터 쪽 구현은 contract/keys.json의 blocked를 읽는다. 두 목록이 같은지는 시험이 지킨다.
 */
export const FORBIDDEN = {
  windows: ['Alt+F4', 'Ctrl+Alt+Delete', 'Ctrl+Shift+Esc', 'Ctrl+Esc', 'Alt+Tab', 'Alt+Shift+Tab', 'Ctrl+Alt+Tab', 'Alt+Esc', 'Alt+Space'],
  macos: ['Cmd+Q', 'Shift+Cmd+Q', 'Opt+Shift+Cmd+Q', 'Ctrl+Cmd+Q', 'Opt+Cmd+Esc', 'Cmd+Tab', 'Shift+Cmd+Tab', 'Cmd+Space', 'Opt+Cmd+Space', 'Cmd+Backspace', 'Shift+Cmd+Backspace', 'Opt+Shift+Cmd+Backspace',
    'Ctrl+Space', 'Ctrl+Opt+Space', 'Ctrl+Up', 'Ctrl+Down', 'Ctrl+Left', 'Ctrl+Right'],
};
/** 지우는 키는 연동이 대상을 확인할 때만 쓴다. 키만 보내는 동작에는 쓰지 않는다. */
export const DELETING = ['Delete', 'Backspace'];

export function isForbidden(text: string, os: 'windows' | 'macos'): boolean {
  const c = parseChord(text, os);
  return !c || FORBIDDEN[os].includes(text) || DELETING.includes(c.key);
}
