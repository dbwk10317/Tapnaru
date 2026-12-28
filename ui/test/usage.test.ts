import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { AgentLimit, AgentUsage } from '../../contract/deck-ui.ts';
import { ago } from '../src/strings.ts';
import { appAgents, limitName, moment, namedAgents, usage } from '../src/usage.ts';

const HOUR = 3_600_000, MINUTE = 60_000;
const limit = (used: number, leftMs: number | null, minutes = 300, model: string | null = null): AgentLimit => ({ used, leftMs, minutes, model });
const agent = (limits: AgentLimit[], ageMs: number | null = 0): AgentUsage => ({ id: 'claude', name: 'Claude', ageMs, limits });

test('큰 눈금에는 가장 많이 쓴 한도가 온다. 모델 하나에만 걸리는 한도는 빼고 고른다', () => {
  assert.equal(usage(agent([limit(36, HOUR), limit(5, 99 * HOUR, 10080)]), 0).main!.minutes, 300);
  assert.equal(usage(agent([limit(36, HOUR), limit(61, 99 * HOUR, 10080)]), 0).main!.minutes, 10080);
  assert.equal(usage(agent([limit(36, HOUR), limit(95, HOUR, 10080, 'Fable')]), 0).main!.used, 36);
  // 둘 다 막혔으면 더 오래 막히는 쪽이 진짜 기다릴 시간이다.
  assert.equal(usage(agent([limit(100, HOUR), limit(100, 99 * HOUR, 10080)]), 0).main!.minutes, 10080);
  assert.equal(usage(agent([limit(100, 99 * HOUR, 10080), limit(100, HOUR)]), 0).main!.minutes, 10080);
});

test('급한 정도는 80과 100에서 바뀌고, 모르는 값은 여유로 보이지 않는다', () => {
  const level = (used: number) => usage(agent([limit(used, HOUR)]), 0).level;
  assert.deepEqual([0, 79, 80, 99, 100].map(level), ['calm', 'calm', 'near', 'near', 'full']);
  assert.equal(usage(agent([], null), 0).level, 'unknown');
  assert.equal(usage(agent([]), 0).level, 'unknown');
  assert.equal(usage(agent([limit(0, HOUR, 10080, 'Fable')]), 0).level, 'unknown');
});

test('다시 찰 시간이 지나면 새 값이 오기 전에도 풀린 것으로 본다', () => {
  const a = agent([limit(100, 10 * MINUTE), limit(40, 50 * HOUR, 10080)]);
  assert.equal(usage(a, 9 * MINUTE).level, 'full');
  assert.equal(usage(a, 9 * MINUTE).main!.leftMs, MINUTE);
  const later = usage(a, 10 * MINUTE);
  assert.equal(later.main!.used, 40);
  assert.deepEqual(later.limits[0], limit(0, null));
  assert.equal(a.limits[0]!.used, 100, '받은 상태를 고치지 않는다');
});

test('값의 나이는 읽을 수 있는 단위 하나로 적는다', () => {
  assert.deepEqual([null, 0, 59_999, MINUTE, HOUR - 1, HOUR, 24 * HOUR - 1, 24 * HOUR, 400 * 24 * HOUR].map(ago),
    ['—', '0초 전', '59초 전', '1분 전', '59분 전', '1시간 전', '23시간 전', '1일 전', '400일 전']);
});

test('나이는 받은 뒤부터 이어서 세고 30분부터 지난 값이다', () => {
  assert.equal(usage(agent([limit(1, HOUR)], 29 * MINUTE), 0).stale, false);
  assert.equal(usage(agent([limit(1, HOUR)], 29 * MINUTE), MINUTE).stale, true);
  assert.equal(usage(agent([], null), 99 * HOUR).stale, false);
});

test('한도의 이름은 주기로 부른다', () => {
  const name = (minutes: number, model: string | null = null) => limitName(limit(0, null, minutes, model));
  assert.deepEqual([300, 10080, 43200, 1440, 90].map(m => name(m).ko), ['5시간', '1주', '1개월', '1일', '90분']);
  assert.deepEqual(name(10080, 'Fable'), { ko: 'Fable 1주', en: 'Fable Weekly' });
});

test('다시 차는 때는 오늘, 내일, 이번 주, 그 뒤로 나눠 적는다', () => {
  const now = new Date(2026, 11, 25, 12, 14, 3).getTime();
  const at = (...d: [number, number, number, number, number]) => new Date(...d).getTime() - now;
  assert.equal(moment(at(2026, 11, 25, 15, 50), now, 'ko'), '15:50');
  assert.equal(moment(at(2026, 11, 26, 2, 5), now, 'ko'), '내일 02:05');
  assert.equal(moment(at(2026, 11, 26, 2, 5), now, 'en'), 'Tomorrow 02:05');
  assert.equal(moment(at(2026, 11, 28, 10, 52), now, 'ko'), '월 10:52');
  assert.equal(moment(at(2027, 0, 1, 10, 52), now, 'ko'), '1월 1일');
  // 몇백 ms 어긋나도 같은 분으로 보인다.
  for (const off of [-900, -1, 0, 1, 900]) assert.equal(moment(at(2026, 11, 25, 15, 50) + off, now, 'ko'), '15:50');
});

test('AI 앱은 등록된 팩에 맞춰 현재 컴퓨터에서 받은 한도만 쓴다', () => {
  const input = [{ ...agent([limit(37, HOUR)]), hostId: 'a' }];
  const forApp = (id: string) => appAgents(id, 'a', input);
  assert.deepEqual(forApp('orca').map(a => a.id), ['claude', 'codex', 'gemini']);
  assert.equal(forApp('claude')[0], input[0]);
  assert.equal(forApp('chatgpt')[0]?.name, 'Codex');
  for (const id of ['gemini', 'antigravity']) assert.equal(forApp(id)[0]?.id, 'gemini');
  for (const id of ['common', 'chrome', 'toString', '__proto__', '']) assert.deepEqual(forApp(id), []);
  const other = appAgents('claude', 'b', input);
  assert.equal(other[0]?.ageMs, null);
  assert.deepEqual(other[0]?.limits, []);
});

test('컴퓨터의 사용량 이름과 순서는 등록표에서만 가져온다', () => {
  const readings = ['gemini', 'unlisted', 'claude'].map(id => ({ id, ageMs: 30, limits: [limit(28, HOUR)] }));
  const named = namedAgents(readings);
  assert.deepEqual(named.map(a => a.name), ['Claude', 'Gemini']);
  assert.equal(named[0]?.limits[0]?.used, 28);
  assert.deepEqual(namedAgents([]), []);
});
