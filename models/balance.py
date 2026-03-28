from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class Balance:
    player_id: str
    current_balance: float
    updated_at: datetime | None = None

    def to_dict(self) -> dict:
        return {
            "player_id": self.player_id,
            "current_balance": self.current_balance,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Balance":
        return cls(
            player_id=data.get("player_id", ""),
            current_balance=float(data.get("current_balance", 0.0)),
            updated_at=data.get("updated_at"),
        )
