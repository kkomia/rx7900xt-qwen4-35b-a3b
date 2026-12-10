# 同显卡（RX 7900 XT / gfx1100）社区实测 vs 我们现在的速度

整理日期：2026-12-10。我们的数据来自本次会话的实测（prefill-check/ab7-*.json、ab8-*.json 与 8081 正式服务的验证）。
社区数据来自公开报告与 issue，每条都标了来源；不同量化、prompt 长度、思考开关之间不可直接相减。

## 我们的基线

硬件：RX 7900 XT 20GB（gfx1100）、9800X3D、48GB DDR5、Windows。
配置：自编译 AlligatorDan fork（Wave32）引擎、GSQ-RCO IQ3_XXS、int8 KV、官方 MTP --spec 4、单槽、--max-context 524288、--kv-resident 32768。

| 场景 | prefill | decode |
|---|---:|---:|
| 36 token 短 prompt，生成 384 token | — | **159.7 tok/s**（草稿 249/402） |
| 10,390 token | 3,121–3,191 tok/s | 146–148 tok/s |
| 252,526 token | **3,328.1 tok/s** | 124.1 tok/s |
| 504,820 token | **2,970.8 tok/s** | 113.8 tok/s |
| 1,010,196 token | 2,377.4 tok/s | 89.2 tok/s |

## 同卡（RX 7900 XT 20GB）社区数据

| 来源 | 配置 | prefill | decode |
|---|---|---:|---:|
| [yomotherboard 汇总](https://yomotherboard.com/question/how-fast-is-qwen4-35b-a3b-on-amd-gpus-with-strata)（转述 llamaperf 报告 493f3529…） | patched Strata、UD-IQ3_XXS、38K prompt、约 900 token 回答 | 约 3,400 tok/s | **140–176 tok/s** |
| [Strata issue #8007](https://github.com/Niko1221/Strata/issues/8007)（mja00） | Qwen4-35B-A3B-Compact.strata、int8 KV、MTP K=2、非 eager | — | **约 134 tok/s** |

判断：

- **和最强的同卡报告基本持平**：我们 159.7 tok/s 落在对方 140–176 的区间中段，prefill 3,328 对约 3,400 也基本一致。两边是同一类 fork 引擎，量化档接近（IQ3_XXS）。
- **比另一份同卡报告快约 19%**（159.7 对 134）。
- issue #8007 里把显卡写成「RX 7900 XT 24 GB」，与该型号 20GB 不符，**可能是笔误，未核实**。
- llamaperf 的 [RX 7900 XT 页面](https://llamaperf.com/gpu/rx-7900-xt) 截至 12-06 有 21 份报告，但**没有 Qwen4-35B-A3B 的条目**（列的是 Inkling 2 Mini、Qwen3.8 27B/125B、Qwen2.5 7B、Raon-1）——同卡跑 Qwen4 的公开样本极少。

## 同架构但不同卡（RX 7900 XTX 24GB，gfx1100）——仅作参照

| 来源 | 配置 | prefill | decode |
|---|---|---:|---:|
| [Strata issue #8089](https://github.com/Niko1221/Strata/issues/8089)（Seralth） | q4_lite HIP、int8 KV、UD-IQ4_XS、Linux | 2,265 / 4,140 / 3,980 tok/s @4K / 32K / 131K | 147（fp8 宏开启）→ 193（关闭）@4K；177 @128K |
| [blog.757688.xyz](https://blog.757688.xyz/en/rx-7900-xtx-qwen4-35b-strata-hip-173-tps-256k-benchmark) | Strata HIP、UD-IQ4_XS、Linux | — | 114.8 → 173.2 @4K；163.25 @256K |
| [AMD-XTX-Qwen4-Engine](https://github.com/Maggus407/AMD-XTX-Qwen4-Engine) | 专用 Vulkan 引擎、UD-IQ4_XS、128K 上下文、62 GiB 内存 | — | **约 300 tok/s**（245–363 波动）；同机 llama.cpp 136–147 |
| llamaperf 中位数 | 单卡单请求无投机 | — | 214.8 tok/s（1 次运行） |
| 2×7900 XTX + [llama-cpp-rdna-boosts](https://github.com/stew675/llama-cpp-rdna-boosts) | UD-Q6_K_XL、双卡 | — | 127.5；代码 + MTP 176 |

## 结论

1. **同卡横向：我们处在社区最好水平**。159.7 tok/s 的短 prompt decode 对上 140–176 的区间，3,328 tok/s 的长 prompt prefill 对上约 3,400，没有落后也没有领先。
2. **长上下文 decode 有明显差距，但对手是 24GB 卡 + Linux**。XTX 上 256K 填满仍有 163.25 tok/s，我们 252K 只有 124.1 tok/s。差 4GB 显存、差操作系统、差量化档（UD-IQ4_XS 比 IQ3_XXS 大），**不能直接归因到引擎**；但这是目前看得到的最大短板。
3. **专用引擎的上限远高于通用引擎**：XTX 上那个只服务一个模型一个量化的 Vulkan 引擎做到约 300 tok/s，是同机 llama.cpp 的两倍多。它需要 62 GiB 内存、约 21.7 GiB 空闲显存、128K 上下文，属于「用通用性换速度」，不适合我们的 524288 上下文诉求。
4. **我们领先的是能力而不是速度**：505K 与 1M 上下文的实测（2,970.8 / 2,377.4 tok/s，两根针都答对）在社区里**找不到同卡先例**——同卡公开报告最长只到 38K prompt。

## 未核实 / 需注意

- 同卡两份报告的量化档（UD-IQ3_XXS、Compact.strata）与我们用的 GSQ-RCO IQ3_XXS 不是同一个文件。
- yomotherboard 是二次转述，原始 llamaperf 报告页需要登录才能看到完整配置。
- 我们所有数据都是 Windows + 自编译 fork；社区多数是 Linux 或官方预编译包。
- issue #8007 的显卡容量写法存疑（见上）。
