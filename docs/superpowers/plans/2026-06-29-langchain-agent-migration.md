# LangChain Agent Persistent Memory Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Migrate the ecommerce customer-service Agent to LangChain 1.x `create_agent` with MySQL-backed short-term checkpoints, MySQL-backed long-term store, LangChain tools, and compatibility with the existing API/evaluation contracts.

**Architecture:** Use `langchain.agents.create_agent` as the Agent harness. Persist short-term conversation state through a custom SQLAlchemy/MySQL `BaseCheckpointSaver`, persist long-term user/conversation memories through a custom SQLAlchemy/MySQL `BaseStore`, and inject request-scoped business context through `ToolRuntime.context`. Keep `messages` as UI/audit transcript and keep `AgentResult` stable for service and evaluation callers.

**Tech Stack:** Python 3.11, LangChain 1.3.11, LangGraph 1.2.6, langchain-openai 1.3.3, SQLAlchemy async ORM, MySQL/aiomysql, FastAPI, pytest, pytest-asyncio.

---

## Implementation Rules

- Use `.venv-langchain/bin/python` for all commands in this plan.
- Write the failing test before production code for every task.
- Keep commits small: one commit per task.
- Preserve rollback path through `AGENT_RUNTIME=legacy|langchain`.
- Do not remove the legacy graph until the online answer evaluation passes.
- Do not enable automatic retries for `submit_after_sale`.
- Do not put `AsyncSession` or other runtime-only objects into checkpoint/store/message payloads.

## File Structure

Create:

- `app/models/agent_persistence.py` — ORM tables for checkpoints, checkpoint writes, and store items.
- `app/agent/persistence/__init__.py` — persistence package exports.
- `app/agent/persistence/serde.py` — JSON-safe serializer helpers for checkpoint/store rows.
- `app/agent/persistence/checkpoint.py` — async MySQL-backed LangGraph `BaseCheckpointSaver`.
- `app/agent/persistence/store.py` — async MySQL-backed LangGraph `BaseStore`.
- `app/agent/schemas/context.py` — per-run `AgentContext`.
- `app/agent/schemas/langchain_state.py` — checkpointed `EcommerceAgentState`.
- `app/agent/core/prompting.py` — prompt and memory formatting.
- `app/agent/core/langchain_agent.py` — `create_agent` factory and runtime selection.
- `scripts/migrate_agent_memory.py` — legacy `conversation_memories` to store/checkpoint migration.
- `tests/test_agent_persistence_models.py`
- `tests/test_agent_mysql_store.py`
- `tests/test_agent_mysql_checkpointer.py`
- `tests/test_langchain_agent_context.py`
- `tests/test_langchain_agent_tools.py`
- `tests/test_langchain_agent_runtime.py`
- `tests/test_agent_memory_migration.py`

Modify:

- `app/models/__init__.py` — export persistence ORM models.
- `app/config.py` — add runtime/checkpoint/store config.
- `app/agent/tools/ecommerce.py` — add real LangChain tools while retaining legacy executor.
- `app/agent/tools/__init__.py` — export legacy and LangChain tool lists separately.
- `app/agent/schemas/results.py` — parse LangChain 1.x tool messages.
- `app/agent/core/runtime.py` — choose LangChain or legacy runtime and return existing `AgentResult`.
- `app/services/chat_service.py` — pass current user message cleanly while keeping transcript writes.
- `app/agent/prompts.py` — tighten tool routing and citation rules.
- `requirements.txt` — after migration stabilizes, merge LangChain 1.x pins from `requirements-langchain.txt`.

Do not modify unless a test exposes a concrete compatibility problem:

- `app/rag/pipeline.py`
- `app/rag/service.py`
- `app/services/order_service.py`
- `app/services/after_sale_service.py`
- `app/evaluation/*`

---

### Task 1: Runtime Configuration and Dependency Baseline

**Files:**
- Modify: `app/config.py`
- Test: `tests/test_langchain_agent_runtime.py`

- [ ] **Step 1: Write the failing config test**

Add this to `tests/test_langchain_agent_runtime.py`:

```python
import importlib


def test_langchain_runtime_config_defaults(monkeypatch):
    monkeypatch.delenv("AGENT_RUNTIME", raising=False)
    monkeypatch.delenv("AGENT_CHECKPOINT_BACKEND", raising=False)
    monkeypatch.delenv("AGENT_STORE_BACKEND", raising=False)

    import app.config as config

    importlib.reload(config)

    assert config.settings.AGENT_RUNTIME == "legacy"
    assert config.settings.AGENT_CHECKPOINT_BACKEND == "mysql"
    assert config.settings.AGENT_STORE_BACKEND == "mysql"


def test_langchain_runtime_config_accepts_override(monkeypatch):
    monkeypatch.setenv("AGENT_RUNTIME", "langchain")
    monkeypatch.setenv("AGENT_CHECKPOINT_BACKEND", "memory")
    monkeypatch.setenv("AGENT_STORE_BACKEND", "memory")

    import app.config as config

    importlib.reload(config)

    assert config.settings.AGENT_RUNTIME == "langchain"
    assert config.settings.AGENT_CHECKPOINT_BACKEND == "memory"
    assert config.settings.AGENT_STORE_BACKEND == "memory"
```

- [ ] **Step 2: Run the test and verify it fails**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_runtime.py::test_langchain_runtime_config_defaults tests/test_langchain_agent_runtime.py::test_langchain_runtime_config_accepts_override -q
```

Expected: FAIL with `AttributeError` for missing `AGENT_RUNTIME`.

- [ ] **Step 3: Add config fields**

In `app/config.py`, add fields near the existing LLM config:

```python
    # --- Agent Runtime ---
    AGENT_RUNTIME: str = os.getenv("AGENT_RUNTIME", "legacy")
    AGENT_CHECKPOINT_BACKEND: str = os.getenv("AGENT_CHECKPOINT_BACKEND", "mysql")
    AGENT_STORE_BACKEND: str = os.getenv("AGENT_STORE_BACKEND", "mysql")
    AGENT_SUMMARY_TRIGGER_MESSAGES: int = int(os.getenv("AGENT_SUMMARY_TRIGGER_MESSAGES", "30"))
    AGENT_SUMMARY_KEEP_MESSAGES: int = int(os.getenv("AGENT_SUMMARY_KEEP_MESSAGES", "20"))
```

- [ ] **Step 4: Run the config test**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_runtime.py::test_langchain_runtime_config_defaults tests/test_langchain_agent_runtime.py::test_langchain_runtime_config_accepts_override -q
```

Expected: PASS.

- [ ] **Step 5: Run baseline tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_graph.py tests/test_agent_state_machine.py tests/test_agent_tools.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/config.py tests/test_langchain_agent_runtime.py
git commit -m "feat: add agent runtime configuration"
```

---

### Task 2: Persistence ORM Models

**Files:**
- Create: `app/models/agent_persistence.py`
- Modify: `app/models/__init__.py`
- Test: `tests/test_agent_persistence_models.py`

- [ ] **Step 1: Write the failing ORM metadata test**

Create `tests/test_agent_persistence_models.py`:

```python
from app.models.agent_persistence import AgentCheckpoint, AgentCheckpointWrite, AgentStoreItem
from app.models.base import Base


def test_agent_persistence_tables_are_registered():
    table_names = set(Base.metadata.tables)

    assert "agent_checkpoints" in table_names
    assert "agent_checkpoint_writes" in table_names
    assert "agent_store_items" in table_names


def test_agent_checkpoint_has_unique_constraint():
    names = {constraint.name for constraint in AgentCheckpoint.__table__.constraints}

    assert "uq_agent_checkpoint" in names


