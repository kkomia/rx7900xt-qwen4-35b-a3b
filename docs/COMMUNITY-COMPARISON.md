# 社区对比：RX 7900 XT 20 GB 上的 Qwen4-35B-A3B 部署算快还是算慢

更新：2026-12-15。范围：公开的 Qwen4-35B-A3B / RDNA3（RX 7900 XT/XTX）报告与本机实测。
这不是统一评测；每条都标出配置、日期/卡片/工具差异。**数字只在相近场景下作量级参考，
不能把不同量化/KV/OS/上下文的峰值拼成排行榜。**

## 结论

**我们的部署在“RX 7900 XT 20 GB + Windows 原生 + 开源通用 Strata 引擎 + OpenAI兼容
单槽服务”条件下属于公开社区第一梯队：decode 170–190 tok/s，prefill约1.7–5.3K tok/s
（取决于上下文/测量口径），不是慢车；但不是绝对第一，也不是每个 workload 最快。**

- 相对多数公开的官方/Windows/4-bit级 XTX报告（约86–163 tok/s），我们20GB卡的现役
  标准读数还略高；这是调优后的wave32 fork、专用Qwen4 hipBLASLt表、56个开关和本机
  FUSION工作的结果，不是“A卡天然慢”。
- 社区有更快的单项：同卡 Linux实验PR #9476 在edit-style(prompt-lookup)报332.5，
  同卡自研引擎部分code decode约190+，XTX24GB未合并实验分支报232–288。它们分别依赖
  lookup窗口、专用实现/Q4_0 KV或更大24GB卡/未合并代码，不是我们这套配置的同条件对照。
- 我们的突出点是**组合**：20GB、原生Windows、int8 KV、524K配置、视觉CPU、普通生成和
  长上下文可用；同时保留每个优化的独立A/B与回退，未以牺牲KV精度换速度。

## 本机现在是什么水平

硬件：RX 7900 XT 20 GB（gfx1100）、Ryzen 7 9800X3D、48 GB DDR5、Windows。
引擎：自编译 AlligatorDan/Strata-7900XTX `b9369a90`（报告0.1.75.2，官方0.1.76 runtime）。
配置：Qwen4-35B-A3B GSQ混合IQ3 pack、int8 KV —kv-resident32768、单槽、--max-context
524288、--prefill12288、MTP --spec4、通用draft词表106299 ids、FUSION-008设备端hit规划；
env共56项。

### 最新标准服务读数（FUSION-001+008后）

`scripts/bench-metrics.py` 对生产端点单轮刷新，SSE、并发1、每档1预热+5计分、每请求唯一
prompt。源：[`results/bench-metrics-after-fusion008.json`](../results/bench-metrics-after-fusion008.json)。

| 目标ISL/OSL | 实际prompt均值 | TTFT p50 | TPOT | decode均值 | 输出吞吐 | 引擎prefill |
|---|---:|---:|---:|---:|---:|---:|
| 512/256 | 395 | 241ms | 5.62ms | 178.3 tok/s | 152.1 | 1679 tok/s |
| 2048/256 | 1478 | 473ms | 5.91ms | 169.6 | 129.1 | 3195 |
| 8192/256 | 5790 | 1401ms | 5.71ms | 176.3 | 89.6 | 4227 |
| 16384/256 | 11457 | 2637ms | 5.86ms | 170.6 | 61.9 | 4383 |
| 2048/1024 | 1475 | 484ms | 5.42ms | 184.8 | 169.8 | 2873 |

五档decode均值175.9 tok/s。此表是一次晋升后的绝对刷新，不是同一时刻配对；历史换表后、
FUSION前快照均值170.8，仅趋势参考，不能把差全归因于融合。

### 更可靠的调优证据（非社区横比）

- FUSION-001草稿词表：四块新prompt、顺序AB/BA/BA/AB，配对 **+5.27%**，95% CI
  [+4.67%,+5.89%]，4/4块B胜；短任务+4.36%，8K/32K平均+9.58%。
