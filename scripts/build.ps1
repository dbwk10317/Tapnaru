#requires -Version 7
<#
.SYNOPSIS
Windows 설치 파일과 Android APK를 로컬 dist 폴더에 만든다.

.DESCRIPTION
화면을 묶고, 태블릿 앱과 Windows 프로그램을 나란히 만들고, -MacSource를 지정한 경우에만 맥 소스를 보관한다.
임시 폴더에서 다 만들고 하나하나 확인한 뒤에 옮긴다. 하나라도 틀리면 dist는 그대로다.

    Tapnaru-버전-Windows.exe     두 번 누르면 설치한다
    Tapnaru-버전-Tablet.apk      Android 태블릿에 설치한다
    Tapnaru-버전.zip             -Guide 사용 시 두 설치 파일, 체험판과 설명서를 묶은 파일
    Tapnaru-버전-Mac.zip         -MacSource 선택 시 제공하는 소스 보관본
    Demo.html                 설치하지 않고 브라우저에서 눌러 보는 화면
    Notices.txt, SHA256.txt   들어 있는 다른 사람의 작업, 파일의 해시

이름과 판은 contract/product.json에서 온다. 태블릿 앱의 서명 키는 scripts/signing.ps1로 한 번 만들어 둔다.
#>
[CmdletBinding()]
param([switch] $Guide, [switch] $MacSource)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

$product = Get-Content (Join-Path $project 'contract\product.json') -Raw | ConvertFrom-Json
$name = "$($product.name)-$($product.version)"
$stage = Join-Path $logs 'stage'; $null = New-Item -ItemType Directory -Force $stage
$dist = Join-Path $project 'dist'
function Stop-Build([string] $Why) { Write-Host "`n$Why`ndist는 바꾸지 않았습니다." -ForegroundColor Red; exit 1 }

$begun = [Diagnostics.Stopwatch]::StartNew()
if (-not $node -or -not $dotnet) { Stop-Build 'Node.js와 .NET 10 SDK를 설치하고 PATH를 확인하세요.' }
if (-not $java -or -not (Test-Path -LiteralPath (Join-Path $java 'bin\javac.exe'))) {
    Stop-Build 'JAVA_HOME을 JDK 21 폴더로 설정하세요.'
}
$kit = Join-Path $android 'build-tools\37.0.0'
foreach ($tool in 'aapt2.exe', 'lib\apksigner.jar') {
    if (-not (Test-Path -LiteralPath (Join-Path $kit $tool))) {
        Stop-Build 'ANDROID_HOME을 확인하고 .\scripts\setup-toolchain.ps1을 실행하세요.'
    }
}
$signing = $env:DECK_SIGNING ?? (Join-Path $HOME '.deck\signing\signing.properties')
if (-not [IO.Path]::IsPathFullyQualified($signing) -or -not (Test-Path -LiteralPath $signing -PathType Leaf)) {
    Stop-Build 'Android 서명 설정을 찾을 수 없습니다. .\scripts\signing.ps1을 먼저 실행하세요.'
}
if ($Guide -and (-not $python -or -not (Get-Command pdftotext.exe -ErrorAction Ignore) -or -not (Get-Command pdffonts.exe -ErrorAction Ignore))) {
    Stop-Build '설명서를 만들려면 Python과 Poppler가 필요합니다. docs/Verification.md를 확인하세요.'
}
if (-not (Test-Path (Join-Path $project 'ui\node_modules'))) {
    $npm = Join-Path (Split-Path $node) 'npm.cmd'
    if (-not (Wait-Step (Start-Step '화면의 도구 받기' 'ui' $npm @('ci', '--no-audit', '--no-fund')))) { Stop-Build '화면을 만들 도구를 받지 못했습니다.' }
}
if (-not (Wait-Step (Start-Step '화면' 'ui' $node @('build.mjs')))) { Stop-Build '화면을 묶지 못했습니다.' }

# 태블릿과 Windows는 서로 기대지 않는다.
$apk = Join-Path $project 'android\app\build\outputs\apk\release\app-release.apk'; Remove-Item $apk -ErrorAction Ignore
$good = Wait-Step @(
    Start-Step '태블릿 앱' 'android' '.\gradlew.bat' @('--no-daemon', '--console=plain', '-q', ':app:assembleRelease')
    Start-Step 'Windows 프로그램' 'windows' $dotnet @('publish', 'Deck.App/Deck.App.csproj', '-c', 'Release', '-r', 'win-x64', '-o', "$stage\windows", '-v', 'q', '--nologo', '--disable-build-servers')
)
if (-not $good) { Stop-Build '만들지 못한 것이 있습니다.' }

