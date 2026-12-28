#!/bin/bash
# 맥 프로그램을 만들어 이 맥에 설치한다. 맥의 터미널에서 부른다.
#
#   bash macos/build.sh              만들고 서명하고 설치해서 켠다. 이미 있으면 새것으로 바꾼다. 설정은 그대로다
#   bash macos/build.sh app          만들고 서명만 한다. macos/.build에 남는다
#   bash macos/build.sh test         판단과 연동을 이 맥에서 시험한다
#   bash macos/build.sh check        설치한 프로그램이 이 맥에서 되는지 살핀다. 설정은 바꾸지 않는다
#   bash macos/build.sh uninstall    지운다. --all을 붙이면 설정과 등록한 태블릿, 서명에 쓴 인증서도 지운다
#
# 맥은 서명을 보고 같은 프로그램인지 알아본다. 서명이 달라지면 시스템 설정에서 허용한 것이 풀린다.
# 그래서 이 맥에서 쓸 인증서를 처음 한 번 만들어 ~/.deck/signing에 두고 계속 쓴다. Apple에서 받은 인증서가 있으면 DECK_IDENTITY에 그 이름을 적는다.
set -euo pipefail
PATH=/usr/bin:/bin:/usr/sbin:/sbin; export PATH
umask 022

fail() { printf '\n%s\n' "$*" >&2; exit 1; }
[ "$(uname -s)" = Darwin ] || fail "맥에서만 쓸 수 있습니다."
[ "$(id -u)" != 0 ] || fail "sudo 없이 실행하세요. 이 사용자에게만 설치합니다."

# Rosetta로 연 터미널이면 이 맥의 칩에 맞게 다시 부른다.
if [ "$(sysctl -n sysctl.proc_translated 2> /dev/null || true)" = 1 ]; then exec arch -arm64 /bin/bash "$0" "$@"; fi

here=$(cd "$(dirname "$0")" > /dev/null && pwd -P); root=$(dirname "$here")
value() { plutil -extract "$2" raw -o - "$root/contract/$1"; }
name=$(value product.json name); version=$(value product.json version); id=$(value product.json id.macos)
[ -n "$name" ] && [ -n "$version" ] && [ -n "$id" ] || fail "contract/product.json을 읽지 못했습니다."
app="$here/.build/$name.app"; data="$HOME/Library/Application Support/$id"; keys="$HOME/.deck/signing"; log="$HOME/Library/Logs/$name-build.log"

