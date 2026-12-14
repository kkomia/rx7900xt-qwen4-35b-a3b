# Hipfire 原生 Windows 隔离部署记录（2026-12-15）

## 结果

按用户要求，在独立目录 `D:\models\Qwen4-35B-A3B\hipfire-win\` 尝试原生 Windows 部署
**warpfront/hipfire beta `a4a3c354036f233b000e6e13ac31b4581705f455`**（2026-12-14 23:28 CST）。
没有用 WSL、没有改现役 Strata 配置。结果：**编译、409 个 gfx1100 内核预编译、HIP 真实推理、
本地 OpenAI HTTP 服务都跑通；0.8B 与官方 Qwen4-35B-A3B 都实际输出了正确结果。**
但 Qwen4 只能靠 host-mapped 部分专家在 20 GB 卡上跑，速度远低于现役 Strata；这是实验部署，
不是生产替换，也没有通过完整质量/长上下文验收。

部署现场、命令、日志和复现步骤见工作区 `hipfire-win\README.md`，机器可读结果同步在
`results\hipfire-native-windows-20261215.json`。Hipfire 原始快照与资料仍在
`_scratch\hipfire-research\2026-12-14\`（非权威历史现场）。

## 工具链与构建

- 独立 Rust **1.100.0 MSVC** 装在 `hipfire-win\toolchain\rustup`（现有全局 GNU Rust 的
  `dlltool` 在此机失败，未采用）；使用已有 VS 2022 Build Tools 14.44 / Windows SDK 10.0.26100。
- 原生 HIP SDK：`D:\Tools\rocm\10.2`，hipcc / AMD clang **7.17**（LLVM 24），
  `amdhip64_7.dll` runtime/driver 均为 71726434。没有改共享 SDK。
- `cargo build --release --locked -p hipfire-daemon -p hipfire-cli` 成功。最终
  `daemon.exe` 132,555,776 B / SHA-256 `38b0bd21…06e4b0`；`hipfire.exe` 121,278,976 B /
  SHA-256 `3baea574…8b767`。CLI 自报 `0.4.6`（beta 的 Cargo 版本还没 bump）。
- `daemon.exe --precompile` 产出 **409 个 indexed modules**，exit 0。

## 自行修改 / 集成的修复

Hipfire 源码在本地下 git，基线 `1281229`（上游固定快照），之后三笔提交都在
`hipfire-win\patches\applied\`：

1. **`3faac0b` 本地补丁**：`crates/rdna-compute/src/compiler.rs` 的 `rocm_root_flags` 在
   `<root>\lib\llvm\amdgcn\bitcode` 存在时显式追加 `--rocm-device-lib-path`。不修时第一次
   `--precompile` 在 `qsa_mrope` 失败（clang 找不到 ROCm device library）；修后 409 个全过。
   这是 issue #1322 报告过的 TheRock/LLVM 24 布局差异，没有改共享 SDK 或全局环境。
2. **`170d41f` ← 上游 PR #1268 `67efb9a09b`（raufaser）**：Windows `read_exact_at` 改为
   positional `FileExt::seek_read`，避免 16 条并行 HFQ 读 lane 共享文件游标而把 2 MiB 块写到
   错误 offset。该 PR 明确记录旧实现会让 35B 在 gfx1100 退化成全 “!”。这是未合入的上游修复。
3. **`66b51c3` ← 上游 PR #1268 `53a55fad88`（raufaser）**：Windows 无 `/proc/meminfo` 时
   `pinnable_host_ram` 回退到平台 host memory，允许超容量模型做 host-mapped spill。

另在 `hipfire-win\env.ps1` 设置 `HSA_USERPTR_FOR_PAGED_MEM=0`、
`GPU_PINNED_MIN_XFER_SIZE=100000`（daemon 对 Qwen4 host-mapped pages 的建议值）。首次
不改时在 layer 34 `down_proj` 申请 143,654,912 B pinned host memory 被 refuse，日志为
`qwen4-first-run.err.log`；设置后第二次成功。还有两点环境处理：源码保持 LF 且本地 git
`core.autocrlf=false`，绕过 issue #1322 的 CRLF `--precompile` panic；本机直连 HF 超时，
下载走 `hf-mirror.com` 并按官方 API 的 SHA-256 全量校验。

## 实测

### 已知正常的小模型（证明引擎/GPU 链）

`qwen3.5:0.8b.mq4`（549,751,424 B，SHA-256 `aedfe31b…ab5dda39`）在 gfx1100 / HIP 7.17 /
legacy Q8 KV / 4096 ctx / fully resident 下：

- `hipfire run` greedy 问 `17 + 25`：输出 `42`，172 tokens（含思考），390.5 tok/s，stop，exit 0。
- `bench --prompt-file ttft_511.txt`（511 tokens），3 runs + 2 warmups，64 generated、min_tokens=64：
  **prefill 中位 14479.7 tok/s**、**decode 中位 456.2 tok/s**、**TTFT 35.3 ms**，无 warning/spill。
- 本地 `serve -d` 127.0.0.1:11435，`/health` 200 `native:true`；关闭思考的
  `/v1/chat/completions` 返回 `17 + 25 = 42`、finish stop、completion 11；随后 stop exit0，
  端口/进程清理干净。默认思考会吃掉 token 预算，这是使用注意不是崩溃。

### Qwen4-35B-A3B（本轮重点）

官方 `hipfire-models/qwen4-35b-a3b` 的 `qwen4-35b-a3b.mq4-xts-rtn-sym`：**42,735,173,656 B，
SHA-256 `cbae21ee96e340e5736ea59ccc65ce9c17eea33247942a0d693c22b345cb7d3c`** 下载后校验一致。

- `hipfire run ... --spec off --max-seq 4096 -t0 -n128 -j`：exit 0，**输出 `42`**，15 tokens，
  finish stop。含加载约 32 s，load phases 27.56 s。GPU **gfx1100 / HIP 7.17 / legacy KV**。
- AR 放置：**34/40 routed expert layers 在 VRAM，14 个 tensors（2.8 GiB）pinned host-mapped，
  prefill chunk=1024**。host link 实测 1461.1 GB/s。运行日志 ERROR/panic=0，runtime hipcc=0。
- Warmed bench（`--spec off`，3 runs/2 warmups，64 generated；短 prompt 不报 prefill）：
  **decode 中位 36.8 tok/s**（36.8 / 36.4 / 37.0，35-token prompt）。
- Warmed bench（`--spec auto` → **qwen4 native MTP K=7**，同条件）：
  35-token prompt **decode 中位 50.8 tok/s**（52.5 / 50.8 / 46.3），τ 1.63 / 1.52 / 1.33；
  MTP 放置 33/34 层驻留、16 tensors（3.2 GiB）host-mapped。首次 MTP 调用于运行时多编译了
  1 个 `gemv_mq4g256v2_moe_gate_up_k8_indexed_batched`，下一次已缓存，511-token run 为 0 runtime compile。
- `--spec auto` + `ttft_511.txt`：实际 522 prompt tokens，**decode 中位 51.7 tok/s**
  （51.8 / 50.9 / 51.7），τ 全 1.63。**两次真实 prefill 为 1090.7 / 1091.7 tok/s，TTFT
  478.2 / 478.6 ms**；第 3 次命中同一个重复 prompt 的缓存显示 prefill 0 / TTFT 0.5 ms。
  因此不能把 3 次当独立冷启动，不能引用聚合 prefill median 作为冷 prefill。

对比：现役 Strata 在 8081 恢复后 `_verify_service.py` 复测 decode **190.6 tok/s**（384-token
code prompt，draft accepted 247/330，vision 四色全对）；社区 gfx1100 Qwen4 路线在 24 GB XTX 的
作者测值为 AR ~94 / MTP ~143 tok/s，且未合入。Hipfire beta 这里只有 37–52 tok/s，且 2.8–3.2 GiB
专家要靠 host 读，**不能替换生产**；但作为“原生 Windows 已真实跑通官方 35B”的实验基线是成功的。
本轮没有测长上下文/视觉/多并发/W3/完整质量，不应外推。

## 运行状态与回退

- 停止 Hipfire 后已恢复现役 Strata：00:37:50 启动，`http://127.0.0.1:8081/health` 返回
  `loaded:true`、ctx 524288、vision avail；`_verify_service.py` exit 0。
- 当前只有 Strata 的 `strata.exe`；无 `daemon.exe` / `hipfire.exe` 残留，Hipfire 11435 关闭。
  占用 `::8081` 的 v6-proxy 未动。
- Hipfire 相关运行依赖、Rust/HIP 运行库与模型都留在 `hipfire-win\`；没有写用户 PATH、全局
  Git 设置或系统 SDK。停 Hipfire 即完成任务，不需要回滚共享组件。回退补丁可用本地 git
  `git revert 66b51c3 170d41f 3faac0b`（倒序）或重解压固定快照。
- 原社区预判“先不装 beta”的依据仍在（主线未合入、Windows 原生未认证）；本轮应“尝试部署”
  的用户要求做了隔离验证，没有把实验版接入生产。