# ── 태블릿 앱: 서명한 사람, 이름, 판을 파일에서 다시 읽는다.
if (-not (Test-Path $apk)) { Stop-Build '태블릿 앱에 서명하지 못했습니다. scripts\signing.ps1을 먼저 실행하세요.' }
$badge = & (Join-Path $kit 'aapt2.exe') dump badging $apk | Out-String
if ($badge -notmatch "package: name='$([regex]::Escape($product.id.android))' versionCode='\d+' versionName='$([regex]::Escape($product.version))'" -or $badge -match 'application-debuggable') { Stop-Build '태블릿 앱의 이름이나 판이 맞지 않습니다.' }
$print = & (Join-Path $java 'bin\java.exe') -jar (Join-Path $kit 'lib\apksigner.jar') verify --print-certs $apk | Out-String
if ($LASTEXITCODE -or $print -notmatch 'certificate SHA-256 digest: (\w+)') { Stop-Build '태블릿 앱의 서명을 확인하지 못했습니다.' }
$signer = $Matches[1]
Copy-Item $apk (Join-Path $stage "$name-Tablet.apk")

# ── Windows 프로그램: 다른 파일 없이 혼자 도는 한 파일이어야 한다.
$made = @(Get-ChildItem "$stage\windows" -Recurse -File)
if ($made.Count -ne 1) { Stop-Build 'Windows 프로그램이 단일 파일이 아닙니다.' }
$info = $made[0].VersionInfo
if ($info.ProductName -cne $product.name -or $info.FileDescription -cne $product.name -or ($info.ProductVersion -split '\+')[0] -cne $product.version) {
    Stop-Build 'Windows 파일의 제품명, 설명 또는 버전이 제품 설정과 다릅니다.'
}
Move-Item $made[0].FullName (Join-Path $stage "$name-Windows.exe"); Remove-Item "$stage\windows" -Recurse

# 이번에 패키징한 .NET 런타임의 고지를 사용한다. 다른 버전의 캐시는 무시한다.
$app = Join-Path $project 'windows\Deck.App'
$props = ([xml](Get-Content -LiteralPath "$app\Deck.App.csproj" -Raw)).SelectSingleNode('/Project/PropertyGroup[TargetFramework and AssemblyName]')
$deps = Get-Content -LiteralPath "$app\bin\Release\$($props.TargetFramework)\win-x64\$($props.AssemblyName).deps.json" -Raw | ConvertFrom-Json -AsHashtable
$runtime = $deps.libraries.Keys | Where-Object { $_ -like 'runtimepack.Microsoft.NETCore.App.Runtime.win-x64/*' }
if (-not $runtime) { Stop-Build '.NET 런타임 버전을 찾지 못했습니다.' }
$version = $runtime.Split('/')[-1]
$packages = (Get-Content -LiteralPath "$app\obj\project.assets.json" -Raw | ConvertFrom-Json -AsHashtable).packageFolders.Keys
$dotnetNotice = $packages | ForEach-Object {
    Join-Path $_ "microsoft.netcore.app.runtime.win-x64\$version\THIRD-PARTY-NOTICES.TXT"
} | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $dotnetNotice) { Stop-Build ".NET $version 라이선스 고지를 찾지 못했습니다." }
$rule = '=' * 78
$notice = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'notices.txt')).TrimEnd()
foreach ($one in @('Tapnaru', (Join-Path $project 'LICENSE')), @('[1] Pretendard', (Join-Path $project 'assets\fonts\LICENSE.txt')), @("[6] .NET Runtime $version third-party notices", $dotnetNotice)) {
    $notice += "`n`n`n$rule`n$($one[0])`n$rule`n`n" + [IO.File]::ReadAllText($one[1]).Trim()
}
[IO.File]::WriteAllText((Join-Path $stage 'Notices.txt'), $notice.Replace("`r`n", "`n") + "`n")

