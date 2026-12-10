> **历史记录（2026-12-04），部分已被现役配置取代。**
> 写这份交接时我们走的是另一条路线：上游 PR #7774 分支 + smashdog 的 rdna_gr 几何修复，
> 引擎是官方 0.1.75.1，KV 用 fp16，400K 上下文配 `--rope-scaling yarn --rope-scale 1.53`，`--prefill 4096`。
> 现在的正式配置改用自编译的 AlligatorDan/Strata-7900XTX fork（wave32）、int8 KV、524288 上下文、
> `--prefill 12288`，不做 rope 缩放，不设环境开关——那些结论见仓库 README 与 docs/BENCHMARKS.md。
> 保留这份文档的理由：第 3 节的模型打包流程仍然适用，第 5、6 节的 gfx11 坑
> （MTP 接受率、`--kv-resident`、`--spec-min-p` 不要照抄）仍然值得看。

---

# Strata × AMD RX 7900 系列 (gfx1100) 适配交接

> 面向：手上有 7900 XT / XTX，要在本地跑 Qwen4-35B-A3B (q4_lite) 的人。
> 编写依据：我们在一张 **RX 7900 XT 20 GB / Windows / ROCm 10.2.0a** 上完整走通了一遍，
> 并交叉核对了上游 PR #7774、#6911、#7830（7900 XTX 24 GB / Linux / ROCm 7.2.4 的实测报告）。
> 文中每条都标了来源：**[我们实测]** / **[#7830 实测]** / **[上游代码]**。
>
> **文档版本：2026-12-04 21:15。** §1 里的提交号是这一刻的分支 tip；上游仍在动（当天该分支推了 5 次），
> 用之前先 `git fetch` 看一眼有没有更新的。

---

## 0. 先看这一段，能省掉一整天

**只打 PR #7774 是不够的。** 在 gfx11 上它会导致 MTP 草稿层接受率恒为 **0%**，而且不报错、不崩，只是慢。

原因链（已逐项核实）：

1. gfx11 默认自动注入 `STRATA_HIP_FAST_DEC=1`（`engine/include/strata/core/gfx11_extra.hpp` → `arch_defaults.cpp`）；
2. 它让 `rdna_gr_enabled()` 返回真，超连接读取走 `engine/src/kernels/cuda/rdna_gr.cu`；
3. 该文件把几何**写死成 Flash-Next 的 N=2560 / HC=4 / LR=320**，而 q4_lite 是 **N=2048 / LR=256**；
4. 主干没事，因为 `verify.cpp` 设了 `q8_down/q8_up`，走几何正确的 Q8 分支；
   **草稿层是全引擎唯一走 BF16 超连接读的地方**（`mtp.cpp` 只设 `w_down/w_up/w_inject`，从不设 `q8_*`），
   于是每行越界读 64 个 bf16、每 token 越界写 64 float。

**[我们实测]** 修复前 `drafts accepted 0 of 399`；仅设 `STRATA_HIP_FAST_DEC=0` 立刻变 29/30；
打上几何修复后稳定 **70–86%**。
**[#7830 实测]** 同一结论：修复前 0%，workaround 74%，修复后 **79.8%** 且 decode 再快 4.6%。

---

## 1. 需要的代码（按顺序）

| # | 内容 | 状态 | 必需性 |
|---|---|---|---|
| 1 | **PR #7774** `qwen4exp: Qwen4-35B-A3B (q4_lite) support`（head `ac85058`） | open | **必需**：几何、融合张量布局、41 层切 MTP 尾 |
| 2 | **rdna_gr 几何修复 + 后续 4 个提交**，分支 tip `142ca82e7`（见下方说明） | open，[saatvik-viniak/Strata#1](https://github.com/saatvik-viniak/Strata/pull/1) 仍指旧提交 | **gfx11 必需**（见 §0）；用 tip 而不是 `34c5ec664` |
| 3 | ~~PR #6911~~ 已折进分支（`fe671b802`，+2/−1） | 已包含 | 不必单独打：`q8_cnt` 为 null 时 `atomicAdd` 写空指针导致的 GPU memory access fault |
| 4 | **PR #7830** `Qwen4-35B-A3B on one RX 7900 XTX 24 GB` | open | 不是代码，是**同卡族的实测报告 + launch-command.txt**，强烈建议先读 |
| 5 | PR #7287 / #7834 | open | 可选性能：gfx11 上 Q8 超连接 up 路径加速（#7834 报 1.80×） |
| 6 | PR #7782 | open | 仅当用 `--serve` 且要 thinking 模板 / effort 映射 / XML 工具解析 |

好消息：`tools/qwen4_split_gguf.py`、`tools/mtp_qwen4_rt.py`、`docs/QWEN4_35B.md` **只在 #7774 分支上，不在 main**。
直接 checkout 那个分支最省事，不要试图在 main 上找这些工具。

```bash
git clone https://github.com/Niko1221/Strata.git && cd Strata
git fetch origin refs/pull/7774/head:pr7774 && git checkout pr7774

# rdna_gr 几何修复（二选一）
git fetch https://github.com/smashdog/Strata.git qwen4-35b-a3b-rdna-geometry
git show 34c5ec664 -- engine/src/kernels/cuda/rdna_gr.cu engine/src/kernels/cuda/fused_gr.cu > /tmp/rdna.patch
git apply /tmp/rdna.patch          # 我们这边 git apply --check 零 fuzz 通过
```

修复做两件事：几何改读 `strata::core::kCompiledGeometry`，并在 `fused_gr_check()` 里
**启动时把 rdna 读与 plain read 逐位比对**，不一致就在该卡上永久退回 plain read。

**该分支在我们打的那个提交之后又加了 4 个（合计 +6/−1 行，2026-12-04 21:01 北京时间）：**

| 提交 | 内容 |
|---|---|
| `e97c3c567` | 把 fused launch 和 scratch 契约也按几何做边界检查（q4_lite 128/136、522/2048 都在界内；几何越界时退回 staged read，不再越界） |
| `9ff22d5e1` | `gr_parity`：int8、poisoned-read、replay 三个检查（移植自 dominick253 的版本） |
| `fe671b802` | 把 #6911 的 counter-free q8 修复折进来（+2/−1） |
| `142ca82e7` | 新增 `STRATA_GR_RDNA_TEST_FAIL=1`，让健康的卡也能主动演一遍「自检失败 → 退回 plain read」 |

所以直接用 tip `142ca82e7`，它已经包含崩溃修复；单独打 `34c5ec664` 会少掉崩溃修复和边界检查。

---

## 2. 构建

### Linux（照 #7830，已实测）

```bash
cmake -S engine -B build-q4lite -G "Unix Makefiles" -DCMAKE_BUILD_TYPE=Release \
  -DSTRATA_ENABLE_HIP=ON -DSTRATA_ENABLE_CUDA=OFF \
  -DCMAKE_HIP_ARCHITECTURES=gfx1100 -DSTRATA_GEOMETRY=q4_lite \
  -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_BUILD_TESTS=OFF
cmake --build build-q4lite --target strata -j
```

### Windows（我们的形状，踩过的坑都在这）

**不要**用 `cmd.exe /c "...vcvars64.bat && ..."`——嵌套 .bat 常被安全策略拦，且 MSYS 会把 `/c` 当路径转换。
手工给 `LIB` / `PATH` 然后直接调 ninja：

```bash
MSVC=$(ls -d "/c/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/VC/Tools/MSVC/"*/lib/x64 | tail -1)
SDKROOT=$(ls -d "/c/Program Files (x86)/Windows Kits/10/Lib/"* | tail -1); SDKVER=$(basename "$SDKROOT")
export LIB="$(cygpath -w "$MSVC");$(cygpath -w "$SDKROOT/ucrt/x64");$(cygpath -w "$SDKROOT/um/x64")"
export PATH="/c/Program Files (x86)/Windows Kits/10/bin/$SDKVER/x64:<rocm>/bin:$PATH"
cd build && /path/to/ninja.exe strata
```

我们的实际开关（`CMakeCache.txt` 实录）：
`CMAKE_BUILD_TYPE=Release`、`STRATA_ENABLE_HIP=ON`、`STRATA_ENABLE_CUDA=OFF`、
`CMAKE_HIP_ARCHITECTURES=gfx1100`、`STRATA_GEOMETRY=q4_lite`、`STRATA_NATIVE_EXPERTS=ON`、
`STRATA_Q6K_EXPERTS=ON`、`STRATA_AMD_COMMUNITY_TUNING=ON`。
ROCm 用的是 pip 包 `_rocm_sdk_devel`（版本 10.2.0a），clang++ 直接当 HIP 编译器，**不必装完整 ROCm**。

---

## 3. 模型 → pack（五步，顺序不能换）

```bash
T=terminal/tools
# 1) 发布的分片1 → trunk40 视图（切掉 blk.40 和 PLE 表；量子化类型不变，逐字节切片，不是重量化）
python $T/qwen4_split_gguf.py --gguf <分片1>.gguf --out qwen4-trunk40.gguf
# 2) 打包（--compat-bf16 必需：把引擎要求 BF16 的小投影反量化）
python $T/iq_pack.py --gguf qwen4-trunk40.gguf --out pack-trunk40 --compat-bf16
# 3) tokenizer（pre-tokenizer 是 qwen4，不是 qwen35）
python $T/strata_tokenizer.py --gguf qwen4-trunk40.gguf --out pack-trunk40
# 4) 专家档案（量化无关，40×256 均匀排序）
python $T/make_profile.py --no-base --n-layer 40 --n-expert 256 --out expert-profile.bin
#    ^^ --n-layer 只在 #7774 分支上有；main 上 N_LAYER 写死 48，会生成 48x512 的错误档案
#    更稳的做法：PR #7831 起支持 --pack <pack 目录> 直接从 native_experts.txt 取形状，
#    不会再出现「header 写 40 层、表是 48 层」这种半错状态
# 5) MTP sidecar（官方 MTP/*.gguf → 运行时格式）
python $T/mtp_qwen4_rt.py --gguf mtp-Qwen4-35B-A3B-Q8_0.gguf --out mtp/rt
```

**每个 pack 用全新空目录。** `iq_pack.py` 会在 `--out` 里写 `experts.bin` 的 sidecar 用于断点续跑，
和旧 pack 混用可能复用上一个模型的中间产物。

**不要给 MTP 加 `--plus-one-norms`。** 那个开关的注释写着它是 Flash-Next checkpoint 的约定，默认关。
**[我们实测]** 三个 +1 变体全部让接受率变差（65.2% / 123 tok/s vs 原始 85.9% / 135 tok/s）。

**PLE / n-gram 表留在分片2**，用 `--ple-gguf` 指过去，不要打进 pack。

---

## 4. 启动

### 长上下文（我们验证 400k / 377k prompt needle 逐字召回）

```bash
STRATA_HEAD_MIX_MULTI=0 STRATA_PF_GEMM=1 STRATA_PF_PAD=0 \
./strata --pack pack-trunk40 \
  --native qwen4-trunk40.gguf --native-dense-gguf qwen4-trunk40.gguf \
  --ple-gguf <分片2>.gguf \
  --expert-profile expert-profile.bin --expert-cache auto \
  --prefill 4096 --max-context 400000 \
  --kv fp16 --kv-resident 32768 \
  --rope-scaling yarn --rope-scale 1.53 \
  --mtp mtp/rt --spec 2 --suffix-draft 0 --max-new 512
```

`--rope-scale` = 目标上下文 / 262144。引擎认定训练长度是 **262144**（不是 GGUF 里写的 1048576），
超过会告警。400k → 1.53，1M → 4.0。

### 短上下文（想抄 #7830 的配方就照这个）

```bash
./strata --serve --pack pack-trunk40 \
  --native qwen4-trunk40.gguf --native-dense-gguf qwen4-trunk40.gguf \
  --ple-gguf <分片2>.gguf --expert-profile expert-profile.bin --expert-cache auto \
  --prefill 4096 --max-context 131072 --kv int8 \
  --mtp mtp/rt --spec 4 --spec-min-p 0.5 --vram-reserve-mib 512
```

---

## 5. 开关表：设什么、为什么

| 开关 | 值 | 理由 | 不设会怎样 |
|---|---|---|---|
| `STRATA_HEAD_MIX_MULTI` | **0** | **[我们实测]** gfx11 默认 1，对本模型输出退化 | 输出质量下降，且难察觉 |
| `--prefill` | **4096** | **[我们实测]** 377k prompt：1024→997 tok/s，4096→**1808 tok/s（+81%）**，首 token 少等 2.8 分钟 | 长 prompt 慢一倍 |
| `--kv-resident` | **32768** | **[我们实测]** 不加则 KV 全驻留 VRAM | 专家缓存 6949→4948 槽，400k 下 decode 掉到 ~40 tok/s |
| `--kv` | fp16（长）/ int8（省内存） | 长上下文 fp16 流式比 k8v4 快 ~12%（73.5 vs 65.5）；1M 用 int8/k8v4 | — |
| `STRATA_PF_GEMM` | 1 | gfx11 矩阵核 prefill GEMM | 慢 |
| `STRATA_PF_PAD` | 0 | 对本模型无提速（673.78 vs 686.09），且会踩 §6.5 的 bug | — |
| `--spec` | **2**（我们）/ 4+min-p（#7830） | 两套配置结论不同，见 §6.4 | — |

---

## 6. PR 里没有的坑（我们趟出来的）

**6.1 `STRATA_HEAD_MIX_MULTI=0`** — gfx11 默认开 1，本模型输出退化，根因未查，三个二进制都能复现。

**6.2 长 prompt 的 `--prefill` 必须放大到 4096** — 我们最初只在几百 token 的短 prompt 上试过块大小，
以为无差别；377k prompt 上差 81%。

**6.3 `--kv-resident` 不是省内存选项，是长上下文的必需项** — 见 §5。

**6.4 `--spec-min-p` 不要照搬别人的结论** — V100 / 3080 的报告说它能把 MTP 从打平变正收益；
**[我们实测]** 7900 XT 20 GB + Q4_K_M 上相反：

| 配置 | 接受率 | token/轮 | decode |
|---|---|---|---|
| `--spec 2`（裸） | 79–83% | 1.78–1.82 | **~131** |
| `--spec 2 --spec-min-p 0.5` | 84.8% | 1.55 | 126.92 |
| `--spec 2 --spec-min-p 0.7` | 92.4% | 1.57 | 131.03 |
| `--spec 4 --spec-min-p 0.5` | 76.2% | 1.92 | 124.71 |

原因：门控是「草稿不够自信就不出草稿」，我们的草稿层修好后已 80%+ 准，门控只丢掉会被接受的好草稿
（124/194 轮有草稿，其余退化单 token）。#7830 用 `--spec 4 --spec-min-p 0.5` 拿到 175.8 tok/s
且接受率 79.8%，但**没有和裸 spec 2 对比过**。所以在自己卡上 two-way A/B 一次，别直接抄。

**6.5 `gate_attn_kernel` / `split_q_kernel` 的几何也写死了 → 现在有官方 PR #7835**

`engine/src/prefill/kernels.cu` 里这两个内核硬编码 Flash-Next 的 24 头（`24*256`/`24*512`），
q4_lite 是 16 头。**[#7835]** 给出了完整的官方修法（两个内核都改读 `kCompiledGeometry`，
并给 `pf_cover_test` 加 16 头回归），并且说明了真实触发条件：

> `gate_attn` **在 KV 被量化时就会跑**（融合 gate 的 epilogue 需要 FP16 K/V pool），
> 在 16 头几何上每行越界写 8 个头（2048 个值）——压到下一个 token 的 FP16 激活上。
> 症状：**1100+ token 的 prompt 全部以 `non-finite logits (#879)` 结束**。

我们早前在本地只修了 `gate_attn`（`kernels.cu`，未上游），因为当时以为它只跟 `STRATA_PF_PAD` 有关；
按 #7835 的说法，它与**KV 是否量化**相关。建议直接用 #7835 替换我们的本地补丁，
这样 `split_q_kernel` 也一并修好。

**6.6 不要照抄「别修 split_q」这条旧结论** — 我们最初判断 `split_q_kernel`（`kernels.cu:2582`）
不在草稿路径上（草稿用 `cudaMemcpy2DAsync` 拆 q/gate），所以没动它。这个判断只对「草稿路径」成立；
#7835 指出它在 **prompt 路径**上会越界写。要修就按 #7835 一起修两个，别只改一半。

**6.7 Windows 的 WDDM 预算** — 20 GB 卡上引擎自动留 2560 MiB 给驱动（否则 Windows 会往内存分页）。
`--vram-reserve-mib` 可调（#7830 在 24 GB / Linux 上设 512）。这是 Windows 特有，Linux 无此问题。

---

## 7. 怎么确认自己真的修好了（三条，缺一不可）

1. **启动日志**必须出现这一行（几何修复自带的检查）：
   ```
   strata hc: CUDA0: the rdna read matches the plain read (..., max diff X.XXe-06)
   ```
   如果是 `differs from the plain read ... not used`，说明补丁生效了但该卡仍不一致 → 退回 plain read，性能会低但正确。
2. **MTP 接受率**必须 > 60%：看 `speculation ... drafts accepted N of M (0.xxx)`。
   我们修复前是 `0 of 399 (0.000)`，这就是最典型的症状。
3. **反向对照**：设 `STRATA_HIP_FAST_DEC=0` 再跑一次，接受率应该**相近**（我们 70–86% vs 76–84%）。
   若关闭后明显更好 → 几何仍错，或补丁没应用上。

另外注意：**不要用 12 token 的短探针判断接受率**。那种被高度可预测的文本会把接受率抬到 96%，
而真实对话 prompt 上是 70–86%。我们最初就被这个假象误导过一轮。

---

## 8. 基线数字（别混用）

| 项目 | 我们 | #7830 |
|---|---|---|
| 卡 | RX 7900 XT **20 GB** | RX 7900 XTX **24 GB** |
| OS / 驱动 | Windows / ROCm 10.2.0a (pip) | Linux / ROCm 7.2.4 |
| 量化 | Qwen4-35B-A3B **Q4_K_M**（36.0 GB） | Unsloth **UD-IQ3_XXS** |
| 上下文 | 400k（yarn 1.53） | 128k |
| 短对话 decode | 81.9（无 MTP）→ **131**（MTP spec 2） | **162.7** |
| MTP 接受率 | 70–86% | 79.8% |
| 4K prompt | — | 2,574 tok/s |
| 377k / 110k prompt | **1808 tok/s**（prefill 4096） | 2,685 tok/s（110k） |
| 400k 满上下文 decode | 96.3 tok/s | — |

差在卡（20 vs 24 GB）、量化（Q4_K_M vs IQ3_XXS，专家更小→缓存命中更高）、上下文长度。
**不是引擎差异**，别拿我们的绝对数当预期。

---

## 9. 参考

- PR #7774 — Qwen4-35B-A3B q4_lite bring-up：https://github.com/Niko1221/Strata/pull/7774
- rdna_gr 几何修复：https://github.com/saatvik-viniak/Strata/pull/1 （提交 `34c5ec664`）
- PR #6911 — counter-less q8 路径崩溃：https://github.com/Niko1221/Strata/pull/6911
- PR #7830 — 7900 XTX 实测（含 launch-command.txt）：https://github.com/Niko1221/Strata/pull/7830
- PR #7287 / #7834 — gfx11 Q8 超连接 up 路径加速
- PR #7835 — qsa: split_q / gate_attn 按编译几何（含 16 头回归测试，替代 §6.5 的本地补丁）
- PR #7831 — make_profile 从模型/pack 取形状，不再写死 48×512
- PR #7837 — q4_lite 在 RX 6700 XT (gfx1031, RDNA2) 上的首个构建报告
- `docs/QWEN4_35B.md`（#7774 分支内）第 3 / 9 节：官方跑法与 MTP
