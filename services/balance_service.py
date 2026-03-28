from __future__ import annotations

from firebase_admin import firestore

from models.balance import Balance
from models.movement import BalanceMovement
from utils.errors import InsufficientBalanceError, PlayerNotFoundError, ValidationError
from utils.time_utils import utc_now


class BalanceService:
    def __init__(self, db: firestore.Client):
        self.db = db
        self.players = db.collection("players")
        self.balances = db.collection("balances")
        self.movements = db.collection("balance_movements")

    def get_balance(self, player_id: str) -> Balance:
        self._assert_player_exists(player_id)

        balance_doc = self.balances.document(player_id).get()
        if not balance_doc.exists:
            fresh_balance = Balance(player_id=player_id, current_balance=0.0, updated_at=utc_now())
            self.balances.document(player_id).set(fresh_balance.to_dict())
            return fresh_balance

        return Balance.from_dict(balance_doc.to_dict() or {})

    def add_balance(self, player_id: str, amount: float, reason: str, created_by: str) -> float:
        return self._apply_movement(
            player_id=player_id,
            amount=amount,
            movement_type="credit",
            reason=reason,
            created_by=created_by,
        )

    def subtract_balance(
        self, player_id: str, amount: float, reason: str, created_by: str
    ) -> float:
        return self._apply_movement(
            player_id=player_id,
            amount=amount,
            movement_type="debit",
            reason=reason,
            created_by=created_by,
        )

    def get_history(self, player_id: str, limit: int = 10) -> list[BalanceMovement]:
        self._assert_player_exists(player_id)
        if limit <= 0:
            raise ValidationError("El limite debe ser mayor a 0.")

        docs = self.movements.where("player_id", "==", player_id).order_by(
            "created_at", direction=firestore.Query.DESCENDING
        ).limit(limit).stream()

        result: list[BalanceMovement] = []
        for doc in docs:
            data = doc.to_dict() or {}
            if "id" not in data:
                data["id"] = doc.id
            result.append(BalanceMovement.from_dict(data))
        return result

    def _apply_movement(
        self,
        player_id: str,
        amount: float,
        movement_type: str,
        reason: str,
        created_by: str,
    ) -> float:
        self._assert_player_exists(player_id)

        clean_amount = self._normalize_amount(amount)
        clean_reason = reason.strip()
        clean_created_by = created_by.strip() or "system"

        if not clean_reason:
            raise ValidationError("Debes indicar un motivo para el movimiento.")
        if movement_type not in {"credit", "debit"}:
            raise ValidationError("Tipo de movimiento invalido. Usa 'credit' o 'debit'.")

        balance_ref = self.balances.document(player_id)
        movement_ref = self.movements.document()
        transaction = self.db.transaction()

        @firestore.transactional
        def apply_transaction(txn: firestore.Transaction) -> float:
            now = utc_now()
            snapshot = balance_ref.get(transaction=txn)
            current_balance = 0.0
            if snapshot.exists:
                data = snapshot.to_dict() or {}
                current_balance = float(data.get("current_balance", 0.0))

            if movement_type == "credit":
                new_balance = round(current_balance + clean_amount, 2)
            else:
                new_balance = round(current_balance - clean_amount, 2)
                if new_balance < 0:
                    raise InsufficientBalanceError(
                        f"Fondos insuficientes. Balance actual: {current_balance:.2f}"
                    )

            txn.set(
                balance_ref,
                {
                    "player_id": player_id,
                    "current_balance": new_balance,
                    "updated_at": now,
                },
                merge=True,
            )

            movement = BalanceMovement(
                id=movement_ref.id,
                player_id=player_id,
                amount=clean_amount,
                movement_type=movement_type,
                reason=clean_reason,
                created_by=clean_created_by,
                created_at=now,
            )
            txn.set(movement_ref, movement.to_dict())
            return new_balance

        return apply_transaction(transaction)

    def _assert_player_exists(self, player_id: str) -> None:
        if not player_id.strip():
            raise ValidationError("player_id es obligatorio.")

        if not self.players.document(player_id).get().exists:
            raise PlayerNotFoundError(f"No existe jugador con id '{player_id}'.")

    @staticmethod
    def _normalize_amount(amount: float) -> float:
        try:
            value = round(float(amount), 2)
        except (TypeError, ValueError) as exc:
            raise ValidationError("El monto debe ser numerico.") from exc
        if value <= 0:
            raise ValidationError("El monto debe ser mayor a 0.")
        return value
