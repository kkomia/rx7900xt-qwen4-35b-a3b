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

### 晋升结果（2026-12-15 更新）

已追加4个全新进程块、每块10条新 prompt（英语解释/SQL/故事、中文 HTTPS/排序/七言绝句、Rust 二分、
行程速度数学、8K 与 32K 上下文），顺序 AB/BA/BA/AB，均为新进程。每块等权均值 A→B：
172.18→179.84、B176.69/A168.01、B179.12/A168.77、167.73→176.67；**B 4/4 块胜**，配对均值
**+5.27%**，块内重采样 bootstrap95% CI **+4.67%–+5.89%**。短任务8项 +4.36%；8K/32K +9.83%/+9.32%
（平均+9.58%）。10条均值9条B高；code-rust -0.70%（2/4块胜），其余未见系统退化；两臂 non-finite/错误
均为0，B草稿接受率60.54% vs A61.41%基本持平。完整汇总在项目 `results/ab001-promotion-summary.json`。
回复文本非逐字节相同（10条中仅math一例相同）：Strata 文档说明 IQ 模型在 MTP 不同 verify 窗口下
greedy 可能在近似并列 token 处得到等价但不同的答案；抽检中英文/代码/数学连贯。不作字节等价宣称。

达到预设门槛后已将 `STRATA_MTP_DRAFT_VOCAB` 写入现役根配置（仅此一项，54→55 env；配置SHA-256
`da35d3a2…9e1ef4` → `1ef0f1bb…e14052`；引擎exe哈希不变），备份在项目 `.runtime`（gitignored，含密钥）。
09:28重启：health loaded:true；引擎日志 `strata mtp: draft head over 106299 tokens (170.3 MiB)`；
`_verify_service.py` exit0，decode190.5/194.3 tok/s、草稿243/336与243/347、视觉 Red,Green,Blue,Yellow。
回退：停8081→恢复 `.runtime/production-before-fusion001.json`→原命令重启。其余FUSION-002+仍未上线。

### FUSION-002 首轮剖析（同日，已恢复生产）

用Strata自带 `STRATA_DECODE_TIMING=1 STRATA_VERIFY_PROFILE=1` 在8186隔离测量（profiling降速，只读占比）：
code384窗口15.86ms：verify13.44ms=84.7%（host per-layer0.70ms、CPU experts0.53ms），draft2.32ms=14.6%；
GPU stages12.68ms中routed-expert VRAM hits4.09ms=32.3%，其余分散在Q8/QKV GEMV、head、HC/router等。
1.47K prose窗口16.33ms：verify84.3%，draft15.1%，routed VRAM hits4.25ms=32.8%；cache命中98.9%。
Hipfire的verify int8-activation GEMV只有在该组件可替换时才有利：按声称组件1.22×，Amdahl总收益约
4.09×(1−1/1.22)=0.74ms/window→**约+4.9% decode**（上限全移除+34.8%），并非+22%。因此进入
“FUSION-002a限时布局/微基准”，不直接写/拷kernel；Strata已有 `native_mmvq_il` 部分路径，须先核实
routed-expert当前dtype与可能已有int8部分。剖析后生产已恢复：health loaded:true、draft head106299日志。
详报项目 `docs/FUSION-002-PROFILE.md` 与 `results/fusion-002-profile-*`。

### FUSION-002a：发现“要移植的 int8 小批量 GEMV”已经在现役，改用剩余热点

