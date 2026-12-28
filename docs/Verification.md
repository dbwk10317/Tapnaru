# 검증과 로컬 빌드

## 준비

Windows x64와 PowerShell 7을 사용한다. [빌드 도구](../README.md#직접-빌드하기)를 준비하고 저장소 루트에서 실행한다. 테스트에는 Python 3.12와 Chrome이 추가로 필요하다. 설치된 Chrome을 Playwright가 사용한다.

```powershell
npm ci --prefix ui
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
.\scripts\test.ps1
```

[기본 검사](../scripts/test.ps1)는 다음 순서로 실행된다. 이름을 넘기면 그 검사만 실행한다. `ui`를 건너뛰었다면 먼저 `npm --prefix ui run build`로 화면을 갱신한다.

| 이름 | 확인 범위 |
|---|---|
| `lint` | [Ruff](https://docs.astral.sh/ruff/linter/)로 빌드 스크립트와 Python 시험 코드의 잘못된 참조, 호출과 예외 처리 검사 |
| `contract` | 앱 팩, 메시지 규약, 동작, 단축키 표와 생성 문서 |
| `ui` | TypeScript, 화면 상태, Chrome에서 실제 버튼과 제스처 |
| `android` | 태블릿, 모의 PC, 연결 복구, 저장, Android Lint |
| `windows` | PC의 상태, 제어 권한, 저장, 통신, 오류 처리 |

앱 코드에는 TypeScript 엄격 검사, Android Lint와 각 플랫폼의 컴파일러를 사용한다. Chrome 회귀 시험은 [실행기](../ui/tools/regression.py)에서 [기능별 묶음](../ui/tools/cases)을 부른다. 한 묶음을 확인할 때는 화면을 빌드한 뒤 아래처럼 이름을 지정한다.

```powershell
$env:ONLY = 'app_dock,theme_choices'
try { python ui/tools/regression.py } finally { Remove-Item Env:ONLY }
```

## 변경에 따라 추가할 검사

| 명령 | 필요한 환경과 영향 |
|---|---|
| `.\scripts\test.ps1 screens` | 작은 창과 큰 글씨, 대비와 겹침, 접근성, 등록 절차, 터치 응답을 검사한다. 시간 측정 중에는 다른 빌드를 멈춘다. |
| `.\scripts\test.ps1 storm` | 무작위 입력과 모의 PC 상태 변화를 겹쳐 입력 대상, 초점과 목록 위치를 검사한다. |
| `.\scripts\test.ps1 pc` | 현재 PC의 창, 오디오 장치, 방화벽과 아이콘을 읽는다. |
| `.\scripts\test.ps1 blender` | Blender를 닫고 `BLENDER`를 실행 파일 경로로 지정하거나 PATH에 추가한다. 별도 데스크톱에서 임시 설정으로 실행한다. |
| `.\scripts\test.ps1 tablet` | 먼저 `.\scripts\setup-toolchain.ps1 -Tablet`과 앱 빌드를 마친다. 가상화 가능한 PC에서 전용 에뮬레이터를 열고 앱 데이터를 초기화한 뒤 모의 PC 두 대와 연결한다. |

가상 기기는 `emulator-5580`을 사용한다. `DECK_TABLET`로 전용 AVD 폴더를 바꿀 수 있다. 실제 설치·제거를 수행하는 `install`과 실제 키를 보내는 `hands`는 다른 작업이 없는 전용 환경에서만 실행한다. 어느 쪽도 기본 검사에 포함되지 않는다.

[접근성 시험](../ui/test/accessibility.py)은 [Playwright와 axe-core](https://playwright.dev/docs/accessibility-testing)로 네트워크 없이 예시 화면을 검사한다. 도구가 판단을 보류한 항목은 별도로 표시한다. 유리 위 글자는 실제 렌더링한 픽셀로 대비를 확인한다. 자동 검사로 화면 읽기 순서나 실제 터치 감각을 모두 검증할 수는 없다.

## 외부 라이브러리 점검

저장소 루트에서 실행한다. 앞의 두 명령은 공개 보안 권고를 조회한다. 마지막 명령은 Android 배포 빌드에 선택된 라이브러리와 버전을 출력한다.

```powershell
npm audit --prefix ui
dotnet package list --project windows/Deck.App/Deck.App.csproj --include-transitive --vulnerable
.\android\gradlew.bat -p android :app:dependencies --configuration releaseRuntimeClasspath
```

Android 목록은 [OSV](https://osv.dev/)에서 Maven 패키지 이름과 버전으로 확인한다. 표에 `A -> B`가 보이면 실제로 선택된 `B`를 쓴다. 간접 의존성의 최소 버전을 정할 때는 [앱의 제약 조건](../android/app/build.gradle.kts)과 [버전 목록](../android/gradle/libs.versions.toml)을 함께 고친다.

## Mac에서 시험하기

저장소 루트에서 실행한다. 앞의 두 명령은 웹 화면을 빌드한다. Windows에서 `.\scripts\build.ps1 -MacSource`로 만든 로컬 소스 ZIP에 화면이 이미 있으면 두 명령을 건너뛴다.

```sh
npm ci --prefix ui
npm --prefix ui run build
bash macos/build.sh test
bash macos/build.sh app
bash macos/Tests/NativeProbe/run.sh
```

[NativeProbe](../macos/Tests/NativeProbe)는 비영구 WebKit 창에 예시 데이터를 넣고 메시지 처리, 언어와 테마를 확인한다. Swift 도구의 중간 파일 구조가 다르면 실행이 제한될 수 있다. 설치된 앱에서 권한과 창 전환은 따로 시험한다.

## 빌드와 업데이트

- 기본 빌드는 [README의 명령](../README.md#직접-빌드하기)을 따른다. 기존 Android 서명 설정을 쓸 때는 `DECK_SIGNING`에 저장소 밖 `signing.properties`의 절대 경로를 지정한다. 지원 필드는 [Android 설정](../android/app/build.gradle.kts)에 있다.
- 오프라인 HTML과 PDF도 필요하면 Poppler의 `pdffonts`와 `pdftotext`를 PATH에 추가하고 `.\scripts\build.ps1 -Guide`를 실행한다. [생성기](guide/build.py)가 문서의 링크, 글자 대비와 인쇄 크기를 확인한다. 결과는 루트의 `Guide.html`, `Guide.pdf`와 `dist`의 ZIP이다.
- 설명서와 [README 이미지](images)를 다시 만들려면 화면 빌드 후 `python docs/guide/build.py --readme`를 실행한다. 여섯 그림 모두 체험 모드의 예시 데이터를 사용한다.
- `dist/SHA256.txt`의 해시를 대조한다. APK의 앱 ID와 서명자가 이전 설치본과 같고 버전이 올라갔는지 확인한다. 등록된 기기에서는 앱을 덮어 설치한 뒤 기존 배열과 연결이 유지되는지 확인한다.

## 실기 확인

| 상황 | 기대 결과 |
|---|---|
| 최초 등록 | QR과 숫자 비교로 각각 등록할 수 있다. 한 PC의 연결이 끊겨도 다른 PC로 명령을 보내지 않는다. |
| 프로그램 변경 | 설치·제거 후 앱 목록과 아이콘이 갱신된다. 전용 배열이 없는 앱도 편집할 수 있다. 체험을 마치면 새 상태를 받은 뒤 입력이 열린다. |
| 하단 독 | 등록한 실행 앱만 보인다. 창 전환을 확인하고, 이미 닫힌 앱은 실행하지 않는다. 편집과 잠금 중에는 숨긴다. |
| 표시 설정 | 언어, 테마와 독 설정은 재실행 후에도 유지된다. 컴퓨터는 제어 중에 테마를 따르고 연결이 끝나면 기존 설정으로 돌아간다. |
| 공통 도구 | 열고 닫는 동안 뒤쪽 키가 눌리지 않는다. 음량을 조정할 때 패널이 움직이지 않는다. |
| 잠금과 오디오 | 잠그면 보관함과 기록이 닫힌다. 미지원·측정값 0·공유 중단을 구별한다. 재생 대상이나 출력 장치가 바뀌면 이전 요청을 거절한다. |
| 화면과 트레이 | 연결된 앱을 열어 둔 동안에만 화면을 유지한다. PC 창을 닫아도 연결은 유지되고 트레이에서 종료하면 포트가 닫힌다. |
