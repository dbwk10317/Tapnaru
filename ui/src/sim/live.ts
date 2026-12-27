import type { Job, Lang, Slot } from '../../../contract/deck-ui.ts';
import type { Pack, PackAction, PackMode } from '../../../contract/pack.ts';
import type { Live } from '../../../contract/protocol.ts';
import { literal } from '../strings.ts';

/** 다른 앱을 쓰는 동안에도 연동으로 실행하는 동작 */
export const remote = (a: PackAction | undefined) => a?.scope === 'host' && !!a.link;
/** 그런 동작을 가진 앱. 지금은 OBS뿐이다. */
export const distant = (p: Pack) => Object.values(p.actions).some(remote);
export const distantMode = (p: Pack, m: PackMode) => m.pages.some(s => s.cells.some(c => c && remote(p.actions[c.split(/[:|]/)[0]!])));

const MINUTE = 60_000;
const scenes = { ko: ['대기 화면', '게임', '카메라', '화면 공유', '채팅', '마무리'], en: ['Starting Soon', 'Gameplay', 'Camera', 'Screen Share', 'Chatting', 'Ending'] };
/** 체험판의 OBS. 이름과 시각은 모두 지어낸 것이다. */
export function obs(scene: string, lang: Lang): Live {
  const on = !['obs-closed', 'obs-off'].includes(scene), names = scene === 'obs-one' ? scenes[lang].slice(0, 1) : scene === 'obs-many' ? [...scenes[lang], ...scenes[lang].map(n => n + ' 2')] : scenes[lang];
  const live: Live = {
    t: 'live', pack: 'obs', link: scene === 'obs-off' ? 'none' : on ? 'on' : 'lost', code: scene === 'obs-off' ? 'link_off' : on ? null : 'app_closed', items: {},
    list: names.map((name, i) => ({ ref: 's' + (i + 1), name })), now: on ? names.length > 1 ? 's2' : 's1' : null, next: scene === 'obs-studio' ? 's4' : null,
  };
  const running = !['obs-idle', 'obs-one'].includes(scene);
  for (const name of ['studio', 'record', 'pause', 'stream', 'replay', 'virtualCamera', 'muteSound', 'muteMic', 'hideCamera']) live.items[name] = { on: false, code: null };
  live.items.record!.on = running;
  live.items.pause!.on = scene === 'obs-paused';
  live.items.studio!.on = scene === 'obs-studio';
  live.items.replay!.on = running;
  live.items.stream!.on = scene === 'obs-studio' || scene === 'obs-retry';
  live.items.muteMic!.on = scene === 'obs-paused';
  return settle(live);
}
/** 지금 할 수 없는 까닭을 다시 셈한다. 진짜 컴퓨터에서는 연동이 알려 준다. */
function settle(live: Live) {
  const on = (name: string) => live.items[name]?.on === true, code = (name: string, reason: string | null) => { live.items[name] = { on: live.items[name]?.on ?? null, code: reason }; };
  code('pause', on('record') ? null : 'not_recording');
  code('chapter', on('pause') ? 'record_paused' : on('record') ? null : 'not_recording');
  code('replaySave', on('pause') ? 'record_paused' : on('replay') ? null : 'replay_off');
  code('transition', live.next === null ? 'studio_off' : null);
  return live;
}
/** 누른 대로 바꾼다. 켜고 끄는 동작은 보이던 것의 반대가 된다. */
export function press(live: Live, id: string) {
  const [name, ref] = id.replace(/^obs\./, '').split(':') as [string, string?], item = live.items[name];
  if (name === 'scene' && ref) {
    if (live.next === null || live.next === ref) { if (live.next !== null) live.next = live.now; live.now = ref; }
    else live.next = ref;
  } else if (name === 'transition' && live.next !== null) [live.now, live.next] = [live.next, live.now];
  else if (item && item.on !== null) {
    item.on = !item.on;
    if (name === 'studio') live.next = item.on ? live.now : null;
    if (name === 'record') live.items.pause!.on = false;
  }
  settle(live);
}
const drawn = (body: string) => 'data:image/svg+xml,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 288" preserveAspectRatio="xMidYMid slice">' + body + '</svg>');
/** 체험판 전용 원화. 512×288 가운데에 피사체를 둔다. 실제 컴퓨터에서는 마지막으로 찍은 JPEG가 온다. */
const views = (() => {
  const repeat = (n: number, draw: (i: number) => string) => Array.from({ length: n }, (_, i) => draw(i)).join('');
  const rect = (fill: string, x = 0, y = 0, width = 512, height = 288, rx = 0) =>
    `<rect x="${x}" y="${y}" width="${width}" height="${height}" rx="${rx}" fill="${fill}"/>`;
  const path = (fill: string, d: string) => `<path fill="${fill}" d="${d}"/>`;
  const stroke = (color: string, d: string, width = 1) =>
    `<path fill="none" stroke="${color}" stroke-width="${width}" stroke-linejoin="round" stroke-linecap="round" d="${d}"/>`;
  const dot = (fill: string, x: number, y: number, r: number) => `<circle fill="${fill}" cx="${x}" cy="${y}" r="${r}"/>`;
  const wash = (id: string, colors: string[], axis = 'y') => {
    const radial = axis === 'r', tag = radial ? 'radialGradient' : 'linearGradient';
    const stops = colors.map((c,i) => `<stop offset="${i/(colors.length-1)}" stop-color="${c}"/>`).join('');
    return `<${tag} id="${id}" ${axis === 'y' ? 'x2="0" y2="1"' : ''}>${stops}</${tag}>`;
  };
  const image = (defs: string, drawing: string) => drawn(`<defs>${defs}</defs>${drawing}`);
  const stars = repeat(84, i => dot('#eafcff', (i*167)%512, (i*i*29+13)%154, i%7 ? .55 : 1));

  // 같은 호숫가의 아침과 밤. 먼 산의 채도와 수면의 잔물결로 거리를 낸다.
  function lake(night: boolean) {
    const sky = night ? ['#0f1346','#292c75','#267a9a','#68dacb'] : ['#0b657b','#49b0bd','#fed9af','#ffae74'];
    const mountains = night ? ['#40709a','#325384','#1a2e5a','#121b43'] : ['#97b3b2','#508c9b','#236377','#123e54'];
    const defs = wash('sky',sky) + wash('lake',[sky[2]!,sky[1]!,sky[0]!]) +
      wash('mist',night ? ['#6de7ff00','#6de7ff66'] : ['#ffd6aa00','#ffdfb778']) +
      wash('sun',night ? ['#9fffff99','#80ffff00'] : ['#fff5bfc4','#fff0b000'],'r') +
      '<path id="fir" d="M0 0L-4 19L-2 18L-8 34L-4 32L-11 50L-7 48L-14 63L-1 60V71H1V60L14 63L7 48L11 50L4 32L8 34L2 18L4 19Z"/>';
    const ridges = [
      'M0 96L112 84L176 115L207 101L218 104L237 91L276 117L304 95L323 101L372 68L512 90',
      'M0 74L125 58L142 71L164 77L188 101L212 108L236 126L249 127L283 148L512 129',
      'M0 150L223 155L259 136L277 132L300 118L314 117L357 88L371 89L421 49L512 61',
      'M0 71L136 110L166 129L185 134L207 146L242 155L0 156Z M302 154L369 127L432 102L512 117',
    ].map((d,i) => path(mountains[i]!, d+'V158H0Z')).join('');
    const pines = repeat(74, i => {
      const x = i*7, h = (.04 + Math.max(0,Math.abs(x-256)-65)*((i*29)%14+10)/1290).toFixed(2);
      return `<use href="#fir" transform="translate(${x} ${226-Number(h)*63}) scale(${h})"/>`;
    });
    return image(defs,
      rect('url(#sky)',0,0,512,165) + (night ? stars : '') +
      dot('url(#sun)',270,80,112) + (night ? path('#d6fdff','M266 52A28 28 0 1 0 298 85A24 24 0 0 1 266 52Z') : dot('#fff7cc',270,80,28)) +
      stroke('#ffffff5c','M101 67L183 71L211 70M315 57L419 55M297 76L352 73M211 89L246 88',1.4) +
      ridges + path('#fff9d670','M196 106L207 101L218 104L237 91L253 102L244 101L236 96L228 105L230 100L217 108L210 105ZM343 98L357 88L371 89L359 93L358 96L355 93Z') +
      rect('url(#mist)',0,112,512,45) + rect('url(#lake)',0,157,512,131) +
      `<g transform="translate(0 261) scale(1 -.66)" opacity=".45">${ridges}</g>` +
      repeat(38,i => rect('#faffff54', 121+(67*i)%221,158+(39*i)%51,5+(i*9)%45,.8)) +
      repeat(21,i => rect('#fff8ccad',264+(13*i)%18-i*.8,158+i*2.25,8+(3*i)%21,.9)) +
      stroke('#173447','M198 47q4 -1 9 4q2 -6 8 -6M219 35q4 -1 7 3q3 -5 7 -5M183 57q2 -1 5 2q3 -4 5 -4',1.7) +
      path('#143442','M235 184Q248 187 263 184L259 188H239Z')+path('#fff8e1','M250 181V154L237 181ZM253 163L261 181H253Z') +
      `<g fill="#082535">${pines}</g>` + path('#081d2c','M0 138Q136 181 211 227Q334 237 512 135V288H0Z'));
  }

  // 바다를 따라 고갯길을 내려가는 자동차 게임. 차체와 후미등의 반사는 따로 그린다.
  function race() {
    const defs = wash('sky',['#542969','#ee5e58','#ffae55','#ffebb0']) +
      wash('glare',['#ffeed2','#ffb54100'],'r') + wash('road',['#b88976','#623f50','#292039','#180f2c']) +
      wash('body',['#fff5bc','#ff994f','#ea3631','#6b0926','#1b0c23']) + wash('glass',['#4a233c','#180f24','#9c5050']) +
      wash('tail',['#ff3243b3','#ff183800']) + wash('edge',['#fd7053','#f12152','#5e1433']);
    const palm = '<path d="M0 0Q-4-50 2-98L6-98Q3-50 8 0ZM3-96Q-22-138-52-96Q-25-116 1-92Q-39-108-42-70Q-23-93 3-90Q-14-78-4-55Q-5-72 7-92Q33-89 46-72Q41-100 12-96Q27-110 50-103Q35-122 3-98Q-2-121 6-135Q-8-130 3-96Z"/>';
    return image(defs,
      rect('url(#sky)',0,0,512,144) + dot('url(#glare)',295,98,125)+dot('#fff6ae',295,98,29) +
      path('#fcb67177','M129 42L223 55L117 48ZM99 61L239 75H154ZM304 64L467 42V57Z')+
      path('#944055','M0 72L130 38L206 104L227 103L265 128L338 103L392 66L512 79V157H0Z')+
      path('#572346','M0 91L147 76L218 123L241 125L271 144L329 125L383 93L512 72V159H0Z')+
      rect('#ffb069',221,132,210,16) + rect('#fff4ae',277,133,28,1) +
      `<g fill="#211634">${repeat(10,i => `<g transform="translate(${i%2 ? 428-i*11 : 108+i*14} 150) scale(${(1.23-i*.103).toFixed(2)})">${palm}</g>`)}</g>` +
      path('url(#road)','M0 151L512 142V288H0Z') +
      path('#29203d','M0 112L255 147L0 187ZM512 113L288 145L512 161Z') +
      path('#ffae6c','M0 121L261 147L0 136ZM512 114L284 146L512 124Z') +
      path('#fece88','M0 205L250 147L0 195ZM512 177L306 148L512 184Z') +
      path('#fed584','M292 148L324 160L317 160ZM369 182L498 237L474 239L360 182ZM219 158L191 168H185ZM134 187L24 228L0 228L117 188Z') +
      repeat(11,i => rect('#fff2aa',111+i*12,152-i*.32,3,2)) +
      path('#120b2299','M153 215L201 192H321L359 215L271 231Z')+
      path('url(#tail)','M201 183L228 187L191 269H99ZM288 185L313 181L425 270H332Z')+
      rect('#130f24',191,183,23,31,5)+rect('#130f24',298,183,23,31,5)+
      path('url(#body)','M187 189L192 165L205 159L222 138Q256 132 290 138L307 159L320 165L325 189L317 204Q256 214 195 204Z') +
      path('url(#glass)','M209 160L224 140Q256 136 288 140L303 160Z') +
      stroke('#ffdb9f','M196 164L213 161L299 161L317 164M225 140L245 139',1.3)+
      path('#190e29','M190 175L221 177L233 182H279L291 177L322 175L318 199H194Z')+
      path('url(#edge)','M191 181L229 186H283L321 181L321 191L312 201L286 199L279 195H233L226 199L200 201L191 191Z') +
      stroke('#ff2c46','M195 177L225 181H287L317 177',7)+stroke('#fff0d0','M195 176L225 180H287L317 176',2)+
      rect('#241328',244,186,24,8,2)+stroke('#ff8956','M248 190H262',2)+
      stroke('#fff6d0','M196 164L193 171M316 164L319 171',1.5) +
      stroke('#341127','M204 162L196 153H188M308 162L316 153H324',3) +
      stroke('#ffc596','M189 152H195M317 152H323M197 169L224 172H288L315 169',1.2) +
      stroke('#643543','M232 206L235 201H278L281 206',2) +
      stroke('#201725','M206 195H216M296 195H306',4) +
      stroke('#fff8d5ab','M146 22H179M333 22H366',2) +
      stroke('#fff6cc','M249 28L256 22L263 28M249 35L256 29L263 35',2.2));
  }

  // 탁상 마이크 뒤로 초점이 나간 조명과 창가의 화분.
  function room() {
    const defs = wash('wall',['#1e2027','#925330','#351a1f','#191e29'],'x') +
      wash('lamp',['#fff6d9','#ffaf42aa','#ff802800'],'r') +
      wash('metal',['#0b101b','#525866','#1f2531','#14161d','#743e31'],'x') +
      wash('head',['#38424a','#151d29','#060b11'],'x') +
      wash('desk',['#c57a43','#5c332d','#191321']) +
      '<filter id="soft"><feGaussianBlur stdDeviation="3"/></filter><pattern id="mesh" width="5" height="4" patternUnits="userSpaceOnUse"><circle fill="#080d17" cx="2" cy="2" r="1.55"/></pattern>';
    return image(defs,rect('url(#wall)') +
      `<g filter="url(#soft)">${repeat(18,i => rect('#291d22b0',65+i*16,0,6,193))}${rect('#ffd697',126,0,13,164,6)}
      ${dot('url(#lamp)',157,87,99)}${rect('#452730',286,32,154,145,3)}${rect('#0e1928',291,38,147,133,4)}
      ${repeat(15,i => rect(['#cf9677','#7896b2','#62c1af'][i%3]!,301+(i*11)%25,47+i*7,54-(i*47)%39,2,1))}
      ${dot('url(#lamp)',327,41,58)}${dot('#ffe495',325,39,7)}${dot('#fff4da',310,50,4)}${dot('#ffdc8c',345,54,8)}
      ${repeat(9,i => `<ellipse fill="${i%2 ? '#30443b' : '#5e653b'}" cx="170" cy="112" rx="11" ry="45" transform="rotate(${i*20-85} 170 153)"/>`)}
      ${rect('#29191c',144,133,52,49,6)}</g>` +
      rect('url(#desk)',0,181,512,112) +
      path('#251823','M266 198L387 201L418 224H238Z')+repeat(4,i=>rect('#ac7967',266-4*i,199+i*5,115+i*7,3))+
      stroke('#120f1c','M434 67L326 177L279 148',17)+stroke('#5e443d','M434 61L326 171L279 142',2.5)+
      stroke('#10131c','M430 84L326 193L276 163',5)+dot('#0b111b',324,176,15)+dot('#735049',324,176,6)+
      `<g transform="rotate(-24 250 131)">${stroke('#0c101a','M203 124V151Q203 188 248 188T293 151V124',12)}
      ${stroke('#c3906c','M197 131V150Q197 171 207 177',1.8)}
      ${rect('url(#metal)',212,65,72,113,28)}${rect('url(#head)',210,45,76,81,32)}
      ${rect('url(#mesh)',210,45,76,81,32)}${rect('url(#metal)',209,107,78,13,6)}
      ${stroke('#f9b05f','M211 99V78Q211 57 231 48',2.5)}${stroke('#d6e3dc','M217 109H247',1.5)}
      ${dot('#11121a',250,144,14)}${dot('#62616a',250,144,10)}${dot('#1c232d',249,145,9)}
      ${stroke('#b7b4b9','M249 136V141',1.6)}${dot('#72ebcd',249,160,2)}
      ${dot('#4c4141',203,134,8)}${dot('#211d27',202,135,6)}${dot('#1f2027',292,134,9)}
      ${stroke('#0a101b','M247 187Q261 226 294 214T347 187',5)}</g>` +
      dot('url(#lamp)',392,143,49)+dot('#ffc378',392,143,6));
  }

  // 공유한 벡터 편집기의 밝은 작업판. 베지어 손잡이와 색 견본까지 직접 그린다.
  function canvas() {
    const defs = wash('petal',['#62e6db','#287ff9','#3424bf']) + wash('fold',['#fde459','#ff644a','#b61d94']) +
      '<pattern id="grid" width="12" height="12" patternUnits="userSpaceOnUse"><path stroke="#e1e5ec" stroke-width=".6" d="M0 12V0H12" fill="none"/></pattern>';
    const curve = 'M184 146C192 79 268 66 323 101';
    return image(defs,rect('#e4e7ec') + rect('#2c3544',0,0,512,23) +
      repeat(3,i => dot(['#ff897f','#ffd275','#60d492'][i]!,12+12*i,11,4)) +
      rect('#7e8798',201,9,98,5,2) + rect('#f9fafc',96,23,309,232) + rect('url(#grid)',96,23,309,232) +
      rect('#1b29401c',157,50,203,178,4) + rect('#fff',154,46,203,178,2) +
      rect('#fbfcff',32,23,96,265)+rect('#fff',379,23,127,265)+
      repeat(8,i => dot(['#1c273c','#f8aa31','#3791fa','#948be8'][i%4]!,48,41+19*i,5)+rect('#a5afbd',59,39+19*i,51-i*3,4,2)) +
      rect('#fafbff',135,29,236,10,2) + repeat(18,i => rect('#8793a7',143+i*11,33,6,.9)) +
      rect('#68768e',389,38,61,6,2)+repeat(7,i => rect('#e4e9ee',389,57+i*21,75,14,3)) +
      repeat(8,i => rect(['#fc8966','#ffb536','#d9c6ff','#5795fc'][i%4]!,389+i*13,222,10,10,2))+
      `<g transform="rotate(-16 254 136)">${repeat(6,i => `<path d="M254 137C176 142 169 73 217 63C211 109 274 82 254 137Z" fill="url(#${i%2 ? 'petal':'fold'})" transform="rotate(${60*i} 254 137)"/>`)}</g>` +
      stroke('#057afa',curve,1.8)+stroke('#3982ed','M146 107L192 79M268 66L353 122',1.2)+
      dot('#1975eb',192,79,3.6)+dot('#1975eb',268,66,3.6)+rect('#1262dd',180,142,8,8,1)+rect('#1262dd',319,97,8,8,1)+
      path('#2b344a','M314 106L318 131L323 123L334 122Z') +
      rect('#1d2637',158,193,193,26,8)+repeat(10,i => dot(['#ff8387','#ffb140','#ffd955','#51d6a6','#6dc8f3','#5c86ee','#875fee','#db60e4','#e8f0fb','#424953'][i]!,174+i*18,206,6)));
  }

  // 밤의 창가에서 올라오는 말풍선. 문구나 실제 대화 자료는 쓰지 않는다.
  function chat() {
    const defs = wash('night',['#150e3b','#4e3c9e','#db6eb6','#f69a7d']) +
      wash('light',['#ff8dd4aa','#ce42e400'],'r') + wash('violet',['#887aff','#6253e0']);
    const bubble = (x: number,y: number,n: number,me: boolean) =>
      rect(me ? 'url(#violet)' : '#fcfaffed',x,y,n,42,19)+
      path(me ? '#6657e2' : '#fcfaffed',me ? `M${x+n-3} ${y+25}q1 12 8 16q-10 2-19-3` : `M${x+3} ${y+25}q-1 12-8 16q10 2 19-3`) +
      dot(me ? '#f7c27b' : '#8f78dd',x+22,y+21,12) + dot(me ? '#bb5064' : '#573c9e',x+22,y+18,4.4)+
      path(me ? '#bb5064' : '#573c9e',`M${x+14} ${y+29}q8-15 16 0q-8 7-16 0`) +
      rect(me ? '#efeaff' : '#452c69',x+43,y+13,n-66,5,2.5) + rect(me ? '#ded4ff' : '#8978b2',x+43,y+24,n*.39,4,2);
    return image(defs,rect('url(#night)',0,0,512,210)+stars+
      dot('url(#light)',345,74,123)+path('#fff0d9','M345 29A16 16 0 1 0 361 46A14 14 0 0 1 345 29Z')+
      repeat(25,i=> {
        const h=45+i*i*37%92;
        return rect(i%2 ? '#332457' : '#1c1642',i*22,266-h,25,h+25)+
          repeat(7,j=>rect(j%2 ? '#ffbaa8' : '#a188dc',i*22+3+(i+j)%2*9,271-h+9*j,5,3));
      }) + rect('#191136',0,241,512,47)+
      bubble(147,54,147,false)+bubble(209,105,144,true)+bubble(162,156,118,false)+
      rect('#302351',299,164,57,28,14)+repeat(3,i=>dot('#ecdeff',317+i*10,178,2.7)));
  }

  const first = [lake(false), race(), room(), canvas(), chat(), null];
  return [...first, lake(true), ...first.slice(1)];
})();
/** 칸에 보일 지금의 모습 */
export function standing(live: Live, id: string, a: PackAction): Pick<Slot, 'label' | 'icon' | 'lit' | 'gesture' | 'view'> & { code: string | null } {
  const ref = id.split(':')[1], item = live.items[id.replace(/^obs\./, '')], choice = live.list.find(c => c.ref === ref);
  const lit = live.link !== 'on' ? null : a.list ? live.now === ref ? 'on' : live.next === ref ? 'next' : null : item?.on ? 'on' : null;
  const look = lit === 'on' ? a.lit : undefined;
  return {
    label: choice ? literal(choice.name) : look?.label ?? a.label, icon: look?.icon ?? a.icon, lit, gesture: look?.gesture ?? a.gesture ?? 'tap',
    view: choice ? views[Number(choice.ref.slice(1)) - 1] ?? null : null, code: live.link !== 'on' ? live.code : a.list ? choice ? null : 'choice_gone' : item?.code ?? null,
  };
}
/** 'scene:3|stream'에 지금 올 동작 */
export function place(live: Live | null, entry: string | null) {
  const made = entry && /^([a-zA-Z]+):(\d+)(?:\|(.+))?$/.exec(entry);
  if (!made || made[1] === 'program' || !live) return entry;
  const choice = live.list[Number(made[2]) - 1];
  return choice ? made[1] + ':' + choice.ref : made[3] ?? null;
}
export function jobs(live: Live, hostId: string, before: Job[]): Job[] {
  return (['record', 'stream'] as const).filter(name => live.link === 'on' && live.items[name]?.on).map(name => {
    const id = 'obs:' + name, old = before.find(j => j.id === id);
    return { hostId, app: 'OBS Studio', id, state: name === 'record' && live.items.pause?.on ? 'paused' : name === 'stream' && old?.state === 'reconnecting' ? 'reconnecting' : 'running', kind: name, done: null, total: null, unit: 'percent',
      elapsedMs: old?.elapsedMs ?? (before.length ? 0 : name === 'record' ? 12 * MINUTE + 34_000 : 41 * MINUTE + 8_000), etaMs: null, ageMs: 0 };
  });
}
