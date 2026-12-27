import type { Lang, Text } from '../../../contract/deck-ui.ts';
import registry from '../../../contract/icons.json' with { type: 'json' };

// 선택기에서 맥락 없이 읽으면 모호한 이름만 풀어 쓴다.
export const symbols: Record<string, Text> = Object.fromEntries(
  Object.entries(registry.icons).map(([id, { ko, en }]) => ['symbol.' + id, { ko, en }])
);
Object.assign(symbols, {
  'symbol.webcam': { ko: '탁상 웹캠', en: 'Desktop Webcam' },
  'symbol.webcam-off': { ko: '웹캠 가림', en: 'Webcam Off' },
  'symbol.virtual-camera': { ko: '가상 카메라', en: 'Virtual Camera' },
  'symbol.mic': { ko: '방송 마이크', en: 'Studio Microphone' },
  'symbol.mic-off': { ko: '방송 마이크 꺼짐', en: 'Studio Microphone Off' },
  'symbol.gradient': { ko: '그라디언트 채우기', en: 'Gradient Fill' },
  'symbol.path-node': { ko: '경로 노드', en: 'Path Node' },
  'symbol.brush-smaller': { ko: '브러시 작게', en: 'Smaller Brush' },
  'symbol.brush-larger': { ko: '브러시 크게', en: 'Larger Brush' },
  'symbol.play-reverse': { ko: '역재생', en: 'Play Reverse' },
  'symbol.play-forward': { ko: '정재생', en: 'Play Forward' },
  'symbol.nodes-all': { ko: '전체 노드 켜고 끄기', en: 'All Nodes On / Off' },
} satisfies Record<string, Text>);

export function symbolName(id: string, lang: Lang) {
  return (symbols['symbol.' + id] ?? symbols['symbol.key']!)[lang];
}
