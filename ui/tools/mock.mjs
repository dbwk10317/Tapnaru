// WebView 메시지 경계에서 측정한다. 엔진의 팩 조합과 사진 캡처는 측정에 넣지 않는다.
import { initial } from '../src/sim/fixtures.ts';
import { obs } from '../src/sim/live.ts';
import { initial as host } from '../src/sim/host.ts';
import { actions, layout, library, pack, packs, supports } from '../src/sim/layout.ts';
import { incoming, samples, setSteps, withSteps } from '../src/sim/steps.ts';

const s = initial(), live = obs('obs-many', 'ko');
s.meta.mode = 'live';
const pages = [];
for (const host of s.hosts) {
  for (const p of packs) {
    if (!supports(p, host.os)) continue;
    const lib = library(host.id, p.id);
    for (const item of lib.apps) item.state = 'active';
    // 단축키만 바꾸는 팩도 해당 앱의 이름, 그림과 조합이 들어간 기본 덱을 검수한다.
    for (const mode of p.modes.length ? p.modes : pack('common').modes) {
      mode.pages.forEach((_, page) => pages.push(layout({
        host, live, library: lib, pinned: null, home: false, editing: false, scene: '', mode: mode.id, page, layouts: {}, revision: 100 + pages.length,
      }, 'asked')));
    }
  }
}
const primary = pages.filter(p => p.hostId === s.hosts[0].id && p.app.ref === s.deck.app.ref);
const firsts = primary.filter(p => p.page === 0);
const decks = [...firsts, ...primary.filter(p => p.page > 0)].slice(0, 3)
  .map((d, i) => ({...d, cause: 'followed', revision: i+2}));
if (decks.length < 3) throw Error('세 배열이 필요합니다');
// 실제 팩에서 위치를 찾는다. 배치가 달라져도 접촉 시험의 전제는 같다.
const controls = s.deck.slots.filter(k => k.state === 'ready' && k.gesture === 'tap' && !k.hold && !k.double);
const choices = actions(s.deck, s.hosts[0], s.library, live);
const hold = choices.find(a => a.gesture === 'hold' && a.state === 'ready');
const extra = choices.find(a => a.id.startsWith('common.') && a.gesture === 'tap' && a.state === 'ready');
if (controls.length < 3 || !hold || !extra) throw Error('탭·길게 누르기·보조 동작 확인 필요');
const held = s.deck.slots.find(k => k.gesture === 'hold' && k.state === 'ready') ?? controls.at(-1);
if (held.gesture !== 'hold') {
  // 길게 누르는 키가 다른 쪽으로 옮겨가도 같은 입력 상태 기계를 검증한다.
  const {id, group, ...slot} = hold;
  Object.assign(held, slot, { actionId: id, hold:null, double:null, meaning: 'test/'+id });
}
const taps = controls.filter(k => k !== held).map(k => k.cell);
const roles = {taps, held: held.cell, hold: hold.id, extra: extra.id, tap: s.deck.slots[taps[0]-1].actionId,
  other: s.deck.slots[taps[1]-1].actionId};
// 새 프로그램을 추가할 자리가 남아 있는 컴퓨터다. 전체 목록은 전수 검사에 쓴다.
const small = { ...s.library, apps: s.library.apps.filter(a => a.running || a.ref === 'files') };
const homes = Object.fromEntries(['apps','home','files'].map(id => [id,layout({
  host:s.hosts[0],live,library:{...small,foreground:id==='home'?s.library.foreground:id==='apps'?'common':'files'},
  pinned:null,home:id==='home',editing:false,scene:id,mode:'',page:0,layouts:{},revision:11
},'asked')]));
const editable = structuredClone(s);
editable.edit.actions = withSteps(choices, editable);
const sequence = samples.map(({steps,label}, i) => {
  const slot = setSteps(editable.deck.slots[10+i], steps, editable);
  if (label) slot.label = label;
  editable.deck.slots[10+i] = slot;
  return slot;
});
const fixtures = { s, decks, pages, homes, roles, actions: choices, host: host('qr', new URLSearchParams('theme=light')),
  sequence, stepActions: withSteps(choices, editable), preview: incoming('import', s) };
if (typeof document === 'undefined') process.stdout.write(JSON.stringify(fixtures));
else window.deckFixtures = fixtures;