def test_agent_checkpoint_write_has_unique_constraint():
    names = {constraint.name for constraint in AgentCheckpointWrite.__table__.constraints}

    assert "uq_agent_checkpoint_write" in names


def test_agent_store_item_has_unique_constraint():
    names = {constraint.name for constraint in AgentStoreItem.__table__.constraints}

    assert "uq_agent_store_item" in names
```

- [ ] **Step 2: Run the test and verify it fails**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_persistence_models.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'app.models.agent_persistence'`.

- [ ] **Step 3: Add ORM models**

Create `app/models/agent_persistence.py`:

```python
"""LangGraph Agent persistence models."""

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AgentCheckpoint(Base):
    """LangGraph checkpoint snapshot for one thread."""

    __tablename__ = "agent_checkpoints"
    __table_args__ = (
        UniqueConstraint("thread_id", "checkpoint_ns", "checkpoint_id", name="uq_agent_checkpoint"),
        Index("ix_agent_checkpoints_thread_ns_created", "thread_id", "checkpoint_ns", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    thread_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    checkpoint_ns: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    checkpoint_id: Mapped[str] = mapped_column(String(128), nullable=False)
    parent_checkpoint_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    checkpoint_type: Mapped[str] = mapped_column(String(64), nullable=False)
    checkpoint_payload: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_type: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_payload: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )


class AgentCheckpointWrite(Base):
    """Pending writes for a LangGraph checkpoint step."""

    __tablename__ = "agent_checkpoint_writes"
    __table_args__ = (
        UniqueConstraint(
            "thread_id",
            "checkpoint_ns",
            "checkpoint_id",
            "task_id",
            "idx",
            name="uq_agent_checkpoint_write",
        ),
        Index("ix_agent_checkpoint_writes_checkpoint", "thread_id", "checkpoint_ns", "checkpoint_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    thread_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    checkpoint_ns: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    checkpoint_id: Mapped[str] = mapped_column(String(128), nullable=False)
    task_id: Mapped[str] = mapped_column(String(256), nullable=False)
    task_path: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    idx: Mapped[int] = mapped_column(Integer, nullable=False)
    channel: Mapped[str] = mapped_column(String(256), nullable=False)
    value_type: Mapped[str] = mapped_column(String(64), nullable=False)
    value_payload: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)


class AgentStoreItem(Base):
    """LangGraph long-term memory store item."""

    __tablename__ = "agent_store_items"
    __table_args__ = (
        UniqueConstraint("namespace", "key", name="uq_agent_store_item"),
        Index("ix_agent_store_items_namespace", "namespace"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    namespace: Mapped[str] = mapped_column(String(1024), nullable=False)
    key: Mapped[str] = mapped_column(String(256), nullable=False)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
```

- [ ] **Step 4: Export ORM models**

Modify `app/models/__init__.py`:

```python
from app.models.agent_persistence import AgentCheckpoint, AgentCheckpointWrite, AgentStoreItem
```

Add the same three names to `__all__`.

- [ ] **Step 5: Run the ORM test**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_persistence_models.py -q
```

Expected: PASS.

- [ ] **Step 6: Run existing model imports**

Run:

```bash
.venv-langchain/bin/python - <<'PY'
from app.models import AgentCheckpoint, AgentCheckpointWrite, AgentStoreItem
print(AgentCheckpoint.__tablename__, AgentCheckpointWrite.__tablename__, AgentStoreItem.__tablename__)
PY
```

Expected output contains `agent_checkpoints agent_checkpoint_writes agent_store_items`.

- [ ] **Step 7: Commit**

```bash
git add app/models/agent_persistence.py app/models/__init__.py tests/test_agent_persistence_models.py
git commit -m "feat: add agent persistence models"
```

---

### Task 3: Serialization Helpers

**Files:**
- Create: `app/agent/persistence/__init__.py`
- Create: `app/agent/persistence/serde.py`
- Test: `tests/test_agent_mysql_checkpointer.py`
- Test: `tests/test_agent_mysql_store.py`

- [ ] **Step 1: Write failing serializer tests**

Create `tests/test_agent_mysql_checkpointer.py` with these initial tests:

```python
from app.agent.persistence.serde import decode_typed_json, encode_typed_json


def test_typed_json_round_trip_for_plain_dict():
    type_name, payload = encode_typed_json({"a": 1, "b": ["x"]})

    assert type_name == "json"
    assert decode_typed_json(type_name, payload) == {"a": 1, "b": ["x"]}
```

Create `tests/test_agent_mysql_store.py` with:

```python
from app.agent.persistence.serde import decode_namespace, encode_namespace


def test_namespace_round_trip_is_stable_json():
    encoded = encode_namespace(("users", "7", "preferences"))

    assert encoded == '["users","7","preferences"]'
    assert decode_namespace(encoded) == ("users", "7", "preferences")
```

- [ ] **Step 2: Run tests and verify they fail**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_mysql_checkpointer.py tests/test_agent_mysql_store.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'app.agent.persistence'`.

- [ ] **Step 3: Add serializer helpers**

Create `app/agent/persistence/__init__.py`:

```python
"""Agent persistence adapters for LangGraph."""
```

Create `app/agent/persistence/serde.py`:

```python
"""JSON-safe persistence serialization helpers."""

from __future__ import annotations

import json
from typing import Any


def encode_typed_json(value: Any) -> tuple[str, str]:
    return "json", json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def decode_typed_json(type_name: str, payload: str) -> Any:
    if type_name != "json":
        raise ValueError(f"Unsupported payload type: {type_name}")
    return json.loads(payload)


def encode_namespace(namespace: tuple[str, ...]) -> str:
    return json.dumps(list(namespace), ensure_ascii=False, separators=(",", ":"))


def decode_namespace(value: str) -> tuple[str, ...]:
    decoded = json.loads(value)
    if not isinstance(decoded, list) or not all(isinstance(item, str) for item in decoded):
        raise ValueError("namespace must be a JSON array of strings")
    return tuple(decoded)
```

- [ ] **Step 4: Run serializer tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_mysql_checkpointer.py tests/test_agent_mysql_store.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/agent/persistence tests/test_agent_mysql_checkpointer.py tests/test_agent_mysql_store.py
git commit -m "feat: add agent persistence serializers"
```

---

### Task 4: MySQL-Backed Long-Term Store

**Files:**
- Create: `app/agent/persistence/store.py`
- Test: `tests/test_agent_mysql_store.py`

- [ ] **Step 1: Extend failing store tests**

Append to `tests/test_agent_mysql_store.py`:

```python
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agent.persistence.store import AsyncSQLAlchemyStore
from app.models.agent_persistence import AgentStoreItem
from app.models.base import Base


@pytest.fixture
async def store_sessionmaker():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all, tables=[AgentStoreItem.__table__])
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.mark.asyncio
async def test_store_put_get_search_and_delete(store_sessionmaker):
    store = AsyncSQLAlchemyStore(store_sessionmaker)
    namespace = ("users", "7", "preferences")

    await store.aput(namespace, "reply_style", {"style": "short", "source": "user"})

    item = await store.aget(namespace, "reply_style")
    assert item is not None
    assert item.namespace == namespace
    assert item.key == "reply_style"
    assert item.value["style"] == "short"

    results = await store.asearch(("users", "7"), filter={"style": "short"})
    assert [result.key for result in results] == ["reply_style"]

    await store.adelete(namespace, "reply_style")
    assert await store.aget(namespace, "reply_style") is None


