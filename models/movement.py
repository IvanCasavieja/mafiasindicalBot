from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class BalanceMovement:
    id: str
    player_id: str
    amount: float
    movement_type: str
    reason: str
    created_by: str
    created_at: datetime | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "player_id": self.player_id,
            "amount": self.amount,
            "type": self.movement_type,
            "reason": self.reason,
            "created_by": self.created_by,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BalanceMovement":
        return cls(
            id=data.get("id", ""),
            player_id=data.get("player_id", ""),
            amount=float(data.get("amount", 0.0)),
            movement_type=data.get("type", ""),
            reason=data.get("reason", ""),
            created_by=data.get("created_by", ""),
            created_at=data.get("created_at"),
        )
