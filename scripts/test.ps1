#requires -Version 7
<#
.SYNOPSIS
시험을 층별로 돌린다. 이름을 적으면 그 층만 돌린다.

.DESCRIPTION
이름 없이 부르면 아래 다섯 가지를 차례로 돌린다. 창은 뜨지 않는다.

    lint       빌드 도구와 시험용 Python 코드 검사
    contract   계약, 앱의 덱, 문서의 표, 세 언어가 함께 푸는 문제집
    ui         화면의 형식과 판단, 크롬에서 실제로 누르고 그리는 회귀 시험
    android    태블릿의 판단과 통신, 저장, 린트
    windows    Windows 프로그램의 판단과 통신, 저장

이름을 적어야만 도는 것

    mac        맥 프로그램의 판단과 통신. 이 PC에서는 Swift로, 맥에서는 bash macos/build.sh test로 돌린다

    screens    태블릿과 컴퓨터 창의 넘침, 겹침, 대비, 유리, 등록 과정과 터치 지연을 확인한다.
    storm      태블릿의 화면과 두뇌를 이어 놓고 화면 아무 데나, 또 목록만 여러 손으로 만진다. 그동안 앱과 제어 대상, 네트워크, 소리도 마음대로 바뀐다. 2분쯤
    pc         이 PC의 마이크, 음량, 창, 화면, 방화벽을 실제로 읽는다. 음량이나 창은 바꾸지 않는다
    install    dist의 설치 파일을 사용자 폴더에 정말로 설치하고, 새 판으로 바꾸고, 지운다. 보이지 않는 바탕 화면에서 10초쯤. 이미 설치돼 있으면 하지 않는다. build.ps1을 먼저 돌린다
    blender    보이지 않는 바탕 화면에서 실제 Blender를 켜 애드온을 시험한다
    tablet     창 없이 도는 가상 태블릿에 dist의 앱을 새로 넣고, 흉내 낸 컴퓨터 두 대에 이어 손가락으로 눌러 본다. 8분쯤. build.ps1을 먼저 돌린다
    hands      작은 시험용 창을 띄워 진짜 키를 넣는다. 1분쯤 손을 떼고 지켜본다. 키보드나 마우스를 만지면 그 자리에서 멈춘다

.EXAMPLE
.\scripts\test.ps1
.\scripts\test.ps1 android mac
#>
[CmdletBinding()]
param([Parameter(ValueFromRemainingArguments)][ValidateSet('lint', 'contract', 'ui', 'android', 'windows', 'mac', 'screens', 'storm', 'pc', 'install', 'blender', 'tablet', 'hands')][string[]] $Name)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')
if (-not $Name) { $Name = 'lint', 'contract', 'ui', 'android', 'windows' }

$count = { param($said) if (($said | Select-String '^ℹ pass (\d+)' | Select-Object -Last 1)) { "$(($said | Select-String '^ℹ pass (\d+)' | Select-Object -Last 1).Matches.Groups[1].Value)건" } }
$last = { param($said) ($said | Where-Object { $_.Trim() } | Select-Object -Last 1) }
$tests = 'windows\Deck.Tests\bin\Release\net10.0-windows10.0.19041.0\Deck.Tests.exe'

function Test-Lint { Wait-Step (Start-Step 'Python 정적 검사' '.' $python @('-m', 'ruff', 'check', '--no-cache', '.') $last) }

function Test-Contract { Wait-Step (Start-Step '계약과 덱' 'ui' $node @('--test', '../tests/*.test.ts') $count) }

function Test-Ui {
    $good = Wait-Step @(
        Start-Step '화면의 형식' 'ui' $node @('node_modules/typescript/bin/tsc', '--noEmit', '-p', '.')
        Start-Step '화면의 판단' 'ui' $node @('--test', 'test/*.test.ts') $count
        Start-Step '화면 묶기' 'ui' $node @('build.mjs')
    )
    if (-not $good) { return $false }
    $script:builtUi = $true
    Wait-Step (Start-Step '크롬에서 회귀 시험' 'ui' $python @('tools/regression.py') { param($said) $said | Select-String '^회귀 \d+묶음 통과' })
}

function Test-Android {
    # 결과 파일을 지우고 저장해 둔 것도 쓰지 않아야, 바뀐 것이 없어도 정말로 다시 돈다.
    Get-Item (Join-Path $project 'android\*\build\test-results') -ErrorAction Ignore | Remove-Item -Recurse -Force
    $tally = {
        $all = Get-ChildItem (Join-Path $project 'android\*\build\test-results') -Recurse -Filter *.xml -ErrorAction Ignore | ForEach-Object { ([xml](Get-Content $_ -Raw)).testsuite }
        "$(($all | Measure-Object tests -Sum).Sum)건, 실패 $(($all | Measure-Object failures -Sum).Sum + ($all | Measure-Object errors -Sum).Sum)건"
    }
    Wait-Step (Start-Step '태블릿의 판단, 통신, 린트' 'android' '.\gradlew.bat' @('--no-daemon', '--no-build-cache', '--console=plain', '-q', '--continue', ':core:test', ':host:test', ':app:testDebugUnitTest', ':app:lintDebug') $tally)
}

