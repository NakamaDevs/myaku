#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p bin .build
cache_key=$(pwd | cksum | cut -d ' ' -f 1)
export MACOSX_DEPLOYMENT_TARGET=14.0
python3 scripts/version.py --swift > .build/BuildInfo.swift
myaku_arch=$(uname -m)
xcrun clang -O2 -mmacosx-version-min=14.0 -c Sources/Counters.c -o .build/Counters.o
xcrun swiftc -O -target "$myaku_arch-apple-macosx14.0" -module-cache-path ".build/modules-$cache_key" -import-objc-header Sources/Counters.h Sources/main.swift Sources/History.swift .build/BuildInfo.swift .build/Counters.o -o bin/myaku
xcrun codesign --force --sign - bin/myaku
xcrun codesign --verify --strict bin/myaku
cp bin/myaku Myaku.alfredui/myaku
