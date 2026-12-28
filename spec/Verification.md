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
| `contract` | 앱 팩, 메시지 규약, 동작, 단축키 표와 생성 문서 |
| `ui` | TypeScript, 화면 상태, Chrome에서 실제 버튼과 제스처 |
| `android` | 태블릿, 모의 PC, 연결 복구, 저장, Android Lint |
| `windows` | PC의 상태, 제어 권한, 저장, 통신, 오류 처리 |

## 변경에 따라 추가할 검사

| 명령 | 필요한 환경과 영향 |
|---|---|
| `.\scripts\test.ps1 screens` | 작은 창과 큰 글씨, 대비와 겹침, 등록 절차, 터치 응답을 검사한다. 시간 측정 중에는 다른 빌드를 멈춘다. |
| `.\scripts\test.ps1 storm` | 무작위 입력과 모의 PC 상태 변화를 겹쳐 입력 대상, 초점과 목록 위치를 검사한다. |
| `.\scripts\test.ps1 pc` | 현재 PC의 창, 오디오 장치, 방화벽과 아이콘을 읽는다. |
| `.\scripts\test.ps1 blender` | Blender를 닫고 `BLENDER`를 실행 파일 경로로 지정하거나 PATH에 추가한다. 별도 데스크톱에서 임시 설정으로 실행한다. |
| `.\scripts\test.ps1 tablet` | 먼저 `.\scripts\setup-toolchain.ps1 -Tablet`과 앱 빌드를 마친다. 가상화 가능한 PC에서 전용 에뮬레이터를 열고 앱 데이터를 초기화한 뒤 모의 PC 두 대와 연결한다. |

가상 기기는 `emulator-5580`을 사용한다. `DECK_TABLET`로 전용 AVD 폴더를 바꿀 수 있다. 실제 설치·제거를 수행하는 `install`과 실제 키를 보내는 `hands`는 다른 작업이 없는 전용 환경에서만 실행한다. 어느 쪽도 기본 검사에 포함되지 않는다.

## 빌드와 업데이트

- 기본 빌드는 [README의 명령](../README.md#직접-빌드하기)을 따른다. 기존 Android 서명 설정을 쓸 때는 `DECK_SIGNING`에 저장소 밖 `signing.properties`의 절대 경로를 지정한다. 지원 필드는 [Android 설정](../android/app/build.gradle.kts)에 있다.
- 오프라인 HTML과 PDF도 필요하면 Poppler의 `pdffonts`와 `pdftotext`를 PATH에 추가하고 `.\scripts\build.ps1 -Guide`를 실행한다. [생성기](../guide/build.py)가 문서의 링크, 글자 대비와 인쇄 크기를 확인한다. 결과는 루트의 `Guide.html`, `Guide.pdf`와 `dist`의 ZIP이다.
- 설명서와 README의 밝은 테마 예시를 다시 만들려면 화면을 빌드한 뒤 `python guide/build.py --readme`를 실행한다. 어두운 예시는 실제 태블릿의 체험 화면을 사용한다.
- `dist/SHA256.txt`의 해시를 대조한다. APK의 앱 ID와 서명자가 이전 설치본과 같고 버전이 올라갔는지 확인한다. 등록된 기기에서는 앱을 덮어 설치한 뒤 기존 배열과 연결이 유지되는지 확인한다.

## 실기 확인

| 상황 | 기대 결과 |
|---|---|
| 최초 등록 | QR과 숫자 비교로 각각 등록할 수 있다. 한 PC의 연결이 끊겨도 다른 PC로 명령을 보내지 않는다. |
| 프로그램 변경 | 설치·제거 후 앱 목록과 아이콘이 갱신된다. 전용 배열이 없는 앱도 편집할 수 있다. 체험을 마치면 새 상태를 받은 뒤 입력이 열린다. |
| 공통 도구 | 열고 닫는 동안 뒤쪽 키가 눌리지 않는다. 음량을 조정할 때 패널이 움직이지 않는다. |
| 잠금과 오디오 | 잠그면 보관함과 기록이 닫힌다. 미지원·측정값 0·공유 중단을 구별한다. 재생 대상이나 출력 장치가 바뀌면 이전 요청을 거절한다. |
| 화면과 트레이 | 연결된 앱을 열어 둔 동안에만 화면을 유지한다. PC 창을 닫아도 연결은 유지되고 트레이에서 종료하면 포트가 닫힌다. |
