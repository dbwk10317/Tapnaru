#requires -Version 7
<#
.SYNOPSIS
태블릿 앱에 서명할 키를 만든다. 이미 있으면 아무것도 하지 않는다.

.DESCRIPTION
안드로이드는 같은 키로 서명한 앱만 덮어서 갱신한다. 키를 잃으면 앱을 지우고 다시 설치해야 하고, 등록과 배열도 함께 사라진다.
그래서 키와 비밀번호는 프로젝트 밖 사용자 폴더(~/.deck/signing)에 두고 이 사용자만 읽을 수 있게 한다. 폴더째 안전한 곳에 한 벌 더 보관한다.
비밀번호는 화면에 적지 않는다. 다른 곳에 있는 키를 쓰려면 DECK_SIGNING에 signing.properties의 경로를 적는다.
#>
param([string] $Java = $env:JAVA_HOME)
$ErrorActionPreference = 'Stop'

if ($env:DECK_SIGNING) {
    if (-not [IO.Path]::IsPathFullyQualified($env:DECK_SIGNING) -or -not (Test-Path -LiteralPath $env:DECK_SIGNING -PathType Leaf)) {
        throw 'DECK_SIGNING에 기존 signing.properties의 절대 경로를 지정하거나 변수를 해제하세요.'
    }
    Write-Host 'DECK_SIGNING에서 지정한 서명 설정을 사용합니다.'
    exit 0
}

$place = Join-Path $HOME '.deck\signing'
$store = Join-Path $place 'deck-release.p12'
$note = Join-Path $place 'signing.properties'
if ((Test-Path $store) -and (Test-Path $note)) { Write-Host "이미 있습니다: $place"; exit 0 }
if ((Test-Path $store) -or (Test-Path $note)) { throw "키와 설명 가운데 하나만 있습니다. 덮어쓰지 않습니다: $place" }

if (-not $Java -or -not (Test-Path -LiteralPath (Join-Path $Java 'bin\keytool.exe'))) {
    throw 'JAVA_HOME을 JDK 21 폴더로 설정하세요.'
}
$keytool = Join-Path $Java 'bin\keytool.exe'

# 상속을 끊고 이 사용자만 쓰게 한 뒤에 만든다.
$null = New-Item -ItemType Directory -Force $place
$acl = [Security.AccessControl.DirectorySecurity]::new()
$acl.SetAccessRuleProtection($true, $false)
$acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new([Security.Principal.WindowsIdentity]::GetCurrent().User, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow'))
[IO.FileSystemAclExtensions]::SetAccessControl([IO.DirectoryInfo]::new($place), $acl)

$secret = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24)).ToLowerInvariant()
$pass = Join-Path $place 'pass.tmp'
try {
    [IO.File]::WriteAllText($pass, $secret)
    & $keytool -genkeypair -keystore $store -storetype PKCS12 -storepass:file $pass -alias deck -keyalg RSA -keysize 4096 -sigalg SHA256withRSA -validity 18250 -dname 'CN=Deck' 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $store)) { throw '키를 만들지 못했습니다.' }
    [IO.File]::WriteAllText($note, "storeFile=deck-release.p12`nstorePassword=$secret`nkeyAlias=deck`n")
}
finally { Remove-Item $pass -Force -ErrorAction Ignore }
Write-Host "만들었습니다: $place"
Write-Host '이 폴더를 안전한 곳에 한 벌 더 보관하세요. 잃으면 앱을 갱신할 수 없습니다.'