# 잠깐 쓰는 폴더와 열쇠고리. 어떻게 끝나도 치운다.
temp=; ring=; rings=()
tidy() {
  if [ -n "$ring" ]; then
    if [ ${#rings[@]} -gt 0 ]; then security list-keychains -d user -s "${rings[@]}" > /dev/null 2>&1 || true; fi
    security delete-keychain "$ring" > /dev/null 2>&1 || true
  fi
  if [ -n "$temp" ]; then rm -rf "$temp"; fi
}
trap tidy EXIT
temp=$(mktemp -d)

# ── 만들기 ──

tools() {
  local why have
  if ! why=$(xcrun --find swift 2>&1); then
    xcode-select --install > /dev/null 2>&1 || true
    fail "Apple의 명령줄 도구가 필요합니다. 설치 창이 열리면 설치한 뒤 같은 명령을 다시 실행하세요.
$why"
  fi
  have=$(swift --version 2> /dev/null | sed -n 's/.*Swift version \([0-9][0-9]*\.[0-9][0-9]*\).*/\1/p') || true
  # 6.0.3과 6.4.4에서 시험했다.
  if [ "${have%%.*}" -lt 6 ] 2> /dev/null || [ -z "$have" ]; then
    fail "Swift 6.0 이상이 필요합니다(지금 ${have:-알 수 없음}). 시스템 설정 > 일반 > 소프트웨어 업데이트에서 명령줄 도구(Command Line Tools)를 업데이트한 뒤 다시 실행하세요."
  fi
}
xml() { printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }
plist() {   # 이름과 내용의 차례로 받은 XML을 묶는다.
  printf '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0">\n<dict>\n'
  while [ $# -gt 0 ]; do printf '  <key>%s</key>%s\n' "$1" "$2"; shift 2; done
  printf '</dict>\n</plist>\n'
}
build() {
  [ -f "$root/ui/dist/host/index.html" ] || fail "창의 화면 파일(ui/dist/host)이 없습니다. 받은 묶음을 그대로 풀었는지 확인하세요. 개발하는 폴더라면 먼저 ui에서 node build.mjs를 실행하세요."
  tools
  echo "만들고 있습니다. 처음에는 몇 분 걸립니다."
  # 이 맥의 컴파일러에서만 나는 오류는 적어 둔 것이 있어야 고칠 수 있다. 맥과 컴파일러의 판을 앞에 적는다.
  mkdir -p "${log%/*}"; { sw_vers; uname -m; swift --version; } > "$log" 2>&1 || true
  swift build -c release --product Deck --package-path "$here" 2>&1 | tee -a "$log" \
    || fail "프로그램을 만들지 못했습니다. 위의 오류를 ${log}에 적어 두었습니다. 그 파일이 있으면 고칠 수 있습니다."
  local bin res part file lang why languages locales=""
  bin=$(swift build -c release --product Deck --package-path "$here" --show-bin-path); res="$app/Contents/Resources"
  rm -rf "$app"; mkdir -p "$app/Contents/MacOS" "$res/contract/packs"
  cp "$bin/Deck" "$app/Contents/MacOS/Deck"
  cp "$root"/contract/*.json "$res/contract/"; cp "$root"/contract/packs/*.json "$res/contract/packs/"
  cp -R "$root/ui/dist/host" "$res/host"
  for part in blender resolve; do
    mkdir -p "$res/addons/$part"
    for file in "$root/addons/$part"/*; do if [ -f "$file" ]; then cp "$file" "$res/addons/$part/"; fi; done
  done
  cp "$here"/Resources/Menu*.png "$res/"; iconutil -c icns -o "$res/AppIcon.icns" "$here/Resources/AppIcon.iconset"
  languages=$(plutil -extract languages xml1 -o - "$root/contract/presentation.json" | sed -nE 's|^[[:space:]]*<key>([a-zA-Z0-9-]+)</key>.*|\1|p')
  [ -n "$languages" ] || fail "언어 목록을 읽을 수 없습니다."
  for lang in $languages; do
    case "$lang" in
      ko|en) why=$(value native-text.json "text.localNetworkWhy.$lang") ;;
      *) why=$(value native-text.json "text.localNetworkWhy.extra.$lang" 2>/dev/null || value native-text.json text.localNetworkWhy.en) ;;
    esac
    locales="$locales<string>$lang</string>"
    mkdir -p "$res/$lang.lproj"
    plist NSLocalNetworkUsageDescription "<string>$(xml "$why")</string>" > "$res/$lang.lproj/InfoPlist.strings"
  done
  plist CFBundleIdentifier "<string>$(xml "$id")</string>" CFBundleName "<string>$(xml "$name")</string>" CFBundleDisplayName "<string>$(xml "$name")</string>" \
    CFBundleShortVersionString "<string>$(xml "$version")</string>" CFBundleVersion "<string>$(xml "$version")</string>" \
    CFBundleExecutable "<string>Deck</string>" CFBundleIconFile "<string>AppIcon</string>" CFBundlePackageType "<string>APPL</string>" CFBundleInfoDictionaryVersion "<string>6.0</string>" \
    CFBundleDevelopmentRegion "<string>ko</string>" CFBundleLocalizations "<array>$locales</array>" \
    LSMinimumSystemVersion "<string>14.0</string>" LSApplicationCategoryType "<string>public.app-category.utilities</string>" LSUIElement "<true/>" \
    NSPrincipalClass "<string>NSApplication</string>" NSHighResolutionCapable "<true/>" \
    NSLocalNetworkUsageDescription "<string>$(xml "$why")</string>" NSBonjourServices "<array><string>_deckhost._tcp</string><string>_deckcheck._tcp</string></array>" > "$app/Contents/Info.plist"
  plutil -lint "$app/Contents/Info.plist" "$res"/*.lproj/InfoPlist.strings > /dev/null || fail "앱의 정보 파일을 만들지 못했습니다."
  # 내려받은 표시 같은 것이 남아 있으면 서명할 수 없거나 맥이 막는다.
  xattr -cr "$app" 2> /dev/null || true
  sign
}

# ── 서명 ──

certificate() {   # 이 맥에서 쓸 인증서. 처음 한 번만 만든다.
  if [ -s "$keys/mac.p12" ] && [ -s "$keys/mac.pass" ]; then return 0; fi
  (
    umask 077
    printf '%s\n' '[req]' 'distinguished_name = who' 'prompt = no' 'x509_extensions = what' '[who]' "CN = $id local signing" '[what]' \
      'basicConstraints = critical,CA:false' 'keyUsage = critical,digitalSignature' 'extendedKeyUsage = critical,codeSigning' > "$temp/conf"
    # 맥의 열쇠고리는 빈 암호와 OpenSSL 3의 기본 방식을 읽지 못한다.
    { mkdir -p "$keys" && openssl rand -hex 24 > "$temp/pass" \
        && openssl req -new -x509 -newkey rsa:2048 -nodes -sha256 -days 3650 -config "$temp/conf" -keyout "$temp/key" -out "$temp/cert" \
        && openssl pkcs12 -export -keypbe PBE-SHA1-3DES -certpbe PBE-SHA1-3DES -macalg sha1 -name "$id" -inkey "$temp/key" -in "$temp/cert" -out "$temp/p12" -passout "file:$temp/pass" \
        && mv "$temp/pass" "$keys/mac.pass" && mv "$temp/p12" "$keys/mac.p12"; } 2> "$temp/why" || { cat "$temp/why" >&2; exit 1; }
  )
}
unlocked() {   # 인증서를 임시 열쇠고리에 넣고 서명할 수 있게 연다. 사용자의 열쇠고리는 건드리지 않는다.
  local word one
  certificate || return 1
  word=$(openssl rand -hex 16)
  security list-keychains -d user > "$temp/rings" 2> /dev/null || true
  while IFS= read -r one; do
    one=${one#*\"}; one=${one%\"*}
    # 앞서 만들다 전원이 꺼지면 우리의 임시 열쇠고리가 목록에 남는다.
    case "$one" in */deck.keychain-db) [ -e "$one" ] || one=;; esac
    if [ -n "$one" ]; then rings+=("$one"); fi
  done < "$temp/rings"
  ring="$temp/deck.keychain-db"
  security create-keychain -p "$word" "$ring" && security set-keychain-settings "$ring" && security unlock-keychain -p "$word" "$ring" \
    && security import "$keys/mac.p12" -k "$ring" -f pkcs12 -P "$(cat "$keys/mac.pass")" -T /usr/bin/codesign > /dev/null \
    && security set-key-partition-list -S apple-tool:,apple: -s -k "$word" "$ring" > /dev/null || return 1
  # codesign은 찾는 목록에 있는 열쇠고리만 본다. 끝나면 되돌린다.
  if [ ${#rings[@]} -gt 0 ]; then security list-keychains -d user -s "${rings[@]}" "$ring"; fi
}
sign() {
  local print
  if [ -n "${DECK_IDENTITY:-}" ]; then codesign --force --options runtime --sign "$DECK_IDENTITY" "$app"; return 0; fi
  if unlocked && openssl pkcs12 -in "$keys/mac.p12" -nokeys -passin "file:$keys/mac.pass" -out "$temp/mine" 2> /dev/null \
    && print=$(openssl x509 -in "$temp/mine" -noout -fingerprint -sha1 | sed -e 's/.*=//' -e 's/://g') \
    && codesign --force --options runtime --timestamp=none --keychain "$ring" --sign "$print" "$app"; then return 0; fi
  echo "만든 인증서로 서명하지 못해 임시로 서명합니다. 다음에 새로 만들면 시스템 설정에서 다시 허용해야 합니다." >&2
  codesign --force --options runtime --timestamp=none --sign - "$app"
}

# ── 설치 ──

installed() {   # 이 맥에 있는 이 프로그램. 한 줄에 하나씩. 제품의 이름이 바뀌었어도 찾는다.
  local one
  for one in /Applications/*.app "$HOME/Applications"/*.app; do
    if [ -f "$one/Contents/Info.plist" ] && grep -qF "<key>CFBundleIdentifier</key><string>$id</string>" "$one/Contents/Info.plist"; then printf '%s\n' "$one"; fi
  done
}
writable() { [ -w "$1" ]; }
mine() {   # 그 가운데 이 사용자가 바꾸고 지울 수 있는 것. 다른 사용자가 /Applications에 설치한 것은 그 사람의 것이라 그대로 둔다.
  local one; installed | while IFS= read -r one; do if writable "$(dirname "$one")"; then printf '%s\n' "$one"; fi; done
}
nl=$'\n'
first() { printf '%s' "${1%%$nl*}"; }
place() {   # 옮겨 놓을 자리. 이름이 같은 다른 앱이 있으면 그대로 두고 번호를 붙인다. 이미 있는 앱에 mv를 하면 그 안으로 들어간다.
  local to="$1/$name.app" n=1; while [ -e "$to" ] || [ -L "$to" ]; do n=$((n + 1)); to="$1/$name $n.app"; done; printf '%s' "$to"
}
blocked() { fail "${1}을(를) 지우지 못했습니다. 시스템 설정 > 개인정보 보호 및 보안 > 앱 관리에서 터미널을 허용하거나, Finder에서 그 앱을 휴지통에 넣고 다시 실행하세요."; }
install() {
  local old dir one to try who last same
  old=$(mine); dir=/Applications; if [ -n "$old" ]; then dir=$(dirname "$(first "$old")"); fi
  if ! writable "$dir"; then dir="$HOME/Applications"; mkdir -p "$dir"; fi
  "$app/Contents/MacOS/Deck" --quit || fail "켜져 있는 ${name}을(를) 끝내지 못했습니다. 메뉴 막대의 아이콘에서 종료한 뒤 다시 실행하세요."
  # 다 옮긴 다음에 바꾼다. 옮기다 멈춰도 쓰던 것이 그대로 있다.
  rm -rf "$dir/.$name.new"; ditto "$app" "$dir/.$name.new"
  if [ -n "$old" ]; then while IFS= read -r one; do rm -rf "$one" 2> /dev/null || { rm -rf "$dir/.$name.new"; blocked "$one"; }; done <<< "$old"; fi
  to=$(place "$dir"); mv "$dir/.$name.new" "$to"
  rm -f "$data/running"
  open "$to"
  # 켜지면 자료 폴더의 lock에 자기 프로세스를, running에 돌고 있다는 표시를 남긴다. 연 것은 launchd에 넘기고 곧 끝나므로, 한 프로세스가 이어서 돌고 있어야 켜진 것이다.
  last=; same=0
  for try in $(seq 40); do
    sleep 0.5; who=$(cat "$data/lock" 2> /dev/null) || true
    if [ -n "$who" ] && [ "$who" = "$last" ] && [ -f "$data/running" ] && kill -0 "$who" 2> /dev/null; then same=$((same + 1)); else same=0; fi
    if [ $same -eq 3 ]; then break; fi
    last=$who
  done
  if [ $same -ne 3 ]; then fail "${to}을 설치했지만 켜지지 않았습니다. bash macos/build.sh check로 무엇이 안 되는지 볼 수 있습니다."; fi
  printf '\n%s\n%s\n' "${to}을 설치하고 켰습니다. 열린 창의 안내에 따라 시스템 설정에서 허용하세요." "무엇이 되는지 하나씩 보려면 bash macos/build.sh check를 실행하세요."
  if [ "$to" != "$dir/$name.app" ]; then one=${to##*/}; echo "이름이 같은 다른 앱이 있어 ‘${one%.app}’라는 이름으로 설치했습니다. 시스템 설정에서도 이 이름을 찾으세요."; fi
}

# ── 살피기와 지우기 ──

check() {
  local one; one=$(first "$(installed)"); [ -n "$one" ] || fail "아직 설치하지 않았습니다."
  # 맥이 켜게 한다. 터미널에서 바로 켜면 이 프로그램이 아니라 터미널에 허용한 것을 보게 된다.
  : > "$temp/check"; open -n -W --stdout "$temp/check" --stderr "$temp/check" "$one" --args --check || true
  cat "$temp/check"; grep -q '^모두 됩니다' "$temp/check"
}
trials() {
  tools
  swift build --product Trial --package-path "$here"
  local bin part all good; bin="$(swift build --product Trial --package-path "$here" --show-bin-path)/Trial"
  echo "시험하고 있습니다."
  for part in 1 2 3 4 5 6; do "$bin" $part/6 > "$temp/$part" 2>&1 & done
  nice -n 19 "$bin" 7/6 > "$temp/7" 2>&1 &     # 프로세서를 모두 쓰는 것은 남는 힘으로만 돈다.
  wait
  "$bin" 0/6 > "$temp/0" 2>&1 || true          # 걸린 시간을 재는 것은 혼자 돈다.
  all=$(grep -c 'Trials.run("' "$here/Tests/Trial/main.swift"); good=$(cat "$temp"/[0-7] | grep -c '^통과 ') || true
  cat "$temp"/[0-7] | grep -A 3 '^실패 ' || true
  if [ "$good" -ne "$all" ]; then fail "${all}건 가운데 ${good}건 통과했습니다."; fi
  echo "모두 ${all}건 통과"
}
uninstall() {
  local old one code=0; old=$(mine)
  if [ -z "$old" ]; then one=$(first "$(installed)"); [ -z "$one" ] || fail "${one}은(는) 다른 사용자가 설치한 것이라 지울 수 없습니다. 관리자로 로그인해 지우세요."; fail "설치한 것이 없습니다."; fi
  one=$(first "$old"); "$one/Contents/MacOS/Deck" --leave || code=$?
  [ $code -ne 1 ] || fail "켜져 있는 ${name}을(를) 끝내지 못했습니다. 메뉴 막대의 아이콘에서 종료한 뒤 다시 실행하세요."
  tccutil reset All "$id" > /dev/null 2>&1 || true
  while IFS= read -r one; do rm -rf "$one" 2> /dev/null || blocked "$one"; done <<< "$old"
  rm -f "$log"
  if [ "${1:-}" = --all ]; then
    rm -rf "$data"; defaults delete "$id" > /dev/null 2>&1 || true
    # 이 맥에서 만든 인증서만 지운다. 같은 폴더에 다른 서명 열쇠가 있을 수 있다.
    rm -f "$keys/mac.p12" "$keys/mac.pass"; rmdir "$keys" "$HOME/.deck" 2> /dev/null || true
  fi
  echo "지웠습니다."
  if [ "${1:-}" != --all ]; then
    echo "설정과 등록한 태블릿은 ${data}에 남겨 두었습니다."
    if [ -e "$keys/mac.p12" ]; then echo "다시 설치할 때 쓸 서명 인증서는 ${keys}에 있습니다."; fi
  fi
  if [ $code -ne 0 ]; then echo "Blender에 넣은 애드온은 남아 있습니다. Blender가 열려 있었다면 환경 설정의 애드온에서 지울 수 있습니다."; fi
}

case "${1:-install}" in
  install) build; install;;
  app) build; echo "$app";;
  test) trials;;
  check) check;;
  uninstall) uninstall "${2:-}";;
  *) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 2;;
esac
