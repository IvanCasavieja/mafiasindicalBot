from __future__ import annotations

import logging

from config import get_settings
from discord_bot import create_bot
from firebase import get_firestore_client
from services import ActivityService, BalanceService, PlayerService


def main() -> None:
    logging.basicConfig(level=logging.INFO)

    settings = get_settings()
    db = get_firestore_client(settings)

    player_service = PlayerService(db)
    balance_service = BalanceService(db)
    activity_service = ActivityService(db)

    bot = create_bot(
        player_service=player_service,
        balance_service=balance_service,
        activity_service=activity_service,
        history_default_limit=settings.history_default_limit,
        guild_id=settings.discord_guild_id,
        logo_path=settings.discord_logo_path,
        manager_role_ids=settings.manager_role_ids,
        manager_role_names=settings.manager_role_names,
        auto_sync_members=settings.auto_sync_members,
        default_player_role=settings.default_player_role,
        activity_channel_id=settings.activity_channel_id,
        activity_ping_role_name=settings.activity_ping_role_name,
    )
    bot.run(settings.discord_token)


if __name__ == "__main__":
    main()
