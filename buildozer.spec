[app]

title = Stack Attack Ultra
package.name = stackattackultra
package.domain = org.stackattack3

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
source.main = main.py

version = 1.1.0

requirements = python3,kivy==2.3.0,plyer,android

orientation = portrait
fullscreen = 0

# Android
android.permissions = VIBRATE
android.api = 33
android.minapi = 21
android.ndk = 25b
android.accept_sdk_license = True
# Одна архитектура — быстрее CI и меньше APK
android.archs = arm64-v8a

android.arch = arm64-v8a

[buildozer]

log_level = 2
warn_on_root = 0
