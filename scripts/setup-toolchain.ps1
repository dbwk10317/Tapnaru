#requires -Version 7
# Android Studio에서 설치한 Command-line Tools로 필요한 SDK 패키지만 추가한다.
[CmdletBinding()]
param([switch] $Tablet)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

if (-not $java -or -not (Test-Path -LiteralPath (Join-Path $java 'bin\javac.exe'))) {
    throw 'JAVA_HOME을 JDK 21 폴더로 설정하세요.'
}
$bin = Join-Path $android 'cmdline-tools\latest\bin'
$cli = Join-Path $bin 'android.exe'
$manager = Join-Path $bin 'sdkmanager.bat'
if (-not (Test-Path -LiteralPath $cli) -or -not (Test-Path -LiteralPath $manager)) {
    throw "Android Studio의 SDK Manager에서 Android SDK Command-line Tools (latest)를 설치하고 ANDROID_HOME을 확인하세요. 검색한 폴더는 $bin 입니다."
}

$packages = @('platform-tools', 'platforms/android-37.0', 'platforms/android-36', 'build-tools/37.0.0', 'build-tools/36.0.0')
if ($Tablet) { $packages += 'emulator', 'system-images/android-36/google_apis_tablet/x86_64' }
$missing = @($packages | Where-Object { -not (Test-Path -LiteralPath (Join-Path $android "$_/package.xml")) })
if ($missing) {
    # 약관은 사용자가 직접 읽고 선택한다.
    & $manager --no-metrics "--sdk_root=$android" --licenses
    if ($LASTEXITCODE) { throw 'Android SDK 약관을 확인할 수 없습니다.' }
    foreach ($package in $missing) {
        & $cli --no-metrics "--sdk=$android" sdk install $package
        if ($LASTEXITCODE -or -not (Test-Path -LiteralPath (Join-Path $android "$package/package.xml"))) {
            throw "Android SDK 패키지를 설치하지 못했습니다. $package"
        }
    }
}
Write-Host "Android SDK 준비 완료 ($android)"
