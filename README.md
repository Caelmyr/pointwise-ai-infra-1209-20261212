# FlowGuard 冷却回路诊断台

    PYTHONPATH=src python3 -m unittest discover -s tests -v
    PYTHONPATH=src python3 -m flowguard demo
    PYTHONPATH=src python3 -m flowguard bench --size 2048 --repeats 8
    PYTHONPATH=src python3 -m flowguard fuzz --size 83 --rounds 16

FlowGuard 接收数据中心冷却回路中多个分区的压力、流量和阀门开度样本，按主采集与独立维护卡两个来源保存证据。工作台形成分区能力基线，比较后续样本，区分仪表共同偏移、真实流量变化和尚未复核的告警，并把结论交给分区切流工单。

运行环境为 Python 3.11 标准库。账本使用 SQLite WAL 保存全部采集代次、基线、诊断、证据和工单。`demo` 使用临时账本跑通共同告警、两张分流单、北区独立复核和重启读回；`bench` 输出诊断吞吐、P95 与峰值内存；`fuzz` 用固定种子重切样本并检查诊断摘要稳定。

## 操作

    PYTHONPATH=src python3 -m flowguard --db /tmp/flow.db op status
    PYTHONPATH=src python3 -m flowguard --db /tmp/flow.db op integrity
    PYTHONPATH=src python3 -m flowguard --db /tmp/flow.db serve --host 127.0.0.1 --port 8080

`GET /healthz` 返回服务状态，`GET /routes` 列出业务 POST 操作。字段和工单约束见 [接口说明](docs/SPEC.md)，统计与持久化职责见 [设计文档](docs/DESIGN.md)。

## 可选容器运行

    docker compose up --build

容器只启动一个 HTTP 服务，账本写入命名卷，宿主机默认监听 24480。
