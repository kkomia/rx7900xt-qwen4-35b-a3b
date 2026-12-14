#!/bin/bash
# Build the strata target of the patched engine (same environment as build-hip-configure.sh).
SDKROOT="D:/models/Qwen4-35B-A3B/rocm-sdk-102/venv/Lib/site-packages/_rocm_sdk_devel"
SDKROOT_MSYS="/d/models/Qwen4-35B-A3B/rocm-sdk-102/venv/Lib/site-packages/_rocm_sdk_devel"
MSVC="C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/VC/Tools/MSVC/14.44.35207"
MSVC_MSYS="/c/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/VC/Tools/MSVC/14.44.35207"
WINSDK="C:/Program Files (x86)/Windows Kits/10"
WINSDK_MSYS="/c/Program Files (x86)/Windows Kits/10"

export PATH="$SDKROOT_MSYS/bin:$SDKROOT_MSYS/lib/llvm/bin:$MSVC_MSYS/bin/Hostx64/x64:$WINSDK_MSYS/bin/10.0.26100.0/x64:/d/Tools/ninja:/d/Tools/cmake-4.5.1-windows-x86_64/bin:$PATH"
export INCLUDE="$MSVC/include;$WINSDK/Include/10.0.26100.0/ucrt;$WINSDK/Include/10.0.26100.0/um;$WINSDK/Include/10.0.26100.0/shared"
export LIB="$MSVC/lib/x64;$WINSDK/Lib/10.0.26100.0/ucrt/x64;$WINSDK/Lib/10.0.26100.0/um/x64"
export ROCM_PATH="$SDKROOT"
export HIP_PATH="$SDKROOT"

# 源码树：默认 b9369a90 快照；换版本用 bash scripts/build-hip.sh <源码目录>
SRC="${1:-/d/models/Qwen4-35B-A3B/src-7900xtx/new-b9369a90}"
cd "$SRC" || exit 1
MSYS_NO_PATHCONV=1 cmake --build build/hip-clang-gfx1100 --target strata
