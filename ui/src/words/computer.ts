import type { Text } from '../../../contract/deck-ui.ts';

/** 컴퓨터 창과 등록 화면의 말. strings.ts의 같은 이름보다 앞선다. */
export const computer: Record<string, Text> = {
  newQR: { ko: '새 QR 코드', en: 'New QR code' },
  hostApps: { ko: '앱', en: 'Apps' },
  stillHere: { ko: '허브와 키보드가 {host}에 그대로 있습니다.', en: 'The hub and keyboard are still on {host}.' },
  hubHere: { ko: '이 컴퓨터에 연결됨', en: 'Connected here' },
  hubAway: { ko: '이 컴퓨터에 연결되지 않음', en: 'Not connected here' },
  manualHere: { ko: '이 컴퓨터를 직접 골라 제어 중', en: 'Controlling this computer manually' },
  metricsPrivacy: { ko: '끄면 이 컴퓨터에서 이 정보를 조회하지 않습니다.', en: 'When off, this computer stops checking these readings.' },
  manyApps: { ko: '앱 200개', en: '200 apps' },
  findApp: { ko: '앱 이름으로 찾기', en: 'Find an app by name' },
  noAppMatches: { ko: '일치하는 앱이 없습니다.', en: 'No matching apps.' },
  usedBy: { ko: '같은 조합을 쓰는 단축키', en: 'Also assigned to' },
  shortcutConflict: { ko: '단축키 충돌', en: 'Conflicting shortcuts' },
  newVersion: { ko: '새 버전', en: 'New version' },
  availableVersion: { ko: '새 버전 1.1을 설치할 수 있습니다.', en: 'Version 1.1 is available.' },
  oneTablet: { ko: '한 대 등록됨', en: 'One paired tablet' },
  pairFailed: { ko: '등록 시간 만료', en: 'Pairing expired' },
};
