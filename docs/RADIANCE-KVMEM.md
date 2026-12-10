# Radiance + KVMem 跑 Qwen4-35B-A3B：7900 XT（gfx1100 / 20GB / Windows）可用性调查

调查日期：2026-12-10。资料来源：GitHub API（kvmem/kvmem）、Codeberg API（StillDeadcode/radiance）、raw.githubusercontent.com 文档、Hugging Face 模型卡、公开博客与社区帖。
原始抓取文件同目录：kvmem-releases.json、kvmem-repo.json、poly1-body.md、readme.md（KVMem 官方 README）、radiance-integration.md、issue719.json、pr801.json。

## 结论一句话

**Radiance + Qwen4-35B-A3B 目前没有 7900 XT 能用的路径**（Qwen4 支持与全部实测都在 RDNA4；gfx1100 上 Radiance 依赖的 libr3d 缺 IQR 支持，只有临时绕过，且实测 decode 比 llama.cpp 慢 2.5 倍）。**KVMem 的 PolyStrata 后端有 RX 7000 预编译包并原生支持 Qwen4-35B-A3B + 256K，但官方明说 AMD 侧 Qwen4 实机验证「仍在补充中」，没有任何 AMD 数字。**

## 一、两个项目是什么

| | Radiance | KVMem |
|---|---|---|
| 仓库 | https://codeberg.org/StillDeadcode/radiance | https://github.com/kvmem/kvmem |
| 定位 | AMD ROCm 推理引擎（radiance 2.4.1 / 2.5.0） | 跨后端 KV 内存虚拟化层，统一控制台 + OpenAI 兼容 API |
| 模型格式 | .rad 容器 | 按后端：.gguf（PolyStrata/llama.cpp）、.rad（Radiance）、.ninfer（NInfer） |
| 热度 | — | 1567 stars，Apache-2.0，最后推送 2026-12-09 |
| 后端 | — | PolyStrata、NInfer、Radiance、llama.cpp |

## 二、Radiance 的 Qwen4 支持与实测（全部在 RDNA4）

- Qwen4-35B-A3B 支持 PR：https://codeberg.org/StillDeadcode/radiance/pulls/801
  「qwen4exp: serve Qwen4-35B-A3B (qwen4_moe)」，2026-12-04 提交。**API 显示 state=closed、未标记 merged**；但 HF 模型卡与后续实测文章都称需要/包含该支持——**合并方式未核实**。
  需要两处改动：qwen4moe → qwen4exp 架构别名；libr4d 新增 gqa8 / head_dim 256 / 4-token-page 注意力单元（tp1/tp2 覆盖，**tp4 未覆盖**）。

- 容器（Hugging Face）：
  - https://huggingface.co/StillDeadcode/qwen4-35b-a3b-iq8r-rtn — qwen4-35b-a3b-iq8r-df2.rad **54.19 GiB**，标签含 rdna4，双 R9700 tp:2。
  - https://huggingface.co/davetha/Qwen4-35B-A3B-Radiance-IQ4R-V4 — 单张 32GB 卡，**约 20.5 GiB 上卡** + 约 21 GiB 主机 RAM（memlock unlimited），200K 上下文 int8 KV。
  - https://huggingface.co/davetha/Qwen4-35B-A3B-Radiance-IQ8R — 54.5 GiB，双卡。

- 实测数字（**全部是 Radeon AI PRO R9700 / gfx1201**）：

| 来源 | 配置 | decode | prefill |
|---|---|---|---|
| PR 801 自测 | 2×R9700 tp2, i8 KV, MTP3 | ~205 tok/s 散文 / ~289 JSON；8 流 ~700 | ~12.0K @2K；8.6–12.6K @16K |
| https://doug.sh/posts/qwen4-35b-a3b-r9700-benchmarks | 2×R9700, radiance 2.5.0, IQ8R | DFlash2 深度 3 最佳 | 950K prompt ≈ **7,900 tok/s**；233K 以内 11–13K |
| davetha IQ4R-V4 模型卡 | 1×R9700 tp1 | 168–231（按任务）；并发 1→199 / 2→295 / 4→426 / 8→422 | 9,404 @2K → 8,682 @64K |
| https://radeon-arena.com/blog/model-qwen4-35b-a3b | R9700 IQ4R-V4 单卡 / IQ8R 双卡 | 108.4（1 请求）/709（32 请求）；双卡 187.4/945 | TTFT 70 ms |
| https://old.feddit.dk/comment/23881058 | 单 R9700 | 500K 上下文 100–150 tok/s；双卡 200；显存限 14GB + 200K 时 40 | — |

  doug.sh 另报：24K–900K 六档上下文共 120 个隐藏码召回 118 个。

