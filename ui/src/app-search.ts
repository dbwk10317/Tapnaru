import { words } from './strings.ts';
import type { Text } from '../../contract/deck-ui.ts';

// 체험 목록은 Windows용이다. 배열을 함께 쓰는 앱도 실제 이름으로 검색할 수 있게 한다.
const previews: Record<string, Text> = {
  chrome: words.previewChrome!,
  files: words.previewFiles!,
};
export const previewName = (p: { id: string; name: Text }) => previews[p.id] ?? p.name;

// 앱 이름만 검색한다. 별칭은 실행 경로나 앱 ID를 바꾸지 않는다.
const aliases: [RegExp, string][] = [
  [/\bblender\b/, '블렌더 블랜더'],
  [/\bdavinci\s*resolve\b/, '다빈치리졸브 다빈치리졸브스튜디오'],
  [/\bobs(?:\s*studio)?\b/, '옵스 오비에스 오비에스스튜디오'],
  [/\b(?:visual\s*studio|vs)\s*code\b/, 'vscode visualstudiocode 브이에스코드 비주얼스튜디오코드'],
  [/\bspotify\b/, '스포티파이'],
  [/\b(?:google\s*)?chrome\b/, '구글크롬'],
  [/\b(?:microsoft\s*)?edge\b/, '마이크로소프트엣지'],
  [/\b(?:naver\s*)?whale\b/, '네이버웨일'],
  [/\baffinity\b/, '어피니티 어피니티디자이너'],
  [/\bpowerpoint\b/, '파워포인트 ppt'],
  [/\bexcel\b/, '엑셀'],
  [/\bword\b/, '워드'],
  [/\bphotoshop\b/, '포토샵 포토숍'],
  [/\billustrator\b/, '일러스트레이터 일러'],
  [/\bindesign\b/, '인디자인'],
  [/\blightroom\b/, '라이트룸'],
  [/\bpremiere\b/, '프리미어프로'],
  [/\bafter\s*effects\b/, '애프터이펙트 에프터이펙트 에펙'],
  [/\baudition\b/, '오디션'],
  [/\bfigma\b/, '피그마'],
  [/\bautocad\b/, '오토캐드'],
  [/\bzoom\b/, '줌'],
  [/\bteams\b/, '팀즈'],
  [/\bdiscord\b/, '디스코드 디코'],
  [/\bslack\b/, '슬랙'],
  [/\borca\b/, '오르카 오카 ai'],
  [/\bchat\s*gpt\b/, '챗지피티 챗gpt 챗쥐피티 오픈ai openai ai'],
  [/\bclaude\b/, '클로드 앤트로픽 anthropic ai'],
  [/\bantigravity\b/, '안티그래비티 안티그라비티 구글 ai'],
  [/\bgemini\b/, '제미나이 젬나이 구글 ai'],
  [/\bcursor\b/, '커서 ai'],
  [/\blm\s*studio\b/, '엘엠스튜디오 lm스튜디오 ai'],
  [/\bnotion\b/, '노션'],
  [/\bfirefox\b/, '파이어폭스 파폭'],
  [/\bvlc\b/, '브이엘씨'],
];

const lower = (s: string) => s.normalize('NFC').trim().toLowerCase();
export function matchesApp(name: string, query: string) {
  const text = lower(name), q = lower(query).replace(/\s+/g, '');
  if (!q || text.replace(/\s+/g, '').includes(q)) return true;
  return aliases.some(([match, other]) => match.test(text) && other.includes(q));
}
