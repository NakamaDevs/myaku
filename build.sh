#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p bin .build
xcrun clang -O2 -c Sources/Counters.c -o .build/Counters.o
xcrun swiftc -O -module-cache-path .build/modules -import-objc-header Sources/Counters.h Sources/main.swift .build/Counters.o -o bin/mac-scope
cp bin/mac-scope MacScope.alfredui/mac-scope