## 三、gfx1100（RDNA3）上的 Radiance 现状——对我们最关键的一条

来源：https://codeberg.org/StillDeadcode/radiance/issues/719 「RDNA3 performance subpar」，2026-11-30 开、2026-12-07 关，20 条评论（**只读了正文，评论未读**）。

报告者用 **7900 XTX 24GB**（不是我们的 20GB 7900 XT），AI 辅助把 radiance 改到能在 gfx1100 上跑：

- libr3d 库在 RDNA3 上**缺 IQR 支持**（issue #590 是所有 RDNA3 问题的汇总帖）；维护者**没有 RDNA3 硬件**，需要贡献者。
- 临时绕过：Strix Halo 的 libhalo 内核库可原样跑在 gfx1100 上，去掉两处版本检查即可（PR #682，11-28 合并）；维护者称这是 libr3d 追上之前的临时方案。
- 当时最新 Docker 镜像仍是 2.3.0（11-26），要用上这个修复得从 Codeberg main 自行编译。

同一套固定 prompt、3 次重复的对比（**模型是 Qwen 系列 iq2r-v4 / Hemmingway iq4r-s，不是 Qwen4-35B-A3B**）：

| 配置 | 显存 | 短 prompt decode | 代码 decode | 8K pf/dec | 24K pf/dec | 48K pf/dec | 60K pf/dec |
|---|---:|---:|---:|---:|---:|---:|---:|
| llama.cpp Q4_K_M, MTP 深度 3 | 22.3 GB | 52.8 | 60.8 | 853 / 57.1 | 832 / 52.9 | 761 / 48.5 | 700 / 46.0 |
| Radiance Qwen iq2r-v4, DFlash2 深度 7 | 14.5 GB | 21.3 | 36.9 | 1239 / 22.1 | 1197 / 20.4 | 1121 / 17.8 | 1054 / 16.8 |
| Radiance Hemmingway iq4r-s, 无投机 | 16.8 GB | 7.3 | 7.3 | 1207 / 6.9 | 1172 / 6.3 | 1101 / 5.5 | 1038 / 5.0 |

读法：在 gfx1100 上 Radiance 的 **prefill 比 llama.cpp 快约 1.45 倍，但 decode 慢 2.5 倍以上**。

## 四、KVMem 的发布与后端矩阵

| 发布 | 日期 | 后端 | 覆盖硬件 |
|---|---|---|---|
| v0.20.poly1 | 2026-12-05 | PolyStrata v0.2.20-poly.10 | NVIDIA RTX 20–50/V100；**AMD RX 6000 / RX 7000 / RX 9000 / Strix Halo** |
| v0.19.poly2 | 2026-12-04 | PolyStrata | NVIDIA；AMD RX 7000 / RX 9000 |
| v0.19.rad1 | 2026-11-13 | Radiance | **仅 gfx1200 / gfx1201**（RX 9060 XT / 9070 XT / R9700），无 RX 7000 包 |

README 的后端表（readme.md:63-65）明确：
- PolyStrata：模型 **Qwen4-35B-A3B（qwen4exp）**、Inkling 2 Mini、Qwen3.6-35B-A3B、Gemma 4 26B-A4B；格式 .gguf；硬件含 **AMD RX 6000 / 7000 / 9000、Strix Halo（HIP）**。
- Radiance：模型 **Qwen3.5 / 3.8 Dense**（IQ3R-S、MXFP4）；格式 .rad；硬件仅 RX 9060 XT（gfx1200）、RX 9070 / XT / R9700（gfx1201）+ Linux 源码。

### v0.20.poly1 里和我们直接相关的部分

- **AMD RX 7000 & Strix Halo（7900–7600 / 8060S）包**：kvmem-v0.20.poly1-windows-x64-amd-rx7000-polystrata.zip，**249.3 MB**，SHA-256 baca238b6df0771e7f0fef5bfab297f7dead5876ae77a43a9b87bf2361a6cf61，要求最新 Adrenalin 驱动。
- 宣称：「6 GB 及以上显存通用，流畅运行 Qwen4-35B-A3B 与 256K 超长上下文」；原生打通 GDN + QSA 混合架构、Q8_0 / F16 KV、内置 MTP、low/high/xhigh 思考分档、多会话隔离、NVMe SSD 二级溢出。
- 预设：极速档 16K/2K、Prefill=512；质量档 32K/4K + 10K 保留前缀。
- 默认 API http://127.0.0.1:18200/v1；要求解压到**纯英文短路径**（如 D:\KVMem），模型路径也不能含中文。
- 视觉默认关闭；AMD 显卡或 6GB 紧张时编码器选 CPU。

