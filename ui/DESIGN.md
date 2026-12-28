# Tapnaru · 화면 설계

한 손은 마우스에 둔다. 다른 손으로 태블릿을 조작할 때는 현재 앱, 동작할 컴퓨터와 다음에 누를 키를 바로 찾을 수 있어야 한다.

- 편집 화면에서는 페이지당 열두 위치를 고정한다. 사용 중에는 작업에 맞춰 폭과 행을 달리한다. 자주 쓰는 동작을 첫 쪽에 놓고 길게 누를 때 실행되는 보조 동작은 키에 적는다.
- 앱 보관함은 이름과 실제 아이콘을 사용한다. 아이콘을 읽을 수 없으면 대체 표시를 쓴다. 설치 여부와 전용 연동 여부는 구분한다.
- 텍스트 입력, PC 전환, 편집과 잠금이 시작되면 이전 터치를 취소한다. 조작이 막혔을 때는 원인과 다음 행동을 알려 준다.

## 시선과 강조

[Apple 한국 홈페이지](https://www.apple.com/kr/)의 첫 장은 제목과 설명, 동작 순으로 크기와 굵기를 줄인다. 탭나루에서는 현재 앱 이름을 먼저 읽게 한다. 연결된 컴퓨터가 한 대면 이름에 상태 점만 붙이고, 두 대일 때만 누를 수 있는 선택기로 바꾼다.

[iPad 제어 센터](https://support.apple.com/ko-kr/guide/ipad/ipade572ca56/27/ipados/27)처럼 밝은 면은 선택과 실제 값에 쓴다. Chrome의 뒤로·앞으로·찾기는 같은 위계로 두고, OBS의 현재 장면과 녹화 상태는 색과 글자로 구별한다. [Logic Remote](https://support.apple.com/ko-kr/guide/logicremote-logicpro-ipad/chs4f08a922c/ipados)처럼 자주 쓰는 조작의 위치를 유지하고 작업에 따라 키 묶음의 너비를 바꾼다.

[Apple 공식 UI 키트](https://developer.apple.com/design/resources/)는 배치와 상태를 비교할 때 참고한다. 앱은 Pretendard와 프로젝트의 [자체 기호](design/SYMBOLS.md)를 쓴다.

## 공통 도구를 여는 동안

[Apple의 Liquid Glass 재질 원칙](https://developer.apple.com/videos/play/wwdc2025/219/)에 따라 패널 한 장에만 배경색과 가장자리 반사를 준다. 패널 안의 버튼은 얇은 면으로 구분한다. 밝은 키가 뒤에 놓여도 앞의 글자를 읽을 수 있게 밝기를 조정하고, 투명도 줄이기나 높은 대비에서는 불투명한 면을 쓴다.

[도구 막대](https://developer.apple.com/design/human-interface-guidelines/toolbars)와 [글자 크기](https://developer.apple.com/design/human-interface-guidelines/typography)를 함께 점검한다. ‘체험 중’과 종료는 한 줄에 두고 각각 48px 이상의 터치 영역을 남긴다. 종료 버튼이 없는 웹 체험판과 실제 태블릿을 따로 검사한다.

오른쪽 손잡이를 당기면 패널이 손끝을 따라오고 배경은 이동한 비율만큼 흐려진다. 빠르게 놓으면 미는 방향을 따르고 천천히 놓으면 절반을 기준으로 열린다. 음량 막대에서는 소리 조절을 우선한다. [Android 뒤로 가기](https://developer.android.com/develop/ui/views/touch-and-input/gestures/gesturenav)와 겹치지 않도록 오른쪽 중앙의 짧은 부분만 손잡이로 쓴다.

패널이 움직이기 시작하면 뒤의 키와 머리글을 잠근다. 배경을 누르면 패널만 닫힌다. [모달 대화상자 지침](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/)에 따라 초점은 패널 안에서 순환하고 닫은 뒤 메뉴로 돌아간다. ‘전체 상태’나 출력 목록에서 돌아오면 패널을 다시 열지만, 컴퓨터를 바꾸거나 잠그면 닫는다.

## 앱이 바뀔 때

| 작업 | 먼저 보일 것 | 경계 |
|---|---|---|
| 음악 듣기 | 곡, 아티스트, 이전·재생·다음, 앱 음량, 검색·대기열 | Spotify 세션이 하나일 때만 재생 제어. 브라우저의 동영상을 대신 멈추지 않는다. |
| 웹 탐색 | 탭 검색, 닫은 탭 복구, 탭 이동과 주소창 | 캐시 무시 새로고침은 길게 누르기에 둔다. |
| 3D와 영상 | 현재 모드나 편집 페이지에 맞는 도구 | 애드온이 없을 때 확인할 수 없는 상태를 단정하지 않는다. |
| 방송 | 현재 장면과 녹화·방송 경과 시간, 마이크와 출력 상태 | 송출과 녹화는 실수로 바뀌지 않게 한다. |
| 개발 | 탐색, 편집과 실행 | 사용자 키맵은 직접 기록한 조합을 우선한다. |
| 회의와 통화 | 앱 안의 마이크, 카메라, 손 들기 | PC 마이크를 별도로 표시한다. 앱의 실제 음소거 상태는 추정하지 않는다. |
| 발표·사진 선별 | 앞뒤 이동과 자주 쓰는 여섯 키 | 사용자가 아래쪽 빈칸에 키를 넣으면 열두 칸 모두 복원한다. |
| 그 밖의 앱 | 앱별 사용자 배열, 공통 키, 앱 전환 | 설치 목록에 나타나는 것과 전용 연동 지원을 구별한다. |

## 잠금과 동작 표시

PC 잠금이 확인될 때만 선택한 기기의 지표를 넓게 보인다. 앱 이름과 입력 키를 숨기고 막대와 선을 누를 수 없게 둔다. 일시 정지·연결 지연·등록 대기는 각각 복구 방법을 안내한다. [Apple의 차트 지침](https://developer.apple.com/design/human-interface-guidelines/charts)과 [Grafana의 대시보드 구성](https://grafana.com/docs/learning-hub/build-a-dashboard/03-how-a-dashboard-is-built-and-shared/06-dashboard-reference/)을 참고했다. CPU와 GPU는 같은 0~100% 눈금과 시간축을 쓰고, 수집 전이나 끊긴 구간은 선을 잇지 않는다. 메모리와 저장 공간은 전체 중 사용량을 나타낸다.

[Windows의 미디어 시간 정보](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssessiontimelineproperties)가 있을 때만 경과 시간과 음반 둘레의 진행률을 그린다. 재생이 멈추면 회전도 멈춘다. [동작 줄이기](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions)를 켜도 텍스트와 값은 유지한다.

## 다른 도구와 비교한 기준

공식 기능 문서와 등록 사례를 비교했다. 속도·오류율의 기기 간 순위는 측정하지 않았다.

| 작업 | 참고한 제품의 강점 | Tapnaru에서 택한 범위 |
|---|---|---|
| 앱 전환·확장 | [Elgato Smart Profiles](https://www.elgato.com/us/en/explorer/products/stream-deck/smart-profiles-stream-deck/)와 [플러그인](https://www.elgato.com/us/en/explorer/products/stream-deck/how-to-get-more-plugins-for-stream-deck/) | 추가 설치 없이 포함된 배열을 찾고, 설치 전에는 격리된 체험판을 연다. 외부 플러그인 장터는 없다. |
| 배치·조작 | [Stream Deck Mobile의 격자 설정](https://help.elgato.com/hc/en-us/articles/16549072466445-Elgato-Stream-Deck-Mobile-2-0-How-to-change-Keypad-Layout), [Touch Portal의 쪽 크기](https://touch-portal.com/blog/post/tutorials/changing-page-sizes-v2.php), [MATRIC의 다이얼·변수](https://matricapp.com/features.html) | 키를 자유로운 크기로 그리는 편집기는 없다. 작업별 배치와 고정 격자를 제공한다. |
| 위젯·자동화 | [Macro Deck](https://macro-deck.app/)의 실시간 위젯과 플러그인 SDK | Spotify 재생 화면과 PC 잠금 시 대시보드를 내장했다. 사용자 제작 위젯과 조건별 자동 실행은 지원하지 않는다. |
| 방송 | [Bitfocus Companion](https://bitfocus.io/companion)의 기기 피드백과 트리거 | OBS 장면과 출력을 중심으로 다룬다. 외부 방송 장비의 조합은 지원하지 않는다. |
| 창작 | [Logitech MX Creative Console](https://support.logi.com/hc/en-us/articles/25438961774743-Plugins-MX-Creative-Console-MX-Keypad)의 Adobe 전용 플러그인 | Adobe는 Windows 단축키를 쓴다. Blender·Resolve에는 현재 모드나 페이지를 반영한다. |

[테마와 앱을 바꾸는 법](../spec/Engineering.md) · [기호](design/SYMBOLS.md) · [유리 렌더링](design/GLASS.md) · [검증](../spec/Verification.md)
