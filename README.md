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
| 环境开关 | 54 个（decode / verify / MTP / 内存 / hipBLASLt），列表在配置文件的 `env` |
| 视觉 | CPU 读取器 |

## 实测

单槽、并发 1、SSE 流式，每档 1 次预热 + 5 次计分，每次请求唯一 prompt。`scripts/bench-metrics.py`

| prompt / 输出 token | TTFT p50 | TTFT p90 | TPOT | decode | 输出吞吐 | 请求吞吐 |
|---:|---:|---:|---:|---:|---:|---:|
| 397 / 256 | 278 ms | 281 ms | 5.85 ms | 172 tok/s | 145 tok/s | 0.57 req/s |
| 1,472 / 256 | 601 ms | 605 ms | 5.71 ms | 177 tok/s | 125 tok/s | 0.49 req/s |
| 5,771 / 256 | 1,764 ms | 1,785 ms | 6.04 ms | 166 tok/s | 77 tok/s | 0.30 req/s |
| 11,472 / 256 | 3,326 ms | 3,340 ms | 6.26 ms | 161 tok/s | 52 tok/s | 0.20 req/s |
| 1,459 / 1,024 | 597 ms | 600 ms | 5.54 ms | 181 tok/s | 164 tok/s | 0.16 req/s |

环境开关 A/B（同一脚本、同一口径）：

| ISL 目标 / OSL | decode 无开关 | decode 53 开关 | TPOT | 输出吞吐 |
|---:|---:|---:|---|---|
| 512 / 256 | 148 tok/s | 172 tok/s（+16.2%） | 6.82 → 5.85 ms | 127 → 145 tok/s |
| 2,048 / 256 | 131 tok/s | 177 tok/s（+34.6%） | 7.64 → 5.71 ms | 101 → 125 tok/s |
| 8,192 / 256 | 118 tok/s | 166 tok/s（+41.2%） | 8.52 → 6.04 ms | 64 → 77 tok/s |
| 16,384 / 256 | 117 tok/s | 161 tok/s（+38.2%） | 8.60 → 6.26 ms | 46 → 52 tok/s |
| 2,048 / 1,024 | 135 tok/s | 181 tok/s（+33.5%） | 7.40 → 5.54 ms | 125 → 164 tok/s |

prefill ±2%，TTFT ±3%。

hipBLASLt 调优表 A/B（同一脚本，只改 `STRATA_HIPBLASLT_TUNING`）：

| 调优表 | 4K prefill | 16K prefill | 64K prefill | decode |
|---|---:|---:|---:|---:|
| 默认 `gfx1100-hipblaslt-100500.txt`（32 行） | 2,294 tok/s | 3,342 tok/s | 3,532 tok/s | 152.7 tok/s |
| `gfx1100-q4lite-hipblaslt-100500.txt`（44 行，现役） | 2,775（+20.9%） | 4,042（+20.9%） | 4,306（+21.9%） | 153.6 tok/s |
| 上游 PR #9481 `-rocm102`（73 行，未采用） | 2,502（+9.0%） | 3,363（+0.6%） | 3,536（+0.1%） | 147.0 tok/s |

三臂的确定性问答输出逐字相同，non-finite 0。

引擎版本 A/B（同一脚本，只换 exe）：

| 引擎源码 | 4K prefill | 16K prefill | 64K prefill | decode |
|---|---:|---:|---:|---:|
| fork `af94433`（12-09，旧） | 3,450 tok/s | 4,220 tok/s | 4,470 tok/s | 160.8 tok/s |
| fork `b9369a90`（12-10，现役） | 3,467（+0.5%） | 4,370（+3.6%） | 4,664（+4.3%） | 164.6 tok/s |

两臂同配置（54 个开关）、同一份 prompt，各自独立起服务。每臂先发一次丢弃的 16K 预热：否则会话里第一个臂会慢 20–30%，看起来像引擎差异。`b9369a90` 新增 14 个开关，其中与单槽可能相关的 3 个（`STRATA_KV_PREFETCH`、`STRATA_BATCH_HIP_GROUPS`、`STRATA_LM_HIP`）实测与默认路径差 ±0.7% 内，其余只在多槽（`parallel>1`）生效，因此都没有进配置。

## 其他实测

| 项 | 值 |
|---|---|
| prefill 10K / 252K / 505K / 1M token（未启用调优表时） | 3191 / 3328 / 2971 / 2377 tok/s |
| prefill 16K / 64K（`b9369a90` + q4lite 调优表，现役） | 4370 / 4664 tok/s |
| 专家缓存 | 9831 槽 / 11.20 GiB |
| 显存空闲 | 2659 MiB |
| 长 prompt 针检索（252K / 505K） | 全部答对 |
| non-finite logits | 0 |

## 注意

- `--prefill 12288`：Windows HIP 上 ≥8192 的 prompt 分块曾以 `0xC0000409` 退出（[#1630](https://github.com/Niko1221/Strata/issues/1630)），本机稳定。
- 20 GB 卡上引擎自动保留 2560 MiB 显存（[#1376](https://github.com/Niko1221/Strata/issues/1376)）。
- 调优表的 solution id 与 hipBLASLt 构建绑定：换库或换卡要重新调表（`terminal/tools/hip/tune_hipblaslt.cpp`），表不匹配时引擎只校验 `100500` 这个版本号。
- 250K 级 prefill 偶发崩溃：`prefill: copy_i32: unspecified launch failure`（观测 5 次里 2 次），崩后 GPU 会进入约 100× 降速的计算状态，只能用重启机器恢复。252K/505K 的针检索是在更早的会话里通过的，`b9369a90` 新增的 Windows WDDM 768 MiB 余量能否改善尚未验证。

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
| `docs/` | [BENCHMARKS.md](docs/BENCHMARKS.md) · [DEPLOYMENT.md](docs/DEPLOYMENT.md) · [ADAPTATION-HANDOFF.md](docs/ADAPTATION-HANDOFF.md) · [COMMUNITY-COMPARISON.md](docs/COMMUNITY-COMPARISON.md) · [RADIANCE-KVMEM.md](docs/RADIANCE-KVMEM.md) |
| `scripts/` | 基准、验证、引擎构建脚本 |
| `results/` | 原始 JSON |

模型权重、引擎二进制、日志、含密钥的配置不入库。

## 链接

- 上游 [Niko1221/Strata](https://github.com/Niko1221/Strata) · fork [AlligatorDan/Strata-7900XTX](https://github.com/AlligatorDan/Strata-7900XTX)（`q4-turbo-gfx1100`）
- 同卡族：上游 PR #7774、#7830、#7835
