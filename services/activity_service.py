from __future__ import annotations

from datetime import datetime
import unicodedata

from firebase_admin import firestore

from models.activity import Activity
from utils.errors import ActivityNotFoundError, ValidationError
from utils.time_utils import utc_now

BALANCE_ALLOWED_ACTIVITY_KEYS = {
    "grupales",
    "avaloniana",
    "avalonianas",
    "estatica",
    "estaticas",
    "roaming",
    "romaing",
}


class ActivityService:
    def __init__(self, db: firestore.Client):
        self.db = db
        self.activities = db.collection("activities")

    def create_activity(
        self,
        *,
        activity_type: str,
        title: str,
        loot_type: str,
        created_by: str,
        created_by_name: str,
        guild_id: str,
        channel_id: str,
        thread_id: str,
        open_hours: int,
        close_at: datetime,
        ping_text: str,
        roster_text: str,
        participants: list[dict] | None = None,
        metadata: dict | None = None,
    ) -> Activity:
        clean_title = title.strip()
        clean_activity_type = activity_type.strip()
        clean_loot_type = loot_type.strip()
        if not clean_title:
            raise ValidationError("El titulo de la actividad es obligatorio.")
        if not clean_activity_type:
            raise ValidationError("El tipo de actividad es obligatorio.")
        if not clean_loot_type:
            raise ValidationError("El tipo de loot es obligatorio.")
        clean_loot_type = self._validate_loot_for_activity(clean_activity_type, clean_loot_type)
        if open_hours <= 0:
            raise ValidationError("open_hours debe ser mayor a 0.")

        now = utc_now()
        ref = self.activities.document()
        activity = Activity(
            id=ref.id,
            activity_type=clean_activity_type,
            title=clean_title,
            loot_type=clean_loot_type,
            status="open",
            created_by=created_by,
            created_by_name=created_by_name,
            guild_id=guild_id,
            channel_id=channel_id,
            thread_id=thread_id,
            open_hours=open_hours,
            created_at=now,
            updated_at=now,
            close_at=close_at,
            ping_text=ping_text,
            roster_text=roster_text,
            participants=participants or [],
            metadata=metadata or {},
        )
        ref.set(activity.to_dict())
        return activity

    def get_activity_by_id(self, activity_id: str) -> Activity:
        doc = self.activities.document(activity_id).get()
        if not doc.exists:
            raise ActivityNotFoundError(f"No existe actividad con id '{activity_id}'.")
        return Activity.from_dict(doc.to_dict() or {})

    def get_activity_by_thread_id(self, thread_id: str) -> Activity | None:
        docs = list(self.activities.where("thread_id", "==", str(thread_id)).limit(1).stream())
        if not docs:
            return None
        return Activity.from_dict(docs[0].to_dict() or {})

    def update_activity(self, activity_id: str, updates: dict) -> Activity:
        if not updates:
            return self.get_activity_by_id(activity_id)

        current = self.get_activity_by_id(activity_id)
        resolved_activity_type = str(
            updates.get("activity_type", current.activity_type)
        ).strip()
        resolved_loot_type = str(updates.get("loot_type", current.loot_type)).strip()
        if not resolved_activity_type:
            raise ValidationError("El tipo de actividad es obligatorio.")
        if not resolved_loot_type:
            raise ValidationError("El tipo de loot es obligatorio.")
        validated_loot = self._validate_loot_for_activity(
            resolved_activity_type,
            resolved_loot_type,
        )
        if "loot_type" in updates:
            updates["loot_type"] = validated_loot

        updates = dict(updates)
        updates["updated_at"] = utc_now()
        self.activities.document(activity_id).update(updates)
        return self.get_activity_by_id(activity_id)

    def set_template_message_id(self, activity_id: str, message_id: str) -> None:
        self.activities.document(activity_id).update(
            {"template_message_id": str(message_id), "updated_at": utc_now()}
        )

    def get_due_open_activities(self, now: datetime, limit: int = 50) -> list[Activity]:
        docs = self.activities.where("close_at", "<=", now).limit(limit).stream()
        result: list[Activity] = []
        for doc in docs:
            activity = Activity.from_dict(doc.to_dict() or {})
            if activity.status == "open":
                result.append(activity)
        return result

    def mark_closed(self, activity_id: str, *, reason: str = "auto_close") -> Activity:
        return self.update_activity(
            activity_id,
            {
                "status": "closed",
                "closed_at": utc_now(),
                "closed_reason": reason,
            },
        )

    @staticmethod
    def _normalize_activity_key(value: str) -> str:
        normalized = unicodedata.normalize("NFKD", value or "")
        without_accents = "".join(
            char for char in normalized if not unicodedata.combining(char)
        )
        return without_accents.strip().lower()

    def _validate_loot_for_activity(self, activity_type: str, loot_type: str) -> str:
        clean_loot = loot_type.strip().title()
        if clean_loot not in {"Split", "Grupo", "Balance"}:
            raise ValidationError("Loot invalido. Valores permitidos: Split, Grupo, Balance.")

        activity_key = self._normalize_activity_key(activity_type)
        if clean_loot == "Balance" and activity_key not in BALANCE_ALLOWED_ACTIVITY_KEYS:
            raise ValidationError(
                "El loot `Balance` solo esta habilitado para: Grupales, Avaloniana, "
                "Estatica y Roaming."
            )

        return clean_loot
