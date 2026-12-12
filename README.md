# FlowGuard 冷却回路诊断台

    PYTHONPATH=src python3 -m unittest discover -s tests -v
    PYTHONPATH=src python3 -m flowguard demo
    PYTHONPATH=src python3 -m flowguard bench --size 2048 --repeats 8
    PYTHONPATH=src python3 -m flowguard fuzz --size 83 --rounds 16

FlowGuard 接收数据中心冷却回路中多个分区的压力、流量和阀门开度样本，按主采集与独立维护卡两个来源保存证据。工作台形成分区能力基线，比较后续样本，区分仪表共同偏移、真实流量变化和尚未复核的告警，并把结论交给分区切流工单。

运行环境为 Python 3.11 标准库。账本使用 SQLite WAL 保存全部采集代次、基线、诊断、证据、工单和复核义务。`demo` 使用临时账本跑通共同告警、两张分流单、北区独立复核、混合证据换证和重启读回；`bench` 输出诊断吞吐、P95 与峰值内存；`fuzz` 用固定种子重切样本并检查诊断摘要与采用的工单范围稳定。

## 混合证据策略

工作台固定采用 `header-release` 策略。策略属于本构建，不是请求字段：`dispatch` 只接受 `request` 与 `diagnosis`，调用方无法在一次请求里在两种策略间切换，`status`、`orders` 与每张新工单都会公开实际采用的范围、证据摘要、主管 generation 与读数代次。

当北区由独立维护卡证伪、南区尚未复核时：

- 诊断给出 `north=falsified`、`south=unresolved`，共同偏移组覆盖两区。
- 一次 `dispatch` 在同一 SQLite 事务内取消两区原有的活动分流工单（`superseded_by` 指向新票据），并为两区写入引用同一 event 证据、当前主管 generation 与代次 2 的 release 工单。
- 南区由共同证据释放，因此账本为它保留一条 `open` 的独立复核义务；只有该分区自身取得 clamp 证据后，下一次派发才会把义务置为 `satisfied`。
- 若诊断引用的 handle 已不再匹配当前证据或主管 generation，派发整体失败并保留原活动工单，不会误关未复核区域或领取过期工单。

## 操作

    PYTHONPATH=src python3 -m flowguard --db /tmp/flow.db op status
    PYTHONPATH=src python3 -m flowguard --db /tmp/flow.db op integrity
    PYTHONPATH=src python3 -m flowguard --db /tmp/flow.db serve --host 127.0.0.1 --port 8080

`GET /healthz` 返回服务状态，`GET /routes` 列出业务 POST 操作。字段、策略后果和工单约束见 [接口说明](docs/SPEC.md)，统计与持久化职责见 [设计文档](docs/DESIGN.md)。

## 可选容器运行

    docker compose up --build

容器只启动一个 HTTP 服务，账本写入命名卷，宿主机默认监听 24480。