@pytest.mark.asyncio
async def test_store_lists_namespaces(store_sessionmaker):
    store = AsyncSQLAlchemyStore(store_sessionmaker)

    await store.aput(("users", "7", "facts"), "default_address", {"city": "上海"})
    await store.aput(("users", "8", "facts"), "default_address", {"city": "北京"})

    namespaces = await store.alist_namespaces(prefix=("users",))

    assert ("users", "7", "facts") in namespaces
    assert ("users", "8", "facts") in namespaces
```

- [ ] **Step 2: Run tests and verify they fail**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_mysql_store.py -q
```

Expected: FAIL with `ModuleNotFoundError` for `app.agent.persistence.store`.

- [ ] **Step 3: Install test-only SQLite driver if missing**

Run:

```bash
.venv-langchain/bin/python -m pip install aiosqlite
```

Expected: `Successfully installed aiosqlite...` or `Requirement already satisfied`.

- [ ] **Step 4: Add store implementation**

Create `app/agent/persistence/store.py`:

```python
"""SQLAlchemy-backed LangGraph long-term store."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from langgraph.store.base import BaseStore, Item, SearchItem
from sqlalchemy import delete, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.agent.persistence.serde import decode_namespace, encode_namespace
from app.models.agent_persistence import AgentStoreItem


class AsyncSQLAlchemyStore(BaseStore):
    def __init__(self, sessionmaker: async_sessionmaker):
        self.sessionmaker = sessionmaker

    def get(self, namespace: tuple[str, ...], key: str, *, refresh_ttl: bool | None = None) -> Item | None:
        raise NotImplementedError("Use async store methods")

    def search(
        self,
        namespace_prefix: tuple[str, ...],
        /,
        *,
        query: str | None = None,
        filter: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
        refresh_ttl: bool | None = None,
    ) -> list[SearchItem]:
        raise NotImplementedError("Use async store methods")

    def put(
        self,
        namespace: tuple[str, ...],
        key: str,
        value: dict[str, Any],
        index: Any = None,
        *,
        ttl: Any = None,
    ) -> None:
        raise NotImplementedError("Use async store methods")

    def delete(self, namespace: tuple[str, ...], key: str) -> None:
        raise NotImplementedError("Use async store methods")

    def list_namespaces(self, *, prefix=None, suffix=None, max_depth=None, limit=100, offset=0):
        raise NotImplementedError("Use async store methods")

    async def aget(self, namespace: tuple[str, ...], key: str, *, refresh_ttl: bool | None = None) -> Item | None:
        async with self.sessionmaker() as db:
            result = await db.execute(
                select(AgentStoreItem).where(
                    AgentStoreItem.namespace == encode_namespace(namespace),
                    AgentStoreItem.key == key,
                )
            )
            row = result.scalar_one_or_none()
            return _row_to_item(row) if row else None

    async def aput(self, namespace: tuple[str, ...], key: str, value: dict[str, Any], index: Any = None, *, ttl: Any = None) -> None:
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        async with self.sessionmaker() as db:
            if db.bind and db.bind.dialect.name == "mysql":
                stmt = mysql_insert(AgentStoreItem).values(
                    namespace=encode_namespace(namespace),
                    key=key,
                    value_json=payload,
                )
                stmt = stmt.on_duplicate_key_update(value_json=payload)
                await db.execute(stmt)
            else:
                result = await db.execute(
                    select(AgentStoreItem).where(
                        AgentStoreItem.namespace == encode_namespace(namespace),
                        AgentStoreItem.key == key,
                    )
                )
                row = result.scalar_one_or_none()
                if row:
                    row.value_json = payload
                else:
                    db.add(AgentStoreItem(namespace=encode_namespace(namespace), key=key, value_json=payload))
            await db.commit()

    async def adelete(self, namespace: tuple[str, ...], key: str) -> None:
        async with self.sessionmaker() as db:
            await db.execute(
                delete(AgentStoreItem).where(
                    AgentStoreItem.namespace == encode_namespace(namespace),
                    AgentStoreItem.key == key,
                )
            )
            await db.commit()

    async def asearch(
        self,
        namespace_prefix: tuple[str, ...],
        /,
        *,
        query: str | None = None,
        filter: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
        refresh_ttl: bool | None = None,
    ) -> list[SearchItem]:
        async with self.sessionmaker() as db:
            result = await db.execute(select(AgentStoreItem).order_by(AgentStoreItem.updated_at.desc()))
            rows = [
                row for row in result.scalars().all()
                if decode_namespace(row.namespace)[: len(namespace_prefix)] == namespace_prefix
            ]
            items = [_row_to_search_item(row) for row in rows]
            if filter:
                items = [
                    item for item in items
                    if all(item.value.get(key) == value for key, value in filter.items())
                ]
            return items[offset : offset + limit]

    async def alist_namespaces(self, *, prefix=None, suffix=None, max_depth=None, limit=100, offset=0) -> list[tuple[str, ...]]:
        async with self.sessionmaker() as db:
            result = await db.execute(select(AgentStoreItem.namespace).distinct())
            namespaces = [decode_namespace(value) for value in result.scalars().all()]
            if prefix:
                namespaces = [ns for ns in namespaces if ns[: len(prefix)] == tuple(prefix)]
            if suffix:
                namespaces = [ns for ns in namespaces if ns[-len(suffix) :] == tuple(suffix)]
            if max_depth is not None:
                namespaces = [ns for ns in namespaces if len(ns) <= max_depth]
            return namespaces[offset : offset + limit]


def _row_to_item(row: AgentStoreItem) -> Item:
    return Item(
        namespace=decode_namespace(row.namespace),
        key=row.key,
        value=json.loads(row.value_json),
        created_at=row.created_at or datetime.utcnow(),
        updated_at=row.updated_at or datetime.utcnow(),
    )


def _row_to_search_item(row: AgentStoreItem) -> SearchItem:
    return SearchItem(
        namespace=decode_namespace(row.namespace),
        key=row.key,
        value=json.loads(row.value_json),
        created_at=row.created_at or datetime.utcnow(),
        updated_at=row.updated_at or datetime.utcnow(),
        score=None,
    )
```

- [ ] **Step 5: Run store tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_mysql_store.py -q
```

Expected: PASS.

- [ ] **Step 6: Add `aiosqlite` to migration requirements if installed**

If Step 3 installed `aiosqlite`, add this line to `requirements-langchain.txt` under test dependencies:

```text
aiosqlite
```

- [ ] **Step 7: Commit**

```bash
git add app/agent/persistence/store.py tests/test_agent_mysql_store.py requirements-langchain.txt
git commit -m "feat: add sql agent memory store"
```

---

### Task 5: MySQL-Backed Checkpointer

**Files:**
- Create: `app/agent/persistence/checkpoint.py`
- Test: `tests/test_agent_mysql_checkpointer.py`

- [ ] **Step 1: Extend failing checkpointer tests**

Append to `tests/test_agent_mysql_checkpointer.py`:

```python
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agent.persistence.checkpoint import AsyncSQLAlchemyCheckpointSaver
from app.models.agent_persistence import AgentCheckpoint, AgentCheckpointWrite
from app.models.base import Base


@pytest.fixture
async def checkpoint_sessionmaker():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(
            Base.metadata.create_all,
            tables=[AgentCheckpoint.__table__, AgentCheckpointWrite.__table__],
        )
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.mark.asyncio
async def test_checkpointer_put_get_list_delete(checkpoint_sessionmaker):
    saver = AsyncSQLAlchemyCheckpointSaver(checkpoint_sessionmaker)
    config = {"configurable": {"thread_id": "conv-1"}}
    checkpoint = {
        "v": 1,
        "id": "ckpt-1",
        "ts": "2026-06-29T00:00:00+00:00",
        "channel_values": {"messages": []},
        "channel_versions": {"messages": "1"},
        "versions_seen": {},
        "updated_channels": ["messages"],
    }

    next_config = await saver.aput(config, checkpoint, {"source": "input", "step": -1}, {"messages": "1"})

    loaded = await saver.aget_tuple(next_config)
    assert loaded is not None
    assert loaded.checkpoint["id"] == "ckpt-1"
    assert loaded.metadata["source"] == "input"

    listed = [item async for item in saver.alist(config)]
    assert [item.checkpoint["id"] for item in listed] == ["ckpt-1"]

    await saver.adelete_thread("conv-1")
    assert await saver.aget_tuple(config) is None


