/** 공용 번역표. 원문과 자리표시자가 모두 맞을 때만 반영하며 기존 파일의 줄 배치를 보존한다. */
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { deepStrictEqual, ok } from 'node:assert/strict';

const root = new URL('../contract/', import.meta.url);
const read = path => readFileSync(path, 'utf8').replace(/^\uFEFF/, '');
const sources = ['presentation.json', 'ui-text.json', 'host-text.json', 'native-text.json', 'icons.json', 'reasons.json',
  ...readdirSync(new URL('packs/', root)).filter(f => f.endsWith('.json')).sort().map(f => 'packs/' + f)];
const tokens = s => s.match(/\{\w+\}/g)?.sort() ?? [];
function check(value, original, key) {
  ok(typeof value === 'string' && value && value.trim() === value, key);
  deepStrictEqual(tokens(value), tokens(original), key);
}
function* entries(node, key) {
  if (node == null || typeof node !== 'object' || key === 'presentation.json/languages') return;
  if (Object.hasOwn(node, 'ko') || Object.hasOwn(node, 'en')) {
    yield [key, node];
    return;
  }
  for (const [part, child] of Object.entries(node)) yield* entries(child, key + '/' + part);
}
export function catalog(lang, input) {
  const files = new Map(), text = {}, edits = new Map();
  for (const file of sources) {
    const source = read(new URL(file, root));
    files.set(file, { source, data: JSON.parse(source) });
  }
  const config = files.get('presentation.json').data;
  if (lang) {
    ok(!['ko', 'en', 'system'].includes(lang) && Intl.getCanonicalLocales(lang)[0] === lang, 'BCP 47');
    if (input) {
      ok(input.lang === lang && typeof input.name === 'string' && input.name.trim(), '언어 코드와 이름');
      config.languages[lang] = input.name.trim();
    }
  }
  const codes = Object.keys(config.languages);
  for (const [file, { source, data }] of files) {
    const pairs = [...entries(data, file)];
    for (const [key, row] of pairs) {
      check(row.ko, row.ko, key);
      check(row.en, row.ko, key);
      if (input) {
        const item = input.text[key];
        ok(item?.ko === row.ko && item.en === row.en, '원문 변경 또는 누락 ' + key);
        (row.extra ??= {})[lang] = item.value;
      }
      for (const code of codes) if (code !== 'ko' && code !== 'en') check(row.extra?.[code], row.en, key + ' ' + code);
      for (const code of Object.keys(row.extra ?? {})) ok(codes.includes(code) && code !== 'ko' && code !== 'en', key + ' ' + code);
      text[key] = { ko: row.ko, en: row.en, value: row.extra?.[lang] ?? '' };
    }
    if (!input) continue;
    let output;
    if (file === 'presentation.json') {
      output = JSON.stringify(data, null, 2) + '\n';
    } else {
      // 각 원문 쌍 바로 뒤에만 추가한다. 다른 필드, 그림과 단축키가 보존됐는지 다시 파싱해 검증한다.
      let index = 0;
      const pair = /("ko"\s*:\s*"(?:[^"\\]|\\.)*"\s*,\s*"en"\s*:\s*"(?:[^"\\]|\\.)*")(?:\s*,\s*"extra"\s*:\s*\{(?:[^"{}]|"(?:[^"\\]|\\.)*")*\})?/g;
      output = source.replace(pair, (_, base) => base + ', "extra": ' + JSON.stringify(pairs[index++][1].extra));
    }
    deepStrictEqual(JSON.parse(output), data, file);
    if (output !== source) edits.set(file, output);
  }
  if (input) deepStrictEqual(Object.keys(input.text).sort(), Object.keys(text).sort(), '번역 항목');
  return { table: { lang, name: config.languages[lang] ?? '', text }, edits };
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const [, , mode, lang, path] = process.argv;
  ok(['export', 'apply'].includes(mode) && lang && path, 'node scripts/language.mjs export|apply <lang> <file.json>');
  const { table, edits } = catalog(lang, mode === 'apply' ? JSON.parse(read(path)) : null);
  if (mode === 'export') writeFileSync(path, JSON.stringify(table, null, 2) + '\n', { flag: 'wx' });
  for (const [file, data] of edits) writeFileSync(new URL(file, root), data);
  console.log(lang, Object.keys(table.text).length, '개 문구');
}
