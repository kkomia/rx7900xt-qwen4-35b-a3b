# RX 7900 XT (20 GB) 上跑 Qwen4-35B-A3B

一张 AMD Radeon RX 7900 XT 20 GB（gfx1100 / RDNA3 wave32）+ 9800X3D + 48 GB DDR5 的 Windows 机器，
把 Qwen4-35B-A3B（IQ3_XXS 系量化）跑到 50 万 token 上下文的完整记录：最终配置、实测数据、复现步骤。

## 结论

单槽 · `--kv int8` · `--max-context 524288` · `--prefill 12288` · `--spec 4` · 不设任何环境变量开关。
引擎用自编译的 [AlligatorDan/Strata-7900XTX](https://github.com/AlligatorDan/Strata-7900XTX) wave32 版
（官方 0.1.76 运行库，只替换 `strata.exe`）。配置见 [`config/strata-batch-gsq.example.json`](config/strata-batch-gsq.example.json)。

## 服务指标

单槽、并发 1、SSE 流式；每次请求用唯一 prompt，避免会话缓存命中。脚本 `scripts/bench-metrics.py`，原始数据 `results/bench-metrics.json`。

| prompt / 输出 token | TTFT p50 | TTFT p90 | TPOT 均值 | decode | 输出吞吐 | 请求吞吐 |
|---:|---:|---:|---:|---:|---:|---:|
| 404 / 256 | 283 ms | 291 ms | 6.8 ms | 148 tok/s | 127 tok/s | 0.50 req/s |
| 1,472 / 256 | 595 ms | 606 ms | 7.6 ms | 131 tok/s | 101 tok/s | 0.39 req/s |
| 5,793 / 256 | 1,818 ms | 1,834 ms | 8.5 ms | 118 tok/s | 64 tok/s | 0.25 req/s |
| 11,516 / 256 | 3,397 ms | 3,406 ms | 8.6 ms | 117 tok/s | 46 tok/s | 0.18 req/s |
| 1,468 / 1,024 | 592 ms | 597 ms | 7.4 ms | 135 tok/s | 125 tok/s | 0.12 req/s |

prefill 随 prompt 变长从 1,570 升到 3,430 tok/s；decode 随上下文变长从 148 降到 117 tok/s。
逐 token 的 ITL 在这台机器上没有参考价值：MTP 投机解码每步吐多个 token，客户端收到的是成串到达的 chunk（p50 0.04 ms、p90 20 ms），所以看 TPOT。

## 取舍

| 决定 | 依据 |
|---|---|
| 单槽，不要 2 并发 | 2 并发各约 74 tok/s，合计低于单槽的 160；RAM 41.9/46.8 GiB，专家缓存 −21.6% |
| KV 用 int8 | 相对 fp16：prefill +20.8%、decode −10~18%；k8v4 prefill 腰斩，q4_0 的长 prompt 与精度未验 |
| 上下文 524288 | 锁页 K/V 5.16 GiB；1M 设置只让 252K prompt 慢 3.8%，却少 1000 个专家缓存槽 |
| 自编译 fork 引擎 | 相对官方 0.1.76：prefill +10.8% / +16.7%，decode +4.6% |
| 不设环境开关 | fork README 那套整表开启会让长 prompt 产生 non-finite logits 并返回 503；只开 decode/MTP 侧子集实测无 NaN、decode +15%，尚未写入正式配置 |
| 视觉走 CPU | 四色题稳定答对，省显存给专家缓存 |

## 已知问题

- `--prefill 12288` 有已知风险：Windows HIP 上 ≥8192 的 prompt 分块曾让提交量暴涨约 70 GB 并以 `0xC0000409` 退出（[#1630](https://github.com/Niko1221/Strata/issues/1630)）。本机一直稳定。
- 20 GB 卡上引擎会自动留 2560 MiB 显存，否则 Windows 分页（[#1376](https://github.com/Niko1221/Strata/issues/1376)）。
- 上下文不需要 rope 缩放：GGUF 里 `context_length = 1048576`，500K 与 1M 都按原生长度跑，针检索全部答对。

## 复现

```bash
bash scripts/build-hip-configure.sh && bash scripts/build-hip.sh   # 编译引擎，先改脚本里的 SDK/MSVC 路径
# 模型 → pack 的流程见 docs/ADAPTATION-HANDOFF.md 第 3 节
python -m serve.server --engine strata --config <你的配置>.json --port 8081
python scripts/_verify_service.py       # 状态 + decode + 视觉
python scripts/bench-metrics.py         # TTFT / TPOT / 吞吐
```

脚本里的路径和端口是本机写死的，并从 `strata-batch-gsq.json` 读 `api_key`，换机器先改这两处。

## 目录

| 路径 | 内容 |
|---|---|
| `config/` | 脱敏后的最终配置示例 |
| `docs/` | [BENCHMARKS.md](docs/BENCHMARKS.md) 全部实测表 · [DEPLOYMENT.md](docs/DEPLOYMENT.md) 部署细节 · [ADAPTATION-HANDOFF.md](docs/ADAPTATION-HANDOFF.md) 模型打包与 gfx11 坑 · [COMMUNITY-COMPARISON.md](docs/COMMUNITY-COMPARISON.md) 同卡社区数据 · [RADIANCE-KVMEM.md](docs/RADIANCE-KVMEM.md) 调研 |
| `scripts/` | 基准、验证与引擎构建脚本 |
| `results/` | 各脚本输出的原始 JSON |

不随仓库分发：模型权重、引擎二进制、日志、含密钥的真实配置。本仓库没有 LICENSE，引擎与模型各自遵循上游许可。

## 相关链接

- 上游引擎 [Niko1221/Strata](https://github.com/Niko1221/Strata) · fork [AlligatorDan/Strata-7900XTX](https://github.com/AlligatorDan/Strata-7900XTX)（`q4-turbo-gfx1100`）
- 同卡族实测：上游 PR #7774、#7830、#7835
