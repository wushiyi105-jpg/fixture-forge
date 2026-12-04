"""产品配置：文案、样例、字段与视觉变量只在这里改。"""
from __future__ import annotations

from typing import Any

from fixture_forge.domain.schema import KIND_CODES, KIND_LABELS, SCENARIO_KINDS, TYPE_LABELS

PRODUCT: dict[str, Any] = {
    "name": "Fixture Forge",
    "cn": "样本工坊",
    "version": "0.1.11",
    "scope": "local",
    "slug": "fixture-forge",
    "pkg": "fixture_forge",
    "kind": "fixture-forge",
    "kicker": "固定种子可复现的验收样本",
    "headline": "把失败样本，一起交付。",
    "deck": "从字段规格到边界场景，生成正常、边界和故意无效的行；每一行都带期望错误和可追溯的清单。",
    "action": "生成样本包",
    "steps": ["定义字段规格", "挑边界与种子", "导出样本与期望"],
    "fields": [
        {"name": "schema_name", "label": "模板名称", "type": "text"},
        {"name": "schema_text", "label": "字段规格", "type": "textarea"},
        {"name": "scenario_text", "label": "边界场景", "type": "textarea"},
        {"name": "seed", "label": "随机种子", "type": "number"},
        {"name": "count", "label": "正常行数", "type": "number"},
        {"name": "test_goal", "label": "这次要验证什么", "type": "text"},
    ],
    "sample": {
        "schema_name": "订单验收样本",
        "schema_text": (
            "field,type,nullable,unique,min,max,enum,label\n"
            "order_id,id,no,yes,,,,订单号\n"
            "customer,name,no,no,,,,客户\n"
            "email,email,yes,no,,,,邮箱\n"
            "amount,decimal,no,no,0.01,999999.99,,金额\n"
            "ordered_on,date,no,no,,,,下单日期\n"
            "status,enum,no,no,,,new|paid|refunded,状态\n"
            "note,text,yes,no,,,,备注"
        ),
        "scenario_text": (
            "email|nullable_empty|邮箱可空\n"
            "order_id|duplicate_value|重复订单号|unique\n"
            "ordered_on|invalid_date|不存在的日期|date\n"
            "amount|extreme_value|上限金额\n"
            "amount|over_max|超过上限|max\n"
            "customer|required_empty|必填客户为空|required"
        ),
        "seed": "20261201",
        "count": "8",
        "test_goal": "验证金额上限、重复订单号和非法日期会被期望捕获。",
    },
    "theme": {
        "bg": "#eef0e9",
        "surface": "#fbfcf7",
        "ink": "#202a24",
        "muted": "#5f6b62",
        "line": "#d2d9cf",
        "accent": "#2f5d50",
        "accent2": "#a9632a",
        "radius": "12px",
        "font": "Noto Sans SC, Source Han Sans SC, system-ui, sans-serif",
        "serif": "Noto Serif SC, Songti SC, Georgia, serif",
    },
    "layout": "split",
    "kind_codes": KIND_CODES,
    "kind_labels": KIND_LABELS,
    "scenario_kinds": SCENARIO_KINDS,
    "type_labels": TYPE_LABELS,
    "sample_label": "订单验收样本",
    "author": "罗之之",
    "author_phone": "15071889700",
    "support": "本地单机 · 数据留在本机",
}

__all__ = ["PRODUCT"]