@pytest.mark.asyncio
async def test_checkpointer_persists_pending_writes(checkpoint_sessionmaker):
    saver = AsyncSQLAlchemyCheckpointSaver(checkpoint_sessionmaker)
    config = {"configurable": {"thread_id": "conv-1"}}
    checkpoint = {
        "v": 1,
        "id": "ckpt-1",
        "ts": "2026-06-29T00:00:00+00:00",
        "channel_values": {},
        "channel_versions": {},
        "versions_seen": {},
        "updated_channels": [],
    }
    next_config = await saver.aput(config, checkpoint, {"source": "input", "step": -1}, {})

    await saver.aput_writes(next_config, [("messages", "hello")], task_id="task-1", task_path="agent")

    loaded = await saver.aget_tuple(next_config)
    assert loaded is not None
    assert loaded.pending_writes == [("task-1", "messages", "hello")]
```

- [ ] **Step 2: Run tests and verify they fail**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_mysql_checkpointer.py -q
```

Expected: FAIL with `ModuleNotFoundError` for `app.agent.persistence.checkpoint`.

- [ ] **Step 3: Add checkpointer implementation**

Create `app/agent/persistence/checkpoint.py`:

```python
"""SQLAlchemy-backed LangGraph checkpointer."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
)
from sqlalchemy import delete, desc, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.agent_persistence import AgentCheckpoint, AgentCheckpointWrite


class AsyncSQLAlchemyCheckpointSaver(BaseCheckpointSaver[str]):
    def __init__(self, sessionmaker: async_sessionmaker):
        super().__init__()
        self.sessionmaker = sessionmaker

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        raise NotImplementedError("Use async checkpointer methods")

    def list(self, config: RunnableConfig | None, *, filter=None, before=None, limit=None):
        raise NotImplementedError("Use async checkpointer methods")

    def put(self, config: RunnableConfig, checkpoint: Checkpoint, metadata: CheckpointMetadata, new_versions: ChannelVersions) -> RunnableConfig:
        raise NotImplementedError("Use async checkpointer methods")

    def put_writes(self, config: RunnableConfig, writes, task_id: str, task_path: str = "") -> None:
        raise NotImplementedError("Use async checkpointer methods")

    def delete_thread(self, thread_id: str) -> None:
        raise NotImplementedError("Use async checkpointer methods")

    async def aget_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        thread_id, checkpoint_ns, checkpoint_id = _config_parts(config)
        async with self.sessionmaker() as db:
            stmt = select(AgentCheckpoint).where(
                AgentCheckpoint.thread_id == thread_id,
                AgentCheckpoint.checkpoint_ns == checkpoint_ns,
            )
            if checkpoint_id:
                stmt = stmt.where(AgentCheckpoint.checkpoint_id == checkpoint_id)
            stmt = stmt.order_by(desc(AgentCheckpoint.created_at), desc(AgentCheckpoint.id)).limit(1)
            row = (await db.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            writes = await _load_writes(db, row, self.serde)
            loaded_config = _checkpoint_config(row.thread_id, row.checkpoint_ns, row.checkpoint_id)
            parent_config = (
                _checkpoint_config(row.thread_id, row.checkpoint_ns, row.parent_checkpoint_id)
                if row.parent_checkpoint_id
                else None
            )
            return CheckpointTuple(
                config=loaded_config,
                checkpoint=self.serde.loads_typed((row.checkpoint_type, row.checkpoint_payload.encode("utf-8"))),
                metadata=self.serde.loads_typed((row.metadata_type, row.metadata_payload.encode("utf-8"))),
                parent_config=parent_config,
                pending_writes=writes,
            )

    async def alist(self, config: RunnableConfig | None, *, filter=None, before=None, limit=None) -> AsyncIterator[CheckpointTuple]:
        thread_id = config.get("configurable", {}).get("thread_id") if config else None
        checkpoint_ns = config.get("configurable", {}).get("checkpoint_ns", "") if config else ""
        async with self.sessionmaker() as db:
            stmt = select(AgentCheckpoint)
            if thread_id is not None:
                stmt = stmt.where(AgentCheckpoint.thread_id == str(thread_id), AgentCheckpoint.checkpoint_ns == checkpoint_ns)
            stmt = stmt.order_by(desc(AgentCheckpoint.created_at), desc(AgentCheckpoint.id))
            if limit is not None:
                stmt = stmt.limit(limit)
            rows = (await db.execute(stmt)).scalars().all()
            for row in rows:
                writes = await _load_writes(db, row, self.serde)
                yield CheckpointTuple(
                    config=_checkpoint_config(row.thread_id, row.checkpoint_ns, row.checkpoint_id),
                    checkpoint=self.serde.loads_typed((row.checkpoint_type, row.checkpoint_payload.encode("utf-8"))),
                    metadata=self.serde.loads_typed((row.metadata_type, row.metadata_payload.encode("utf-8"))),
                    parent_config=(
                        _checkpoint_config(row.thread_id, row.checkpoint_ns, row.parent_checkpoint_id)
                        if row.parent_checkpoint_id
                        else None
                    ),
                    pending_writes=writes,
                )

    async def aput(self, config: RunnableConfig, checkpoint: Checkpoint, metadata: CheckpointMetadata, new_versions: ChannelVersions) -> RunnableConfig:
        thread_id, checkpoint_ns, _ = _config_parts(config)
        parent_checkpoint_id = config.get("configurable", {}).get("checkpoint_id")
        checkpoint_type, checkpoint_bytes = self.serde.dumps_typed(checkpoint)
        metadata_type, metadata_bytes = self.serde.dumps_typed(metadata)
        values = {
            "thread_id": thread_id,
            "checkpoint_ns": checkpoint_ns,
            "checkpoint_id": checkpoint["id"],
            "parent_checkpoint_id": parent_checkpoint_id,
            "checkpoint_type": checkpoint_type,
            "checkpoint_payload": checkpoint_bytes.decode("utf-8"),
            "metadata_type": metadata_type,
            "metadata_payload": metadata_bytes.decode("utf-8"),
        }
        async with self.sessionmaker() as db:
            if db.bind and db.bind.dialect.name == "mysql":
                stmt = mysql_insert(AgentCheckpoint).values(**values)
                stmt = stmt.on_duplicate_key_update(**values)
                await db.execute(stmt)
            else:
                result = await db.execute(
                    select(AgentCheckpoint).where(
                        AgentCheckpoint.thread_id == thread_id,
                        AgentCheckpoint.checkpoint_ns == checkpoint_ns,
                        AgentCheckpoint.checkpoint_id == checkpoint["id"],
                    )
                )
                row = result.scalar_one_or_none()
                if row:
                    for key, value in values.items():
                        setattr(row, key, value)
                else:
                    db.add(AgentCheckpoint(**values))
            await db.commit()
        return _checkpoint_config(thread_id, checkpoint_ns, checkpoint["id"])

    async def aput_writes(self, config: RunnableConfig, writes, task_id: str, task_path: str = "") -> None:
        thread_id, checkpoint_ns, checkpoint_id = _config_parts(config)
        async with self.sessionmaker() as db:
            for idx, (channel, value) in enumerate(writes):
                value_type, value_bytes = self.serde.dumps_typed(value)
                db.add(
                    AgentCheckpointWrite(
                        thread_id=thread_id,
                        checkpoint_ns=checkpoint_ns,
                        checkpoint_id=checkpoint_id,
                        task_id=task_id,
                        task_path=task_path,
                        idx=idx,
                        channel=channel,
                        value_type=value_type,
                        value_payload=value_bytes.decode("utf-8"),
                    )
                )
            await db.commit()

    async def adelete_thread(self, thread_id: str) -> None:
        async with self.sessionmaker() as db:
            await db.execute(delete(AgentCheckpointWrite).where(AgentCheckpointWrite.thread_id == thread_id))
            await db.execute(delete(AgentCheckpoint).where(AgentCheckpoint.thread_id == thread_id))
            await db.commit()


def _config_parts(config: RunnableConfig) -> tuple[str, str, str]:
    configurable = config.get("configurable", {})
    return (
        str(configurable["thread_id"]),
        str(configurable.get("checkpoint_ns", "")),
        str(configurable.get("checkpoint_id", "")),
    )


def _checkpoint_config(thread_id: str, checkpoint_ns: str, checkpoint_id: str | None) -> RunnableConfig:
    config: RunnableConfig = {"configurable": {"thread_id": thread_id, "checkpoint_ns": checkpoint_ns}}
    if checkpoint_id:
        config["configurable"]["checkpoint_id"] = checkpoint_id
    return config


async def _load_writes(db: Any, row: AgentCheckpoint, serde):
    result = await db.execute(
        select(AgentCheckpointWrite)
        .where(
            AgentCheckpointWrite.thread_id == row.thread_id,
            AgentCheckpointWrite.checkpoint_ns == row.checkpoint_ns,
            AgentCheckpointWrite.checkpoint_id == row.checkpoint_id,
        )
        .order_by(AgentCheckpointWrite.idx.asc())
    )
    writes = []
    for write in result.scalars().all():
        writes.append((write.task_id, write.channel, serde.loads_typed((write.value_type, write.value_payload.encode("utf-8")))))
    return writes
```

