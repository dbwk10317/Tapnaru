# Tapnaru · 탭나루

**Android 태블릿을 Windows용 컨트롤러로 씁니다.** PC에서 앱을 바꾸면 태블릿도 따라갑니다. Chrome에서는 방금 닫은 탭을 열고, Spotify에서는 곡을 넘기고, Blender에서는 편집 모드로 전환할 수 있습니다.

![태블릿에서 보는 Spotify 덱. 곡 진행률을 보면서 재생과 음량을 조절하는 화면.](assets/readme-hero.png)

[바로 체험하기](#바로-체험하기) · [직접 빌드하기](#직접-빌드하기) · [처음 연결하기](#처음-연결하기) · [앱별 배열](spec/Decks.md) · [MIT](LICENSE)

## 바로 체험하기

이 저장소는 **소스만 공개**합니다. 화면만 먼저 보려면 [Node.js](https://nodejs.org/) 24 이상을 설치하고 저장소 루트에서 다음 명령을 실행하세요.

```powershell
npm ci --prefix ui
npm --prefix ui run build
Start-Process .\ui\dist\demo\Tablet.html
```

브라우저에서 **체험 중 → 앱별 키 배열 둘러보기**를 누르세요. PC 화면은 같은 폴더의 `Computer.html`에서 볼 수 있습니다. 체험 모드는 예시 데이터를 쓰며 PC로 키를 보내지 않습니다.

| 기본 덱에서 앱 열기 | OBS Studio에서 장면 바꾸기 |
|:---:|:---:|
| ![앱 바로 가기와 공통 키](assets/readme-home.png) | ![방송 중인 장면과 녹화 제어](assets/readme-obs.png) |

## 어떤 일을 할 수 있나요?

- **앱별 조작** Windows용 전용 배열 27종이 있습니다. Blender·DaVinci Resolve·OBS Studio는 연동하면 작업 상태를 보여 줍니다. Office·Adobe 등은 기본 단축키를 사용합니다. [동작과 단축키 표](spec/Keys.md)에서 지원 범위를 확인하세요.
- **나만의 배치** 앱 보관함에서 설치된 프로그램을 찾아 홈에 놓고, 전용 배열이 없는 앱에도 자주 쓰는 단축키를 넣을 수 있습니다. 테마와 글자 크기도 바꿀 수 있습니다.
- **공통 도구** 오른쪽 가장자리를 왼쪽으로 밀거나 오른쪽 위 메뉴를 누릅니다. 앱별 음량, 마이크, 화면 캡처를 쓰는 동안 뒤쪽 버튼은 잠깁니다.
- **화면 유지** 연결된 태블릿에서 앱을 열어 두면 화면이 켜져 있습니다. 기본값은 밝기 유지입니다. PC를 잠그면 키 대신 공유 중인 성능 지표만 보입니다. PC의 **상태 표시**에서 공유를 끌 수 있습니다.

| 공통 도구를 연 모습 | PC를 잠갔을 때 |
|:---:|:---:|
| ![덱 위로 열린 음량과 캡처 패널](assets/readme-controls.png) | ![CPU와 GPU의 최근 60초 그래프, 메모리와 저장 공간](assets/readme-locked.png) |

<sub>어두운 화면은 Android 태블릿에서 체험 모드를 촬영했습니다. 밝은 화면은 브라우저 체험판입니다. 곡명, 장면, 기기 이름과 측정값은 예시입니다.</sub>

## 직접 빌드하기

사용 환경은 **Windows 10 버전 2004 이상(x64)**, [WebView2 런타임](https://developer.microsoft.com/microsoft-edge/webview2/#download), **Android 14 이상 태블릿**입니다. macOS 코드는 보관 중이며 현재 지원 범위에서 제외합니다.

1. Windows에 [PowerShell 7](https://github.com/PowerShell/PowerShell/releases), Node.js 24 이상과 npm, [.NET 10 SDK](https://dotnet.microsoft.com/download/dotnet/10.0), [JDK 21](https://adoptium.net/temurin/releases/?version=21)을 설치하세요.
2. [Android Studio](https://developer.android.com/studio)의 SDK Manager에서 **Android SDK Command-line Tools (latest)**를 설치하세요. `JAVA_HOME`은 JDK 폴더, `ANDROID_HOME`은 SDK 폴더로 설정하세요.
3. 새 PowerShell 7 창에서 저장소 루트로 이동해 실행하세요. 처음에는 SDK 패키지와 빌드 도구를 내려받습니다. Android 약관은 직접 확인하세요.

```powershell
.\scripts\setup-toolchain.ps1
.\scripts\signing.ps1
.\scripts\build.ps1
```

`dist`에 Windows 설치 파일, 태블릿 APK, `Demo.html`, `Notices.txt`, `SHA256.txt`가 생깁니다. Windows 파일에는 배포자 서명이 없습니다. Android 키는 처음 한 번 생성됩니다. **업데이트에는 같은 키가 필요합니다.** `$HOME\.deck\signing` 폴더를 따로 백업하고 공유하거나 커밋하지 마세요.

## 처음 연결하기

1. PC와 태블릿을 같은 네트워크에 연결하세요. PC는 유선으로 연결해도 됩니다.
2. PC에서 직접 만든 `*-Windows.exe`를 실행하고, 태블릿에는 `*-Tablet.apk`를 설치하세요. Windows에 로그인하면 탭나루가 자동으로 시작됩니다. 방화벽 안내가 뜨면 사용할 네트워크를 확인하세요.
3. PC에서 **태블릿 등록**을 누른 뒤 태블릿에서 **QR 코드 스캔**을 선택하세요. 카메라 없이 등록하려면 **가까운 컴퓨터 찾기**를 눌러 양쪽의 여섯 자리가 같은지 확인하세요.
4. PC에서 Chrome을 열고 태블릿에서 **새 탭**을 눌러 보세요.

다음부터는 저장된 PC에 다시 연결됩니다. 두 대를 등록했다면 상단에서 사용할 컴퓨터를 고릅니다. PC 창을 닫아도 연결은 유지됩니다. 입력을 잠시 멈추거나 앱을 종료하려면 작업 표시줄 알림 영역의 아이콘을 오른쪽 클릭하세요.

![Windows 앱에서 연결된 태블릿과 앱별 허용 상태를 확인하는 화면](assets/readme-computer.png)

### 태블릿에 보이는 정보

등록한 태블릿에는 앱 이름과 아이콘, 재생 중인 곡, 오디오 장치와 PC 상태가 표시될 수 있습니다. OBS를 연결하면 장면 이름과 미리보기도 보입니다. 기본 덱 예시의 코딩 도구 사용량은 **Orca를 실행 중일 때만** 읽는 선택 기능입니다. 탭나루를 쓰는 데 Orca 계정은 필요하지 않습니다.

PC의 **상태 표시**에서 공유할 정보를 확인하세요. 태블릿을 분실했다면 PC에서 **태블릿 → 등록 해제**를 눌러 연결을 끊으세요. 등록용 QR 코드와 확인 번호를 공개하지 마세요.

## 개발과 라이선스

[구조와 앱 추가 방법](spec/Engineering.md) · [테스트와 설명서 만들기](spec/Verification.md) · [화면 설계](ui/DESIGN.md)

탭나루 본체는 [MIT 라이선스](LICENSE)로 공개합니다. 저작권과 허가 문구를 포함하면 수정·재배포·상업적 이용이 가능합니다. 아래 구성요소에는 각 라이선스가 적용됩니다.

| 구성요소 | 라이선스 |
|---|---|
| [Blender 애드온](addons/blender)과 [해당 테스트](tests/blender) | [GPL-3.0-or-later](addons/blender/LICENSE) |
| [Pretendard](assets/fonts) | [SIL Open Font License 1.1](assets/fonts/LICENSE.txt) |
| [Gradle Wrapper](android/gradle/wrapper)와 실행 스크립트 | [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) |

[외부 구성요소 고지](scripts/notices.txt)와 빌드 시 생성되는 `dist/Notices.txt`에서 사용한 라이브러리와 라이선스를 확인할 수 있습니다.
