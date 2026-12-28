# Tapnaru 작업 지침

이 저장소는 Windows·macOS 호스트와 Android 태블릿 앱을 함께 관리한다. [README](README.md)의 설치 절차와 [구조와 확장](docs/Engineering.md)을 먼저 확인한다.

## 수정 전 확인

- 제품명, 버전, 설치 식별자는 [product.json](contract/product.json)에서 관리한다. 기존 기기의 등록과 업데이트에 쓰는 식별자를 유지한다.
- 앱별 키 배치는 [팩](contract/packs)과 [팩 목록](contract/packs.json)을 고친다. [앱별 키 배치](docs/Decks.md)와 [단축키 표](docs/Keys.md)는 생성 절차로 갱신한다.
- [화면](ui/src) 변경은 [설계 기준](ui/DESIGN.md)을 따른다. 실제 PC로 전달할 입력과 체험 모드의 동작을 분리한다. 잠금, 연결 상실, 대상 전환 중에는 이전 화면의 입력을 실행하지 않는다.
- 공용 메시지를 바꾸면 [규약](contract), [예제](contract/vectors), [태블릿](android/core), [Windows](windows/Deck.Core), [macOS](macos/Sources), [모의 호스트](android/host)의 처리와 테스트를 확인한다.
- 언어와 테마는 [표시 설정](contract/presentation.json)에서 등록하고 공통 문구는 [번역표](contract/ui-text.json)에 둔다. 앱 이름 등 외부 문자열은 번역 문구와 분리한다.

## 검증과 공개

- Windows의 PowerShell 7에서 저장소 루트를 기준으로 실행한다. 준비 방법과 선택 시험은 [검증 안내](docs/Verification.md)에 있다. 기본 검사는 `.\scripts\test.ps1`이다. 새 브라우저 회귀 시험은 [기능별 파일](ui/tools/cases)에 넣고 [실행기](ui/tools/regression.py)에 등록한다. 화면을 바꿨다면 `.\scripts\test.ps1 screens`도 실행한다. Swift나 공용 규약을 고쳤다면 Mac에서 빌드와 시험을 하고, 실행할 수 없는 환경이면 미검증으로 남긴다.
- 설치·제거, 실제 키 입력이나 사용자 앱 조작은 허가받은 시험 환경에서만 한다. 검증 결과에는 실제 기기, 가상 기기와 체험 모드를 구분하고 건너뛴 항목을 밝힌다.
- 소스와 필요한 자산만 커밋한다. 빌드 결과, 로컬 설정, 서명 자료, 등록 정보, 실제 계정 데이터와 개인 화면을 올리지 않는다. README용 캡처는 예시 데이터를 쓴다.
- 본체는 [MIT](LICENSE)를 따른다. [별도 라이선스](README.md#개발과-라이선스)가 있는 코드와 글꼴의 고지를 유지한다.