function Build-Windows { Wait-Step (Start-Step 'Windows 프로그램 만들기' 'windows' $dotnet @('build', 'Deck.slnx', '-c', 'Release', '-v', 'q', '--nologo', '--disable-build-servers')) -Quiet }
function Test-Windows([string] $What, [string] $Filter) {
    if (-not (Build-Windows)) { return $false }
    $tally = { param($said) ($said | Select-String '^\s*succeeded: (\d+)' | Select-Object -Last 1)?.Matches.Groups[1].Value + '건' }
    Wait-Step (Start-Step $What 'windows' (Join-Path $project $tests) @('--output', 'Detailed', '--progress', 'off', '--filter', $Filter) $tally)
}

function Test-Hands {
    if (-not (Build-Windows)) { return $false }
    Write-Host '  시험용 창 둘을 띄우고 거기에 진짜 키를 넣습니다. 1분쯤 키보드와 마우스에서 손을 떼 주세요. 만지면 바로 멈춥니다.'
    foreach ($n in 5..1) { Write-Host "  $n" -NoNewline; Start-Sleep 1 }
    Write-Host ''
    # 멈추거나 건너뛴 것은 통과가 아니다. 까닭과 잰 값을 함께 보여 준다.
    $script:skipped = 0
    $tally = {
        param($said)
        $script:skipped = [int]($said | Select-String '^\s*skipped: (\d+)' | Select-Object -Last 1)?.Matches.Groups[1].Value
        $said | Select-String '조합 \d|부탁에서|직전 앱으로 p50|잠겨 있다|쓰고 있' | Select-Object -Unique | ForEach-Object { Write-Host "        $($_.Line.Trim())" }
        ($said | Select-String '^\s*succeeded: (\d+)' | Select-Object -Last 1)?.Matches.Groups[1].Value + '건' + $(if ($script:skipped) { ", 건너뜀 $($script:skipped)건" })
    }
    $good = Wait-Step (Start-Step '진짜 키 넣기' 'windows' (Join-Path $project $tests) @('--output', 'Detailed', '--progress', 'off', '--show-stdout', 'all', '--filter', 'TestCategory=hands') $tally @{ DECK_HANDS = 'now' })
    $good -and -not $script:skipped
}

function Test-Screens {
    if (-not $script:builtUi -and -not (Wait-Step (Start-Step '화면 묶기' 'ui' $node @('build.mjs')))) { return $false }
    $marks = { param($said) "$(@($said | Select-String '^통과').Count)건" }
    $good = Wait-Step @(
        Start-Step '두 앱의 접근성' 'ui' $python @('test/accessibility.py') $last
        Start-Step '유리 그려 견주기' 'ui' $python @('tools/glass.py') $marks
        Start-Step '장면 그림 위 글자의 대비' 'ui' $python @('tools/contrast.py') $last
        Start-Step '컴퓨터 창의 대비' 'ui' $python @('tools/host_verify.py') $last
    )
    # 전체 검사는 ui의 회귀와 위의 컴퓨터 창 검사를 다시 실행한다. 여기서는 나머지만 한 번씩 돌린다.
    foreach ($part in 'deck', 'journey', 'touch') {
        $good = (Wait-Step (Start-Step "화면 검사 $part" 'ui' $python @('tools/verify.py', '--only', $part) {
            param($said) $said | Select-String '화면 검사|검수 .*초|^.*95%|^전체 팩' | ForEach-Object Line
        })) -and $good
    }
    $good
}

function Test-Storm {
    $good = (Wait-Step (Start-Step '시험용 화면 묶기' 'ui' $node @('build.mjs', '--dev')) -Quiet) -and
        (Wait-Step (Start-Step '흉내 낸 컴퓨터 만들기' 'android' '.\gradlew.bat' @('--no-daemon', '--console=plain', '-q', ':dev:installDist')) -Quiet)
    if (-not $good) { return $false }
    $tally = { param($said) $said | Select-String '^화면 소란' | ForEach-Object { Write-Host "        $($_.Line)" }; & $last $said }
    Wait-Step @(
        Start-Step '화면 소란' 'ui' $python @('tools/storm.py', '6', '60') $tally
        Start-Step '목록 소란' 'ui' $python @('tools/storm.py', '3', '60', '--lists') $tally
    )
}