后续核查源码并抓实际 `STRATA_VERIFY_NODES=2` 图（原始节点计数在一次性隔离日志中，源码
commit `437f76a`）：`verify.cpp` 的 routed-expert VRAM-hit 调 `native_expert_grouped`，
激活已是 `block_q8_1`，`Fmt::dot` 走 `vec_dot_iq*_q8_1` + `ggml_cuda_dp4a`（RDNA3
`v_dot4_i32_i8`），gate/up 还用 `native_gu_fused_kernel` 融合 SwiGLU/下一层量化。
Hipfire 的 int8-activation 小批量 GEMV 与 Strata 的路径同类，不需要重复移植；其
MQ4G256V2布局不能直接用于 Strata 混合格式。实际 `native_experts.txt` 为每层混合：
gu IQ3_S×18/IQ2_S×9/IQ2_XXS×5/IQ2_XS×4/IQ3_XXS×3/IQ1_M×1，down IQ3_S×30/Q4_K×6/
IQ3_XXS×4（不是全 IQ3_XXS）；1-token窗口1453节点与此严格对应。结论：FUSION-002
收口为“已有能力，无需写重复kernel”；仅余 persistent grid、nontemporal load 等微思路，
要单独微基准。详报融合项目 `docs/FUSION-002-PROFILE.md`。

同一张图还暴露：每层有空的 `native_gu_multi_kernel`/`native_down_multi_kernel` 是
没有 PCIe miss 时也发射的第二个 grouped 调用，profile 中 `PCIe grp` 0.17+0.05ms
及 waitA/waitB 就是可动目标。另试 `STRATA_RDNA23=1`：AB轮A166.30/B180.27，反向
B165.63/A173.80，第二启动位置总更快，profile的 VRAM hits 3.64 vs3.56ms 无目标收益；
判定顺序噪声/不稳定，不采纳（融合项目 `docs/FUSION-007-RDNA23-NO-GO.md`）。

### FUSION-008：设备端 VRAM-hit planning 晋升（2026-12-15）

Strata 已有 `STRATA_VERIFY_DEVICE_HITS=1`：native pack、pcie_frac自动时，它把
pcie_frac置0（miss全由CPU pool算）、设备上规划hit组，去掉host plan/PCIe flag waits
及空PCIe expert发射。实验脚本 `strata-fusion/experiments/ab_env.py`；A为FUSION-001
后55开关现役配置，D仅加此env；每臂独立进程、丢弃式2K warmup、greedy。

- 首轮3prompt两向：AD A177.07→D180.23（+1.78%），DA D183.73→A180.57（+1.75%）。
- 对照profile（单独诊断，不作性能SLA）：code384稳态窗口15.86→15.40ms，GPU stages
  12.68→12.17ms；waitA GDN0.40→0.03、waitB+PCIe grp（GDN0.37/QSA0.25）消失，代价是
  GDN waitCPU0.14→0.41、plan+bell0.13→0.22等，净省约0.3–0.5ms/window。
- 扩大验证：四块各10条新prompt（英/中/代码/数学/8K/32K），顺序AD/DA/DA/AD；原始结果
  `strata-fusion/results/fusion-008-promotion-block1..4-*`。
  A/D各：175.26/184.17、176.12/182.56、175.74/185.78、179.52/181.84，**D 4/4胜**；
  块等权 **+3.94%**，20k块bootstrap95 **+2.24%–+5.40%**；合并40条 A176.66→D183.59
  tok/s（+3.92%）。短任务8条+2.84%；8K +12.92%、32K +5.78%（各4次，长上下文接受率
  也更高，别当纯kernel收益）。逐prompt均值9/10正，zh-autumn −4.21%。总草稿接受率
  A61.32%→D60.16%，不是靠多收草稿；A/B各40请求全成功无non-finite，两臂同配置跨进程
  greedy文本也不字节相同（既有MTP窗口行为），未宣称质量提升/字节等价。
- 晋升：根配置只加 `STRATA_VERIFY_DEVICE_HITS=1`，env55→56，SHA-256
  `1ef0f1bb…e14052`→`c2ac1bb04ea64909628075ceaff45d2bb535ef4b9ac5684c775fb69dbedbc466`；
  脱敏 example 同步；回退副本融合项目 `.runtime/production-before-fusion008.json`
  （gitignored，含真实密钥，勿外发）。10:56重启8081：health loaded:true；日志
  `STRATA_VERIFY_DEVICE_HITS=1 -> pcie_frac 0.00`、`planning VRAM expert hits on-device`、
  draft head106299；`_verify_service.py` exit0，decode189.6 tok/s、drafts240/371、视觉四色对。