- [ ] **Step 4: Run checkpointer tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_mysql_checkpointer.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/agent/persistence/checkpoint.py tests/test_agent_mysql_checkpointer.py
git commit -m "feat: add sql agent checkpointer"
```

---

### Task 6: Agent Context, State, Prompting, and Factory

**Files:**
- Create: `app/agent/schemas/context.py`
- Create: `app/agent/schemas/langchain_state.py`
- Create: `app/agent/core/prompting.py`
- Create: `app/agent/core/langchain_agent.py`
- Modify: `app/agent/core/graph.py`
- Test: `tests/test_langchain_agent_context.py`
- Test: `tests/test_langchain_agent_runtime.py`

- [ ] **Step 1: Write failing context and prompt tests**

Create `tests/test_langchain_agent_context.py`:

```python
from unittest.mock import Mock

from app.agent.core.prompting import build_system_prompt, format_memory_for_prompt
from app.agent.schemas.context import AgentContext


def test_agent_context_holds_runtime_only_values():
    db = Mock()
    context = AgentContext(db=db, user_id=7, conversation_id=18)

    assert context.db is db
    assert context.user_id == 7
    assert context.conversation_id == 18


def test_format_memory_for_prompt_excludes_cursor_values():
    prompt = format_memory_for_prompt(
        {
            "summary": "用户在查物流。",
            "task_state": '{"intent":"query_logistics"}',
            "preference": "用户希望简洁。",
            "fact": "用户默认地址在上海。",
            "summary_cursor": "99",
            "rule_cursor": "100",
        }
    )

    assert "[会话摘要]" in prompt
    assert "[当前任务状态]" in prompt
    assert "summary_cursor" not in prompt
    assert "99" not in prompt


def test_build_system_prompt_includes_memory_and_user_id():
    prompt = build_system_prompt({"summary": "用户在查物流。"}, user_id=7)

    assert "当前用户 ID：7" in prompt
    assert "[会话记忆]" in prompt
    assert "用户在查物流。" in prompt
```

- [ ] **Step 2: Run tests and verify they fail**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_context.py -q
```

Expected: FAIL with missing modules.

- [ ] **Step 3: Add context and state schemas**

Create `app/agent/schemas/context.py`:

```python
"""LangChain Agent runtime context."""

from dataclasses import dataclass
from typing import Any


@dataclass
class AgentContext:
    db: Any
    user_id: int
    conversation_id: int
```

Create `app/agent/schemas/langchain_state.py`:

```python
"""LangChain Agent checkpointed state."""

from typing import Any, NotRequired

from langchain.agents import AgentState


class EcommerceAgentState(AgentState):
    user_id: NotRequired[int | None]
    conversation_id: NotRequired[int | None]
    task_state: NotRequired[dict[str, Any] | None]
    memory_summary: NotRequired[str | None]
    active_order_id: NotRequired[int | None]
    last_tool_results: NotRequired[list[dict[str, Any]]]
```

- [ ] **Step 4: Move prompt helpers**

Create `app/agent/core/prompting.py`:

```python
"""Prompt construction for the LangChain Agent runtime."""

from __future__ import annotations

import json

from app.agent.prompts import SYSTEM_PROMPT
from app.agent.schemas.task_state import MemoryType


def format_memory_for_prompt(memory_map: dict) -> str:
    sections = []
    summary = memory_map.get(MemoryType.SUMMARY.value)
    if summary:
        sections.append(f"[会话摘要]\n{summary}")
    task_state = memory_map.get(MemoryType.TASK_STATE.value)
    if task_state:
        try:
            task_state_text = json.dumps(json.loads(task_state), ensure_ascii=False, indent=2)
        except (TypeError, json.JSONDecodeError):
            task_state_text = str(task_state)
        sections.append(f"[当前任务状态]\n{task_state_text}")
    preference = memory_map.get(MemoryType.PREFERENCE.value)
    if preference:
        sections.append(f"[用户偏好]\n{preference}")
    fact = memory_map.get(MemoryType.FACT.value)
    if fact:
        sections.append(f"[已知事实]\n{fact}")
    return "\n\n".join(sections)


def build_system_prompt(memory_map: dict, *, user_id: int) -> str:
    memory_text = format_memory_for_prompt(memory_map) if memory_map else ""
    if memory_text:
        return f"{SYSTEM_PROMPT}\n\n[会话记忆]\n{memory_text}\n\n当前用户 ID：{user_id}。"
    return f"{SYSTEM_PROMPT}\n\n当前用户 ID：{user_id}。"
```

Modify `app/agent/core/graph.py` to import and re-export compatibility names:

```python
from app.agent.core.prompting import format_memory_for_prompt as _format_memory_for_prompt
```

Remove the old inline `_format_memory_for_prompt()` implementation after tests pass.

- [ ] **Step 5: Add LangChain agent factory**

Create `app/agent/core/langchain_agent.py`:

```python
"""LangChain Agent factory."""

from __future__ import annotations

from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ModelRetryMiddleware, ToolCallLimitMiddleware
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore

from app.agent.schemas.context import AgentContext
from app.agent.schemas.langchain_state import EcommerceAgentState
from app.agent.tools import LANGCHAIN_AGENT_TOOLS
from app.config import settings


@lru_cache(maxsize=1)
def get_langchain_model() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.LLM_MODEL,
        api_key=settings.OPENAI_API_KEY,
        base_url=settings.OPENAI_BASE_URL,
    )


@lru_cache(maxsize=1)
def get_langchain_agent():
    return create_agent(
        model=get_langchain_model(),
        tools=LANGCHAIN_AGENT_TOOLS,
        state_schema=EcommerceAgentState,
        context_schema=AgentContext,
        checkpointer=InMemorySaver(),
        store=InMemoryStore(),
        middleware=[
            ModelRetryMiddleware(max_retries=2),
            ToolCallLimitMiddleware(run_limit=4, exit_behavior="continue"),
            ModelCallLimitMiddleware(run_limit=5, exit_behavior="end"),
        ],
    )
```

