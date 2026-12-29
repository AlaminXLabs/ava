"""Build an APK with GitHub Actions for an Android project or a simple web app."""
import base64
import json
import time
import urllib.error
import urllib.request

from . import config

API = "https://api.github.com/"
PATH = ".github/workflows/ava-apk.yml"
WORKFLOW = r"""name: AVA APK
on: workflow_dispatch
permissions:
  contents: write
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: 17
      - uses: gradle/actions/setup-gradle@v4
        with:
          gradle-version: '8.9'
      - name: Build
        run: |
          if [ -f gradlew ]; then
            bash gradlew assembleDebug
          elif [ -f settings.gradle ] || [ -f settings.gradle.kts ]; then
            gradle assembleDebug
          elif [ -f index.html ]; then
            W=/tmp/wrap
            mkdir -p $W/app/src/main/assets $W/app/src/main/java/com/ava/web
            tar --exclude=.git --exclude=.github -cf - . | tar -xf - -C $W/app/src/main/assets
            NAME="${GITHUB_REPOSITORY##*/}"
            ID=$(echo "$NAME" | tr 'A-Z' 'a-z' | tr -cd 'a-z0-9')
            cat > $W/settings.gradle <<END
          pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
          dependencyResolutionManagement { repositories { google(); mavenCentral() } }
          include ':app'
          END
            cat > $W/app/build.gradle <<END
          plugins { id 'com.android.application' version '8.7.3' }
          android {
            namespace 'com.ava.web'
            compileSdk 34
            defaultConfig { applicationId "com.ava.web.a$ID"; minSdk 24; targetSdk 34; versionCode 1; versionName '1.0' }
          }
          END
            cat > $W/app/src/main/AndroidManifest.xml <<END
          <manifest xmlns:android="http://schemas.android.com/apk/res/android">
            <uses-permission android:name="android.permission.INTERNET"/>
            <application android:label="$NAME" android:theme="@android:style/Theme.DeviceDefault.NoActionBar">
              <activity android:name=".MainActivity" android:exported="true">
                <intent-filter>
                  <action android:name="android.intent.action.MAIN"/>
                  <category android:name="android.intent.category.LAUNCHER"/>
                </intent-filter>
              </activity>
            </application>
          </manifest>
          END
            cat > $W/app/src/main/java/com/ava/web/MainActivity.java <<END
          package com.ava.web;
          public class MainActivity extends android.app.Activity {
            @Override protected void onCreate(android.os.Bundle b) {
              super.onCreate(b);
              android.webkit.WebView w = new android.webkit.WebView(this);
              w.getSettings().setJavaScriptEnabled(true);
              w.getSettings().setDomStorageEnabled(true);
              w.setWebViewClient(new android.webkit.WebViewClient());
              w.loadUrl("file:///android_asset/index.html");
              setContentView(w);
            }
          }
          END
            gradle -p $W assembleDebug
          else
            echo "No Android project and no index.html in the repository root"; exit 1
          fi
          mkdir -p out
          cp "$(find . /tmp/wrap -name '*debug*.apk' 2>/dev/null | head -1)" out/app.apk
      - name: Release
        env:
          GH_TOKEN: ${{ github.token }}
        run: gh release create "ava-apk-$GITHUB_RUN_NUMBER" out/app.apk --title "APK $GITHUB_RUN_NUMBER" --notes "Built by AVA"
"""


def call(path, data=None, method=None):
    token = (config.load().get("github") or {}).get("token")
    req = urllib.request.Request(
        API + path, data=json.dumps(data).encode() if data else None, method=method,
        headers={"Authorization": "Bearer " + token, "User-Agent": "AVA",
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read().decode()
    return json.loads(body) if body else {}


def latest(repo):
    runs = call("repos/%s/actions/workflows/ava-apk.yml/runs?per_page=1" % repo)
    return (runs.get("workflow_runs") or [{}])[0]


def build(repo, tell):
    try:
        if "/" not in repo:
            repo = "%s/%s" % (call("user")["login"], repo)
        info = call("repos/%s" % repo)
        new = {"message": "AVA: APK workflow",
               "content": base64.b64encode(WORKFLOW.encode()).decode()}
        try:
            old = call("repos/%s/contents/%s" % (repo, PATH))
            new["sha"] = old["sha"]
            same = base64.b64decode(old["content"]).decode() == WORKFLOW
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            same = False
        if not same:
            call("repos/%s/contents/%s" % (repo, PATH), new, "PUT")
            time.sleep(8)
        try:
            before = latest(repo).get("id")
        except urllib.error.HTTPError:
            before = None
        for attempt in range(5):
            try:
                call("repos/%s/actions/workflows/ava-apk.yml/dispatches" % repo,
                     {"ref": info["default_branch"]}, "POST")
                break
            except urllib.error.HTTPError as e:
                if attempt == 4 or e.code not in (404, 422):
                    raise
                time.sleep(8)
        tell("🔨 %s-এর বিল্ড শুরু হয়েছে, ৩-১০ মিনিট লাগতে পারে।" % repo)
        for _ in range(60):
            time.sleep(15)
            run = latest(repo)
            if run.get("id") in (None, before) or run.get("status") != "completed":
                continue
            if run.get("conclusion") != "success":
                return tell("❌ বিল্ড ব্যর্থ। লগ: %s" % run.get("html_url"))
            return tell("✅ APK তৈরি:\nhttps://github.com/%s/releases/download/ava-apk-%s/app.apk%s"
                        % (repo, run["run_number"], "\n(প্রাইভেট রিপো, GitHub-এ লগইন লাগবে)"
                           if info.get("private") else ""))
        tell("⌛ বিল্ড এখনো শেষ হয়নি: https://github.com/%s/actions" % repo)
    except urllib.error.HTTPError as e:
        hint = {401: "টোকেন কাজ করছে না", 403: "টোকেনে repo ও workflow অনুমতি লাগবে",
                404: "রিপো পাওয়া যায়নি, অথবা টোকেনে workflow অনুমতি নেই"}.get(e.code, "")
        tell("❌ GitHub ভুল দিয়েছে (HTTP %s)। %s" % (e.code, hint))
    except (OSError, ValueError, KeyError, TypeError) as e:
        tell("❌ হয়নি: %s" % type(e).__name__)