### 官方对 AMD 的保留（发布说明原文）

> NVIDIA 6 / 8 / 16 GB 已完成 Qwen4 256K 实机验证；AMD RX 9000 / RX 7000 / RX 6000 已通过编译与 clean-PATH 依赖校验，**Qwen4 实机验证仍在补充中**，欢迎 A 卡用户反馈。

README 同样写：AMD v0.20.poly1 HIP 包通过了完整编译与 clean-PATH 检查，**AMD Qwen4 运行时资格验证仍在进行中**。

已公布的 Qwen4 256K 数字**全是 NVIDIA**（UD-Q4_K_M、Q8_0 KV、内置 MTP 2），格式为 prefill / decode tok/s：

| 上下文 | 6 GB（RTX 5050 模拟） | 8 GB（RTX 5050 35W） | 16 GB（RTX 3080 Ti） |
|---|---:|---:|---:|
| 32K | 329.5 / 27.4 | 386.0 / 24.1 | 788.9 / 16.7 |
| 128K | 325.5 / 36.2 | 379.2 / 41.4 | 653.3 / 56.2 |
| 256K | 323.6 / 33.5 | 375.5 / 39.1 | 670.2 / 60.9 |
| 256K 召回 | TTFT 5.28 s / 37.3 t/s（3/3） | TTFT 3.97 s / 40.4 t/s（3/3） | TTFT 3.20 s / 55.3 t/s（3/3） |
| 峰值显存 | 5.13 GiB | 6.66 GiB | 14.70 GiB |

AMD 侧唯一的实测行是 **RX 7800M 12 GB 跑 Inkling 2 Mini**（205.8 / 43.7 tok/s），不是 Qwen4。

## 五、对这台机器的判断

1. **Radiance + Qwen4-35B-A3B 在 7900 XT 上目前不可行**：
   - Qwen4 支持与全部实测都在 RDNA4；现成容器 IQ8R 54.5 GiB（双卡）、IQ4R-V4 约 20.5 GiB 上卡（**已超过 20GB 显存**）。
   - gfx1100 上 libr3d 缺 IQR 支持，只有 libhalo 临时绕过（PR #682），且需从源码编译；issue #719 的实测显示 decode 比 llama.cpp 慢 2.5 倍。
   - KVMem 的 Radiance Windows 包只有 gfx1200/gfx1201，没有 RX 7000。
2. **KVMem + PolyStrata 是唯一可试的**：有 RX 7000 预编译包（249.3 MB），原生支持 Qwen4-35B-A3B + 256K，AMD 侧**尚无任何实测数字**。
3. **与现有方案对比**（同机、我们的自编译 Strata fork、单槽 int8 524288）：

| | prefill | decode |
|---|---:|---:|
| 我们现在：252K prompt | 3328.1 tok/s | 124.1 tok/s（长上下文）/ 159.7（短 prompt） |
| 我们现在：505K prompt | 2970.8 tok/s | 113.8 tok/s |
| KVMem 公布（NVIDIA 256K，UD-Q4_K_M） | 323.6–670.2 tok/s | 33.5–60.9 tok/s |
| llama.cpp @7900 XTX（issue 719，8K） | 853 tok/s | 57.1 tok/s |

   硬件、量化、引擎、负载都不同，**不可直接比较**；但我们这套在长上下文 prefill 上明显高于 KVMem 公布的 NVIDIA 数字，没有切换的动机。

## 六、未核实项

- PR #801 的合并状态：Codeberg API 显示 state=closed、未标记 merged；radiance 2.5.0 是否已正式包含 Qwen4 支持**未核实**。
- issue #719 的 20 条评论未读，报告者后续是否找到改善方案未知。
- 7900 XTX（24GB）与我们的 7900 XT（20GB）显存不同，issue #719 的数字不能直接套用。
- KVMem RX 7000 包跑 Qwen4 的实际速度、稳定性、是否支持我们现有的 GSQ-RCO IQ3_XXS 自定义量化（发布说明只说支持 unsloth 的各档 GGUF）**均未验证**。

## 七、动作建议

如果要试，唯一值得下载的是 KVMem v0.20.poly1 的 **RX 7000 包（249.3 MB）**，解压到 D:\KVMem 这类纯英文短路径，模型用 unsloth 的 Qwen4-35B-A3B GGUF。**试之前必须先停掉 8081 的 Strata 服务**（单槽 524288 已占 31.4 GiB 物理内存和 17.9 GiB 显存），否则必然 OOM。预期收益未验证，建议只当一次性可行性实验，不要替换现役配置。
