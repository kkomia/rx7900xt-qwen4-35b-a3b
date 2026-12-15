# Strata × Hipfire gfx1100 融合项目 · 立项与 FUSION-001

2026-12-15。工作目录：`D:\models\Qwen4-35B-A3B\strata-fusion\`（独立 Git 项目）；Strata 源码
`src-7900xtx/new-b9369a90` 已建立本地基线 `437f76a`，实验分支 `fusion/gfx1100`。**没有改
引擎代码或现役默认配置**。生产 `engine-wave32/strata.exe` SHA-256 `63f06909…66014776` 保持不变。

## 项目边界

不是整体替换引擎，而是把 Hipfire 有数据支持的局部优化逐项映射到 Strata：Hipfire 证据 →
Strata 是否已有等价能力 → 没有则评估布局/移植成本 → 同卡同模型隔离 A/B → 只有过晋升门槛
才进默认。Hipfire 为 Apache-2.0/MIT，Strata MIT；复制具体代码要保留文件头/作者/提交；本轮没有复制代码。

候选初版：

| ID | Hipfire 候选 | Strata 现状 | 结论 |
|---|---|---|---|
| FUSION-001 | gfx1100 dense MTP 裁剪 draft head 词表，发布约 +7–9% | **已有** `STRATA_MTP_DRAFT_VOCAB`、多语言子集、工具；现役未启用 | 本轮实机筛选阳性，+4.24%；不移植代码，待扩大样本后决定是否晋升 |
| FUSION-002 | int8-activation verify GEMV（gfx1100，dense27B 1K +22%） | 自有 q4_lite/GSQ 布局和大量融合核 | 高价值高成本，先做 verify profile/布局映射，不直接拷贝 |
| FUSION-003 | WMMA split-K verify attention（dense 27B 32K 约 +24–27%） | 已有 ATTN_V3/QSA/GDN | 等 FUSION-002 profiling 决定 |
| FUSION-004 | 自动 MTP 开窗/成本定价 | 已有 SPEC_COST/PROB/COUPLED/GUMBEL、GREEDY_BURST等 | 多数已覆盖；先比较 trace |
| FUSION-005 | 自动路由/专家驻留/host回退 | fork 已有 expert cache 与推荐开关集，但手工 | 工程化改进，不是本机近期速度收益 |

整体换 Hipfire / 搬 W3 低比特均不立项：本机 beta 的 Qwen4 AR36.8、MTP50.8–51.7 tok/s，远低于
Strata；Windows 原生无 Redline/VMM、gfx1100 35B 未合入；W3质量代价明显。

## FUSION-001：用 Hipfire 的机制，用 Strata 已有的接口

资产 `strata-fusion/assets/qwen4-draft-vocab-general.bin`（取自 Strata 自带 data，SHA-256
`b1e1d3a7…cb91`）：106,299 ids，覆盖全部汉字/假名/谚文/CJK标点/Latin，避免英文子集伤中文。
只新增 env `STRATA_MTP_DRAFT_VOCAB=<asset>`；exe/模型/其余54开关不变，greedy，两个独立服务进程。
顺序 A→B 和 B→A 两轮，每臂丢弃2048+128 warmup，5条 workload（2k英文prose×2、code384、zh-code、
zh-prose）。原始结果见仓库结果文件与项目 `results/ab001-*.json`。

| workload | A全草稿头均值 | B通用子集均值 | 差 |
|---|---:|---:|---:|
| prose2k-a | 168.80 | 174.40 | +3.32% |
| prose2k-b | 163.10 | 171.95 | +5.43% |
| code | 188.30 | 195.35 | +3.74% |
| zh-code | 161.85 | 171.45 | +5.93% |
| zh-prose | 133.90 | 137.40 | +2.61% |
| **等权均值** | **163.19** | **170.11** | **+4.24%** |

两轮方向一致：A→B轮 A161.42→B169.38；B→A轮 B170.84→A164.96。候选日志
`strata mtp: draft head over 106299 tokens (170.3 MiB)`；两臂 non-finite 0、无错误。
合并草稿接受率 B1626/3216=50.56% 反低于 A1653/3053=54.14%，却更快，符合小 draft head
降低评估成本；也提示收益随输出类型/接受率波动。**仅为阳性筛选**：每格 n=2、5条 prompt、缺CI、
未测质量/长上下文/多语言其它脚本；默认配置未改。下一步先扩独立prompt/交替块和CI、覆盖长上下文，
稳定≥3%且质量不回归才写入现役 env。

## 生产状态

为 A/B 暂停8081后已恢复（重启记录和验证日志在 `strata-fusion/results/`）；health `loaded:true`，`_verify_service.py` exit0，
decode179.7 tok/s（草稿245/358），视觉四色全对；8184/8185端口/临时引擎已清理；含密钥的临时config
已删除且不入库。项目、证据、脚本、结果和待办在 `D:\models\Qwen4-35B-A3B\strata-fusion\README.md`。
