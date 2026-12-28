# Tapnaru · 탭나루

**Android 태블릿에서 컴퓨터 앱을 제어합니다.** 컴퓨터에서 Chrome을 열면 탭을 다루는 키가, Spotify로 옮기면 곡 정보와 재생 버튼이 나타납니다. 반대로 태블릿 아래쪽의 앱 아이콘을 눌러 컴퓨터 창을 바꿀 수도 있습니다.

![태블릿에서 보는 Spotify 덱. 곡 진행률을 보면서 재생과 음량을 조절하는 화면.](docs/images/readme-hero.png)

[바로 체험하기](#바로-체험하기) · [직접 빌드하기](#직접-빌드하기) · [처음 연결하기](#처음-연결하기) · [앱별 키 배치](docs/Decks.md) · [MIT](LICENSE)

## 바로 체험하기

이 저장소는 **소스만 공개**합니다. 화면만 먼저 보려면 [Node.js](https://nodejs.org/) 24 이상을 설치하고 저장소 루트에서 다음 명령을 실행하세요.

```powershell
npm ci --prefix ui
npm --prefix ui run build
Start-Process .\ui\dist\demo\Tablet.html
```

브라우저에서 **체험 중 → 앱별 키 배치 둘러보기**를 누르세요. PC 화면은 같은 폴더의 `Computer.html`에서 볼 수 있습니다. 체험 모드는 예시 데이터를 쓰며 PC로 키를 보내지 않습니다.

| 기본 덱에서 앱 열기 | OBS Studio에서 장면 바꾸기 |
|:---:|:---:|
| ![앱 바로 가기와 공통 키](docs/images/readme-home.png) | ![방송 중인 장면과 녹화 제어](docs/images/readme-obs.png) |

## 어떤 일을 할 수 있나요?

- **앱별 키 배치**는 Windows 34종, macOS 16종입니다. Blender·DaVinci Resolve·OBS Studio는 연동하면 작업 상태도 표시합니다. [앱별 동작과 단축키](docs/Keys.md)에서 운영체제에 따라 쓸 수 있는 키를 확인하세요.
- **하단 독**에는 등록한 앱 중 실행 중인 앱만 보입니다. 아이콘을 누르면 그 창이 앞으로 옵니다. 공간이 더 필요하면 설정에서 **하단에 실행 중인 앱 표시**를 끄세요.
- **AI 앱**에서는 Orca의 탭 이동, ChatGPT의 새 대화, Claude의 대화 검색 등을 쓸 수 있습니다. Antigravity, Gemini, Cursor, LM Studio도 전용 키가 있습니다. 앱 버전과 단축키 설정에 따라 동작이 달라집니다.
- **앱 보관함**에서 설치한 앱을 찾아 홈에 놓을 수 있습니다. 전용 키가 없는 앱은 자주 쓰는 단축키로 채우세요.
- **공통 도구**는 오른쪽 가장자리를 왼쪽으로 밀거나 오른쪽 위 메뉴를 눌러 엽니다. 앱별 음량, 마이크, 화면 캡처를 쓰는 동안 뒤쪽 키는 잠깁니다.
- **화면 유지**는 연결된 태블릿에서 앱을 열어 두면 적용됩니다. 컴퓨터가 잠기면 키 대신 공유한 성능 지표만 보입니다. 컴퓨터의 **상태 표시**에서 공유 항목을 고르세요.

| 공통 도구를 연 모습 | PC를 잠갔을 때 |
|:---:|:---:|
| ![덱 위로 열린 음량과 캡처 패널](docs/images/readme-controls.png) | ![CPU와 GPU의 최근 60초 그래프, 메모리와 저장 공간](docs/images/readme-locked.png) |

<sub>모든 이미지는 예시 데이터를 사용한 브라우저 체험 화면입니다. 곡명, 장면, 기기 이름, 아이콘과 측정값은 예시입니다.</sub>

## 내 화면에 맞추기

태블릿의 **설정 → 화면과 조작**에서 한국어와 영어, 오로라 글라스·실버 글라스·스페이스 글라스를 고를 수 있습니다. 테마를 고른 뒤 **화면 모드**에서 밝기 스타일을 바꿀 수 있습니다.

컴퓨터의 테마는 기본적으로 **태블릿과 동기화**됩니다. 제어 중에는 태블릿의 테마와 밝은 모드 또는 어두운 모드를 따릅니다. 제어가 끝나면 컴퓨터 설정으로 돌아갑니다. 컴퓨터에 다른 테마를 지정해 두거나 운영체제의 고대비 설정을 사용할 수도 있습니다.

## 직접 빌드하기

태블릿은 **Android 14 이상**이 필요합니다. 기본 빌드는 Windows에서 태블릿 APK와 Windows 앱을 만듭니다. Windows 앱은 **Windows 10 버전 2004 이상(x64)**과 [WebView2 런타임](https://developer.microsoft.com/microsoft-edge/webview2/#download)이 필요합니다.

1. Windows에 [PowerShell 7](https://github.com/PowerShell/PowerShell/releases), Node.js 24 이상과 npm, [.NET 10 SDK](https://dotnet.microsoft.com/download/dotnet/10.0), [JDK 21](https://adoptium.net/temurin/releases/?version=21)을 설치하세요.
2. [Android Studio](https://developer.android.com/studio)의 SDK Manager에서 **Android SDK Command-line Tools (latest)**를 설치하세요. `JAVA_HOME`은 JDK 폴더, `ANDROID_HOME`은 SDK 폴더로 설정하세요.
3. 새 PowerShell 7 창에서 저장소 루트로 이동해 실행하세요. 처음에는 SDK 패키지와 빌드 도구를 내려받습니다. Android 약관은 직접 확인하세요.

```powershell
.\scripts\setup-toolchain.ps1
.\scripts\signing.ps1
.\scripts\build.ps1
```

`dist`에 Windows 설치 파일, 태블릿 APK, `Demo.html`, `Notices.txt`, `SHA256.txt`가 생깁니다. Windows 파일에는 배포자 서명이 없습니다. Android 키는 처음 한 번 생성됩니다. **업데이트에는 같은 키가 필요합니다.** `$HOME\.deck\signing` 폴더를 따로 백업하고 공유하거나 커밋하지 마세요.

### Mac에서 컴퓨터 앱 빌드하기

macOS 14 이상과 Swift 6 이상이 필요합니다. 명령줄 도구를 설치한 Mac에서 위의 체험 화면 빌드 명령 두 줄(`npm`)을 실행한 뒤 `bash macos/build.sh app`으로 앱을 빌드하고 로컬 서명합니다. 설치하고 자동 실행까지 설정하려면 `bash macos/build.sh`를 실행하세요. 필요한 입력 권한과 로컬 네트워크 접근은 Mac에서 직접 승인합니다.

[Mac에서 시험하기](docs/Verification.md#mac에서-시험하기)에서 설치 전에 확인할 수 있는 항목을 안내합니다. 단축키와 권한은 앱마다 다릅니다.

## 처음 연결하기

1. PC와 태블릿을 같은 네트워크에 연결하세요. PC는 유선으로 연결해도 됩니다.
2. PC에서 직접 만든 `*-Windows.exe`를 실행하고, 태블릿에는 `*-Tablet.apk`를 설치하세요. Windows에 로그인하면 탭나루가 자동으로 시작됩니다. 방화벽 안내가 뜨면 사용할 네트워크를 확인하세요.
3. PC에서 **태블릿 등록**을 누른 뒤 태블릿에서 **QR 코드 스캔**을 선택하세요. 카메라 없이 등록하려면 **가까운 컴퓨터 찾기**를 눌러 양쪽의 여섯 자리가 같은지 확인하세요.
4. PC에서 Chrome을 열고 태블릿에서 **새 탭**을 눌러 보세요.

다음부터는 저장된 PC에 다시 연결됩니다. 두 대를 등록했다면 상단에서 사용할 컴퓨터를 고릅니다. PC 창을 닫아도 연결은 유지됩니다. 입력을 잠시 멈추거나 앱을 종료하려면 작업 표시줄 알림 영역의 아이콘을 오른쪽 클릭하세요.

![컴퓨터 앱에서 연결된 태블릿, 입력 일시 정지와 앱 승인을 확인하는 화면](docs/images/readme-computer.png)

### 태블릿에 보이는 정보

등록한 태블릿에는 앱 이름과 아이콘, 재생 중인 곡, 오디오 장치와 PC 상태가 표시될 수 있습니다. OBS를 연결하면 장면 이름과 미리보기도 보입니다. 탭나루를 쓰는 데 Orca 계정은 필요하지 않습니다.

**AI 사용량**을 보려면 컴퓨터에서 Orca를 실행하고 탭나루의 **상태 표시**에서 공유를 켜세요. 태블릿이 연결되면 컴퓨터의 **개요**와 태블릿의 Orca 덱 상단에 Claude·Codex·Gemini 사용량이 보입니다. Claude는 Claude 한도, Gemini와 Antigravity는 Gemini 한도를 표시합니다. ChatGPT 덱의 **Codex** 수치는 코딩 도구 한도이며 ChatGPT 대화 한도와 다릅니다. 태블릿에서 사용량을 누르면 주기별 한도와 초기화 시각이 열립니다.

PC의 **상태 표시**에서 공유할 정보를 확인하세요. HTTPS로 외부 상태를 읽으려면 컴퓨터가 신뢰하는 인증서가 필요합니다. 태블릿을 분실했다면 PC에서 **태블릿 → 등록 해제**를 눌러 연결을 끊으세요. 등록용 QR 코드와 확인 번호를 공개하지 마세요.

## 저장소 둘러보기

| 작업 | 시작할 곳 |
|---|---|
| 앱을 추가하거나 키 바꾸기 | [앱 팩](contract/packs) · [목록](contract/packs.json) · [단축키 표](docs/Keys.md) |
| 언어·테마·화면 수정 | [표시 설정](contract/presentation.json) · [공통 문구](contract/ui-text.json) · [화면](ui/src) |
| 기기별 동작 확인 | [태블릿](android) · [Windows](windows) · [Mac](macos) · [Blender 애드온](addons/blender) |
| 빌드와 시험 | [스크립트](scripts) · [통합 시험](tests) · [회귀 시험](ui/tools/cases) · [설명서](docs/guide) |

## 개발과 라이선스

[구조와 앱 추가 방법](docs/Engineering.md) · [테스트와 설명서 만들기](docs/Verification.md) · [화면 설계](ui/DESIGN.md)

탭나루 본체는 [MIT 라이선스](LICENSE)로 공개합니다. 저작권과 허가 문구를 포함하면 수정·재배포·상업적 이용이 가능합니다. 아래 구성요소에는 각 라이선스가 적용됩니다.

| 구성요소 | 라이선스 |
|---|---|
| [Blender 애드온](addons/blender)과 [해당 테스트](tests/blender) | [GPL-3.0-or-later](addons/blender/LICENSE) |
| [Pretendard](assets/fonts) | [SIL Open Font License 1.1](assets/fonts/LICENSE.txt) |
| [Gradle Wrapper](android/gradle/wrapper)와 실행 스크립트 | [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) |

[외부 구성요소 고지](scripts/notices.txt)와 빌드 시 생성되는 `dist/Notices.txt`에서 사용한 라이브러리와 라이선스를 확인할 수 있습니다.
