// 앱 이름만 검색한다. 별칭은 실행 경로나 앱 ID를 바꾸지 않는다.
const aliases: [RegExp, string][] = [
  [/\bblender\b/, '블렌더 블랜더'],
  [/\bdavinci\s*resolve\b/, '다빈치리졸브 다빈치리졸브스튜디오'],
  [/\bobs(?:\s*studio)?\b/, '옵스 오비에스 오비에스스튜디오'],
  [/\bvisual\s*studio\s*code\b/, 'vscode 브이에스코드 비주얼스튜디오코드'],
  [/\bspotify\b/, '스포티파이'],
  [/\b(?:google\s*)?chrome\b/, '구글크롬'],
  [/\bmicrosoft\s*edge\b/, '마이크로소프트엣지'],
  [/\baffinity\b/, '어피니티 어피니티디자이너'],
  [/\bpowerpoint\b/, '파워포인트 ppt'],
  [/\bexcel\b/, '엑셀'],
  [/\bword\b/, '워드'],
];

const lower = (s: string) => s.normalize('NFC').trim().toLowerCase();
export function matchesApp(name: string, query: string) {
  const text = lower(name), q = lower(query).replace(/\s+/g, '');
  if (!q || text.replace(/\s+/g, '').includes(q)) return true;
  return aliases.some(([match, other]) => match.test(text) && other.includes(q));
}