- FUSION-008设备端hit规划：四块新prompt、顺序AD/DA/DA/AD、每臂40请求，A176.66→
  D183.59 tok/s，**+3.94%**，块bootstrap95% CI [+2.24%,+5.40%]，4/4块D胜；短任务
  +2.84%，8K+12.92%，32K+5.78%（长样本各4次，受接受率影响大）。草稿接受率
  A61.32%→D60.16%，不靠多接受草稿。
- 固定prompt热调优表（PR#9769）配对：4K/16K/64K prefill 3741/4779/5269 tok/s；
  升级表前为3451/4308/4602（+8.4%/+10.9%/+14.5%），decode噪声内。
- 单次生产验证（FUSION-008重启后）：`_verify_service.py` exit0，decode189.6 tok/s、
  drafts240/371、视觉`Red, Green, Blue, Yellow`。
- 长上下文边界：64K针检索两针全对；约222K有一次222562 token成功（prefill3475 tok/s、
  decode164 tok/s、两针召回），另一次222433 token在约47s后503报
  `prefill copy_i32: unspecified launch failure`。所以524K是配置能力，**>64K当前不能称稳定**；
  这也削弱了我们相对社区在“稳定超长上下文”上的宣称。

## 社区数据（公开，按时间/卡/条件）

### RX 7900 XT 20GB（最相关）

