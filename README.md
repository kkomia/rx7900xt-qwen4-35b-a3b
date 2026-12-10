# RX 7900 XT (20 GB) 上跑 Qwen4-35B-A3B：实测出来的最优部署

一张 **AMD Radeon RX 7900 XT 20 GB（gfx1100 / RDNA3 wave32）+ 48 GB DDR5 + Windows** 的机器，
把 Qwen4-35B-A3B（IQ3_XXS 系量化）跑到 **50 万 token 上下文 + 约 160 tok/s decode + 3300 tok/s prefill** 的完整记录：
最终配置、每一项取舍的实测依据、复现步骤、踩过的坑。

> 结论先行：**单槽 + `--kv int8` + `--max-context 524288` + `--prefill 12288` + `--spec 4`，
> 引擎用自编译的 [AlligatorDan/Strata-7900XTX](https://github.com/AlligatorDan/Strata-7900XTX) wave32 版，
> 不加任何环境变量开关。** 下面每一项都有 A/B 数据支撑，原始结果在 `results/`。

## 机器与软件

| 项 | 值 |
|---|---|
| 显卡 | AMD Radeon RX 7900 XT，20 GB（进程可见 20464 MiB），gfx1100 |
| CPU / 内存 | Ryzen 7 9800X3D / 48 GB DDR5（引擎看到 46.8 GiB） |
| 系统 | Windows 10.0.26300 x64，Git Bash（MSYS） |
| 引擎 | 自编译 fork `strata.exe`（59,490,304 B，SHA-256 `9eec1d5f8da1297597b8a09d7fa1975207016acd31276f02474bee5973eec56b`），自报 `0.1.75.2` |
| 运行库 | 官方 0.1.76 Windows 包的 DLL / `strata-vision.exe` / `strata-q4-lite.exe`（与官方目录逐文件哈希一致），只替换了 `strata.exe` |
| 构建 | ROCm 10.2.0a（TheRock pip wheel，clang++ 直接当 HIP 编译器）+ MSVC 14.44.35207 + Windows SDK 10.0.26100.0 + Ninja |
| 服务层 | 官方 Strata `terminal` 的 `serve.server`（Python） |
| 模型 | Qwen4-35B-A3B：`gsq-trunk40.gguf`（40 层主干，15.5 GB）+ `Qwen4-35B-A3B-ngram-Q8_0.gguf`（PLE/n-gram 表，21.8 GB）+ native experts pack + 40×256 专家档案 + MTP 草稿层 + BF16 mmproj（视觉） |

## 最终配置

完整文件见 [`config/strata-batch-gsq.example.json`](config/strata-batch-gsq.example.json)（`api_key` 已脱敏，路径是本机的，改成你自己的）。

```jsonc
"parallel": 1,            // 单槽
"args": [
  "--pack", "pack/gsq-iq3xxs",
  "--native", "gsq-iq3xxs/gsq-trunk40.gguf",
  "--native-dense-gguf", "gsq-iq3xxs/gsq-trunk40.gguf",
  "--ple-gguf", "gsq-iq3xxs/Qwen4-35B-A3B-ngram-Q8_0.gguf",
  "--expert-profile", "expert-profile-40x256.bin",
  "--expert-cache", "auto",
  "--prefill", "12288",
  "--max-context", "524288",
  "--kv", "int8",
  "--kv-resident", "32768",
  "--mtp", "mtp-rt-official",
  "--spec", "4",
  "--suffix-draft", "0",
  "--conversation-cache-mib", "3072"
],
"vision": { "gpu": false }, // 视觉走 CPU 读取器
"env": {}                   // 不设任何 STRATA_* 开关
```

当前服务（2026-12-10，端口 8081）实测：decode 384 token **159.7 tok/s**（草稿接受 249/402）、
四色视觉题答对、RAM 31.4/46.8 GiB、锁页 K/V 5.16 GiB、专家缓存 9317 槽 / 10.61 GiB、
Windows commit 余量 24.1 GiB、显存空闲 2624 MiB。

## 六项取舍，每项都有实测

1. **单槽，不要 2 并发。** 2 并发能开，但 RAM 涨到 41.9/46.8 GiB、专家缓存从 9317 掉到 7297 槽（−21.6%），
   两路各约 74 tok/s、合计约 148，反而低于单槽的 160；254K 长 prompt prefill 期间 KV 命中率掉到 48.57%。
   引擎自己也会警告「only 1 slot would keep 8 GiB free」。
2. **KV 用 int8。** 相对 fp16：prefill +20.8%，decode −10~18%（样本小）。k8v4 的 prefill 直接腰斩
   （长 prompt −54~57%，短 prompt −35%），却只省 1.18 GiB 锁页。q4_0 在短 prompt 上最快（decode 165.9、
   锁页 2.81 GiB），但长 prompt 表现和精度都没验证，所以没采用。
3. **上下文设 524288。** 锁页 K/V 5.16 GiB；把设置拉到 1M 只让 252K 的实际 prompt 慢 3.8%，
   却要少 1000 个专家缓存槽（9645 → 8623）。**真正决定速度的是 prompt 实际长度，不是设置值**：
   10K → 252K → 505K → 1M 实测 prefill 为 3191 → 3328 → 2971 → 2377 tok/s。
4. **引擎用自编译 fork，不用官方 0.1.76。** 单槽 262144 下对比（`results/ab5-results.json`）：
   prefill 7.6K / 18.1K token 从 2378.5 / 2561.3 提到 **2635.3 / 2988.5**（+10.8% / +16.7%），
   decode 从 158.1 提到 **165.3**（+4.6%）；双槽下同向（`results/ab4-results.json`）。
5. **不启用 fork README 里的那套环境开关。** 开了之后 decode 确实更快（172.9~178.6），
   但两个 prefill 请求都返回 **HTTP 503**，原因未查明，所以正式配置 `env` 是空的。
6. **视觉走 CPU。** `vision.gpu = false`，四色题稳定答对，省下显存给专家缓存。

## 已知的坑与警告

- `--prefill 12288` 会触发引擎警告：Windows HIP 上 ≥8192 的 prompt 分块曾让提交量暴涨约 70 GB、
  退出码 `0xC0000409`（[#1630](https://github.com/Niko1221/Strata/issues/1630)），7500 及以下稳定。
  我们一直用 12288 且稳定，但这是已知风险，不是零风险。
- 20 GB 卡上引擎会自动留 2560 MiB 显存（默认 1280 MiB 会让 Windows 分页，
  [#1376](https://github.com/Niko1221/Strata/issues/1376)）；写入槽位后余量不足时它还会自动缩小专家缓存。
- 上下文**不需要** rope 缩放：GGUF 里 `context_length = 1048576`，当前运行日志没有任何 yarn 行，
  500K 与 1M 都按原生长度跑，针检索全部答对。（早期 400K 配置用过 `--rope-scaling yarn --rope-scale 1.53`，
  那时引擎提示「trained context of 262144」，与现在不同。）
- 专家缓存命中率在长 prompt 期间会下降；1M 设置下更明显。

## 复现

```bash
# 1) 编译引擎（把脚本里的 SDK/MSVC 路径改成你的）
bash scripts/build-hip-configure.sh && bash scripts/build-hip.sh

# 2) 模型 → pack（切 trunk40、iq_pack、tokenizer、专家档案、MTP 运行时）
#    流程见 docs/ADAPTATION-HANDOFF.md 第 3 节

# 3) 复制 config/strata-batch-gsq.example.json，填 api_key 与本机路径

# 4) 起服务
python -m serve.server --engine strata --config <你的配置>.json --port 8081

# 5) 验证 + 跑基准
python scripts/_verify_service.py          # 状态 + decode + 视觉
python scripts/ab6.py                      # 上下文扫描（只验加载）
python scripts/ab7.py A C                  # 长 prompt 针检索
python scripts/ab8.py int8 k8v4 q4_0       # 短 prompt 三档 KV
python scripts/ab9.py                      # 2 并发可行性
```

脚本里的路径和端口是本机写死的（`D:/models/Qwen4-35B-A3B`、8101~8104），
并且从 `strata-batch-gsq.json` 读 `api_key`——换机器请先改这两处。详见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

## 目录

```
config/    脱敏后的最终配置示例
docs/      BENCHMARKS.md（全部实测表）  DEPLOYMENT.md（部署细节）
           ADAPTATION-HANDOFF.md（2026-12-04 的适配交接，含模型打包流程与 gfx11 坑）
           COMMUNITY-COMPARISON.md（同卡社区数据对比）  RADIANCE-KVMEM.md（Radiance / KVMem 调研）
scripts/   基准与验证脚本、引擎构建脚本
results/   各脚本输出的原始 JSON
```

**不随仓库分发**：模型权重、引擎二进制、日志、含密钥的真实配置。
本仓库没有 LICENSE 文件——引擎与模型各自遵循上游许可，要让别人复用你的文字请自行补一个。

## 相关链接

- 上游引擎：[Niko1221/Strata](https://github.com/Niko1221/Strata)
- 我们用的 fork：[AlligatorDan/Strata-7900XTX](https://github.com/AlligatorDan/Strata-7900XTX)（`q4-turbo-gfx1100`，RX 7900 XTX / gfx1100 wave32 优化）
- 同卡族实测报告：上游 PR #7774（Qwen4-35B-A3B q4_lite 支持）、#7830（7900 XTX 24 GB 实测）、#7835（prefill 内核几何修复）
