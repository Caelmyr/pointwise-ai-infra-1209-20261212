# 冷却回路诊断接口

## 共性

CLI 使用 `python3 -m flowguard op ACTION JSON`，HTTP 使用 `POST /api/ACTION`。写操作可带 ledger `generation` 做版本检查，响应返回提交后的 generation 与 result。

## 配置与采集

`configure` 接收 `config` 对象：

- `loop`：冷却回路标识。
- `header`：泵主管标识。
- `zones`：分区名称。
- `baseline_generation`：正常基线代次。
- `tolerance_bps`：允许的工程偏差。

`upload` 接收 `receipt`：

```json
{
  "loop": "loop-alpha",
  "header": "pump-west",
  "zone": "north",
  "source": "primary",
  "generation": 2,
  "header_generation": 2,
  "chunks": [[
    {"sample": 0, "elapsed": 0,
     "pressure": 125, "flow": 1000, "valve": 50}
  ]]
}
```

`source` 为 `primary` 或 `clamp`。样本必须落在 100 单位周期网格，相同 sample 重复且内容一致时合并，内容冲突时拒收。相同 source、zone、generation 只能对应一份收据；较低 generation 不能覆盖较新收据。

## 基线与诊断

`baseline` 接收 `source` 与 `measurement_generation`，为每个声明分区生成稳健能力概要和证据摘要。

`diagnose` 接收 `event_generation` 与可选 `baseline`。它只比较相同回路、区域和代次的证据，输出每个分区的主采集偏差、独立复核偏差、状态和共同告警组。状态为 `stable`、`unresolved`、`falsified` 或 `confirmed`。诊断输出 evidence bundle，bundle 分别列出有独立证据的区域、未决区域、确认漂移区域和共同偏移组，并只说明策略是否可考虑，不替操作员选择策略。

## 工单

`dispatch` 接收 `request` 和 `diagnosis`。工单绑定区域、证据摘要、诊断摘要、主管 generation 与采集来源。现有统一派发可处理所有区域都需要分流，或所有区域都可释放的状态；混合状态必须由实现采用一致的换证策略。

`orders` 读取全部或指定 request 的工单。活动工单必须指向存在的证据和诊断；失败派发不能改变已有活动工单。

## 读取

- `status`：各分区最新主/独立采集代次、活动范围与请求。
- `diagnosis`、`evidence`：按摘要读取完整记录。
- `inventory`：主采集与独立复核的 generation 清单。
- `history`：按 ledger generation 读取提交事件。
- `integrity`：检查基线、诊断、证据和工单引用。

HTTP 同时提供 `GET /healthz` 与 `GET /routes`。
