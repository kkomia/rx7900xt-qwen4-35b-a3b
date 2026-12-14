#!/bin/bash
# Configure the patched Strata engine (AlligatorDan/Strata-7900XTX) for gfx1100 with the TheRock ROCm 10.2 devel SDK.
SDKROOT="D:/models/Qwen4-35B-A3B/rocm-sdk-102/venv/Lib/site-packages/_rocm_sdk_devel"
SDKROOT_MSYS="/d/models/Qwen4-35B-A3B/rocm-sdk-102/venv/Lib/site-packages/_rocm_sdk_devel"
CLANG="$SDKROOT/lib/llvm/bin/clang++.exe"
MSVC="C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/VC/Tools/MSVC/14.44.35207"
MSVC_MSYS="/c/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/VC/Tools/MSVC/14.44.35207"
WINSDK="C:/Program Files (x86)/Windows Kits/10"
WINSDK_MSYS="/c/Program Files (x86)/Windows Kits/10"

# MSYS bash only resolves /c/... style entries; the Windows-style ones go to -D and INCLUDE/LIB.
export PATH="$SDKROOT_MSYS/bin:$SDKROOT_MSYS/lib/llvm/bin:$MSVC_MSYS/bin/Hostx64/x64:$WINSDK_MSYS/bin/10.0.26100.0/x64:/d/Tools/ninja:/d/Tools/cmake-4.5.1-windows-x86_64/bin:$PATH"
export INCLUDE="$MSVC/include;$WINSDK/Include/10.0.26100.0/ucrt;$WINSDK/Include/10.0.26100.0/um;$WINSDK/Include/10.0.26100.0/shared"
export LIB="$MSVC/lib/x64;$WINSDK/Lib/10.0.26100.0/ucrt/x64;$WINSDK/Lib/10.0.26100.0/um/x64"
export ROCM_PATH="$SDKROOT"
export HIP_PATH="$SDKROOT"

# 源码树：默认 b9369a90 快照；换版本用 bash scripts/build-hip-configure.sh <源码目录>
SRC="${1:-/d/models/Qwen4-35B-A3B/src-7900xtx/new-b9369a90}"
cd "$SRC" || exit 1
MSYS_NO_PATHCONV=1 cmake -S engine -B build/hip-clang-gfx1100 -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_COMPILER="$CLANG" \
  -DCMAKE_HIP_COMPILER="$CLANG" \
  -DCMAKE_HIP_FLAGS="--rocm-device-lib-path=$SDKROOT/lib/llvm/amdgcn/bitcode" \
  -DSTRATA_ENABLE_HIP=ON \
  -DSTRATA_ENABLE_CUDA=OFF \
  -DSTRATA_BUILD_TESTS=OFF \
  -DSTRATA_PORTABLE=OFF \
  -DSTRATA_GEOMETRY=q4_lite \
  -DCMAKE_HIP_ARCHITECTURES=gfx1100
