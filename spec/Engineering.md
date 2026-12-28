# 구조와 확장

## 입력 한 번이 지나가는 곳

| 위치 | 책임 |
|---|---|
| [contract](../contract) | 제품 이름과 버전, 동작 팩, 화면·통신 형식과 시험 사례 |
| [ui/src](../ui/src) | 태블릿과 Windows의 로컬 화면. [모의 데이터](../ui/src/sim)는 체험판과 시험에서만 사용한다. |
| [Android core](../android/core/src/main/kotlin/deck/core) | 등록, 연결 대상 선택, 레이아웃, 편집기, 표시 상태와 보낼 명령을 결정한다. |
| [Android app](../android/app/src/main/kotlin/deck/app) | WebView, 연결, 카메라, 저장소와 화면 켜짐 유지 |
| [Deck.Core](../windows/Deck.Core) | 등록된 태블릿 확인, 제어 권한, 실행 대상과 조합 검사 |
| [Deck.App](../windows/Deck.App) | Windows 앱 탐색, 창과 키 입력, 미디어·소리, 트레이와 설치 |
| [안내서](../guide) | 체험판을 촬영해 오프라인 HTML, PDF와 README 그림을 만든다. |

공유 규약은 [protocol.ts](../contract/protocol.ts), [deck-ui.ts](../contract/deck-ui.ts), [host-ui.ts](../contract/host-ui.ts)에 있다. UI가 넘긴 명령을 PC에서 다시 검사한다. 태블릿은 임의 실행 경로나 명령문을 보낼 수 없다. 등록 코드와 인증 정보는 로그, 문서, 저장소에 남기지 않는다.

### 연결과 재접속

1. [Onboarding](../android/core/src/main/kotlin/deck/core/Onboarding.kt)에서 PC의 초대를 확인하고 신뢰할 기기로 등록한다. 네트워크 탐색은 후보를 찾는 데 쓴다.
2. [Route](../android/core/src/main/kotlin/deck/core/Route.kt)가 등록 정보, 선택한 컴퓨터와 현재 연결 상태로 대상을 고른다. 앱과 키 배열은 대상의 운영체제와 현재 창을 따른다.
3. 대상을 바꾸면 이전 권한이 해제되거나 만료되기까지 기다린다. 한 번에 한 대상에만 제어 명령을 보낸다. 연결이 끊겼을 때 다른 컴퓨터에 임의로 명령을 넘기지 않는다.
4. Windows 호스트는 `single` 요청만 받는다. 잠금, 입력 일시 정지, 보기 전용, 대상 창 변경과 오래된 제어 권한을 검사한다. 예전 연결 형식은 과거 데이터 및 호환 시험용이다. 사용자에게 모니터나 USB 확인을 요구하지 않는다.

`Deck.exe`, `app.deck.host`, `app.deck.tablet`은 설치·데이터 식별자다. [제품 이름](../contract/product.json)과 별도로 유지한다. 바꾸면 이전 버전의 저장 데이터와 자동 실행, 업데이트 경로가 분리된다. `macos`는 별도 작업용으로 보관한다. 기본 배포에 넣지 않는다.

## 앱 하나를 추가하거나 뺄 때

1. 공통 단축키만 필요하면 태블릿 앱 목록에서 대상 프로그램을 고르고 편집한다. 프로그램 추가와 사용자 배열은 컴퓨터별로 관리한다.
2. 배포용 기본 배열은 [팩](../contract/packs) 하나에 넣는다. [형식](../contract/pack.ts)에 맞춰 고정 ID, 실행 파일 식별자, 운영체제별 동작, 번역, 아이콘과 12칸씩의 페이지를 정한다. [팩 순서](../contract/packs.json)와 [검색 별명](../ui/src/app-search.ts)을 점검한다. 기존에 저장된 ID의 의미를 바꾸지 않는다.
3. 앱의 현재 상태가 필요하면 해당 앱의 연결 모듈을 사용한다. Spotify는 [Sessions.cs](../windows/Deck.App/Sessions.cs)에서 확인한 대상에만 명령한다. 선택한 컴퓨터에서 제어 권한이 유효할 때만 곡과 앱별 음량을 확인한다. 세션이 사라지거나 여러 개면 전역 미디어 키로 대체하지 않는다. 앱별 음량은 해당 출력 장치의 세션에만 적용한다.
4. 일반 단축키 팩은 JSON 파일과 등록 목록을 함께 추가하거나 뺀다. 아래 명령으로 [배열 표](Decks.md)와 [단축키 표](Keys.md)를 다시 만든다. [체험판](../ui/src/sim/layout.ts)과 [인쇄용 부록](../guide/build.py)은 빌드할 때 이 목록을 읽는다. 별칭이나 전용 연동을 따로 만들었다면 해당 설정과 설명도 확인한다. 사용자 데이터는 보존한다.

```powershell
$env:DECKS = 'write'
try { node --test tests/decks.test.ts } finally { Remove-Item Env:DECKS }
.\scripts\test.ps1 contract windows android ui
```

## 테마와 화면

[기본 색과 크기](../ui/src/tokens.css), [버튼과 패널의 표면](../ui/src/surface.css), [화면 폭별 배치](../ui/src/fit.css)를 분리한다. 화면 모드는 시스템·밝게·어둡게, 재질은 유리·실버·단색을 제공한다. [기호](../ui/design/SYMBOLS.md)와 [유리 효과](../ui/design/GLASS.md)는 공통으로 사용한다. 새 테마는 기존의 한글·영문 레이아웃, 확대 글자와 유리 효과를 쓸 수 없는 경우까지 확인한다.

페이지의 선택 필드 `shape`에 [배치](../ui/src/shapes.css)를 지정한다. `navigation`은 3·5·4칸, `list`는 두 열, `focus`는 큰 두 키와 세부 키, `timeline`은 넓은 마지막 키, `scenes`는 위쪽 여섯 장면, `player`는 재생 패널과 두 줄의 키다. 비우면 고정 격자를 쓴다. 작은 창·큰 글씨·편집 모드에서도 키 번호와 동작은 같다. 전용 팩 추가 시 예전 이름표와 차단 기록을 유지하고, 이미 고친 공통 배열은 보존한다.

[잠금 화면](../ui/src/dashboard.ts)은 PC가 보낸 값과 [최근 부하](../android/core/src/main/kotlin/deck/core/Watch.kt)만 그린다. 빈 `info` 메시지는 공유 중단을 뜻한다. 작업이나 에이전트만 달라진 알림은 부하 이력을 건드리지 않는다.

[공통 도구](../ui/src/drawer.ts)는 배경 흐림과 가로 위치를 같은 비율로 그린다. 열리는 순간부터 닫힘이 끝날 때까지 뒤쪽을 `inert`로 두고 이전 입력을 취소한다. [도구 표시](../ui/src/rail.ts)는 덱과 별개로 갱신한다. Spotify 전용 음량은 대상 PC가 보낸 해당 채널이 하나로 확인될 때만 표시한다. [음량 조절](../ui/src/mixer.ts)은 출력 목록과 같은 세션 토큰과 채널 식별자를 검증한다.

화면의 동작은 [모의 PC](../android/host)와 실제 Windows 양쪽에서 확인한다. 모의 PC와 과거 플랫폼 코드는 현재 Windows 기능을 보증하지 않는다.
