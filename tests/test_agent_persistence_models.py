from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects import mysql

from app.models.agent_persistence import AgentCheckpoint, AgentCheckpointWrite, AgentStoreItem
from app.models.base import Base


def _unique_constraint_columns(table, constraint_name):
    for constraint in table.constraints:
        if isinstance(constraint, UniqueConstraint) and constraint.name == constraint_name:
            return {column.name for column in constraint.columns}

    raise AssertionError(f"Unique constraint {constraint_name} not found")


def _assert_mysql_longtext(model, column_name):
    column_type = model.__table__.c[column_name].type

    assert isinstance(column_type.dialect_impl(mysql.dialect()), mysql.LONGTEXT)


def test_agent_persistence_tables_are_registered():
    table_names = set(Base.metadata.tables)

    assert "agent_checkpoints" in table_names
    assert "agent_checkpoint_writes" in table_names
    assert "agent_store_items" in table_names


def test_agent_checkpoint_has_unique_constraint():
    names = {constraint.name for constraint in AgentCheckpoint.__table__.constraints}

    assert "uq_agent_checkpoint" in names
    assert _unique_constraint_columns(AgentCheckpoint.__table__, "uq_agent_checkpoint") == {
        "thread_id",
        "checkpoint_ns",
        "checkpoint_id",
    }


def test_agent_checkpoint_write_has_unique_constraint():
    names = {constraint.name for constraint in AgentCheckpointWrite.__table__.constraints}

    assert "uq_agent_checkpoint_write" in names
    assert _unique_constraint_columns(AgentCheckpointWrite.__table__, "uq_agent_checkpoint_write") == {
        "thread_id",
        "checkpoint_ns",
        "checkpoint_id",
        "task_id",
        "idx",
    }


def test_agent_store_item_has_unique_constraint():
    names = {constraint.name for constraint in AgentStoreItem.__table__.constraints}

    assert "uq_agent_store_item" in names
    assert _unique_constraint_columns(AgentStoreItem.__table__, "uq_agent_store_item") == {
        "namespace",
        "key",
    }


def test_agent_store_item_namespace_length_fits_mysql_utf8mb4_index_limit():
    assert AgentStoreItem.__table__.c.namespace.type.length == 512


def test_serialized_payload_columns_use_mysql_longtext_variant():
    _assert_mysql_longtext(AgentCheckpoint, "checkpoint_payload")
    _assert_mysql_longtext(AgentCheckpoint, "metadata_payload")
    _assert_mysql_longtext(AgentCheckpointWrite, "value_payload")
    _assert_mysql_longtext(AgentStoreItem, "value_json")
