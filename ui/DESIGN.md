# Tapnaru · 화면 설계

## 조작할 때

한 손은 마우스에 둔다. 다른 손은 태블릿의 같은 자리에서 다음 동작을 찾을 수 있어야 한다. 앱 이름, 선택한 컴퓨터, 실제로 누를 수 있는 키를 먼저 보인다. 설치와 권한 안내는 필요한 순간에 띄운다.

- **연결**은 PC에서 태블릿 등록, 태블릿에서 QR 스캔 순서다. 카메라를 쓸 수 없으면 주변 컴퓨터와 코드를 확인한다. 컴퓨터가 두 대일 때만 상단 이름에 선택 기능을 준다. 화면 잠금이나 연결 단절로 조작이 멈추면 이유와 다음 행동이 보여야 한다.
- **배열**은 한 쪽에 4열 3행을 유지한다. 자주 누르는 키는 첫 쪽에 놓고 파생 동작은 길게 눌렀을 때 실행한다. 길게 누를 때 어떤 일이 생기는지 작은 글자로 함께 보여 준다. 텍스트 입력, 컴퓨터 변경, 편집 중에 이전 화면에서 시작한 터치를 실행하지 않는다.
- **공통 조작**은 오른쪽에 모은다. 1280×800, 글자 130%의 기존 한 대 화면에서 오른쪽 폭은 288px(22.5%)였다. 작업 정보와 성능 그래프가 비었을 때도 높이 702px 중 302px를 차지했다. 하단으로 옮기면 키 높이가 줄어든다. 오른쪽의 자리는 유지하고 내용을 자동, 성능, 소리 중에서 고르게 했다.
- **처음 쓰는 앱**은 이름과 실제 아이콘을 먼저 찾는다. PC에서 가져오지 못한 아이콘은 대체 표시를 쓴다. 앱 이름의 대소문자와 띄어쓰기를 무시하고, 자주 쓰는 한글 이름과 별칭으로도 검색한다. 기본 배열을 고친 적이 있는 앱에는 자동 추천으로 덮어쓰지 않는다.
- **시각 규칙**은 화면 모드와 재질을 분리한다. 같은 기능은 같은 버튼 모양, 누름 피드백, 비활성 표현을 갖는다. 장식용 유리 효과에 글자 대비를 맡기지 않는다. 키 이름은 짧은 명사나 동사로 쓴다. 문구가 다음 행동에 도움을 주지 않으면 지운다.

## 앱이 바뀔 때

| 작업 | 먼저 보일 것 | 경계 |
|---|---|---|
| 음악 듣기 | 곡, 아티스트, 이전·재생·다음, 검색·대기열 | Spotify 세션이 하나일 때만 재생 제어. 브라우저의 동영상을 대신 멈추지 않는다. |
| 웹 탐색 | 탭 검색, 닫은 탭 복구, 탭 이동과 주소창 | 캐시 무시 새로고침은 길게 누르기에 둔다. |
| 3D와 영상 | 현재 모드나 편집 페이지에 맞는 도구 | 애드온이 없을 때 확인할 수 없는 상태를 단정하지 않는다. |
| 방송 | 장면, 마이크와 출력 상태 | 송출과 녹화는 실수로 바뀌지 않게 한다. |
| 개발 | 탐색, 편집과 실행 | 사용자 키맵은 직접 기록한 조합을 우선한다. |
| 그 밖의 앱 | 앱별 사용자 배열, 공통 키, 앱 전환 | 설치 목록에 나타나는 것과 전용 연동 지원을 구별한다. |

## 조사에서 가져온 판단

[Elgato의 설정 예시](https://www.elgato.com/us/en/explorer/products/stream-deck/stream-deck-8-0-one-click-setups-with-ideas/)와 [고정 동작](https://help.elgato.com/hc/en-us/articles/26638431612429-Elgato-Stream-Deck-Pinned-Actions-and-Folders)을 참고했다. 처음부터 빈 화면을 편집하게 하기보다 시작 배열을 고르고 필요한 키만 고치도록 했다. [앱별 음량 조절](https://help.elgato.com/hc/en-us/articles/10568396413965-Elgato-Stream-Deck-Volume-Controller-Plugin)과 [Touch Portal 슬라이더](https://www.touch-portal.com/blog/post/tutorials/create-your-first-slider.php)를 비교해 음량은 손으로 끌어 조절하고 음소거는 따로 누르게 했다.

[Spotify 단축키](https://support.spotify.com/us/article/keyboard-shortcuts/)와 [Windows 미디어 세션](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssession)을 구분한다. 예를 들어 Spotify의 Ctrl+S는 셔플이다. [Chrome 키보드 단축키](https://support.google.com/chrome/answer/2391819?hl=en-IN)와 [탭 관리](https://support.google.com/chrome/answer/157179?hl=en)를 참고해 탭 탐색을 앞에 놓았다.

작업별 배열을 검토할 때는 [Blender 기본 키맵](https://docs.blender.org/manual/en/latest/interface/keymap/blender_default.html), [Resolve 편집 키보드](https://www.blackmagicdesign.com/uk/products/davinciresolve/keyboard), [OBS Studio 개요](https://obsproject.com/kb/OBS-studio-overview), [VS Code 사용 예](https://code.visualstudio.com/docs/editing/getting-started/tips-and-tricks)를 기준으로 삼았다. 사용자 키맵, 앱 버전과 플러그인에 따라 실제 동작이 다를 수 있다.

[테마와 앱을 바꾸는 법](../spec/Engineering.md) · [기호](design/SYMBOLS.md) · [유리 렌더링](design/GLASS.md) · [검증](../spec/Verification.md)
