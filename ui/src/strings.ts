import type { Lang, Text, Reason } from '../../contract/deck-ui.ts';
import reasons from '../../contract/reasons.json' with { type: 'json' };
import labels from '../../contract/ui-text.json' with { type: 'json' };
import { symbols } from './words/symbols.ts';
import { languageOf, languages, textOf } from './presentation.ts';

export const words: Record<string, Text> = { ...labels, ...symbols };
export let language: Lang = 'ko';
let product = '—';
export function localize(lang: Lang, productName: string) {
  language = languageOf(lang);
  product = productName;
  document.documentElement.lang = language;
}
export const tx = (value?: Text | null) => textOf(value, language);
export const word = (key: string, lang: Lang) => Object.hasOwn(words, key) ? textOf(words[key], lang) : key;
export const tr = (key: string) => word(key, language);
export const format = (key: string, values: Record<string, string | number>, lang = language) =>
  word(key, lang).replace(/\{(\w+)\}/g, (match, name: string) => Object.hasOwn(values, name) ? String(values[name]) : match);
// 이름, 앱, 기기 등 외부에서 온 값은 재해석하지 않고 한 번만 넣는다.
export function translated(make: (lang: Lang) => string): Text {
  const text: Text = { ko: make('ko'), en: make('en') };
  if (languages.length > 2) text.extra = Object.fromEntries(languages.filter(([l]) => l !== 'ko' && l !== 'en').map(([l]) => [l, make(l)]));
  return text;
}
export const phrase = (key: string, values: Record<string, string | number | Text>): Text =>
  translated(lang => word(key, lang).replace(/\{(\w+)\}/g, (match, name: string) => {
    const value = Object.hasOwn(values, name) ? values[name] : undefined;
    return typeof value === 'object' ? textOf(value, lang) : String(value ?? match);
  }));

// 버튼 이름은 닫는 따옴표와 조사까지, 붙여 읽는 말은 한 덩어리로 줄을 넘긴다.
const joined = [
  '‘태블릿 등록’', '‘같습니다’', '‘제어’', 'QR 코드', '태블릿 등록', '이 태블릿', '같은 네트워크',
  '두 컴퓨터', '여섯 자리', '유선 네트워크',
  '한 번', '“Pair tablet”', '“They match”', 'QR code', 'Pair tablet',
  'six digits', 'this computer',
  'this tablet', 'the computer', 'wired network', 'same network', 'connect power',
];
export const setupPhrases = new RegExp('((?:' + joined.join('|') + ')[가-힣]*)', 'g');
export const literal = (value: string): Text => ({ ko: value, en: value });
export function why(reason?: Reason | null, full = false) {
  return reasonText(reason, language, product, full);
}
export function reasonText(reason: Reason | null | undefined, lang: Lang, name: string, full = false) {
  if (!reason) return '';
  const { codes } = reasons;
  const item = Object.hasOwn(codes, reason.code) ? codes[reason.code as keyof typeof codes] : codes.unknown;
  return [textOf(item.short, lang), full && textOf(item.long, lang)].filter(Boolean).join('. ').replace(/\{(\w+)\}/g,
    (_, key: string) => key === 'product' ? name : reason.params && Object.hasOwn(reason.params, key) ? reason.params[key]! : '—');
}
export function savedDate(at: number, now = new Date()) {
  const time = new Date(at), yesterday = new Date(now);
  yesterday.setDate(yesterday.getDate() - 1);
  if (time.toDateString() === now.toDateString())
    return tr('today') + ' ' + time.toLocaleTimeString(language, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  if (time.toDateString() === yesterday.toDateString()) return tr('yesterday');
  return time.toLocaleDateString(language, { year: time.getFullYear() === now.getFullYear() ? undefined : 'numeric', month: 'short', day: 'numeric' });
}
export function date(at: number | null) {
  return at == null ? '—' : new Date(at).toLocaleString(language, { month:'short',day:'numeric', hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23' });
}
export function duration(ms: number | null) {
  if (ms == null) return '—';
  const s = Math.floor(ms / 1000);
  return [Math.floor(s/3600) || null, Math.floor(s/60)%60, s%60].filter(v=>v!=null).map(n=>String(n).padStart(2,'0')).join(':');
}
/** 꺼 둔 컴퓨터의 값은 며칠이 지나기도 한다. 읽을 수 있는 단위 하나로 적는다. */
export function ago(ms: number | null) {
  if (ms == null) return '—';
  const s = Math.max(0, Math.floor(ms / 1000));
  return s < 60 ? format('secondsAgo', { n: s }) : s < 3600 ? format('minutesAgo', { n: Math.floor(s / 60) })
    : s < 86400 ? format('hoursAgo', { n: Math.floor(s / 3600) }) : format('daysAgo', { n: Math.floor(s / 86400) });
}
export const countdown = (ms: number) => format('seconds', { n: Math.max(0, Math.ceil(ms / 1000)) });
export const digits = (code: string | null) => code?.replace(/^(\d{3})(\d{3})$/, '$1 $2') ?? '—';
