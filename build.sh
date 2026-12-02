#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p bin .build
cache_key=$(pwd | cksum | cut -d ' ' -f 1)
xcrun clang -O2 -c Sources/Counters.c -o .build/Counters.o
xcrun swiftc -O -module-cache-path ".build/modules-$cache_key" -import-objc-header Sources/Counters.h Sources/main.swift .build/Counters.o -o bin/myaku
cp bin/myaku Myaku.alfredui/myaku