This initially uses memory-backed persistence. Task 9 switches it to SQL-backed persistence.

- [ ] **Step 6: Run context tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_context.py tests/test_agent_graph.py::test_format_memory_for_prompt_groups_by_type -q
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add app/agent/schemas/context.py app/agent/schemas/langchain_state.py app/agent/core/prompting.py app/agent/core/langchain_agent.py app/agent/core/graph.py tests/test_langchain_agent_context.py
git commit -m "feat: add langchain agent context and factory"
```

---

### Task 7: LangChain Tool Migration

**Files:**
- Modify: `app/agent/tools/ecommerce.py`
- Modify: `app/agent/tools/__init__.py`
- Modify: `app/agent/schemas/results.py`
- Test: `tests/test_langchain_agent_tools.py`
- Test: `tests/test_agent_tools.py`

- [ ] **Step 1: Write failing LangChain tool tests**

Create `tests/test_langchain_agent_tools.py`:

```python
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.agent.schemas.context import AgentContext
from app.agent.tools import LANGCHAIN_AGENT_TOOLS
from app.agent.tools.ecommerce import query_orders_lc, submit_after_sale_lc


def test_langchain_tool_list_preserves_tool_names():
    names = {tool.name for tool in LANGCHAIN_AGENT_TOOLS}

    assert names == {
        "query_orders",
        "query_order_detail",
        "query_logistics",
        "submit_after_sale",
        "search_faq_knowledge",
    }


def test_runtime_context_is_hidden_from_tool_schema():
    schema = query_orders_lc.args_schema.model_json_schema()

    assert "runtime" not in schema.get("properties", {})


@pytest.mark.asyncio
async def test_submit_after_sale_langchain_tool_returns_tool_result_shape():
    context = AgentContext(db=AsyncMock(), user_id=7, conversation_id=18)
    runtime = SimpleNamespace(context=context, state={}, store=None, tool_call_id="call_1")
    record = SimpleNamespace(id=3, type="refund", status="pending")

    with patch("app.agent.tools.ecommerce._resolve_order_id", AsyncMock(return_value=(18, None))), \
         patch("app.agent.tools.ecommerce.create_after_sale", AsyncMock(return_value=record)):
        result = await submit_after_sale_lc.coroutine(
            order_id="202605280001",
            sale_type="refund",
            reason="商品破损",
            runtime=runtime,
        )

    assert result["ok"] is True
    assert result["tool"] == "submit_after_sale"
    assert result["data"]["type_label"] == "退款"
```

- [ ] **Step 2: Run tests and verify they fail**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_tools.py -q
```

Expected: FAIL because `LANGCHAIN_AGENT_TOOLS` and `query_orders_lc` do not exist.

- [ ] **Step 3: Add LangChain tool wrappers**

In `app/agent/tools/ecommerce.py`, keep the existing legacy `@tool` declarations and `execute_tool()` for rollback. Add LangChain wrappers below `execute_tool()`:

```python
from langchain.tools import ToolRuntime, tool as lc_tool
from app.agent.schemas.context import AgentContext
from app.agent.schemas.langchain_state import EcommerceAgentState


async def _execute_tool_as_dict(tool_name: str, tool_args: dict, runtime: ToolRuntime[AgentContext, EcommerceAgentState]) -> dict:
    result = await execute_tool(
        tool_name=tool_name,
        tool_args=tool_args,
        db=runtime.context.db,
        user_id=runtime.context.user_id,
    )
    return result.model_dump(mode="json", exclude_none=True)


@lc_tool("query_orders")
async def query_orders_lc(runtime: ToolRuntime[AgentContext, EcommerceAgentState]) -> dict:
    """查当前用户的订单列表。只在用户明确查询个人订单时使用。"""
    return await _execute_tool_as_dict("query_orders", {}, runtime)


@lc_tool("query_order_detail")
async def query_order_detail_lc(order_id: str, runtime: ToolRuntime[AgentContext, EcommerceAgentState]) -> dict:
    """查订单详情，含商品明细。order_id 可以是数字 ID 或订单号。"""
    return await _execute_tool_as_dict("query_order_detail", {"order_id": order_id}, runtime)


@lc_tool("query_logistics")
async def query_logistics_lc(order_id: str, runtime: ToolRuntime[AgentContext, EcommerceAgentState]) -> dict:
    """查订单物流信息。order_id 可以是数字 ID 或订单号。"""
    return await _execute_tool_as_dict("query_logistics", {"order_id": order_id}, runtime)


@lc_tool("submit_after_sale")
async def submit_after_sale_lc(order_id: str, sale_type: str, reason: str, runtime: ToolRuntime[AgentContext, EcommerceAgentState]) -> dict:
    """提交售后申请。sale_type 为 return/refund/exchange；reason 必须来自用户明确表达。"""
    return await _execute_tool_as_dict(
        "submit_after_sale",
        {"order_id": order_id, "sale_type": sale_type, "reason": reason},
        runtime,
    )


@lc_tool("search_faq_knowledge")
async def search_faq_knowledge_lc(query: str, category: str = "", runtime: ToolRuntime[AgentContext, EcommerceAgentState] | None = None) -> dict:
    """查询京东帮助中心 FAQ 知识库。适合查询退换货规则、物流配送规则、支付发票、账户管理等平台政策。"""
    if runtime is None:
        raise ValueError("runtime is required")
    return await _execute_tool_as_dict("search_faq_knowledge", {"query": query, "category": category}, runtime)


LANGCHAIN_AGENT_TOOLS = [
    query_orders_lc,
    query_order_detail_lc,
    query_logistics_lc,
    submit_after_sale_lc,
    search_faq_knowledge_lc,
]
```

- [ ] **Step 4: Export LangChain tools**

Modify `app/agent/tools/__init__.py`:

```python
from app.agent.tools.ecommerce import AGENT_TOOLS, LANGCHAIN_AGENT_TOOLS, execute_tool

__all__ = ["AGENT_TOOLS", "LANGCHAIN_AGENT_TOOLS", "execute_tool"]
```

- [ ] **Step 5: Adapt result parsing for dict ToolMessage content**

In `app/agent/schemas/results.py`, update `ToolResult.from_tool_message()` so it accepts JSON generated from a dict tool return:

```python
    @classmethod
    def from_tool_message(cls, content: str) -> "ToolResult":
        try:
            return cls.model_validate_json(content)
        except Exception:
            try:
                payload = json.loads(content)
                if isinstance(payload, dict):
                    return cls.model_validate(payload)
            except Exception:
                pass
            ok = not content.startswith("错误")
            return cls(ok=ok, tool="unknown", message=content, error_code=None if ok else "TOOL_ERROR")
```

Add `import json` at the top of `app/agent/schemas/results.py`.

- [ ] **Step 6: Run LangChain tool tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_tools.py tests/test_agent_tools.py -q
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add app/agent/tools/ecommerce.py app/agent/tools/__init__.py app/agent/schemas/results.py tests/test_langchain_agent_tools.py tests/test_agent_tools.py
git commit -m "feat: add langchain ecommerce tools"
```

---

### Task 8: Runtime Switch to LangChain Agent

**Files:**
- Modify: `app/agent/core/runtime.py`
- Modify: `app/services/chat_service.py`
- Test: `tests/test_langchain_agent_runtime.py`

- [ ] **Step 1: Add failing runtime switch tests**

Append to `tests/test_langchain_agent_runtime.py`:

```python
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.agent.core.runtime import run_agent