| 来源 | 日期/条件 | 公开结果 | 怎么看 |
|---|---|---|---|
| [我们给Strata的#9186](https://github.com/Niko1221/Strata/issues/9186) | 12-10、Win、GSQ、int8、53env（FUSION前） | short 172–181；222,562 token prefill 3475、decode164、两针正确 | 自己的报告，不是独立复现；现役经FUSION后标准读数见上 |
| [Strata PR #9476](https://github.com/Niko1221/Strata/pull/9476) | 12-10左右、Linux、UD-IQ4_XS、lookup16 sizes10/12/16、PR实验开关 | short **176.3**；edit **332.5**（4启动均值；未开时163.2/282.7） | 同卡最亮眼的编辑型数字；PR未合并、开关默认关，prompt-lookup窗口与质量门是专门优化；提示我们纯MTP路线不是所有任务最快 |
| [Theblackcat98/rdna3-qwen4-opt](https://github.com/Theblackcat98/rdna3-qwen4-opt) | README截至12-07、同卡、UD-IQ4_XS、**KV q4_0**、作者自报 | 调优Vulkan MTP2：code136–142/prose96–109；Wave2 HIP code181–194/prose136–178 @64K–256K | 自研引擎，强decode但`pp512`仅约1203–1369，显著慢于我们prefill；KV更小（我们quality理由选int8：文档KL0.0070 vs q4_0 0.0113），非同质量/同通用性 |
| [Strata #8007](https://github.com/Niko1221/Strata/issues/8007) | 12-04、mja00自报XTX写成“7900XT24GB”型号/容量疑有误、Compact.strata、MTP K2 | 约134 tok/s；N3 verify profile19.47ms | 旧版/不同包；容量疑点未核实，不能当20GB严格样本 |
| [Hipfire beta 本机部署](HIPFIRE-WINDOWS-DEPLOY-2026-12-15.md) | 12-15、本机20GB Win、官方MQ4、beta a4a3c354 | AR36.8、MTP50.8–51.7 tok/s | 同一张卡实测；Hipfire在20GB Windows的35B路径尚远慢，gfx1100 35B PR尚未合并；不能由Hipfire27B的gfx1100成绩外推 |

### RX 7900 XTX 24GB（同架构、更大显存；只作参照）

| 来源 | 条件 | 公开结果 | 怎么看 |
|---|---|---|---|
| [Strata PR #7830](https://github.com/Niko1221/Strata/pull/7830) / 12-04 | 早期Qwen4 bring-up、UD-IQ3_XXS、Linux | short **162.7**（143.4–189.3）；prefill2.57/3.13/3.20K @4K/16K/32K | 我们的短答/ prefill处于或高于其量级；XTX官方早期版本不是天花板 |
| [PR #9371](https://github.com/Niko1221/Strata/pull/9371) / 12-10 | Win11、TheRock10.2、UD-Q4_K_M、131K、int8 | short **117.0**；4K prefill3689 | Windows基线较低，仍低于我们当前；量化/上下文不同 |
| [PR #9460](https://github.com/Niko1221/Strata/pull/9460) & [PR #9463](https://github.com/Niko1221/Strata/pull/9463) / 12-11–12 | Linux、UD-Q4_K_M、262K；hipBLASLt表关/开 | short **114.0/123.8**；PR9463 128-token decode116→86；prefill3420–4059 | 更长的128-token答案、不同量化；他们的表无 measurable effect，我们的Qwen4专用表有小幅稳定收益 |
| [Strata #9405](https://github.com/Niko1221/Strata/issues/9405) / 12-10 | Win11、官方0.1.76 Balanced `.strata`、int8、--vram-reserve3000 | short **134.6**；prefill1.9–2.3K；262K只有13.7–18.1 tok/s | 官方开箱均衡不是速度极限；大reserve/缓存取舍很重要；我们自编译调优路线明显更快 |
| [Strata #9039](https://github.com/Niko1221/Strata/issues/9039) / 12-08前后 | XTX24GB、MTP spec5、作者私有fork多项未合并 | **232→288 tok/s**；基线主线约170；同卡长prefill3.6→5.3–5.8K | 当前看到的高端前沿，但24GB、私有/未合并、prompt/质量口径需逐项复核；说明我们仍有空间，不能自称第一 |
| [Strata #9571](https://github.com/Niko1221/Strata/issues/9571) / 12-11 | Win XTX、官方q4-lite Balanced异常 | 5–7 tok/s，同版本其他报告75–112 | 已知Windows显存配置/准入异常，不是正常能力；也说明Windows部署参差、我们稳定跑通有工程价值 |

其他聚合站（如 llm-bench.io）的552 tok/s峰值混合了其他GPU/工具，无法作为RDNA3同条件
比较；不采用。早期[Hipfire社区记录](HIPFIRE-COMMUNITY-2026-12-14.md)和
[12-14巡查](COMMUNITY-2026-12-14.md)保留当时快照。

## 按维度判断

| 维度 | 判断 |
|---|---|
| 普通/短decode | **快，第一梯队**。现役标准169.6–184.8、独立A/B平均183.6；同卡公开176.3/181–194、旧多卡官方114–163。没有证据说我们落后 |
| 长上下文decode | **中上但证据不如短答**。22.8K内部profile有QSA效率；社区XTX24GB有116→86（Q4KM）、163@256K（IQ4_XS）、181–194自研；我们252K旧测124.1，当前未做FUSION后的统一长扫。不能只报优势 |
| prefill | **强项**。Qwen4专用表后4K/16K/64K热测3.7/4.8/5.3K；社区官方2.6–4.2K、专用引擎约1.2–1.4K。XTX实验分支可达5.3–7.4K，所以不是绝对第一 |
| 量化/质量 | 我们GSQ混合IQ3+int8 KV，强调质量/容量平衡；别人的UD-IQ4_XS或Q4_0 KV不可直接当更差，需KL/任务评测评。未跑全量质量基准是全社区共同限制，不作“更好质量”宣称 |
| 工程/可复现 | **强**：同卡同prompt独立进程A/B、原始JSON、回退配置、构建记录、验证脚本。这是相对很多单次自报结果的优势；但>64K故障未解是明确短板 |

一句话：**已经快到能让“A卡跑AI不行”的说法站不住，尤其是在20GB消费卡+Windows上；
但这是调优到第一梯队，不是绝对冠军，更不是可以停止实验的终点。**