- 边界：此路径依赖高专家缓存命中（本机稳态98.8–99.1%）；冷缓存/大量miss时CPU pool等待
  可能吞掉收益，未证。下一项 FUSION-003 的 HIP 缺口真实存在：`qsa_decode_attn_split`
  在 `__HIPCC__` 下直接返回false；先32K profile/微基准，再决定写WMMA split-K HIP原型。
  详报融合项目 `docs/FUSION-008-DEVICE-HITS.md`。

### 后续轮次（同日）：先量 attention，未盲目写 kernel；发射融合尝试不晋升

- **FUSION-003量化后暂缓。** 校正前提：`qsa_decode_attn_batch`本身已按64-cell
  `attn_chunk_q8_v3_kernel`分块写partial再merge，是有split-K的；CUDA-only的
  `qsa_decode_attn_split`只是另一种int8 mma路径。gfx11源码已有hi+lo FP16 WMMA的
  prompt attention（`prompt_attn_wmma_*`，含pair/quad），但不服务小T verify。实测
  当前56env配置在5.76K/22.84K实际token上下文：窗口14.23/14.93ms，其中10个QSA层的
  `attention`仅0.39/0.41ms（22.84K时**2.7%窗口**）；即便全免费，吞吐上限约**+2.8%**。
  QSA top-k=2048使它在32K不会像dense27B全注意力那样爆发，Hipfire +24–27%不可外推。
  故暂不写整套WMMA小T packed/partial kernel，等非top-k/更长上下文使占比≥10%再评。
  原始 `strata-fusion/results/fusion-002-profile-engine-long.log`，详报融合项目
  `docs/FUSION-003-ATTENTION-ROI.md`。profile开关会降速，仅用各stage绝对份额。
- **FUSION-009（FUSE_WAIT/FUSE_HITS/QFUSE_HC单独打开）未晋升。** RDNA23 master里
  带这些发射融合，但本fork现役没有；3prompt初筛 A182.70、E(FUSE_WAIT)186.93、
  G(两者)185.73、H(+QFUSE_HC)187.13看似+1.7～2.4%，10prompt块则 A185.39、
  E182.44(−1.59%)、G171.14(−7.69%)、H184.57(−0.44%)；early gains消失，不能把单轮
  的MTP接受/输出差异归因给融合。原始 `fusion-009-fusions-screen1-A-EFGH.json` /
  `fusion-009-fusions-tenprompt1-A-EGH.json`，详报融合项目
  `docs/FUSION-009-FUSION-FLAGS-NO-GO.md`。没有写根配置。
- 至此FUSION-002原有“待移植int8 GEMV”已确认为现役；FUSION-001/008是两项经独立
  进程与统计验证的现役收益，FUSION-003/007/009有明确数据后止损/否决；后续真正值得
  投入的是现役已用dp4a的routed-expert内核级微基准（persistent grid、nontemporal
  load ring等），源码分支仍干净，未有未经验证的开关进生产。

## 生产状态

FUSION-001+008现役。为A/B/profile暂停8081后已恢复；重启/验证日志在
`strata-fusion/results/`，health `loaded:true`。（FUSION-008复测 decode189.6 tok/s、
drafts240/371、视觉Red,Green,Blue,Yellow；后续profile/筛选后再次重启health通过。）
8184–8191端口/临时引擎已清理；含密钥临时config已删除且不入库。引擎源码与exe未改
（SHA-256 `63f06909…66014776`），回退只需恢复
配置并重启。项目、证据、脚本、结果和待办在 `D:\models\Qwen4-35B-A3B\strata-fusion\README.md`。
