from __future__ import annotations

from firebase_admin import firestore

from models.balance import Balance
from models.player import Player
from utils.errors import (
    PlayerAlreadyLinkedError,
    PlayerNameAmbiguousError,
    PlayerNotFoundError,
    PlayerNotLinkedError,
    ValidationError,
)
from utils.time_utils import utc_now


class PlayerService:
    def __init__(self, db: firestore.Client):
        self.db = db
        self.players = db.collection("players")
        self.balances = db.collection("balances")

    def create_player(
        self,
        name: str,
        role: str = "player",
        discord_user_id: str | None = None,
    ) -> Player:
        clean_name = name.strip()
        clean_role = role.strip() or "player"

        if not clean_name:
            raise ValidationError("El nombre del jugador es obligatorio.")

        if discord_user_id:
            existing_owner = self._find_player_by_discord_user(discord_user_id)
            if existing_owner is not None:
                raise PlayerAlreadyLinkedError(
                    f"El discord_user_id ya esta vinculado al jugador {existing_owner.name} ({existing_owner.id})."
                )

        now = utc_now()
        player_ref = self.players.document()

        player = Player(
            id=player_ref.id,
            name=clean_name,
            discord_user_id=discord_user_id,
            role=clean_role,
            created_at=now,
        )
        player_ref.set(player.to_dict())

        # Cada jugador tiene su balance en un documento con el mismo id.
        self.balances.document(player.id).set(
            Balance(player_id=player.id, current_balance=0.0, updated_at=now).to_dict()
        )

        return player

    def link_discord_user(self, player_identifier: str, discord_user_id: str) -> Player:
        clean_identifier = player_identifier.strip()
        clean_discord_user_id = str(discord_user_id).strip()

        if not clean_identifier:
            raise ValidationError("Debes indicar un player_id o nombre de jugador.")
        if not clean_discord_user_id:
            raise ValidationError("El discord_user_id es obligatorio.")

        player = self.find_player_by_identifier(clean_identifier)

        if player.discord_user_id and player.discord_user_id != clean_discord_user_id:
            raise PlayerAlreadyLinkedError(
                f"El jugador {player.name} ({player.id}) ya esta vinculado a otro usuario."
            )

        existing_owner = self._find_player_by_discord_user(clean_discord_user_id)
        if existing_owner and existing_owner.id != player.id:
            raise PlayerAlreadyLinkedError(
                f"Tu usuario ya esta vinculado al jugador {existing_owner.name} ({existing_owner.id})."
            )

        self.players.document(player.id).update({"discord_user_id": clean_discord_user_id})
        player.discord_user_id = clean_discord_user_id
        return player

    def get_player_by_id(self, player_id: str) -> Player:
        doc = self.players.document(player_id).get()
        if not doc.exists:
            raise PlayerNotFoundError(f"No existe jugador con id '{player_id}'.")
        return Player.from_dict(doc.to_dict() or {})

    def get_player_by_discord_user(self, discord_user_id: str) -> Player:
        player = self._find_player_by_discord_user(discord_user_id)
        if player is None:
            raise PlayerNotLinkedError(
                "Tu usuario de Discord no esta vinculado a ningun jugador."
            )
        return player

    def get_optional_player_by_discord_user(self, discord_user_id: str) -> Player | None:
        return self._find_player_by_discord_user(discord_user_id)

    def ensure_player_for_discord_user(
        self,
        discord_user_id: str,
        display_name: str,
        player_role: str = "player",
    ) -> tuple[Player, bool]:
        clean_discord_user_id = str(discord_user_id).strip()
        clean_display_name = display_name.strip()
        if not clean_discord_user_id:
            raise ValidationError("discord_user_id es obligatorio.")
        if not clean_display_name:
            raise ValidationError("display_name es obligatorio.")

        existing_player = self._find_player_by_discord_user(clean_discord_user_id)
        if existing_player is not None:
            if existing_player.name != clean_display_name:
                self.players.document(existing_player.id).update({"name": clean_display_name})
                existing_player.name = clean_display_name
            return existing_player, False

        created = self.create_player(
            name=clean_display_name,
            role=player_role,
            discord_user_id=clean_discord_user_id,
        )
        return created, True

    def find_player_by_identifier(self, identifier: str) -> Player:
        clean_identifier = identifier.strip()
        if not clean_identifier:
            raise ValidationError("El identificador de jugador no puede estar vacio.")

        by_id_doc = self.players.document(clean_identifier).get()
        if by_id_doc.exists:
            return Player.from_dict(by_id_doc.to_dict() or {})

        name_docs = list(self.players.where("name", "==", clean_identifier).limit(2).stream())
        if not name_docs:
            raise PlayerNotFoundError(
                f"No existe jugador con id o nombre '{clean_identifier}'."
            )
        if len(name_docs) > 1:
            raise PlayerNameAmbiguousError(
                "Hay mas de un jugador con ese nombre. Usa el player_id para vincular."
            )

        return Player.from_dict(name_docs[0].to_dict() or {})

    def delete_player(self, player_identifier: str, delete_movements: bool = True) -> dict[str, int]:
        player = self.find_player_by_identifier(player_identifier)

        deleted_movements = 0
        if delete_movements:
            movements_query = self.db.collection("balance_movements").where(
                "player_id", "==", player.id
            )
            batch = self.db.batch()
            batch_count = 0
            for movement_doc in movements_query.stream():
                batch.delete(movement_doc.reference)
                batch_count += 1
                deleted_movements += 1
                if batch_count >= 400:
                    batch.commit()
                    batch = self.db.batch()
                    batch_count = 0
            if batch_count > 0:
                batch.commit()

        self.balances.document(player.id).delete()
        self.players.document(player.id).delete()

        return {"deleted_movements": deleted_movements}

    def _find_player_by_discord_user(self, discord_user_id: str) -> Player | None:
        clean_discord_user_id = str(discord_user_id).strip()
        if not clean_discord_user_id:
            return None

        docs = list(
            self.players.where("discord_user_id", "==", clean_discord_user_id).limit(1).stream()
        )
        if not docs:
            return None
        return Player.from_dict(docs[0].to_dict() or {})
