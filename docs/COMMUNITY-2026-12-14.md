# 社区巡查记录（2026-12-14 晚）

范围：AlligatorDan/Strata-7900XTX、Niko1221/Strata 的最新提交 / issue / PR，以及 RX 7900 系列上的
Qwen4-35B-A3B / q4_lite 报告。目标只选能在这台 RX 7900 XT 20 GB、Windows、现役 GGUF pack 上低风险复现的改动。

## 已采纳

### PR #9769：gfx1100 Qwen4 hipBLASLt 调优表（30 行）

- 来源：<https://github.com/Niko1221/Strata/pull/9769>
- 它做了什么：为 gfx1100 / hipBLASLt 1.5.0（version 100500）补 Qwen4-35B-A3B 的矩阵形状和 16K bucket。
  不改程序，只换 `STRATA_HIPBLASLT_TUNING` 指向的表。
- 本机实测（`prefill-check/ab19.py`，正反序两轮、丢弃式 16K 预热、其余配置不变）：
  4K / 16K / 64K prefill **+8.4% / +10.9% / +14.5%**；decode 165.2 → 168.7 tok/s（噪声内）。
  结果见 `results/ab19-hipblaslt-qwen4.json`，详情见 BENCHMARKS 6.5。
- 已写入：`engine-wave32/tuning/gfx1100-hipblaslt-100500-qwen4.txt`（现役配置和示例配置的 env 指向它），
  仓库快照在 `config/tuning/`；旧 44 行表留在原处供回退。
- 注意：solution id 绑定 hipBLASLt 构建和显卡；换库或换卡需重调。

## 看过但未采纳

| 来源 | 声称 / 内容 | 本机判断 |
|---|---|---|
| [PR #9770](https://github.com/Niko1221/Strata/pull/9770)（draft） | RX 7900 XT 上 Qwen4 Ultra、upstream 0.1.80：5K cold prefill 3.96→3.61 s，36K 22.88→19.44 s；9 文件 +332 行，多个 `STRATA_LOCAL_*` 开关 | 方向相关但基线是 upstream 0.1.80 + Ultra `.strata`，不是本机 fork/GGUF；当前 fork 直接 `git apply --check` 在 `qsa_decode_attn.cu`、`q4_mixers_fn.cu` 冲突。暂不移植，等作者收口或上游合并 |
| [PR #9518](https://github.com/Niko1221/Strata/pull/9518) | gfx11 FP16 融合 GDN prefill `STRATA_GDN_FUSE=1` + `STRATA_GDN_CHUNKED` | 本机源码已有这两个开关；此前本地 G1 组（含 `PF_GDN_F16`）短 prompt prefill 曾 +5~6%，但 250K 时触发 `copy_i32` 故障（ab15）；PR 作者 12-13 的隔离 screen 也报无可测收益。继续关闭 |
| [PR #9517](https://github.com/Niko1221/Strata/pull/9517) | `STRATA_ROUTER_HIP`、`STRATA_MMVF_EXACT78` | `STRATA_ROUTER_HIP=1` 已在现役 54 开关里；`MMVF_ROWS=0` 时 `MMVF_EXACT78` 不起作用，且作者没有速度数据 |
| [PR #9686](https://github.com/Niko1221/Strata/pull/9686) | Wave32 `STRATA_HIP_MMVQ_IL=1`，RDNA2 + DFlash2 上 +2~6% decode | 只在 RX 6700 XT（gfx1031）+ DFlash2 测，非本机 gfx1100 / MTP；未在本机验证，不进入现役 |
| [PR #9583](https://github.com/Niko1221/Strata/pull/9583) | `STRATA_SELECT_LONG=1` 把多 CTA top-k 编进 Wave32 HIP | 作者无单独数字；评论里 RDNA2 实测大致打平到 -2.8%。本机此前 G3 组（混有其他 select 开关）出现 7K/18K prefill 暴跌（ab12），不单独冒险 |
| [PR #9624](https://github.com/Niko1221/Strata/pull/9624) / [#9643](https://github.com/Niko1221/Strata/pull/9643) / [#9774](https://github.com/Niko1221/Strata/pull/9774) | q4lite CUDA Tensor Core 的 Top-K 头裁剪、in-place Q8 修复、Pascal `dense_f32` | CUDA/sm_80+ 或 sm_60 路径，HIP 上不生效 |
| [issue #9006](https://github.com/Niko1221/Strata/issues/9006) | RX 7900 XTX / Q8 / 0.1.76：`STRATA_ADAPT_FETCH=1 --adapt-every 1 --adapt-swaps 192 --adapt-decay 0.92 --adapt-async 0`、`STRATA_PREFILL_RING=384`、`--prefill 7168` 提高 125–250K decode | 该卡专家缓存部分驻留；本机实测 decode expert cache hit 约 99.6–100%，当前主要瓶颈不是 PCIe 换入。且 `--prefill 7168` 会丢掉现役 12288 的 prefill 优势；未进配置 |
| [fork PR #1](https://github.com/AlligatorDan/Strata-7900XTX/pull/1)（closed 未合） | 独立 RX 7900 XT / Linux 实测确认 fork 的收益；认为 `--spec 4` 优于 8；`suffix/lookup` 对 edit decode 有增益 | 本机已在 `--spec 4`；lookup 此前 ab11 的 E 臂对一般短/中 prompt 有升有降（147–179 tok/s），未稳定优于基线，故不默认开 |
| [issue #9547](https://github.com/Niko1221/Strata/issues/9547) | greedy 输出会随之前请求改变（状态相关） | 是质量/可复现性风险，不是提速项；本机未做该复现，保持关注 |

## 现役未变

- fork `q4-turbo-gfx1100` 头仍为 `b9369a90`，没有更新的分支提交。
- 上游最新 release 是 v0.2.31（2026-12-14）；它的 Qwen4 engine 0.1.79 是官方包，未替换本机自编译 wave32 fork。
- 250K-level `prefill copy_i32: unspecified launch failure` 本次再复现；64K 通过。见 BENCHMARKS 6.5 与 README。
