"""SQLite 适配器：旧记录、模板、场景和运行。业务层不导入这里。"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

from sqlalchemy import JSON, DateTime, String, create_engine, delete, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from fixture_forge.domain.errors import DomainError, NotFound, StaleRevision

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv("FIXTURE_FORGE_DB", str(ROOT / "data" / "fixture-forge.db")))


class Base(DeclarativeBase):
    pass


class Record(Base):
    __tablename__ = "records"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    kind: Mapped[str] = mapped_column(String(48), index=True)
    status: Mapped[str] = mapped_column(String(16), default="ok")
    fields: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FixtureSchema(Base):
    __tablename__ = "fixture_schemas"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(300), default="")
    version: Mapped[int] = mapped_column(default=1)
    revision: Mapped[int] = mapped_column(default=1)
    fields: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FixtureScenario(Base):
    __tablename__ = "fixture_scenarios"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    schema_id: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    field: Mapped[str] = mapped_column(String(40), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    expected_code: Mapped[str] = mapped_column(String(40), default="")
    position: Mapped[int] = mapped_column(default=1)


class FixtureRun(Base):
    __tablename__ = "fixture_runs"
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    schema_id: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    schema_version: Mapped[int] = mapped_column(default=1)
    seed: Mapped[int] = mapped_column(default=0)
    row_count: Mapped[int] = mapped_column(default=0)
    scenario_count: Mapped[int] = mapped_column(default=0)
    test_goal: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(16), default="ok")
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(
    f"sqlite:///{DB_PATH}",
    future=True,
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


def init_db() -> None:
    Base.metadata.create_all(engine)


class ReviewConflict(DomainError):
    """复核备忘录保存时乐观锁冲突；current 为库内当前 revision。"""

    def __init__(self, current: int) -> None:
        super().__init__("这份复核记录已被更新；请核对后再保存。")
        self.current = current


class SqlStore:
    """兼容旧记录与 AI 草稿的最小存储。"""

    def save(self, kind: str, status: str, fields: dict[str, Any], result: dict[str, Any], record_id: str) -> str:
        with SessionLocal.begin() as db:
            if db.get(Record, record_id) is not None:
                return record_id
            db.add(Record(id=record_id, kind=kind, status=status, fields=fields, result=result))
        return record_id

    def get(self, record_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(Record, record_id)
            if row is None:
                return None
            return {
                "id": row.id,
                "kind": row.kind,
                "status": row.status,
                "fields": row.fields,
                "result": row.result,
                "created_at": row.created_at.isoformat(),
            }

    def list(self, kind: str, limit: int = 20) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(
                select(Record).where(Record.kind == kind).order_by(Record.created_at.desc()).limit(limit)
            ).all()
            return [
                {
                    "id": r.id,
                    "status": r.status,
                    "summary": r.result.get("summary", ""),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]

    # AI 复核台：复核记录持久化（kind=fixture-review）。
    def save_review(self, result: dict[str, Any]) -> str:
        review_id = result.get("review_id") or f"RV-{uuid4().hex[:8].upper()}"
        result["review_id"] = review_id
        result["revision"] = 1
        fields = {"source_schema_id": result.get("source_schema_id", "")}
        with SessionLocal.begin() as db:
            if db.get(Record, review_id) is not None:
                return review_id
            db.add(Record(id=review_id, kind="fixture-review", status="ok", fields=fields, result=result))
        return review_id

    def get_review(self, review_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(Record, review_id)
            if row is None or row.kind != "fixture-review":
                return None
            result = dict(row.result or {})
            result["revision"] = int(result.get("revision", 1))
            return {
                "id": row.id,
                "fields": row.fields,
                "result": result,
                "revision": result["revision"],
                "created_at": row.created_at.isoformat(),
                "updated_at": row.updated_at.isoformat(),
            }

    def update_review(
        self,
        review_id: str,
        expected_revision: int,
        memo_body: str,
        edited_at: str,
    ) -> dict[str, Any]:
        with SessionLocal.begin() as db:
            row = db.get(Record, review_id)
            if row is None or row.kind != "fixture-review":
                raise NotFound(f"复核记录 {review_id} 不存在")
            result = dict(row.result or {})
            current = int(result.get("revision", 1))
            if int(expected_revision) != current:
                raise ReviewConflict(current)
            memo = dict(result.get("memo") or {})
            memo["body"] = memo_body
            memo["edited_at"] = edited_at
            result["memo"] = memo
            result["revision"] = current + 1
            changed = cast(CursorResult[Any], db.execute(
                update(Record)
                .where(
                    Record.id == review_id,
                    Record.kind == "fixture-review",
                    Record.result["revision"].as_integer() == current,
                )
                .values(result=result, updated_at=datetime.now(timezone.utc))
            ))
            if changed.rowcount != 1:
                fresh = db.get(Record, review_id)
                latest = int(dict(fresh.result or {}).get("revision", 1)) if fresh is not None else current
                raise ReviewConflict(latest)
            return {"id": review_id, "result": result, "revision": current + 1}


def _iso(value: datetime | None) -> str:
    return value.isoformat() if value else ""


class SqlWorkspace:
    """模板与运行的 SQLite 实现。所有写入都在短事务里完成。"""

    def list_schemas(self, limit: int = 20) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            rows = db.scalars(select(FixtureSchema).order_by(FixtureSchema.updated_at.desc()).limit(limit)).all()
            return [self._schema_summary(db, row) for row in rows]

    def get_schema(self, schema_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(FixtureSchema, schema_id)
            if row is None:
                return None
            return self._schema_dict(db, row)

    def get_schema_or_raise(self, schema_id: str) -> dict[str, Any]:
        item = self.get_schema(schema_id)
        if item is None:
            raise NotFound("模板不存在")
        return item

    def create_schema(
        self,
        name: str,
        description: str,
        fields: list[dict[str, Any]],
        scenarios: list[dict[str, Any]],
    ) -> dict[str, Any]:
        schema_id = uuid4().hex[:12]
        now = datetime.now(timezone.utc)
        with SessionLocal.begin() as db:
            db.add(FixtureSchema(
                id=schema_id,
                name=name[:80] or "未命名字段表",
                description=description[:300],
                version=1,
                revision=1,
                fields=fields,
                created_at=now,
                updated_at=now,
            ))
            for position, item in enumerate(scenarios, start=1):
                db.add(FixtureScenario(
                    id=uuid4().hex[:12],
                    schema_id=schema_id,
                    field=str(item["field"])[:40],
                    kind=str(item["kind"])[:40],
                    label=str(item.get("label") or item["kind"])[:80],
                    expected_code=str(item.get("expected_code") or "")[:40],
                    position=position,
                ))
        return self.get_schema_or_raise(schema_id)

    def update_schema(
        self,
        schema_id: str,
        name: str,
        description: str,
        fields: list[dict[str, Any]],
        scenarios: list[dict[str, Any]],
        base_revision: int | None,
    ) -> dict[str, Any]:
        with SessionLocal.begin() as db:
            row = db.get(FixtureSchema, schema_id)
            if row is None:
                raise NotFound("模板不存在")
            if base_revision is not None and int(base_revision) != row.revision:
                raise StaleRevision(row.revision, base_revision)
            row.name = name[:80] or row.name
            row.description = description[:300]
            row.fields = fields
            row.revision = row.revision + 1
            row.updated_at = datetime.now(timezone.utc)
            db.execute(delete(FixtureScenario).where(FixtureScenario.schema_id == schema_id))
            for position, item in enumerate(scenarios, start=1):
                db.add(FixtureScenario(
                    id=uuid4().hex[:12],
                    schema_id=schema_id,
                    field=str(item["field"])[:40],
                    kind=str(item["kind"])[:40],
                    label=str(item.get("label") or item["kind"])[:80],
                    expected_code=str(item.get("expected_code") or "")[:40],
                    position=position,
                ))
        return self.get_schema_or_raise(schema_id)

    def save_run(
        self,
        schema_id: str,
        schema_version: int,
        seed: int,
        row_count: int,
        scenario_count: int,
        test_goal: str,
        status: str,
        result: dict[str, Any],
    ) -> dict[str, Any]:
        run_id = uuid4().hex[:12]
        with SessionLocal.begin() as db:
            db.add(FixtureRun(
                id=run_id,
                schema_id=schema_id,
                schema_version=schema_version,
                seed=seed,
                row_count=row_count,
                scenario_count=scenario_count,
                test_goal=test_goal[:300],
                status=status,
                result=result,
                created_at=datetime.now(timezone.utc),
            ))
        return self.get_run_or_raise(run_id)

    def list_runs(self, limit: int = 20, schema_id: str | None = None) -> list[dict[str, Any]]:
        with SessionLocal() as db:
            query = select(FixtureRun).order_by(FixtureRun.created_at.desc()).limit(limit)
            if schema_id:
                query = query.where(FixtureRun.schema_id == schema_id)
            rows = db.scalars(query).all()
            return [self._run_summary(row) for row in rows]

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with SessionLocal() as db:
            row = db.get(FixtureRun, run_id)
            if row is None:
                return None
            return self._run_dict(row)

    def get_run_or_raise(self, run_id: str) -> dict[str, Any]:
        item = self.get_run(run_id)
        if item is None:
            raise NotFound("运行记录不存在")
        return item

    def latest_schema_id(self) -> str | None:
        with SessionLocal() as db:
            row = db.scalars(select(FixtureSchema).order_by(FixtureSchema.updated_at.desc()).limit(1)).first()
            return row.id if row else None

    def _schema_summary(self, db: Session, row: FixtureSchema) -> dict[str, Any]:
        scenario_count = len(db.scalars(select(FixtureScenario).where(FixtureScenario.schema_id == row.id)).all())
        return {
            "id": row.id,
            "name": row.name,
            "description": row.description,
            "version": row.version,
            "revision": row.revision,
            "field_count": len(row.fields or []),
            "scenario_count": scenario_count,
            "updated_at": _iso(row.updated_at),
        }

    def _schema_dict(self, db: Session, row: FixtureSchema) -> dict[str, Any]:
        scenarios = db.scalars(
            select(FixtureScenario)
            .where(FixtureScenario.schema_id == row.id)
            .order_by(FixtureScenario.position)
        ).all()
        return {
            "id": row.id,
            "name": row.name,
            "description": row.description,
            "version": row.version,
            "revision": row.revision,
            "fields": row.fields or [],
            "scenarios": [
                {
                    "field": item.field,
                    "kind": item.kind,
                    "label": item.label,
                    "expected_code": item.expected_code,
                }
                for item in scenarios
            ],
            "created_at": _iso(row.created_at),
            "updated_at": _iso(row.updated_at),
        }

    def _run_summary(self, row: FixtureRun) -> dict[str, Any]:
        result = row.result or {}
        return {
            "id": row.id,
            "schema_id": row.schema_id,
            "schema_version": row.schema_version,
            "seed": row.seed,
            "row_count": row.row_count,
            "scenario_count": row.scenario_count,
            "test_goal": row.test_goal,
            "status": row.status,
            "summary": result.get("summary", ""),
            "counts": result.get("counts", {}),
            "created_at": _iso(row.created_at),
        }

    def _run_dict(self, row: FixtureRun) -> dict[str, Any]:
        return {
            **self._run_summary(row),
            "result": row.result,
            "created_at": _iso(row.created_at),
        }


store = SqlStore()
workspace = SqlWorkspace()

__all__ = [
    "Base",
    "DB_PATH",
    "engine",
    "SessionLocal",
    "init_db",
    "Record",
    "FixtureSchema",
    "FixtureScenario",
    "FixtureRun",
    "ReviewConflict",
    "SqlStore",
    "SqlWorkspace",
    "store",
    "workspace",
]
