# Tapnaru · 탭나루

Windows에서 앱을 바꾸면 태블릿의 키와 배치도 바뀝니다. Chrome에서는 탭을 찾고, Spotify에서는 노래를 넘기고, Blender에서는 현재 모드에 맞는 도구를 고릅니다.

![Blender를 조작하는 태블릿](assets/readme-hero.png)

## 처음 연결하기

Windows 10 버전 2004 이상(x64)과 Android 14 이상 태블릿에서 사용할 수 있습니다. PC에서 WebView2가 없다는 안내가 나오면 [Microsoft Edge WebView2 런타임](https://developer.microsoft.com/ko-kr/microsoft-edge/webview2/#download)을 설치한 뒤 앱을 다시 여세요.

설치 전에 둘러보려면 [비공개 배포본](https://github.com/dbwk10317/Tapnaru/releases)의 ZIP을 풀고 `Demo.html`을 엽니다. **체험 중 → 앱별 키 배열 둘러보기**에서 체험할 앱을 고르세요. 실제 PC로 입력을 보내지 않습니다.

1. PC와 태블릿을 같은 네트워크에 연결합니다. PC는 유선으로 연결해도 됩니다.
2. ZIP 안의 Windows 설치 파일과 태블릿 APK를 각 기기에 설치합니다. Windows에서 방화벽 안내가 뜨면 사용할 네트워크를 확인하고 허용합니다.
3. PC의 **태블릿 등록**을 누릅니다. 태블릿에서 **QR 코드 스캔**을 눌러 화면을 비춥니다. 카메라를 쓰기 어렵다면 주변 컴퓨터를 찾아 코드를 확인합니다.
4. PC에서 Chrome을 열고 태블릿에서 **새 탭**을 눌러 보세요.

다음부터는 앱을 열면 저장된 컴퓨터에 연결됩니다. 두 대를 등록했다면 상단에서 사용할 컴퓨터 이름을 누르세요. 연결이 끊겼을 때 다른 컴퓨터로 입력이 넘어가지 않습니다.

| 기본 덱 | OBS Studio |
|---|---|
| ![앱 바로 가기와 공통 키](assets/readme-home.png) | ![장면과 방송 제어](assets/readme-obs.png) |

## 매일 쓰는 기능

- **앱 보관함**에서는 PC에 설치된 프로그램을 검색하고 자주 쓰는 앱을 홈에 놓습니다. **앱별 키 배열 둘러보기**에서 설치 전에도 전용 배열을 체험할 수 있습니다.
- Windows용 [전용 배열](spec/Decks.md)은 27종입니다. Blender·Resolve·OBS는 연동 상태를 반영하고, Zoom·Office·Adobe 등은 기본 단축키를 사용합니다. 전용 배열이 없는 앱에도 내 단축키를 넣을 수 있습니다.
- **오른쪽 영역**에서 앱별 음량을 조절하고, 표시할 도구를 고릅니다. Spotify 재생 버튼은 해당 앱의 재생 세션이 확인될 때만 동작합니다.
- **설정**에서 키 배치, 테마, 글자 크기와 화면을 어둡게 할 시간을 고릅니다. 기본값은 밝기 유지입니다. 태블릿 앱을 열고 PC에 연결한 동안에는 화면이 꺼지지 않습니다.
- **PC를 잠그면** 키 대신 최근 60초의 CPU·GPU 사용률과 메모리, 저장 공간이 보입니다. 기기가 제공하지 않는 값은 표시하지 않습니다. PC의 **상태 표시**에서 공유를 끌 수 있습니다.
- **PC 창 닫기**는 연결을 유지합니다. 알림 영역의 아이콘을 오른쪽 클릭하면 앱 관리, 기록, 설정과 태블릿 등록을 열 수 있습니다. 입력 일시 정지와 종료도 이 메뉴에 있습니다.

![Windows 앱](assets/readme-computer.png)

## 소스에서 만들기

PowerShell 7에서 실행합니다. Node.js 24, .NET SDK 10, JDK 21, Android SDK와 Python이 필요합니다. [환경 준비와 검증](spec/Verification.md)에 외부 도구와 서명 절차가 있습니다.

```powershell
npm ci --prefix ui
.\scripts\test.ps1 windows contract ui android
.\scripts\build.ps1 -Guide
```

`dist`에 설치 파일, 브라우저로 체험하는 `Demo.html`, 라이선스와 SHA-256 목록이 생깁니다. `-Guide`를 쓰면 이 파일과 설명서를 ZIP으로도 묶습니다. 사용 설명서는 루트의 `Guide.html`과 `Guide.pdf`입니다. Windows 실행 파일에 배포자 서명이 없으므로 출처가 확인된 내부 시험본만 사용하세요.

[설계와 조사](ui/DESIGN.md) · [구조와 확장](spec/Engineering.md) · [앱별 배열](spec/Decks.md) · [단축키 표](spec/Keys.md) · [검증 방법](spec/Verification.md)
