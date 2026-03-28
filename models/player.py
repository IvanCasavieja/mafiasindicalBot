from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class Player:
    id: str
    name: str
    discord_user_id: str | None
    role: str
    created_at: datetime | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "discord_user_id": self.discord_user_id,
            "role": self.role,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Player":
        return cls(
            id=data.get("id", ""),
            name=data.get("name", ""),
            discord_user_id=data.get("discord_user_id"),
            role=data.get("role", "player"),
            created_at=data.get("created_at"),
        )
