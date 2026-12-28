# 빌드와 시험은 설치된 명령과 명시한 SDK를 쓴다. 환경은 자식 프로세스에만 전달한다.
$project = Split-Path $PSScriptRoot
$logs = Join-Path ([IO.Path]::GetTempPath()) "deck-$PID-$([guid]::NewGuid().ToString('N'))"

$node = (Get-Command node.exe -CommandType Application -TotalCount 1 -ErrorAction Ignore)?.Source
$dotnet = (Get-Command dotnet.exe -CommandType Application -TotalCount 1 -ErrorAction Ignore)?.Source
$java = $env:JAVA_HOME
$android = $env:ANDROID_HOME ?? $env:ANDROID_SDK_ROOT ?? (Join-Path $env:LOCALAPPDATA 'Android\Sdk')
$python = $env:PLAYWRIGHT_PYTHON ?? (Get-Command python.exe -CommandType Application -TotalCount 1 -ErrorAction Ignore)?.Source

$place = @{
    DOTNET_CLI_TELEMETRY_OPTOUT = '1'; DOTNET_NOLOGO = '1'; DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'; DOTNET_CLI_UI_LANGUAGE = 'en'
    TESTINGPLATFORM_TELEMETRY_OPTOUT = '1'; TESTINGPLATFORM_NOBANNER = '1'; PYTHONUTF8 = '1'
}
if ($java) { $place.JAVA_HOME = $java }
if ($android) { $place.ANDROID_HOME = $android }
if ($python) { $place.PLAYWRIGHT_PYTHON = $python }

# 명령 하나를 뒤에서 시작한다. 말은 파일로 받는다. Gradle과 .NET은 뒤에 남는 프로그램을 띄우기도 해서, 말을 관으로 받으면 그것이 끝날 때까지 기다리게 된다.
function Start-Step([string] $Name, [string] $Folder, [string] $Exe, [string[]] $With, [scriptblock] $Tell, [hashtable] $More = @{}) {
    if (-not $Exe) { throw "${Name}에 쓰는 도구가 없습니다. README.md의 준비 단계를 확인하세요." }
    $null = New-Item -ItemType Directory -Force $logs
    $log = Join-Path $logs ($Name + '.log')
    $line = (@($Exe) + $With | ForEach-Object { '"' + $_ + '"' }) -join ' '
    # .NET 프로그램은 콘솔의 부호로 적는다. 새로 여는 숨은 콘솔을 UTF-8로 바꿔 두어야 한글로 된 시험 이름이 깨지지 않는다.
    $info = [Diagnostics.ProcessStartInfo]::new("$env:SystemRoot\System32\cmd.exe", "/d /s /c `"chcp 65001 >nul & $line > `"$log`" 2>&1`"")
    $info.WorkingDirectory = Join-Path $project $Folder; $info.UseShellExecute = $false; $info.CreateNoWindow = $true
    foreach ($one in ($place + $More).GetEnumerator()) { $info.Environment[$one.Key] = $one.Value }
    [pscustomobject]@{ Name = $Name; Process = [Diagnostics.Process]::Start($info); Log = $log; Tell = $Tell; Clock = [Diagnostics.Stopwatch]::StartNew() }
}

# 시작한 것이 모두 끝날 때까지 기다린다. 떨어진 것이 있으면 기록의 끝을 보여 주고 $false를 돌려준다.
function Wait-Step([object[]] $Steps, [switch] $Quiet) {
    $good = $true; $left = [Collections.Generic.List[object]]::new($Steps)
    while ($left.Count) {
        $done = $left | Where-Object { $_.Process.HasExited } | Select-Object -First 1
        if (-not $done) { Start-Sleep -Milliseconds 100; continue }
        $null = $left.Remove($done); $said = @(Get-Content $done.Log -Encoding utf8 -ErrorAction Ignore)
        $word = if ($done.Tell) { & $done.Tell $said } else { '' }
        $time = '{0,4:0}초' -f $done.Clock.Elapsed.TotalSeconds
        if ($done.Process.ExitCode -eq 0) { if (-not $Quiet) { Write-Host "  통과  $time  $($done.Name)  $word" }; continue }
        $good = $false
        Write-Host "  실패  $time  $($done.Name)  $word" -ForegroundColor Red
        $said | Where-Object { $_.Trim() } | Select-Object -Last 40 | ForEach-Object { Write-Host "        $_" }
        Write-Host "        전체 기록: $($done.Log)"
    }
    $good
}