@pytest.mark.asyncio
async def test_run_agent_uses_langchain_agent_when_configured(monkeypatch):
    monkeypatch.setattr("app.config.settings.AGENT_RUNTIME", "langchain")
    user = SimpleNamespace(id=7)
    db = AsyncMock()
    message = SimpleNamespace(role="user", content="查一下订单")
    fake_agent = AsyncMock()
    fake_agent.ainvoke.return_value = {"messages": [HumanMessage(content="查一下订单"), AIMessage(content="可以查询订单。")]}

    with patch("app.agent.core.runtime.get_langchain_agent", return_value=fake_agent):
        result = await run_agent(db=db, user=user, conversation_id=18, messages=[message])

    assert result.reply == "可以查询订单。"
    fake_agent.ainvoke.assert_awaited_once()
    _, kwargs = fake_agent.ainvoke.await_args
    assert kwargs["config"]["configurable"]["thread_id"] == "18"
    assert kwargs["context"].user_id == 7


@pytest.mark.asyncio
async def test_run_agent_keeps_legacy_path_when_configured(monkeypatch):
    monkeypatch.setattr("app.config.settings.AGENT_RUNTIME", "legacy")
    user = SimpleNamespace(id=7)
    db = AsyncMock()
    message = SimpleNamespace(role="user", content="你好")
    fake_graph = AsyncMock()
    fake_graph.ainvoke.return_value = {"messages": [HumanMessage(content="你好"), AIMessage(content="你好，有什么可以帮您？")]}

    with patch("app.agent.core.runtime.get_agent_graph", return_value=fake_graph):
        result = await run_agent(db=db, user=user, conversation_id=18, messages=[message])

    assert result.reply == "你好，有什么可以帮您？"
```

- [ ] **Step 2: Run runtime tests and verify failure**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_runtime.py -q
```

Expected: FAIL because `runtime.py` does not import/use `get_langchain_agent`.

- [ ] **Step 3: Update runtime imports**

In `app/agent/core/runtime.py`, add:

```python
from app.agent.core.langchain_agent import get_langchain_agent
from app.agent.schemas.context import AgentContext
from app.config import settings
```

- [ ] **Step 4: Split legacy and LangChain runtime paths**

Refactor `run_agent()`:

```python
async def run_agent(*, db: AsyncSession, user: User, conversation_id: int, messages: list[Message]) -> AgentResult:
    if settings.AGENT_RUNTIME == "langchain":
        return await _run_langchain_agent(db=db, user=user, conversation_id=conversation_id, messages=messages)
    return await _run_legacy_agent(db=db, user=user, conversation_id=conversation_id, messages=messages)
```

Move the existing function body into `_run_legacy_agent(...)`.

Add `_run_langchain_agent(...)`:

```python
async def _run_langchain_agent(*, db: AsyncSession, user: User, conversation_id: int, messages: list[Message]) -> AgentResult:
    lc_messages = messages_to_langchain(messages[-1:]) if messages else []
    result = await get_langchain_agent().ainvoke(
        {"messages": lc_messages},
        config={"configurable": {"thread_id": str(conversation_id)}},
        context=AgentContext(db=db, user_id=user.id, conversation_id=conversation_id),
    )
    final_messages = result["messages"]
    task_state = reduce_task_state(user_id=user.id, messages=final_messages)
    tool_calls = parse_tool_calls_from_messages(final_messages)
    return AgentResult(
        reply=_extract_agent_reply(final_messages),
        task_state=task_state,
        tool_calls=tool_calls,
        tool_call_count=len(tool_calls),
        confidence=task_state.confidence,
        should_transfer=task_state.intent == TaskIntent.TRANSFER_HUMAN,
    )
```

- [ ] **Step 5: Run runtime tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_runtime.py tests/test_agent_graph.py tests/test_agent_state_machine.py -q
```

Expected: PASS.

- [ ] **Step 6: Run chat service smoke tests if present**

Run:

```bash
.venv-langchain/bin/python -m pytest tests -q
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add app/agent/core/runtime.py app/services/chat_service.py tests/test_langchain_agent_runtime.py
git commit -m "feat: route runtime through langchain agent"
```

---

### Task 9: Switch Agent Factory to SQL Persistence

**Files:**
- Modify: `app/agent/core/langchain_agent.py`
- Test: `tests/test_langchain_agent_runtime.py`

- [ ] **Step 1: Add failing factory backend tests**

Append to `tests/test_langchain_agent_runtime.py`:

```python
from app.agent.persistence.checkpoint import AsyncSQLAlchemyCheckpointSaver
from app.agent.persistence.store import AsyncSQLAlchemyStore
from app.agent.core.langchain_agent import build_checkpointer, build_store


def test_build_checkpointer_uses_sql_backend_by_default(monkeypatch):
    monkeypatch.setattr("app.config.settings.AGENT_CHECKPOINT_BACKEND", "mysql")

    checkpointer = build_checkpointer()

    assert isinstance(checkpointer, AsyncSQLAlchemyCheckpointSaver)


def test_build_store_uses_sql_backend_by_default(monkeypatch):
    monkeypatch.setattr("app.config.settings.AGENT_STORE_BACKEND", "mysql")

    store = build_store()

    assert isinstance(store, AsyncSQLAlchemyStore)
```

- [ ] **Step 2: Run tests and verify failure**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_runtime.py::test_build_checkpointer_uses_sql_backend_by_default tests/test_langchain_agent_runtime.py::test_build_store_uses_sql_backend_by_default -q
```

Expected: FAIL because `build_checkpointer` and `build_store` do not exist.

- [ ] **Step 3: Add backend builders**

Modify `app/agent/core/langchain_agent.py`:

```python
from app.agent.persistence.checkpoint import AsyncSQLAlchemyCheckpointSaver
from app.agent.persistence.store import AsyncSQLAlchemyStore
from app.database import AsyncSessionLocal
from app.config import settings


def build_checkpointer():
    if settings.AGENT_CHECKPOINT_BACKEND == "memory":
        return InMemorySaver()
    return AsyncSQLAlchemyCheckpointSaver(AsyncSessionLocal)


def build_store():
    if settings.AGENT_STORE_BACKEND == "memory":
        return InMemoryStore()
    return AsyncSQLAlchemyStore(AsyncSessionLocal)
```

Change `get_langchain_agent()`:

```python
        checkpointer=build_checkpointer(),
        store=build_store(),
```

- [ ] **Step 4: Run factory tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_runtime.py -q
```

Expected: PASS.

- [ ] **Step 5: Run full tests**

Run:

```bash
.venv-langchain/bin/python -m pytest -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/agent/core/langchain_agent.py tests/test_langchain_agent_runtime.py
git commit -m "feat: use sql persistence for langchain agent"
```

---

### Task 10: Legacy Memory Migration Script

**Files:**
- Create: `scripts/migrate_agent_memory.py`
- Test: `tests/test_agent_memory_migration.py`

- [ ] **Step 1: Write failing migration tests**

Create `tests/test_agent_memory_migration.py`:

```python
from scripts.migrate_agent_memory import memory_to_store_items


def test_memory_to_store_items_maps_preference_and_fact():
    rows = [
        {"conversation_id": 18, "user_id": 7, "memory_type": "preference", "content": "用户希望简洁回答。"},
        {"conversation_id": 18, "user_id": 7, "memory_type": "fact", "content": "用户默认地址是上海。"},
    ]

    items = memory_to_store_items(rows)

    assert items == [
        (("users", "7", "preferences"), "reply_style", {"content": "用户希望简洁回答。", "source": "legacy"}),
        (("users", "7", "facts"), "fact_18", {"content": "用户默认地址是上海。", "source": "legacy"}),
    ]
