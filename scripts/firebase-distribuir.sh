#!/usr/bin/env bash
# firebase-distribuir.sh — gera o .ipa Ad Hoc do Boris+ e distribui via
# Firebase App Distribution. NÃO publica em server/ios_dist e NÃO commita:
# o canal aqui é só o Firebase (canal de testadores, reversível).
#
#   FIREBASE_APP_ID=1:123:ios:abc \
#   FIREBASE_TESTERS="a@x.com,b@y.com" \
#   bash scripts/firebase-distribuir.sh [--so-gerar] [--notas "texto"]
#
# Pré-requisitos (uma vez; nada disso o script cria sozinho):
#   1. Projeto Firebase com o app iOS registrado (bundle com.alexandrecamerini.bolsia)
#      -> FIREBASE_APP_ID é o "App ID" dele (Configurações do projeto > Seus apps).
#   2. `firebase login` feito; App Distribution habilitado no projeto.
#   3. UDID de cada aparelho de teste no perfil Ad Hoc (Apple Developer, team
#      LC65399YC9) ANTES de gerar — senão o export falha ou o .ipa não instala.
#   4. web/ios existente e com o bundle atual: `bash scripts/instalar-iphone.sh`
#      (ou `cd web && npx cap sync ios`) depois do publicar-web/bump.
#
# --so-gerar: arquiva e exporta o .ipa, sem enviar ao Firebase.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"

say(){ printf "\n\033[1m== %s ==\033[0m\n" "$*"; }
ok(){ printf "  \033[32m[OK]\033[0m %s\n" "$*"; }
die(){ printf "  \033[31m[X]\033[0m %s\n" "$*" >&2; exit 1; }

SO_GERAR=0; NOTAS=""
while [ $# -gt 0 ]; do
  case "$1" in
    --so-gerar) SO_GERAR=1 ;;
    --notas) shift; NOTAS="${1:-}" ;;
    *) die "opção desconhecida: $1" ;;
  esac
  shift
done

PROJ="web/ios/App/App.xcodeproj"
PBXPROJ="$PROJ/project.pbxproj"
BUILD_DIR="build/firebase"
ARCHIVE="$BUILD_DIR/App.xcarchive"
EXPORT_DIR="$BUILD_DIR/export"
EXPORT_PLIST="$BUILD_DIR/ExportOptions.plist"

[ -f "$PBXPROJ" ] || die "$PBXPROJ ausente — rode 'bash scripts/instalar-iphone.sh' (gera web/ios) antes"
if [ "$SO_GERAR" = "0" ]; then
  [ -n "${FIREBASE_APP_ID:-}" ] || die "defina FIREBASE_APP_ID (App ID do app iOS no Firebase)"
  [ -n "${FIREBASE_TESTERS:-}" ] || die "defina FIREBASE_TESTERS (e-mails separados por vírgula)"
  command -v firebase >/dev/null || die "firebase CLI não instalado (npm i -g firebase-tools)"
fi

# Carimbo: o bundle do app tem de ser o que está em produção.
BUILD_LOCAL="$(sed -n 's/.*BUILD_ID = "\([^"]*\)".*/\1/p' web/src/version.js)"
grep -rq "$BUILD_LOCAL" web/ios/App/App/public/assets/*.js 2>/dev/null \
  || die "bundle iOS não contém o carimbo $BUILD_LOCAL — rode 'cd web && npx cap sync ios' antes"
ok "bundle iOS com o carimbo $BUILD_LOCAL"

SCHEME="${IOS_SCHEME:-}"
if [ -z "$SCHEME" ]; then
  SF="$(find "$PROJ/xcshareddata/xcschemes" -maxdepth 1 -name '*.xcscheme' 2>/dev/null | head -1 || true)"
  if [ -n "$SF" ]; then SCHEME="$(basename "$SF" .xcscheme)"; fi
fi
# Capacitor gera o projeto sem scheme compartilhado; o scheme implícito é "App".
SCHEME="${SCHEME:-App}"
ok "scheme: $SCHEME"

say "0/3 · Certificado de distribuição"
security find-identity -v -p codesigning | grep -q "Apple Distribution" \
  || die "sem certificado 'Apple Distribution' no keychain"
ok "certificado encontrado"

say "1/3 · Arquivar"
rm -rf "$BUILD_DIR"; mkdir -p "$BUILD_DIR"
xcodebuild -project "$PROJ" -scheme "$SCHEME" -configuration Release \
  -archivePath "$ARCHIVE" -destination "generic/platform=iOS" \
  -allowProvisioningUpdates archive > "$BUILD_DIR/archive.log" 2>&1 \
  || { tail -60 "$BUILD_DIR/archive.log"; die "archive falhou — $BUILD_DIR/archive.log"; }
ok "$ARCHIVE"

say "2/3 · Exportar .ipa (Ad Hoc)"
TEAM_ID="$(sed -n 's/.*DEVELOPMENT_TEAM = \([A-Z0-9]*\);.*/\1/p' "$PBXPROJ" | head -1)"
[ "$TEAM_ID" = "LC65399YC9" ] || die "team '$TEAM_ID' != LC65399YC9 — corrija em Signing & Capabilities"
cat > "$EXPORT_PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>method</key><string>ad-hoc</string>
<key>teamID</key><string>$TEAM_ID</string>
<key>signingStyle</key><string>automatic</string>
<key>compileBitcode</key><false/>
</dict></plist>
PLIST
xcodebuild -exportArchive -archivePath "$ARCHIVE" -exportPath "$EXPORT_DIR" \
  -exportOptionsPlist "$EXPORT_PLIST" -allowProvisioningUpdates > "$BUILD_DIR/export.log" 2>&1 \
  || { tail -60 "$BUILD_DIR/export.log"; die "export falhou (causa comum: UDID fora do perfil Ad Hoc)"; }
IPA="$(find "$EXPORT_DIR" -maxdepth 1 -name '*.ipa' | head -1)"
[ -f "$IPA" ] || die ".ipa não gerado — $BUILD_DIR/export.log"
ok "$IPA ($(du -h "$IPA" | cut -f1))"

if [ "$SO_GERAR" = "1" ]; then ok "--so-gerar: parei antes do Firebase"; exit 0; fi

say "3/3 · Firebase App Distribution"
[ -n "$NOTAS" ] || NOTAS="Boris+ build $BUILD_LOCAL"
firebase appdistribution:distribute "$IPA" \
  --app "$FIREBASE_APP_ID" --testers "$FIREBASE_TESTERS" --release-notes "$NOTAS" \
  || die "upload ao Firebase falhou"
ok "distribuído: $BUILD_LOCAL -> $FIREBASE_TESTERS"
