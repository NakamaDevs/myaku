#!/bin/sh
set -eu
if [ "$(uname -s)" != Darwin ]; then
  echo 'Mac Scope requires macOS.' >&2
  exit 1
fi
if ! xcrun --find clang >/dev/null 2>&1 || ! xcrun --find swiftc >/dev/null 2>&1 || ! xcrun --show-sdk-path >/dev/null 2>&1; then
  echo 'Apple compiler tools are missing. Install Xcode or run xcode-select --install, then retry mise run setup.' >&2
  exit 1
fi
echo 'Apple compiler toolchain is available.' >&2
