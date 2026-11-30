"""业务错误。Web、CLI、导出都从这里拿到可解释的失败原因。"""
from __future__ import annotations


class DomainError(ValueError):
    """用户可纠正的输入或生成错误。"""


class NotFound(LookupError):
    """模板或运行记录不存在。"""


class StaleRevision(RuntimeError):
    """编辑基于旧 revision，不能覆盖已保存的模板。"""

    def __init__(self, current_revision: int, submitted_revision: int | None) -> None:
        self.current_revision = int(current_revision)
        self.submitted_revision = submitted_revision
        super().__init__(f"模板已经更新到 revision {self.current_revision}")


__all__ = ["DomainError", "NotFound", "StaleRevision"]
