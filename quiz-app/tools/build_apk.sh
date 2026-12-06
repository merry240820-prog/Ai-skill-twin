#!/usr/bin/env bash
# 쿠팡위탁 퀴즈 APK 빌드 스크립트
# 필요한 도구 (Ubuntu): apt-get install aapt apksigner zipalign dalvik-exchange android-sdk-platform-23
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${OUT:-$ROOT/build}"
ANDROID_JAR="${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}"
KEYSTORE="${KEYSTORE:-$ROOT/android/quiz-release.keystore}"
VERSION_CODE="${VERSION_CODE:-1}"
VERSION_NAME="${VERSION_NAME:-1.0}"

rm -rf "$OUT/stage" && mkdir -p "$OUT/stage/classes" "$OUT/stage/assets/www"

# 1) 웹 앱(오프라인 퀴즈)을 assets/www 로 복사
cp -r "$ROOT/web/." "$OUT/stage/assets/www/"

# 2) 자바 컴파일 → dex
javac -nowarn --release 8 -encoding UTF-8 -classpath "$ANDROID_JAR" \
  -d "$OUT/stage/classes" $(find "$ROOT/android/src" -name '*.java')
dalvik-exchange --dex --min-sdk-version=21 --output="$OUT/stage/classes.dex" "$OUT/stage/classes"

# 3) 리소스·매니페스트·assets 패키징
aapt package -f \
  -M "$ROOT/android/AndroidManifest.xml" \
  -S "$ROOT/android/res" \
  -A "$OUT/stage/assets" \
  -I "$ANDROID_JAR" \
  --min-sdk-version 21 --target-sdk-version 34 \
  --version-code "$VERSION_CODE" --version-name "$VERSION_NAME" \
  -F "$OUT/stage/app.unaligned.apk"
(cd "$OUT/stage" && aapt add -f app.unaligned.apk classes.dex >/dev/null)

# 4) 정렬 + 서명 (v1 + v2)
zipalign -f -p 4 "$OUT/stage/app.unaligned.apk" "$OUT/stage/app.aligned.apk"
if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -keystore "$KEYSTORE" -alias quiz -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass quizpass -keypass quizpass -dname "CN=Coupang Quiz, O=Skill Twin, C=KR" 2>/dev/null
fi
apksigner sign --ks "$KEYSTORE" --ks-key-alias quiz --ks-pass pass:quizpass --key-pass pass:quizpass \
  --v1-signing-enabled true --v2-signing-enabled true \
  --out "$OUT/coupang-quiz-1000.apk" "$OUT/stage/app.aligned.apk"
apksigner verify --verbose "$OUT/coupang-quiz-1000.apk" | head -4
ls -l "$OUT/coupang-quiz-1000.apk"