```

- [ ] **Step 2: Run migration test and verify failure**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_memory_migration.py -q
```

Expected: FAIL with missing module.

- [ ] **Step 3: Add migration script**

Create `scripts/migrate_agent_memory.py`:

```python
"""Migrate legacy conversation_memories into LangGraph store/checkpoint records."""

from __future__ import annotations

import argparse
import asyncio
from typing import Iterable

from sqlalchemy import select

from app.agent.core.langchain_agent import build_store
from app.database import AsyncSessionLocal
from app.models.conversation import ConversationMemory


def memory_to_store_items(rows: Iterable[dict]):
    items = []
    for row in rows:
        conversation_id = str(row["conversation_id"])
        user_id = str(row["user_id"])
        memory_type = row["memory_type"]
        content = row["content"]
        if memory_type == "preference":
            items.append((("users", user_id, "preferences"), "reply_style", {"content": content, "source": "legacy"}))
        elif memory_type == "fact":
            items.append((("users", user_id, "facts"), f"fact_{conversation_id}", {"content": content, "source": "legacy"}))
        elif memory_type == "summary":
            items.append((("conversations", conversation_id, "summaries"), "legacy_summary", {"content": content, "source": "legacy"}))
        elif memory_type == "task_state":
            items.append((("conversations", conversation_id, "facts"), "last_known_task_state", {"content": content, "source": "legacy"}))
    return items


async def migrate(dry_run: bool = True) -> int:
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(ConversationMemory))).scalars().all()
        payloads = [
            {
                "conversation_id": row.conversation_id,
                "user_id": row.user_id,
                "memory_type": row.memory_type,
                "content": row.content,
            }
            for row in rows
        ]
    items = memory_to_store_items(payloads)
    if dry_run:
        for namespace, key, value in items:
            print(namespace, key, value)
        return len(items)
    store = build_store()
    for namespace, key, value in items:
        await store.aput(namespace, key, value)
    return len(items)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    count = asyncio.run(migrate(dry_run=not args.apply))
    print(f"migrated_items={count}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run migration tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_memory_migration.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/migrate_agent_memory.py tests/test_agent_memory_migration.py
git commit -m "feat: add legacy agent memory migration"
```

---

### Task 11: Prompt and Routing Tightening

**Files:**
- Modify: `app/agent/prompts.py`
- Test: `tests/test_langchain_agent_runtime.py`

- [ ] **Step 1: Add failing prompt regression test**

Append to `tests/test_langchain_agent_runtime.py`:

```python
from app.agent.prompts import SYSTEM_PROMPT


def test_prompt_distinguishes_policy_from_personal_order_tools():
    assert "纯规则问题中提到“订单”不等于必须查订单" in SYSTEM_PROMPT
    assert "使用知识库回答时必须附来源链接" in SYSTEM_PROMPT
    assert "非电商客服范围" in SYSTEM_PROMPT
```

- [ ] **Step 2: Run prompt test and verify failure**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_runtime.py::test_prompt_distinguishes_policy_from_personal_order_tools -q
```

Expected: FAIL because the exact stricter prompt text is absent.

- [ ] **Step 3: Update prompt**

In `app/agent/prompts.py`, add these rules under tool selection and tool result handling:

```text
- 用户问规则、条件、流程、时效、费用时，优先调用 search_faq_knowledge。
- 只有用户明确查询“我的订单 / 我的物流 / 我的售后状态”等个人业务数据时，才调用订单、物流或售后业务工具。
- 纯规则问题中提到“订单”不等于必须查订单。
- 非电商客服范围的问题，应简短说明无法处理，不调用业务工具或知识库。
- 使用知识库回答时必须附来源链接。
- 知识库资料没有明确支持的内容不要补充；资料不足时说“我暂时没有查到明确规则”。
```

- [ ] **Step 4: Run prompt tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_langchain_agent_runtime.py::test_prompt_distinguishes_policy_from_personal_order_tools -q
```

Expected: PASS.

- [ ] **Step 5: Run all Agent deterministic tests**

Run:

```bash
.venv-langchain/bin/python -m pytest tests/test_agent_graph.py tests/test_agent_state_machine.py tests/test_agent_tools.py tests/test_langchain_agent_tools.py tests/test_langchain_agent_runtime.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/agent/prompts.py tests/test_langchain_agent_runtime.py
git commit -m "fix: tighten langchain agent routing prompt"
```

---

### Task 12: End-to-End Verification and Evaluation Run

**Files:**
- Modify: `README.md`
- Artifact: `data/rag_eval/answer_runs/langchain-agent-v1/report.md`

- [ ] **Step 1: Run full test suite**

Run:

```bash
.venv-langchain/bin/python -m pytest -q
```

Expected: `129 passed` or a higher pass count with zero failures.

- [ ] **Step 2: Run import smoke test**

Run:

```bash
.venv-langchain/bin/python - <<'PY'
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from app.agent.core.langchain_agent import get_langchain_agent
print(create_agent, ChatOpenAI, type(get_langchain_agent()))
PY
```

Expected: prints callable/class/compiled graph without exception.

- [ ] **Step 3: Run online answer evaluation**

Run only after confirming MySQL eval DB is available:

```bash
EVAL_DATABASE_URL=mysql+aiomysql://root@localhost:3306/ecommerce_cs_eval \
AGENT_RUNTIME=langchain \
.venv-langchain/bin/python scripts/rag_answer_eval.py \
  --reset-eval-db \
  --repetitions 3 \
  --concurrency 3 \
  --run-id langchain-agent-v1
```

Expected:

- `300` attempts.
- `0` execution errors.
- report written to `data/rag_eval/answer_runs/langchain-agent-v1/report.md`.

- [ ] **Step 4: Compare key metrics with baseline-v2**

Open both reports:

```bash
sed -n '1,120p' data/rag_eval/answer_runs/baseline-v2/report.md
sed -n '1,120p' data/rag_eval/answer_runs/langchain-agent-v1/report.md
```

Required comparison:

- Routing exact match >= `84.0%`.
- Extra tool rate < `14.0%`.
- Execution errors = `0`.
- Quality Judge means not lower by more than `0.1`.
- Faithfulness mean not lower by more than `0.1`.

- [ ] **Step 5: Update README runtime section**

Add to `README.md`:

```markdown
### LangChain Agent runtime

Use the Python 3.11 migration environment:

```bash
source .venv-langchain/bin/activate
```

Select runtime:

```bash
AGENT_RUNTIME=langchain
```

Rollback:

```bash
AGENT_RUNTIME=legacy
```
```

- [ ] **Step 6: Commit final verification artifacts**

```bash
git add README.md data/rag_eval/answer_runs/langchain-agent-v1/report.md
git commit -m "docs: document langchain agent runtime"
```

Do not commit `results.json`, `checkpoint.jsonl`, or `data/chroma/chroma.sqlite3`.

---

## Final Handoff Checklist

- [ ] `.venv-langchain/bin/python -m pytest -q` passes.
- [ ] `AGENT_RUNTIME=legacy` still works.
- [ ] `AGENT_RUNTIME=langchain` works.
- [ ] MySQL checkpointer and store tests pass.
- [ ] LangChain tool tests pass.
- [ ] Legacy `conversation_memories` migration script dry-run works.
- [ ] Online answer eval report exists for `langchain-agent-v1`.
- [ ] Evaluation comparison is documented in final response.
- [ ] Working tree contains no unintended `data/chroma/chroma.sqlite3` changes.

