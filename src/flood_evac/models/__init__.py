"""
Public API for the flood_evac.models package.

Re-exports all pure dataclass domain models for use by downstream phases.
These models have no Pydantic dependency — stdlib only.
"""
from flood_evac.models.data import (
    Agent,
    Packet,
    PacketStatus,
    SimulationResult,
    TickSnapshot,
)

__all__ = [
    "PacketStatus",
    "Packet",
    "Agent",
    "TickSnapshot",
    "SimulationResult",
]
