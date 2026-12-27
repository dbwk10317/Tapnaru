# build.ps1과 test.ps1이 함께 쓴다. 도구가 있는 자리를 찾고, 명령을 나란히 돌리고, 떨어진 것의 기록만 보여 준다.
# 작업 공간의 tools에 풀어 둔 도구를 먼저 쓰고 없으면 이 컴퓨터에 설치된 것을 쓴다. 환경 변수는 여기서 부르는 명령에만 주고 이 창의 것은 바꾸지 않는다.

$project = Split-Path $PSScriptRoot
$tools = Join-Path (Split-Path $project) 'tools'
$logs = Join-Path ([IO.Path]::GetTempPath()) "deck-$PID-$([guid]::NewGuid().ToString('N'))"

function Get-Newest([string] $Pattern) {
    # 숫자의 자릿수를 맞춰 글자로 견주면 9보다 10이 뒤에 온다.
    Get-Item (Join-Path $tools $Pattern) -ErrorAction Ignore | Sort-Object { [regex]::Replace($_.FullName, '\d+', { $args[0].Value.PadLeft(8, '0') }) } | Select-Object -Last 1 -ExpandProperty FullName
}

$node = (Get-Newest 'apps\node-*\*\node.exe') ?? (Get-Command node -ErrorAction Ignore)?.Source
$java = (Get-Newest 'apps\jdk-21*') ?? $env:JAVA_HOME
$android = (Get-Newest 'apps\android-sdk') ?? $env:ANDROID_HOME
$python = (Get-Newest 'python\.venv\Scripts\python.exe') ?? (Get-Command python -ErrorAction Ignore)?.Source
$dotnet = (Get-Command dotnet -ErrorAction Ignore)?.Source

$place = @{
    DOTNET_CLI_TELEMETRY_OPTOUT = '1'; DOTNET_NOLOGO = '1'; DOTNET_GENERATE_ASPNET_CERTIFICATE = 'false'; DOTNET_CLI_UI_LANGUAGE = 'en'
    TESTINGPLATFORM_TELEMETRY_OPTOUT = '1'; TESTINGPLATFORM_NOBANNER = '1'; PYTHONUTF8 = '1'
}
if ($java) { $place.JAVA_HOME = $java }
if ($android) { $place.ANDROID_HOME = $android }
if ($node) { $place.PATH = "$(Split-Path $node);$env:PATH" }
if (Test-Path (Join-Path $tools 'cache')) {
    # 내려받은 부품은 작업 공간의 tools\cache에 모은다.
    foreach ($one in @{ GRADLE_USER_HOME = 'gradle'; NUGET_PACKAGES = 'nuget'; npm_config_cache = 'npm'; ANDROID_USER_HOME = 'android' }.GetEnumerator()) { $place[$one.Key] = Join-Path $tools "cache\$($one.Value)" }
}

# 명령 하나를 뒤에서 시작한다. 말은 파일로 받는다. Gradle과 .NET은 뒤에 남는 프로그램을 띄우기도 해서, 말을 관으로 받으면 그것이 끝날 때까지 기다리게 된다.
function Start-Step([string] $Name, [string] $Folder, [string] $Exe, [string[]] $With, [scriptblock] $Tell, [hashtable] $More = @{}) {
    if (-not $Exe) { throw "${Name}에 쓰는 도구가 없습니다. scripts\setup-toolchain.ps1과 README를 보세요." }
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
