# FlowGuard 设计

冷却水系统由同一泵主管向多个分区供水。现场在线采集和独立维护卡使用不同测量链路；同一分区在主管压力代次变化后出现能力下降，既可能来自真实阀门或流量变化，也可能来自共同测量链路偏移。FlowGuard 把数值诊断与分区工单分开保存，避免一份正确 correlation 自动关闭所有未复核区域。

| 子系统 | 职责 | 入口 |
|---|---|---|
| intake | 校验回路、区域、来源、代次和样本周期 | configure、upload |
| baseline | 形成稳健分区能力基线 | baseline |
| drift | 比较主采集和独立复核证据 | diagnose |
| evidence | 组织直接、未决、确认和共同告警范围 | diagnose |
| dispatch | 创建与校验分区分流/释放工单，执行固定换证策略 | dispatch、orders |
| reconcile | 检查候选采用范围及后续复核义务 | 工单决策支持 |
| policy | 声明本构建固定的混合证据采用策略 | 所有派发路径 |
| ledger | 原子保存采集、基线、诊断、证据、工单与义务 | 所有写操作 |

数据依赖为 `intake → baseline → drift → evidence → dispatch/reconcile`。ledger 只保存经过前置模块校验的不可变记录，并在单个 SQLite `BEGIN IMMEDIATE` 事务中完成状态校验、工单取消/新增、义务更新与事件追加。

主采集与独立维护卡保留不同 source 身份。分区 profile 记录样本数、稳健中心、上下带和极值；诊断记录每个区域的来源摘要和状态，不把不同 source 的样本合并成一个 profile。主管 generation 同时进入诊断和工单，避免换泵配置后复用旧结论。

混合证据的采用策略是 `flowguard.policy.ADOPTION_POLICY`，不经过请求载荷。`dispatch` 先用存储的不可变收据重放同一基线，确认提交的 diagnosis handle 仍对应当前证据与最高主管 generation，再执行策略。`header-release` 的取消与新建在同一事务内完成：旧票据保留为 `cancelled` 并通过 `superseded_by` 指向新票据；仅由共同证据释放的区域写入 `open` 复核义务，在该区域自身 clamp 证据出现后由后续派发置为 `satisfied`。

工单记录 zone、kind、status、policy、evidence、diagnosis、header generation、measurement generation 和 source handle，因此工单永远能说明它覆盖哪个区域、依据哪份证据、采用哪一代主管读数。活动工单若引用不存在或已错配的证据，完整性检查失败。重启从同一 SQLite 状态恢复工单、活动范围与未结义务。