function Test-Install {
    $tally = { param($said) ([string][int][regex]::Match(($said -join [Environment]::NewLine), '(\d+) passed').Groups[1].Value) + '건' }
    Wait-Step (Start-Step '설치, 새 판, 제거' '.' $python @('tests/blender/quiet.py', '--run', $python, '-m', 'pytest', '-p', 'no:cacheprovider', '-x', '-q', 'tests/install') $tally)
}

function Test-Blender {
    $exe = $env:BLENDER ?? (Get-Command blender.exe -CommandType Application -TotalCount 1 -ErrorAction Ignore)?.Source
    if (-not $exe -or -not (Test-Path -LiteralPath $exe -PathType Leaf)) {
        Write-Host '  BLENDER에 blender.exe 경로를 지정하거나 PATH에 추가하세요.' -ForegroundColor Red
        return $false
    }
    $place.BLENDER = (Resolve-Path -LiteralPath $exe).Path
    # 창은 보이지 않는 바탕 화면에 뜨고, 한 번에 하나씩 낮은 순위로 돈다.
    $good = Wait-Step (Start-Step '실제 Blender 안에서 애드온' '.' $python @('tests/blender/quiet.py', '-q') $last)
    if (-not (Build-Windows)) { return $false }
    $tally = { param($said) ($said | Select-String '^\s*succeeded: (\d+)' | Select-Object -Last 1)?.Matches.Groups[1].Value + '건' }
    (Wait-Step (Start-Step 'Windows 프로그램과 실제 Blender' '.' $python @('tests/blender/quiet.py', '--run', (Join-Path $project $tests), '--output', 'Detailed', '--progress', 'off', '--filter', 'TestCategory=blender') $tally)) -and $good
}

function Test-Tablet {
    if (-not $android -or -not (Test-Path (Join-Path $android 'emulator\emulator.exe')) -or -not (Test-Path (Join-Path $android 'system-images\android-36\google_apis_tablet\x86_64'))) {
        Write-Host '  가상 태블릿이 없습니다. scripts\setup-toolchain.ps1 -Tablet 으로 준비하세요.' -ForegroundColor Red
        return $false
    }
    if (-not (Wait-Step (Start-Step '흉내 낸 컴퓨터 만들기' 'android' '.\gradlew.bat' @('--no-daemon', '--console=plain', '-q', ':dev:installDist')) -Quiet)) { return $false }
    $tally = {
        param($said)
        $said | Select-String ' ms \(\d+번\)$|\d초\(' | ForEach-Object { Write-Host "        $($_.Line.Trim())" }
        ([string][int][regex]::Match(($said -join [Environment]::NewLine), '(\d+) passed').Groups[1].Value) + '건'
    }
    Wait-Step (Start-Step '가상 태블릿에서 앱' '.' $python @('-m', 'pytest', '-q', 'tests/tablet') $tally)
}

function Test-Mac {
    if (-not (Get-Command swift -ErrorAction Ignore)) {
        Write-Host '  건너뜀        맥 프로그램. 이 PC에 Swift가 없습니다. 맥에서 bash macos/build.sh test를 돌리세요.' -ForegroundColor Yellow
        return $true
    }
    # 프로세서를 모두 쓰므로 다른 것과 나란히 돌리지 않는다.
    $good = Wait-Step (Start-Step '맥 프로그램의 판단과 통신' '.' $python @('scripts/test_macos.py') $last)
    (Wait-Step (Start-Step '맥에서만 도는 부분의 형식' '.' $python @('scripts/test_macos.py', '--types') $last)) -and $good
}

$begun = [Diagnostics.Stopwatch]::StartNew(); $bad = @()
foreach ($one in $Name | Select-Object -Unique) {
    Write-Host $one
    $good = switch ($one) {
        'lint' { Test-Lint }
        'contract' { Test-Contract }
        'ui' { Test-Ui }
        'android' { Test-Android }
        'windows' { Test-Windows 'Windows 프로그램의 판단과 통신' 'TestCategory!=pc&TestCategory!=blender&TestCategory!=resolve&TestCategory!=obs&TestCategory!=hands' }
        'mac' { Test-Mac }
        'screens' { Test-Screens }
        'storm' { Test-Storm }
        'pc' { Test-Windows '이 PC에서 읽기' 'TestCategory=pc' }
        'install' { Test-Install }
        'hands' { Test-Hands }
        'blender' { Test-Blender }
        'tablet' { Test-Tablet }
    }
    if (-not $good) { $bad += $one }
}
Write-Host ''
if ($bad) { Write-Host "떨어진 층: $($bad -join ', ')" -ForegroundColor Red; exit 1 }
Remove-Item $logs -Recurse -Force -ErrorAction Ignore
Write-Host ('모두 통과했습니다. {0:0}초' -f $begun.Elapsed.TotalSeconds)