# ── 맥 묶음: 만들고 시험하는 데 필요한 것만 담는다.
if ($MacSource) {
$mac = Join-Path $stage "$name-Mac"
foreach ($part in 'macos\Package.swift', 'macos\build.sh', 'macos\Resources', 'macos\Sources', 'macos\Tests\Trial', 'macos\Tests\NativeProbe', 'contract', 'addons', 'ui\dist\host') {
    $to = Join-Path $mac $part; $null = New-Item -ItemType Directory -Force (Split-Path $to); Copy-Item (Join-Path $project $part) $to -Recurse
}
Get-ChildItem $mac -Recurse -Force -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
Copy-Item (Join-Path $stage 'Notices.txt') $mac
[IO.File]::WriteAllText((Join-Path $mac '설치하기.txt'), @"
$($product.name) $($product.version) — 맥에 설치하기

1. 터미널을 연다. (Spotlight에서 '터미널'을 찾는다)
2. bash 를 치고 한 칸 띄운 뒤, 이 폴더의 macos 안에 있는 build.sh를 터미널 창으로 끌어다 놓고 return을 누른다.
3. 처음에는 Apple의 명령줄 도구를 설치하라는 창이 열릴 수 있다. 설치한 뒤 같은 명령을 한 번 더 실행한다.
4. 메뉴 막대에 아이콘이 나타나면 창의 안내대로 권한을 허용한다.

지우기: bash …/macos/build.sh uninstall
이 소스는 별도 검증용이며 Windows용 배포본에는 들어가지 않는다.
"@.Replace("`r`n", "`n"))
if (Get-ChildItem $mac -Recurse -Include *.sh, *.swift | Where-Object { [IO.File]::ReadAllText($_.FullName).Contains("`r") }) { Stop-Build '맥의 셸이 읽지 못하는 줄바꿈이 있습니다.' }
[IO.Compression.ZipFile]::CreateFromDirectory($mac, (Join-Path $stage "$name-Mac.zip"), 'Optimal', $true, [Text.Encoding]::UTF8); Remove-Item $mac -Recurse
}
Copy-Item (Join-Path $project 'ui\dist\demo\Tablet.html') (Join-Path $stage 'Demo.html')
if ($Guide -and -not (Wait-Step (Start-Step '설명서와 그림' '.' $python @('docs/guide/build.py')))) { Stop-Build '설명서를 만들지 못했습니다.' }

# 배포 폴더와 압축 파일은 각각 그 안의 파일만 상대 경로로 기록한다.
function Write-TapnaruHashes([string] $Root) {
    $rows = Get-ChildItem -LiteralPath $Root -File -Recurse | Sort-Object FullName | ForEach-Object {
        $rel = [IO.Path]::GetRelativePath($Root, $_.FullName).Replace('\', '/')
        "$((Get-FileHash -LiteralPath $_.FullName).Hash.ToLowerInvariant())  $rel"
    }
    [IO.File]::WriteAllText((Join-Path $Root 'SHA256.txt'), ($rows -join "`n") + "`n")
}

if ($Guide) {
    $kitRoot = Join-Path $logs $name
    $null = New-Item -ItemType Directory -Path "$kitRoot\docs", "$kitRoot\addons\blender" -Force
    foreach ($file in "$name-Windows.exe", "$name-Tablet.apk", 'Demo.html', 'Notices.txt') {
        Copy-Item -LiteralPath (Join-Path $stage $file) -Destination $kitRoot
    }
    Copy-Item -LiteralPath "$project\Guide.html", "$project\Guide.pdf" -Destination $kitRoot
    Copy-Item -LiteralPath "$project\docs\Keys.md" -Destination "$kitRoot\docs"
    $decks = [IO.File]::ReadAllText("$project\docs\Decks.md").Replace('[앱 팩](../contract/packs)', '앱 팩')
    [IO.File]::WriteAllText("$kitRoot\docs\Decks.md", $decks)
    Copy-Item -LiteralPath "$project\addons\blender\LICENSE", "$project\addons\blender\blender_manifest.toml" -Destination "$kitRoot\addons\blender"
    Copy-Item -Path "$project\addons\blender\*.py" -Destination "$kitRoot\addons\blender"
    Write-TapnaruHashes $kitRoot
    [IO.Compression.ZipFile]::CreateFromDirectory($kitRoot, "$stage\$name.zip", 'Optimal', $true, [Text.Encoding]::UTF8)
}

# 새 해시 목록을 만들 때는 이전 목록이나 목록 자체를 포함하지 않는다.
$files = Get-ChildItem $stage -File
Write-TapnaruHashes $stage
$null = New-Item -ItemType Directory -Force $dist
# 새 판을 먼저 옮긴다. 이전 해시 목록에 없거나 내용이 달라진 파일은 보존한다.
$previous = Join-Path $dist 'SHA256.txt'
$old = if (Test-Path -LiteralPath $previous) { Get-Content -LiteralPath $previous }
$files | Move-Item -Destination $dist -Force
Move-Item -LiteralPath (Join-Path $stage 'SHA256.txt') -Destination $dist -Force
foreach ($line in $old) {
    if ($line -notmatch "^([a-f0-9]{64})  ((?:Deck|$([regex]::Escape($product.name)))-\d+\.\d+\.\d+(?:-Windows\.exe|-Tablet\.apk|(?:-Mac)?\.zip))$") { continue }
    $hash, $leaf = $Matches[1], $Matches[2]
    $path = Join-Path $dist $leaf
    if ($leaf -notin $files.Name -and (Test-Path -LiteralPath $path -PathType Leaf) -and (Get-FileHash -LiteralPath $path).Hash -eq $hash) { Remove-Item -LiteralPath $path }
}
Remove-Item $logs -Recurse -Force

Write-Host ''
Get-ChildItem $dist -File | ForEach-Object { Write-Host ('  {0,7:0.0} MB  {1}' -f ($_.Length / 1MB), $_.Name) }
Write-Host ("`ndist에 넣었습니다. {0:0}초`n태블릿 앱의 서명 $($signer.Substring(0, 16))…" -f $begun.Elapsed.TotalSeconds)
