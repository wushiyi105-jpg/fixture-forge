# 测试样本

6 行由种子 42 生成，可复现。

- **行数**：6
- **字段**：5
- **种子**：42

## 生成预览
| order_id | amount | created | email | note |
| --- | --- | --- | --- | --- |
| ID-42-001 | 839.10 | 2026-02-01 | user421@example.com | note sample 1 |
| ID-42-002 | 183.89 | 2026-12-04 | user422@example.com | note sample 2 |
| ID-42-003 | 114.95 | 2026-10-14 |  |  |
| ID-42-004 | 305.95 | 2026-09-20 |  |  |
| ID-42-005 | 852.81 | 2026-12-18 | user425@example.com | note sample 5 |
| ID-42-006 | 365.63 | 2026-01-25 | user426@example.com | note sample 6 |

## 边界提示
- 空值按 nullable 列随机出现；无效行需另选场景。
- 同一 schema 与种子输出一致。
