import { HOST_LIMITS, type HostState } from '../../contract/host-ui.ts';
import { textOf } from './presentation.ts';
import { reasonText, word as label } from './strings.ts';

function stamp(date: Date) {
  const two = (n: number) => String(n).padStart(2, '0');
  return [date.getFullYear(), two(date.getMonth() + 1), two(date.getDate())].join('-') + ' ' +
    [date.getHours(), date.getMinutes(), date.getSeconds()].map(two).join(':');
}

// 줄바꿈은 항목 사이에만 넣는다. 미리보기와 저장에 같은 문자열을 넘긴다.
const single = (value: string) => value.replace(/[\r\n\u2028\u2029]+/g, ' ');
export function logFile({ meta, log }: Pick<HostState, 'meta' | 'log'>, now = new Date()) {
  const { lang, product, version, os } = meta, time = stamp(now);
  const word = (key: string) => label(key, lang);
  const name = single([product, word('logFile'), time.slice(0, 10)].join(' ')) + '.txt';
  const header = single([product + ' ' + version, os === 'macos' ? 'macOS' : 'Windows', word('exportedAt') + ' ' + time].join('  /  '));
  let text = header.slice(0, HOST_LIMITS.log);
  for (const entry of [...log].sort((a, b) => b.at - a.at)) {
    const detail = [textOf(entry.text, lang), entry.result && word(entry.result), reasonText(entry.reason, lang, product)].filter(Boolean).join('  —  ');
    const line = '\n' + stamp(new Date(entry.at)) + '  [' + word(entry.kind) + ']  ' + single(detail);
    if (text.length + line.length > HOST_LIMITS.log) break;
    text += line;
  }
  return { name, text };
}
