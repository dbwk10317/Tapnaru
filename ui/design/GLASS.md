# 빛과 유리

키마다 반사를 겹치면 앱과 동작을 구별하기 어렵다. 키에는 낮은 채도의 바탕과 얇은 테를 쓰고, [공통 도구](../src/drawer.css)는 뒤의 내용이 비치는 한 장의 패널로 만든다. 시스템의 투명도 줄이기, 고대비 또는 강제 색상이 감지되면 배경 반사를 끄고 패널과 하단 독을 불투명하게 표시한다.

## 빛의 지도

[Blender 원본 스크립트](../glass/wall.py)는 세 장의 면을 휘고 좌상단의 창과 오른쪽 되비침을 법선에 비춘다. 직교 카메라에 화면 사방 8%를 더 담았다. [16비트 원본](../glass/light.png)에서 [변환기](../glass/pack.py)가 다섯 구역의 노출을 맞추고 기호와 글자 쪽의 초점을 풀어 준다. [실행용 지도](../src/glass/light.webp)는 빨강에 상위 8비트, 초록에 하위 8비트, 파랑에 0을 담은 무손실 WebP다. 색 관리나 손실 압축을 거치면 값이 달라진다.

키 격자를 바꾸면 해당 위치의 초점도 달라진다. [기준 격자](grid.json)를 수정한 뒤에는 변환기를 다시 실행한다. 검사할 때 실행용 지도의 모든 픽셀을 원본에서 다시 계산한 16비트 값과 비교하고, 체험판의 내장 파일도 확인한다.

## 여덟 가지 빛

[색 사다리](../src/glass/ramps.ts)에서 앱 색과 은빛을 같은 휘도로 맞춘 뒤 섞는다. [셰이더](../src/glass/shader.ts)는 왼쪽 위에서 들어오는 넓은 빛과 지도의 무늬를 함께 쓴다. [유리 수치](../src/glass/look.ts)로 누름, 길게 누르는 동안 차오르는 면, 가장자리 반사를 조절한다. 현재 켜진 기능은 밝은 채움으로 구별한다.

## 검수

- [색 검사](../test/glass-look.test.ts)는 두 테마의 256단계에서 색역과 휘도, 누를 때의 대비를 확인한다. [시작 화면 검사](../test/native.test.ts)는 Android가 첫 프레임 전에 칠하는 바탕색을 은빛 중간색과 비교한다.
- [화면 검사](../glass/check.py)는 어둡고 밝은 테마에서 앱 8종과 공통 도구, 입력 불가, 컴퓨터 이동, 배열 교체를 재현한다. 글자를 숨기고 각 글자 영역에서 대비가 가장 낮은 1%의 평균을 잰다. 기본 글자 7 대 1, 보조·상태 글자 4.5 대 1이 이 표본의 하한이다. 키 둘레의 60% 이상에서 바깥과의 명도 차이가 10 이상인지 확인한다.
- [움직임 검사](../glass/motion.py)는 짧게 누르기와 길게 누르기, 앱과 컴퓨터 변경, 설정 화면을 재현한다. 앱이 바뀌는 동안 여섯 시점에서 강조 키의 이름을 검사한다. 실제 태블릿에서는 손가락으로 여는 동작과 체험 화면의 종료 버튼을 따로 확인한다.

## 재현

PowerShell 7에서 `ui`를 작업 폴더로 쓴다. 기존 원본을 그대로 쓰면 Blender 단계는 건너뛴다. Blender 명령 맨 뒤에 `-- study`를 붙이면 비교용 세 구도만 작게 굽는다.

```powershell
$py = (Get-Command python).Source
$node = (Get-Command node).Source
$blender = (Get-Command blender).Source
& $blender -b --factory-startup --python-exit-code 1 -P (Resolve-Path glass/wall.py).Path
& $py -X utf8 glass/pack.py
& $node --test test/glass-look.test.ts
& $node build.mjs
& $py -X utf8 glass/check.py --shots
& $node tools/mock.mjs | & $py -X utf8 glass/motion.py
```
