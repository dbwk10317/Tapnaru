import { test } from 'node:test';
import assert from 'node:assert/strict';
import { catalog } from '../scripts/language.mjs';
import { languageOf, textOf } from '../ui/src/presentation.ts';
import { format, phrase, reasonText } from '../ui/src/strings.ts';
import type { Lang } from '../contract/deck-ui.ts';

test('공용 번역과 새 언어 가져오기 · 원문, 빠진 번역, 자리표시자를 쓰기 전에 확인한다', () => {
  const lang = 'en-GB' as Lang;
  const { table } = catalog(lang);
  assert.ok(Object.keys(table.text).length > 2000);
  table.name = 'English (UK)';
  for (const row of Object.values(table.text) as { en: string; value: string }[]) row.value = row.en;
  const row = table.text['ui-text.json/dockSwitch'];
  row.value = 'Show {app}';
  const { edits } = catalog(lang, table);
  assert.equal(JSON.parse(edits.get('presentation.json')).languages[lang], table.name);
  assert.equal(textOf(JSON.parse(edits.get('ui-text.json')).dockSwitch, lang), 'Show {app}');
  assert.equal(textOf({ ko: '창', en: 'Window' }, lang), 'Window');
  row.value = '';
  assert.throws(() => catalog(lang, table), /dockSwitch/);
  row.value = 'Show {computer}';
  assert.throws(() => catalog(lang, table), /dockSwitch/);
  row.value = row.en;
  row.ko = '다른 원문';
  assert.throws(() => catalog(lang, table), /dockSwitch/);
});

test('기기의 지역 언어와 이름 안의 특수 문자를 그대로 표시한다', () => {
  assert.equal(languageOf('KO-kr'), 'ko');
  assert.equal(languageOf('en-US'), 'en');
  assert.equal(languageOf('und'), 'en');
  const app = 'X $& {host} {app}';
  assert.equal(format('dockSwitch', { app }, 'en'), 'Switch to ' + app);
  assert.equal(phrase('dockSwitch', { app: { ko: '도구', en: app } }).en, 'Switch to ' + app);
  assert.equal(reasonText({ code: 'app_closed', params: { app, host: 'test' } }, 'en', 'Tapnaru'), app + ' is not running');
});
