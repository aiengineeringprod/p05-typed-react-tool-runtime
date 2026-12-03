"""Durable run records and audit events in PostgreSQL.

A run row is written as in_progress before any tool executes. The unique (tenant, idempotency key)
constraint makes replay safe. A row still in_progress past the stale window is reconciled to
unknown_outcome. Prompts and goals are retained only in this lab's database; retention rules are
deferred (see docs/architecture.md). Audit rows are append-only and tenant-scoped.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import BigInteger, DateTime, Integer, String, UniqueConstraint, func, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .contracts import DomainError, ErrorInfo, RunRecord


class Base(DeclarativeBase):
    pass


class RunRow(Base):
    __tablename__ = "tool_runs"
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key", name="uq_run_idempotency"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    record: Mapped[dict[str, Any]] = mapped_column(JSONB)


class AuditRow(Base):
    __tablename__ = "tool_audit_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(36), index=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    caller_id: Mapped[str] = mapped_column(String(80))
    sequence: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(32))
    resource: Mapped[str] = mapped_column(String(80))
    outcome: Mapped[str] = mapped_column(String(64))
    policy_version: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Store:
    def __init__(self, url: str, stale_after_seconds: float = 150.0):
        self.engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.stale_after = stale_after_seconds

    async def initialize(self) -> None:
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def ready(self) -> None:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def close(self) -> None:
        await self.engine.dispose()

    async def begin(self, record: RunRecord, fingerprint: str) -> tuple[RunRecord, bool]:
        row = RunRow(
            id=str(record.id),
            tenant_id=record.tenant_id,
            idempotency_key=record.idempotency_key,
            fingerprint=fingerprint,
            status=record.status,
            created_at=record.created_at,
            record=record.model_dump(mode="json"),
        )
        try:
            async with self.sessions() as session, session.begin():
                session.add(row)
            return record, True
        except IntegrityError:
            async with self.sessions() as session:
                existing = (
                    await session.execute(
                        select(RunRow).where(
                            RunRow.tenant_id == record.tenant_id,
                            RunRow.idempotency_key == record.idempotency_key,
                        )
                    )
                ).scalar_one()
            if existing.fingerprint != fingerprint:
                raise DomainError(409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was used with a different payload") from None
            return await self._reconcile(existing), False

    async def finish(self, record: RunRecord, audit: list[dict[str, Any]]) -> None:
        async with self.sessions() as session, session.begin():
            row = await session.get(RunRow, str(record.id))
            if row is None:
                raise DomainError(500, "INTERNAL_FAILURE", "Run record disappeared")
            row.status = record.status
            row.record = record.model_dump(mode="json")
            for event in audit:
                session.add(AuditRow(**event))

    async def get(self, run_id: str, tenant_id: str) -> RunRecord:
        async with self.sessions() as session:
            row = await session.get(RunRow, run_id)
        if row is None or row.tenant_id != tenant_id:
            raise DomainError(404, "RUN_NOT_FOUND", "No run with that ID in this tenant")
        return await self._reconcile(row)

    async def recent(self, tenant_id: str) -> list[RunRecord]:
        async with self.sessions() as session:
            rows = (
                (
                    await session.execute(
                        select(RunRow)
                        .where(RunRow.tenant_id == tenant_id)
                        .order_by(RunRow.created_at.desc())
                        .limit(50)
                    )
                )
                .scalars()
                .all()
            )
        return [RunRecord.model_validate(row.record) for row in rows]

    async def audit(self, run_id: str, tenant_id: str) -> list[dict[str, Any]]:
        await self.get(run_id, tenant_id)
        async with self.sessions() as session:
            rows = (
                (
                    await session.execute(
                        select(AuditRow)
                        .where(AuditRow.run_id == run_id, AuditRow.tenant_id == tenant_id)
                        .order_by(AuditRow.sequence)
                    )
                )
                .scalars()
                .all()
            )
        return [
            {
                "run_id": row.run_id,
                "sequence": row.sequence,
                "action": row.action,
                "resource": row.resource,
                "outcome": row.outcome,
                "policy_version": row.policy_version,
                "created_at": row.created_at,
            }
            for row in rows
        ]

    async def _reconcile(self, row: RunRow) -> RunRecord:
        record = RunRecord.model_validate(row.record)
        age = (datetime.now(UTC) - record.created_at).total_seconds()
        if record.status != "in_progress" or age <= self.stale_after:
            return record
        record.status = "unknown_outcome"
        record.completed_at = datetime.now(UTC)
        record.error = ErrorInfo(
            category="unknown_remote_outcome",
            code="EXECUTOR_INTERRUPTED",
            message="Executor stopped before a terminal checkpoint; outcome is unknown",
            retryable=False,
        )
        async with self.sessions() as session, session.begin():
            stored = await session.get(RunRow, row.id)
            if stored is not None and stored.status == "in_progress":
                stored.status = record.status
                stored.record = record.model_dump(mode="json")
        return record


def new_run_id() -> str:
    return str(uuid4())
