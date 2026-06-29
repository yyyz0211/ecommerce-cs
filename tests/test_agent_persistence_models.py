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
