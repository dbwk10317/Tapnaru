import { test } from 'node:test';
import assert from 'node:assert/strict';
import { HOST_LIMITS, type HostLogEntry, type HostMeta } from '../../contract/host-ui.ts';
import { logFile } from '../src/host-log.ts';
import { literal } from '../src/strings.ts';

const meta: HostMeta = {
  product: 'Desk', version: '2.1', os: 'windows', lang: 'ko', view: 'log',
  window: 'main', dark: false, contrast: false, material: false, motion: 'full',
};
const now = new Date(2026, 11, 25, 14, 3, 22);
const event: HostLogEntry = {
  id: '1', at: new Date(2026, 0, 2, 0, 4, 5).getTime(), kind: 'command', text: { ko: '실행', en: 'Run' },
  result: 'failed', reason: { code: 'app_refused', params: { app: 'Blender' } },
};

test('기록의 이름, 시각과 사유를 언어와 운영체제에 맞춘다', () => {
  assert.deepEqual(logFile({ meta, log: [event] }, now), {
    name: 'Desk 기록 2026-12-25.txt',
    text: 'Desk 2.1  /  Windows  /  내보낸 시각 2026-12-25 14:03:22\n2026-01-02 00:04:05  [명령]  실행  —  실패  —  Blender에서 이 동작을 실행하지 못했습니다',
  });
  assert.deepEqual(logFile({ meta: { ...meta, lang: 'en', os: 'macos' }, log: [event] }, now), {
    name: 'Desk activity 2026-12-25.txt',
    text: 'Desk 2.1  /  macOS  /  Exported 2026-12-25 14:03:22\n2026-01-02 00:04:05  [Command]  Run  —  Failed  —  Couldn’t complete this action in Blender',
  });
});

test('원본 순서를 보존하고 최신 항목부터 한 줄에 하나씩 내보낸다', () => {
  const log: HostLogEntry[] = [
    { ...event, kind: 'security', reason: { code: 'qr_invalid' }, result: null },
    { ...event, id: '2', at: now.getTime(), kind: 'link', text: literal('첫\r\n둘\u2028셋'), result: null, reason: null },
  ];
  const file = logFile({ meta, log }, now);
  assert.equal(log[0]!.id, '1');
  log.length = 0;
  assert.deepEqual(file.text.split('\n').slice(1), [
    '2026-12-25 14:03:22  [연결]  첫 둘 셋',
    '2026-01-02 00:04:05  [보안]  실행  —  Desk QR 코드가 아닙니다',
  ]);
  assert.equal(logFile({ meta, log }, now).text.split('\n').length, 1);
});

test('길이 한계까지는 보존하고 한 글자라도 넘으면 가장 오래된 줄 전체를 뺀다', () => {
  const oldest = { ...event, at: 0, text: literal('오래된 항목') };
  const remaining = HOST_LIMITS.log - logFile({ meta, log: [oldest, event] }, now).text.length;
  const fill = (length: number) => ({ ...event, text: literal('최신' + '한'.repeat(length)) });
  const exact = logFile({ meta, log: [oldest, fill(remaining)] }, now).text;
  assert.equal(exact.length, HOST_LIMITS.log);
  assert.ok(exact.includes('오래된 항목'));
  const shorter = logFile({ meta, log: [oldest, fill(remaining + 1)] }, now).text;
  assert.equal(shorter, logFile({ meta, log: [fill(remaining + 1)] }, now).text);
  assert.ok(shorter.includes('최신') && shorter.length < HOST_LIMITS.log);
  assert.equal(logFile({ meta, log: [fill(HOST_LIMITS.log)] }, now).text, logFile({ meta, log: [] }, now).text);
});
