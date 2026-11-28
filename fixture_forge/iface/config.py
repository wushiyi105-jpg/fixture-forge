"""产品配置：文案、字段、样例和主题只在这里改。"""

PRODUCT = {
  "name": "Fixture Forge",
  "scope": "local",
  "slug": "fixture-forge",
  "pkg": "fixture_forge",
  "cn": "样本工坊",
  "kicker": "固定种子可复现的测试样本",
  "headline": "同一个种子，永远生成同一批假数据。",
  "deck": "按字段 schema 和边界场景生成 CSV；正常、边界和故意无效的行分别标出，可把失败点一起交付。",
  "action": "生成测试样本",
  "steps": [
    "定义字段",
    "选边界与种子",
    "导出样本和期望"
  ],
  "fields": [
    {
      "name": "schema",
      "label": "字段（field,type,nullable）",
      "rows": 6
    },
    {
      "name": "seed",
      "label": "随机种子",
      "rows": 1
    },
    {
      "name": "count",
      "label": "生成行数",
      "rows": 1
    }
  ],
  "sample": {
    "schema": "field,type,nullable\norder_id,id,no\namount,amount,no\ncreated,date,no\nemail,email,yes\nnote,text,yes",
    "seed": "42",
    "count": "6"
  },
  "theme": {
    "bg": "#eceef2",
    "surface": "#fbfcff",
    "ink": "#252b38",
    "muted": "#6b7280",
    "line": "#d4d9e2",
    "accent": "#3f5f9b",
    "accent2": "#a06a2c",
    "radius": "8px",
    "font": "system-ui, sans-serif",
    "serif": "Georgia, serif"
  },
  "layout": "split"
}
