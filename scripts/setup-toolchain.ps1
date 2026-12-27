#requires -Version 7
<#
  Tapnaru 빌드 도구를 작업 공간의 tools/apps 아래에 휴대용으로 준비한다.
  시스템 PATH, 레지스트리, 사용자 환경 변수는 바꾸지 않는다. 이미 있으면 건너뛴다.

  Android SDK 사용 약관(android-sdk-license)에 동의해야 패키지를 받을 수 있다.
  약관: https://developer.android.com/studio/terms

  -Tablet을 붙이면 scripts\test.ps1 tablet에 쓰는 가상 태블릿도 받는다. 풀면 5.3GB다.
#>
[CmdletBinding()]
param(
  [switch]$SkipAndroid,
  [switch]$Tablet,
  [string]$Sdk,                 # 기본값: tools/apps/android-sdk
  [string[]]$Packages = @('platform-tools', 'platforms/android-37.0', 'platforms/android-36', 'build-tools/37.0.0', 'build-tools/36.0.0')
)

if ($Tablet) { $Packages += 'emulator', 'system-images/android-36/google_apis_tablet/x86_64' }
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$apps = Join-Path $root 'tools\apps'
$cache = Join-Path $root 'tools\cache\downloads'
New-Item -ItemType Directory -Force $apps, $cache | Out-Null

$jdk = @{
  Dir  = Join-Path $apps 'jdk-21.0.13.1'
  Url  = 'https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_x64_windows_hotspot_21.0.13.1_2.zip'
  Algo = 'SHA256'
  Hash = 'bbebea1469996b276683c9299c227b294f85c847039c82633218186a4ad4fbf2'
}
# 저장소 메타데이터(repository2-3.xml)가 이 파일에는 SHA-1만 제공한다.
$cmdline = @{
  Url  = 'https://dl.google.com/android/repository/commandlinetools-win-17093898_latest.zip'
  Algo = 'SHA1'
  Hash = '967ec3b35648fec8bb5720e2745b04073767a1ce'
}
if (-not $Sdk) { $Sdk = Join-Path $apps 'android-sdk' }

function Get-Verified([string]$Url, [string]$Algo, [string]$Hash) {
  $file = Join-Path $cache (Split-Path ([Uri]::UnescapeDataString($Url)) -Leaf)
  if (-not (Test-Path $file) -or (Get-FileHash $file -Algorithm $Algo).Hash -ne $Hash) {
    & "$env:SystemRoot\System32\curl.exe" -fsSL --proto '=https' --proto-redir '=https' --retry 3 --connect-timeout 20 -o $file $Url
    if ($LASTEXITCODE) { throw "내려받기 실패: $Url" }
  }
  if ((Get-FileHash $file -Algorithm $Algo).Hash -ne $Hash) { throw "해시 불일치: $file" }
  $file
}

function Expand-Into([string]$Zip, [string]$Dest) {
  # 압축을 임시 폴더에 풀고 최상위 폴더 하나를 벗긴 뒤 한 번에 옮긴다.
  $tmp = Join-Path $apps ('.unpack-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
  New-Item -ItemType Directory $tmp | Out-Null
  try {
    & "$env:SystemRoot\System32\tar.exe" -xf $Zip -C $tmp
    if ($LASTEXITCODE) { throw "압축 해제 실패: $Zip" }
    $inner = Get-ChildItem $tmp
    if ($inner.Count -ne 1) { throw "예상하지 못한 압축 구조: $Zip" }
    New-Item -ItemType Directory -Force (Split-Path $Dest) | Out-Null
    Move-Item $inner[0].FullName $Dest
  } finally { Remove-Item $tmp -Recurse -Force -ErrorAction Ignore }
}

if (-not (Test-Path (Join-Path $jdk.Dir 'bin\java.exe'))) {
  Expand-Into (Get-Verified $jdk.Url $jdk.Algo $jdk.Hash) $jdk.Dir
}
"JDK      $($jdk.Dir)"

if (-not $SkipAndroid) {
  $env:JAVA_HOME = $jdk.Dir
  $tools = Join-Path $Sdk 'cmdline-tools\latest'
  $cli = Join-Path $tools 'bin\android.exe'
  if (-not (Test-Path $cli)) {
    Expand-Into (Get-Verified $cmdline.Url $cmdline.Algo $cmdline.Hash) $tools
  }
  $missing = @($Packages | Where-Object { -not (Test-Path (Join-Path $Sdk $_)) })
  if ($missing) {
    # 약관 동의는 sdkmanager가, 설치는 새 android CLI가 맡는다. 사용 통계는 보내지 않는다.
    (1..40 | ForEach-Object { 'y' }) | & (Join-Path $tools 'bin\sdkmanager.bat') --no-metrics "--sdk_root=$Sdk" --licenses *> $null
    foreach ($package in $missing) {
      & $cli --no-metrics "--sdk=$Sdk" sdk install $package *> $null
      if ($LASTEXITCODE -or -not (Test-Path (Join-Path $Sdk $package))) { throw "설치 실패: $package" }
    }
  }
  "Android  $Sdk"
  foreach ($package in $Packages) { "         $package" }
}
