# Qwen4-35B-A3B on RX 7900 XT (20 GB)

RX 7900 XT 20 GB（gfx1100 / RDNA3 wave32）· Ryzen 7 9800X3D · 48 GB DDR5 · Windows
Qwen4-35B-A3B（IQ3_XXS 系量化）· 单槽 · 524,288 token 上下文 · int8 KV

## 配置

[`config/strata-batch-gsq.example.json`](config/strata-batch-gsq.example.json)

| 项 | 值 |
|---|---|
| 引擎 | 自编译 [AlligatorDan/Strata-7900XTX](https://github.com/AlligatorDan/Strata-7900XTX) `b9369a90`（wave32）+ 官方 0.1.76 运行库 |
| 服务层 | Strata `terminal` 的 `serve.server` |
| 并发 | 1 |
| KV | int8，锁页 5.16 GiB |
| 上下文 | 524288 |
| prefill | 12288 |
| 投机 | `--spec 4` + MTP |
| hipBLASLt 表 | [PR #9769](https://github.com/Niko1221/Strata/pull/9769) 的 Qwen4 30 行表；快照在 `config/tuning/` |
| 环境开关 | 56 个（decode / verify / MTP / 内存 / hipBLASLt / FUSION-001 草稿词表 / FUSION-008 设备端hit规划），列表在配置文件的 `env` |
| 视觉 | CPU 读取器 |

**2026-12-15 FUSION-001 已晋升**：`env.STRATA_MTP_DRAFT_VOCAB` 指向独立融合项目的通用草稿词表
（106,299 ids，覆盖全部 CJK/Latin；冻结在 `strata-fusion/assets/qwen4-draft-vocab-general.bin`）。
与全草稿头同卡同模型交叉 A/B：四块新 prompt 配对 decode **+5.27%**（bootstrap95% CI +4.67–5.89%），
短任务 +4.36%，8K/32K 长上下文 +9.58%，无 non-finite/错误；晋升后重启加载106299-token草稿头，
`_verify_service.py` exit0，decode190.5/194.3 tok/s、草稿243/336与243/347、视觉四色正确。
下方标准指标表是晋升前基线的原始测量（不重写历史）；项目证据见
[FUSION-PROJECT-2026-12-15.md](docs/FUSION-PROJECT-2026-12-15.md)。

**2026-12-15 FUSION-008 已晋升**：`env.STRATA_VERIFY_DEVICE_HITS=1`。顺着 FUSION-002a
捕获图发现，现役高命中率缓存虽约99%命中，partial-residency 路径仍每层发射空 PCIe
expert kernel并等待；Strata 已有的设备端 hit 规划开关令 `pcie_frac=0`、miss全走CPU，
去掉空发射和 plan/PCIe flag waits。A为FUSION-001后现役配置，D只加此env；四块新
prompt、顺序AD/DA/DA/AD、每臂40请求：D **4/4块胜**，块等权均值 **+3.94%**（20k
bootstrap95% CI **+2.24–5.40%**）；短任务+2.84%、8K+12.92%、32K+5.78%，长任务样本少
波动大；草稿接受率A61.32%→D60.16%，80请求全成功、无 non-finite。配置 SHA-256
`1ef0f1bb…6e14052`→`c2ac1bb0…edbc466`；重启后 `loaded:true`、`_verify_service.py`
exit0、decode189.6 tok/s、视觉四色正确。边界：收益依赖高缓存命中率，冷缓存/大量miss
未证；不是新量化，不宣称每prompt或长上下文纯kernel收益。证据见
[FUSION-PROJECT-2026-12-15.md](docs/FUSION-PROJECT-2026-12-15.md) 与融合项目
`strata-fusion/docs/FUSION-008-DEVICE-HITS.md`。

**同日后续评估**：22.84K实际token上下文的profile显示10个QSA层attention合计仅
0.41ms / 14.93ms窗口（2.7%），split-K已存在，缺的小T WMMA版本即使全免费也只约
+2.8%上限，故FUSION-003暂缓；逐项试 `FUSE_WAIT/FUSE_HITS/QFUSE_HC` 在10-prompt块
无稳定收益（−0.44%～−7.69%），未写配置（FUSION-009）。现役配置/源码未因这两项改动。

## 实测

单槽、并发 1、SSE 流式，每档 1 次预热 + 5 次计分，每次请求唯一 prompt。`scripts/bench-metrics.py`。
下表为换 PR #9769 调优表后的标准复测（`results/bench-metrics-qwen4-table.json`）。

| 目标 ISL / OSL | TTFT p50 | TTFT p90 | TPOT | decode | 输出吞吐 | 请求吞吐 |
|---:|---:|---:|---:|---:|---:|---:|
| 512 / 256 | 240 ms | 246 ms | 5.61 ms | 180 tok/s | 154 tok/s | 0.60 req/s |
| 2,048 / 256 | 461 ms | 479 ms | 5.95 ms | 168 tok/s | 129 tok/s | 0.50 req/s |
| 8,192 / 256 | 1,242 ms | 1,251 ms | 6.24 ms | 161 tok/s | 90 tok/s | 0.35 req/s |
| 16,384 / 256 | 2,337 ms | 2,358 ms | 6.10 ms | 165 tok/s | 66 tok/s | 0.26 req/s |
| 2,048 / 1,024 | 444 ms | 477 ms | 5.56 ms | 180 tok/s | 166 tok/s | 0.17 req/s |

末档 5 次中 1 次以 `stop` 提前结束，平均输出 987 token；其余为 256。换表前同一脚本的结果在
[`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) 6.2。

环境开关 A/B（同一脚本、同一口径）：

| ISL 目标 / OSL | decode 无开关 | decode 53 开关 | TPOT | 输出吞吐 |
|---:|---:|---:|---|---|
| 512 / 256 | 148 tok/s | 172 tok/s（+16.2%） | 6.82 → 5.85 ms | 127 → 145 tok/s |
| 2,048 / 256 | 131 tok/s | 177 tok/s（+34.6%） | 7.64 → 5.71 ms | 101 → 125 tok/s |
| 8,192 / 256 | 118 tok/s | 166 tok/s（+41.2%） | 8.52 → 6.04 ms | 64 → 77 tok/s |
| 16,384 / 256 | 117 tok/s | 161 tok/s（+38.2%） | 8.60 → 6.26 ms | 46 → 52 tok/s |
| 2,048 / 1,024 | 135 tok/s | 181 tok/s（+33.5%） | 7.40 → 5.54 ms | 125 → 164 tok/s |

prefill ±2%，TTFT ±3%。

早期 hipBLASLt 调优表 A/B（2026-12-14 上午，旧 44 行表当时的结果）：

| 调优表 | 4K prefill | 16K prefill | 64K prefill | decode |
|---|---:|---:|---:|---:|
| 默认 `gfx1100-hipblaslt-100500.txt`（32 行） | 2,294 tok/s | 3,342 tok/s | 3,532 tok/s | 152.7 tok/s |
| `gfx1100-q4lite-hipblaslt-100500.txt`（44 行，旧表） | 2,775（+20.9%） | 4,042（+20.9%） | 4,306（+21.9%） | 153.6 tok/s |
| 上游 PR #9481 `-rocm102`（73 行，未采用） | 2,502（+9.0%） | 3,363（+0.6%） | 3,536（+0.1%） | 147.0 tok/s |

三臂的确定性问答输出逐字相同，non-finite 0。

**2026-12-14 晚换成 PR #9769 的 Qwen4 30 行表**：固定 prompt、丢弃式 16K 预热、正反序两轮 A/B，
4K / 16K / 64K prefill 平均从 3451 / 4308 / 4602 提到 3741 / 4779 / 5269 tok/s
（**+8.4% / +10.9% / +14.5%**），decode 165.2 → 168.7 tok/s（噪声内）。原始结果
[`results/ab19-hipblaslt-qwen4.json`](results/ab19-hipblaslt-qwen4.json)，细节见 BENCHMARKS 6.5。

引擎版本 A/B（ab18，同一脚本，只换 exe；当时用 44 行表）：

| 引擎源码 | 4K prefill | 16K prefill | 64K prefill | decode |
|---|---:|---:|---:|---:|
| fork `af94433`（12-09，旧） | 3,450 tok/s | 4,220 tok/s | 4,470 tok/s | 160.8 tok/s |
| fork `b9369a90`（12-10，现役） | 3,467（+0.5%） | 4,370（+3.6%） | 4,664（+4.3%） | 164.6 tok/s |

两臂同配置（54 个开关）、同一份 prompt，各自独立起服务。每臂先发一次丢弃的 16K 预热：否则会话里第一个臂会慢 20–30%，看起来像引擎差异。`b9369a90` 新增 14 个开关，其中与单槽可能相关的 3 个（`STRATA_KV_PREFETCH`、`STRATA_BATCH_HIP_GROUPS`、`STRATA_LM_HIP`）实测与默认路径差 ±0.7% 内，其余只在多槽（`parallel>1`）生效，因此都没有进配置。

## 其他实测

| 项 | 值 |
|---|---|
| 固定 prompt 调优表 A/B（4K / 16K / 64K，预热后） | 旧 3451 / 4308 / 4602 → 新 3741 / 4779 / 5269 tok/s |
| 标准服务 16K TTFT p50（旧表 → 新表） | 3326 → 2337 ms |
| 专家缓存（新表启动日志） | 9476–9479 槽 / 10.79–10.80 GiB |
| 64K 针检索（新表） | 两针全对；57,163 prompt，5105.7 tok/s prefill，187.7 decode |
| 250K 针检索（新表） | 未通过，见“注意” |
| non-finite logits（本轮 A/B 与验证） | 0 |

## 注意

- `--prefill 12288`：Windows HIP 上 ≥8192 的 prompt 分块曾以 `0xC0000409` 退出（[#1630](https://github.com/Niko1221/Strata/issues/1630)），本机 4K–64K 实测稳定；250K 见下条。
- 20 GB 卡上引擎自动保留 2560 MiB 显存（[#1376](https://github.com/Niko1221/Strata/issues/1376)）。
- 调优表的 solution id 与 hipBLASLt 构建绑定：换库或换卡要重新调表（`terminal/tools/hip/tune_hipblaslt.cpp`），表不匹配时引擎只校验 `100500` 这个版本号。
- **250K 级 prefill 仍是已知未解问题**：2026-12-14 晚换新表后以 222,433-token prompt 复测，约 47 s 后返回 503，引擎报 `prefill copy_i32: unspecified launch failure`。下一次小请求触发自动重启后正常（16 token 请求 13.8 s、178.2 tok/s），`_verify_service.py` 与 64K 针检索通过。此前旧表/旧版引擎也观测到 5 次里 2 次同样故障，因此不是本次新调优表引入；根因未解，不能把 250K 当作稳定能力。

## 复现

```bash
bash scripts/build-hip-configure.sh && bash scripts/build-hip.sh   # 编译引擎（默认 b9369a90 快照，可传源码目录）
python -m serve.server --engine strata --config <你的配置>.json --port 8081
python scripts/_verify_service.py
python scripts/bench-metrics.py
```

脚本里的路径与端口写死本机，并从 `strata-batch-gsq.json` 读 `api_key`。

## 目录

| 路径 | 内容 |
|---|---|
| `config/` | 最终配置示例 |
| `docs/` | [BENCHMARKS.md](docs/BENCHMARKS.md) · [DEPLOYMENT.md](docs/DEPLOYMENT.md) · [COMMUNITY-2026-12-14.md](docs/COMMUNITY-2026-12-14.md) · [HIPFIRE-COMMUNITY-2026-12-14.md](docs/HIPFIRE-COMMUNITY-2026-12-14.md) · [HIPFIRE-WINDOWS-DEPLOY-2026-12-15.md](docs/HIPFIRE-WINDOWS-DEPLOY-2026-12-15.md) · [FUSION-PROJECT-2026-12-15.md](docs/FUSION-PROJECT-2026-12-15.md) · [ADAPTATION-HANDOFF.md](docs/ADAPTATION-HANDOFF.md) · [COMMUNITY-COMPARISON.md](docs/COMMUNITY-COMPARISON.md) · [RADIANCE-KVMEM.md](docs/RADIANCE-KVMEM.md) |
| `scripts/` | 基准、验证、引擎构建脚本 |
| `results/` | 原始 JSON |

模型权重、引擎二进制、日志、含密钥的配置不入库。

## 链接

- 上游 [Niko1221/Strata](https://github.com/Niko1221/Strata) · fork [AlligatorDan/Strata-7900XTX](https://github.com/AlligatorDan/Strata-7900XTX)（`q4-turbo-gfx1100`）
- 同卡族：上游 PR #7774、#7830、#7835
