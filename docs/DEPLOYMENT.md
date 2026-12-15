# 部署细节

## 1. 引擎

运行目录 `engine-wave32/` = 官方 0.1.76 Windows 包 + 我们自己编译的 `strata.exe`。
除 `strata.exe` 外，其余可执行文件与 DLL 和官方目录逐文件 SHA-256 一致
（`strata-vision.exe`、`strata-q4-lite.exe`、`amd_comgr.dll`、`amdhip64_7.dll` 等）。

```bash
# 配置（脚本里写死了本机的 SDK / MSVC / Windows SDK 路径）
bash scripts/build-hip-configure.sh
# 关键开关：-DSTRATA_ENABLE_HIP=ON -DSTRATA_ENABLE_CUDA=OFF -DSTRATA_BUILD_TESTS=OFF
#           -DSTRATA_PORTABLE=OFF -DSTRATA_GEOMETRY=q4_lite -DCMAKE_HIP_ARCHITECTURES=gfx1100
#           -DCMAKE_HIP_FLAGS=--rocm-device-lib-path=<SDK>/lib/llvm/amdgcn/bitcode

# 编译
bash scripts/build-hip.sh        # cmake --build build/hip-clang-gfx1100 --target strata
```

产物 `build/hip-clang-gfx1100/strata.exe`（59,945,984 B，
SHA-256 `63f06909725a3b5a260cf52c4313c7c7a46f698ff530a54e5883d23666014776`）即运行目录里那一个，源码 `b9369a90`（fork 的 `q4-turbo-gfx1100` 头，2026-12-10）。
引擎自报版本 `0.1.75.2`（源码树 CMake 的 project 版本），运行库来自 0.1.76 包。

回退路径：`engine-wave32/strata-af94433.exe`（上一版自编译，源码 `af944334`，59,490,304 B）、`engine-0176/`（官方 0.1.76 原样）、`D:\Tools\strata-official`（0.1.75.1）。

hipBLASLt 表：`engine-wave32/tuning/gfx1100-hipblaslt-100500-qwen4.txt`
（社区 [PR #9769](https://github.com/Niko1221/Strata/pull/9769)，30 行，仓库快照 `config/tuning/`），
由现役配置的 `env.STRATA_HIPBLASLT_TUNING` 指向。旧 44 行表 `gfx1100-q4lite-hipblaslt-100500.txt`
仍在同目录作为回退。solution id 绑定 gfx1100 和 hipBLASLt 100500，换库/换卡必须重调或重做 A/B。

## 2. 模型产物

| 文件 | 作用 |
|---|---|
| `gsq-iq3xxs/gsq-trunk40.gguf`（15.5 GB） | 40 层主干（`--native` / `--native-dense-gguf`） |
| `gsq-iq3xxs/Qwen4-35B-A3B-ngram-Q8_0.gguf`（21.8 GB） | PLE / n-gram 表（`--ple-gguf`，不进 pack） |
| `pack/gsq-iq3xxs/` | native experts pack（`index.txt` 记 901 个张量）+ tokenizer |
| `expert-profile-40x256.bin` | 专家档案（10240 ranked pairs） |
| `mtp-rt-official/` | MTP 草稿层运行时（native Q8_0/Q8_0，占 925 MiB 显存） |
| `mmproj-Qwen4-35B-A3B-BF16.gguf` | 视觉投影（CPU 读取器） |

GGUF 元数据：`context_length = 1048576`、`block_count = 40`、`head_count = 16`、`head_count_kv = 2`、
`expert_count = 256`、`expert_used_count = 8`、`rope.freq_base = 1e7`。

打包流程（切 trunk40 → `iq_pack.py --compat-bf16` → `strata_tokenizer.py` → `make_profile.py` →
`mtp_qwen4_rt.py`）见 [ADAPTATION-HANDOFF.md](ADAPTATION-HANDOFF.md) 第 3 节。注意每个 pack 用全新空目录。

## 3. 服务

启动（Git Bash）：

```bash
cd <Strata>/terminal
nohup python -m serve.server --engine strata \
  --config "D:/models/Qwen4-35B-A3B/strata-batch-gsq.json" --port 8081 \
  >> gsq-webui-key.log 2>&1 & disown
```

停止（按端口取 PID；MSYS 下 `awk '{print $5}'` 会取错列，用 `sed` 取最后一列）：

```bash
MSYS_NO_PATHCONV=1 netstat -ano | grep ":8081 " | grep LISTENING | sed "s/.* //" | sort -u > /tmp/p8081.txt
while read p; do MSYS_NO_PATHCONV=1 taskkill /F /T /PID $p; done < /tmp/p8081.txt
MSYS_NO_PATHCONV=1 taskkill /F /IM strata.exe
```

健康检查（`status` 是 `"ok"` 带空格；用 `"loaded": true` 判断加载完成）：

```bash
curl -s -S --max-time 10 http://127.0.0.1:8081/health
```

日常启动入口是根目录 `strata-webui.bat`：它固定读取根目录 `strata-batch-gsq.json`
（当前为上面这套 56 开关 + PR #9769 Qwen4 30 行调优表 + FUSION-001 通用草稿词表 +
FUSION-008 设备端 VRAM-hit 规划），以 `--port 8081 --open` 启动。
桌面 `Strata WebUI.lnk` 指向它；桌面 `Strata GSQ-RCO.bat` 只是 `call` 它的包装。
`make_link.ps1` 同时重建快捷方式并重写该包装，修改默认配置只需改根配置和根启动器，
不要在桌面另存一份参数。当前 8081 服务已在该配置上运行，改启动入口无需重启它。

`/v1/status` 里的 `machine`（GPU / RAM）、`concurrency`、`cache_max_tokens`、`last_timings` 是所有基准脚本的数据来源。

## 4. 脚本

| 脚本 | 端口 | 作用 |
|---|---|---|
| `_verify_service.py` | 8081 | 引擎版本、并发、decode 384 token、视觉四色题 |
| `_mon.py <cfg> <port>` | 任意 | 机器状态 + `last_timings` |
| `_status.py` | 8081 | 打印完整 status |
| `ab4.py` / `ab5.py` | 8093~8100 | 官方 0.1.76 vs fork A/B（双槽 / 单槽） |
| `ab6.py` | 8101 | 六档 `--max-context` 加载扫描 |
| `ab7.py [臂...]` | 8102 | 长 prompt 针检索（默认 A B C） |
| `ab8.py [kv...]` | 8103 | 短 prompt 三档 KV（默认 int8 k8v4 q4_0） |
| `ab9.py` | 8104 | 2 并发可行性 |
| `probe.py` / `_gguf_meta.py` / `_verify_wave32.py` | — | 辅助：探测、GGUF 元数据、wave32 验证 |

所有脚本都从 `D:/models/Qwen4-35B-A3B/strata-batch-gsq.json` 读 `api_key`（不硬编码），
路径与端口写死在本机，换机器需要改。跑基准脚本会自己起停引擎，**不要**在 8081 正式服务运行时去动它的配置。
验证脚本使用仓库内的 `fixtures/`（`prompt_code.txt`、`vision-request.json`、`test-quadrants.png`）。

## 5. 密钥

真实配置 `strata-batch-gsq.json` 的 `api_key` 字段是密钥，仓库里只放脱敏示例
（`config/strata-batch-gsq.example.json` 的 `api_key` 是 `REPLACE_WITH_YOUR_KEY`）。
基准脚本运行时会生成临时配置（`cfg*.json`）并带上这个 key，用完即删。
