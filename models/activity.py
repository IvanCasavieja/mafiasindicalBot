from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class Activity:
    id: str
    activity_type: str
    title: str
    loot_type: str
    status: str
    created_by: str
    created_by_name: str
    guild_id: str
    channel_id: str
    thread_id: str
    open_hours: int
    created_at: datetime | None = None
    updated_at: datetime | None = None
    close_at: datetime | None = None
    closed_at: datetime | None = None
    template_message_id: str | None = None
    ping_text: str = "@Mafia sindical"
    roster_text: str = ""
    participants: list[dict] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "activity_type": self.activity_type,
            "title": self.title,
            "loot_type": self.loot_type,
            "status": self.status,
            "created_by": self.created_by,
            "created_by_name": self.created_by_name,
            "guild_id": self.guild_id,
            "channel_id": self.channel_id,
            "thread_id": self.thread_id,
            "open_hours": self.open_hours,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "close_at": self.close_at,
            "closed_at": self.closed_at,
            "template_message_id": self.template_message_id,
            "ping_text": self.ping_text,
            "roster_text": self.roster_text,
            "participants": self.participants,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Activity":
        return cls(
            id=data.get("id", ""),
            activity_type=data.get("activity_type", ""),
            title=data.get("title", ""),
            loot_type=data.get("loot_type", ""),
            status=data.get("status", "open"),
            created_by=data.get("created_by", ""),
            created_by_name=data.get("created_by_name", ""),
            guild_id=data.get("guild_id", ""),
            channel_id=data.get("channel_id", ""),
            thread_id=data.get("thread_id", ""),
            open_hours=int(data.get("open_hours", 0)),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
            close_at=data.get("close_at"),
            closed_at=data.get("closed_at"),
            template_message_id=data.get("template_message_id"),
            ping_text=data.get("ping_text", "@Mafia sindical"),
            roster_text=data.get("roster_text", ""),
            participants=data.get("participants", []),
            metadata=data.get("metadata", {}),
        )
