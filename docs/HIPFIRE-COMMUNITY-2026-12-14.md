# Hipfire 社区动向速报（2026-12-14）

> **后续：** 2026-12-15 已按用户要求另建 `hipfire-win\` 做了原生 Windows 实机部署，
> Rust MSVC 编译、409 内核预编译、0.8B 与官方 Qwen4-35B-A3B 均跑通。结果与补丁见
> [HIPFIRE-WINDOWS-DEPLOY-2026-12-15.md](HIPFIRE-WINDOWS-DEPLOY-2026-12-15.md)。
> 下文的社区状态仍是 12-14 快照；生产选型结论未变。

时点：2026-12-14 23:55（Asia/Shanghai）。公开页面的星标、提交号与 PR 状态都会继续变化。

## 结论

**值得持续跟踪，但现在不值得用 Hipfire 替换现役 Strata。** 它在 RX 7900 XTX / gfx1100 上的
Qwen3.8-27B 已有稳定线支持，最近三周真正密集的 `Qwen4-35B-A3B` 工作主要在未发布的 `beta`
和贡献者分支上：`gfx1151` 的 engine loop / lanes 已合入多条，**`gfx1100` 的 35B 主路线仍
停在开放的 PR #1268，低显存 W3 是另一个开放的 PR #1309，单卡 AR lanes 是 lab-only 草稿
#1352**。已有性能数字来自 7900 XTX（24 GB）或 W7900，不是我们的 RX 7900 XT 20 GB；
Windows 原生路线也仍有一串未收口的构建、准入与显存换页问题。

## 工作区先查证

- 当前工作区没有名为 `hipfire` 的现成研究目录，也没有 `.hipfire` 安装目录或 `hipfire` 命令。
- 名称/文本搜索只在归档的 `_archive/feed-check/llamaperf-7900xt.html` 中命中：那是社区报告
  页面，不是研究资料夹。它主要记录 Qwen3.8-27B 等其它模型，不能当作 Qwen4-35B-A3B 的数据。
- 本轮原始快照放在 `_scratch/hipfire-research/2026-12-14/`（GitHub/HF 页面、PR 正文、评论）；
  本文是索引和结论。没有下载模型、安装 Hipfire 或动现役服务。

## 仓库与发布节奏

- 仓库：[warpfront/hipfire](https://github.com/warpfront/hipfire)（旧 `Kaden-Schutt/hipfire`
  重定向到此）。公开元数据约 870 stars、118 forks；Rust + HIP，Apache-2.0。
- 稳定线最新是 [v0.4.8](https://github.com/warpfront/hipfire/releases/tag/v0.4.8)（2026-11-25 UTC），
  是建立在 v0.4.7 上的修补版，主要为 R9700/gfx1201 的 Flash-Next 单卡提速与慢模式修复，并
  回移 beta 修复；不改变默认数值。发布资产是 Linux ROCm 二进制和内核包（gfx1100 有包），
  Windows 由脚本从源码构建。
- `master` 最新提交 `c1061ff0`（11-25）。`beta` 最新提交
  [`a4a3c354`](https://github.com/warpfront/hipfire/commit/a4a3c354036f233b000e6e13ac31b4581705f455)
  （12-14 15:28 UTC，即本地 23:28）；GitHub compare 显示相对 `master` ahead 1,868、behind 58，
  两者已分叉。PR 列表在 12-05 至 12-14 间非常活跃，Qwen4-35B-A3B、engine loop/lanes、gfx1151
  与 gfx1201 占了大头，也有今天仍在提交的 Windows 修复。
- 稳定线 README 仍写 **Native Windows 和 WSL2 在 GPU 硬件上未测试**，Windows 原生是
  best-effort；文档首选 WSL2。当前这台机器没有安装 WSL 发行版。

## 直接相关的 Qwen4-35B-A3B

### 官方量化文件与 20 GB 卡的距离

- [hipfire-models/qwen4-35b-a3b](https://huggingface.co/hipfire-models/qwen4-35b-a3b) 已发布
  `qwen4-35b-a3b.mq4-xts-rtn-sym`，模型卡在 12-08 更新到源检查点 `c93e56b8`：
  文件 42,735,173,656 B，SHA-256 `cbae21ee…cb7d3c`，**内含 128 个 Q8 PLE n-gram 分片
  （21.76 GB）和原生 MTP 头，不含视觉塔**。文件大小不等于显存占用，但它不是我们现用的
  GSQ 格式，需要另下约 40 GiB 的专用权重；视觉支持还另有开放 PR #1345。
- 需求与协调帖：[Feature Request: Qwen4-35B-A3B #1266](https://github.com/warpfront/hipfire/issues/1266)。
  发起人请求支持；raufaser、HUSRCF、fivetide 在 12-04 至 12-07 协调了 gfx1100 bring-up、量化
  格式命名与仅此一份的官方产物。fivetide 明确说当时合入的是 **gfx1151 的 opt-in engine-loop
  AR 路线**；这不等于 gfx1100 已合入。

### `gfx1100` 主线：PR #1268 仍未合入

[docs(plan): Qwen4-35B-A3B gfx1100 forward route #1268](https://github.com/warpfront/hipfire/pull/1268)
由 raufaser 维护，12-04 开，最新快照仍 **open**，33 个文件、+1000/−57。它做加载器/CPU 准入、
Windows 并行 HFQ 读竞态修复、gfx1100 路由与 prefill 优化，不改 Flash-Next 数值。

作者在 PR 正文给出的 gfx1100（后文明确为 **7900 XTX 24 GB**、HIP 7.17）数字，属作者自测，
不是下游独立复现，也不是发布默认承诺：

| 项 | BASE | 候选分支 | 备注 |
|---|---:|---:|---|
| 固定标准 decode，128 tok | 91.1 tok/s | 94.0 tok/s | 作者称约 +3% |
| pp2048 prefill | 3904 tok/s | 4454 tok/s | 约 +14%，主要收益 |
| tg128 @ ctx128 / 2048 | 89.6 / 60.5 | 92.7 / 61.7 | 短中上下文小升 |
| 64K prefill | — | 3712 tok/s | 作者自测，已弃用部分旧数据 |
| native MTP 对比 AR | AR 约 94 tok/s | MTP 143.4 tok/s | 固定 prompt；贪心输出在共同前缀后可能有分叉 |

**状态很重要：** 维护者 fivetide 12-14 的审查结论仍是 **defects / Do not merge this head**，
要求当前 head 的 gfx1100/gfx1151/gfx1201 硬件回执、默认 walk 绑定与若干 Q8/vec4 修正。
作者随后贴出 7900 XTX 上 AR/MTP 各内核路径逐位相同的自测，但截至快照没有合并或批准；
分支还把旧的 walked plan 删掉了，35B 在 gfx1100 暂时走预测的回退计划。PR #1352 也明确
不改生产策略、准入或默认值。

### 更激进的两条实验线

- [PR #1352](https://github.com/warpfront/hipfire/pull/1352)（HUSRCF，12-14 开，**Draft/lab-only**）：
  单卡 gfx1100 上 Qwen4-35B-A3B 贪心 AR lanes 的资格验证，在 **W7900** 上 pilot，峰值显存
  23.43 GiB，spec off、greedy。C1 聚合 69.76→69.14 tok/s（没收益），C2 68.70→105.02
  （1.53×），C4 68.84→149.04（2.17×）。这是实验分支的并发 lane 数字，不是 release 默认、
  不是上游 beta 对候选成绩；对单槽日常吞吐没有直接收益，且 23.4 GiB 超过 20 GB 卡。
- [PR #1309](https://github.com/warpfront/hipfire/pull/1309)（raufaser，12-08 开，**open**）：
  给 gfx1100 的 35B 加 W3（MQ3-I4）专家 slab + Q4 KV，产物在贡献者命名空间
  `Raufaser/Qwen4-35B-A3B-hipfire-MQ3`，不是官方 registry；12-09 换成 GPTQ3 校准版
  `w3-cal-72w.hfq`，38,206,976,024 B。92 文件、+12365/−7552，没合入。
  作者在 **RX 7900 XTX 24 GB** 报 W3-Q4：32K decode 87–88 tok/s、prefill 约 3.5K；
  512K 时 87.9 tok/s、prefill 约 3.0–3.5K，整套 19–20 GiB 驻留。W3-Q8 在 512K 会溢出，
  降到 69 tok/s、prefill 约 1.4K。代价是明显的质量差距：自教师 WT2 上 W3-Q4 prefill KLD
  0.3273（开 FWHT_K 后 0.1604），而 MQ4-Q8 基线 0.0168；W3 校准后 Q8 也仍高于 MQ4-Q8。
  这是低显存容量的研究线，不是无损加速，更没有 20 GB 卡的成功回执。

## 同卡 Windows 社区报告：能跑，但还不到省心

[Issue #1322](https://github.com/warpfront/hipfire/issues/1322)（mirox-one，12-11 开，12-14 仍有更新）
是 **RX 7900 XT 20 GB、Windows 11、HIP 7.2、beta `3b5f26fd`** 的实测，但模型是
**Qwen3.8-27B**，不是 Qwen4-35B-A3B。作者用 xwin/clang-cl 便携工具链本地编译（没有装
Visual Studio Build Tools 或系统 HIP SDK），自报发现：

1. `v0.4.8` / `master` 在该 `windows-msvc` 工具链链接 `daemon.exe` 失败；`beta` 可编译运行。
2. Windows Git 默认 `core.autocrlf=true` 时 `--precompile` 因 `.hip` 被改成 CRLF 而 panic；
   本地改 LF 可绕过。HUSRCF 12-14 为此开了草稿 [PR #1353](https://github.com/warpfront/hipfire/pull/1353)，
   仅在 Linux 复现了 guard 计数，尚未跑原生 Windows precompile。
3. 其它 Windows 工具链/安装脚本/诊断问题多条；12-14 维护者评论只对第 2 条开了修复草稿。
4. **gfx1100 + Windows 的默认准入拒绝全部 27B 变体**：`kernel.gfx1100_fa2_split_verify`
   只准 VMM KV，而 Windows 自动解析到 `legacy`；作者整套测试必须加
   `HIPFIRE_GFX1100_FA2_SPLIT_VERIFY=0` 才能跑。
5. 报告表单里 `qwen3.5:0.8b` 的生成正确性填的是“乱码/错误”；27B 的长文本则自报连贯。
6. 27B MTP 在 8K/16K/32K 报过 55–100 tok/s 的不同 decode，32K prefill 只有 426 tok/s；
   16K/32K 出现 WDDM 共享内存溢出（+0.75/+1.46 GB），prefill 随分块明显掉速，32K 关投机
   时 decode 可掉到 19–44 tok/s。自报数字波动大，说明 Windows 显存/分块路径还不稳。

本地归档的 [llamaperf RX 7900 XT 社区页](https://llamaperf.com/gpu/rx-7900-xt) 也有旧反馈
（快照 12-10）：12-02 的 Qwen3.8-27B MQ4-XTS、Q8 KV、49K、MTP 报 79.2 decode /
1831.7 prefill，但用了前缀缓存、不是冷 prefill，用户仍把长上下文留给 llama.cpp；11-05 的
Raon-1 mini-preview 在 20 GB 卡上只有 4.6 decode / 12.6 prefill，社区归因于它当时对循环
状态逐 token 处理、没有批量 prefill 内核。**引擎速度高度依赖模型架构和是否已有专用路径**，
不能拿 27B dense 的成绩推断 35B-A3B。

## 对我们的含义

| 维度 | 现役 Strata + GSQ | Hipfire 当前证据 |
|---|---|---|
| 我们的模型/卡 | Qwen4-35B-A3B、RX 7900 XT 20 GB，已长期实测 | 35B 的 gfx1100 PR 在 24 GB XTX/W7900；没有 20 GB 卡回执 |
| 支持状态 | 自编译 fork，单槽生产配置稳定 | gfx1100 35B 主线未合并；beta 的已合并 Qwen4-35B 工作主要在 gfx1151 |
| 视觉 | CPU 视觉已实测通过 | 官方产物无视觉塔，PR #1345 仍开放 |
| Windows | 原生 Windows 路径已跑通 | 稳定线称原生 GPU 支持未测试；有可复现链接/CRLF/准入/换页问题 |
| 性能 | 新表标准复测 decode 约 161–180 tok/s，prefill 热测 3.7K–5.3K | 24 GB XTX 的作者 MTP 约 143 tok/s；口径不同，不能直接赛马或证明可替换 |
| 兼容成本 | 已部署、调优、文档齐全 | 新格式、新权重、新 CLI/daemon，多份实验产物未入 registry |

**建议：现役 Strata 保持不动，不下载 42.7 GB 文件、不装 beta。** 继续观察这几个信号：

- PR #1268 是否获得维护者批准并合入 beta，是否出现 RX 7900 XT **20 GB**、Qwen4-35B-A3B 的
  独立实测；特别看 MTP/长上下文和与我们同口径的冷 prefill，而不是只看 pp2048。
- #1309 的 W3 路线是否进入官方 registry、质量差距是否缩小，以及 20 GB 是否真的不溢出。
- Windows 原生修复（#1353 及其它 #1322 条目）是否落地；否则即使内核值得试，也应先在
  WSL2/独立目录做隔离评估，不要动 8081 现役环境。
- 当前最实际的“黑科技”仍是我们已采用的 PR #9769 调优表；Hipfire 暂时是下一代候选，
  不是现成可吸的收益。

## 主要来源

- [warpfront/hipfire](https://github.com/warpfront/hipfire) · [v0.4.8](https://github.com/warpfront/hipfire/releases/tag/v0.4.8)
- [issue #1266 Qwen4-35B-A3B 需求与官方 MQ4 产物](https://github.com/warpfront/hipfire/issues/1266)
- [PR #1268 gfx1100 35B forward route](https://github.com/warpfront/hipfire/pull/1268)
- [PR #1352 gfx1100 单卡贪心 AR lanes 草稿](https://github.com/warpfront/hipfire/pull/1352)
- [PR #1309 W3 slab + Q4 KV](https://github.com/warpfront/hipfire/pull/1309)
- [issue #1322 同卡 Windows 报告](https://github.com/warpfront/hipfire/issues/1322) · [PR #1353 Windows CRLF 草稿](https://github.com/warpfront/hipfire/pull/1353)
- [官方 Qwen4-35B-A3B 量化模型卡](https://huggingface.co/hipfire-models/qwen4-35b-a3b)
- [llamaperf RX 7900 XT（本地归档快照为 12-10）](https://llamaperf.com/gpu/rx-7900-xt)
