from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True, slots=True)
class Settings:
    discord_token: str
    firebase_credentials_path: Path
    firebase_project_id: str
    discord_guild_id: int | None
    history_default_limit: int
    discord_logo_path: Path | None
    manager_role_ids: tuple[int, ...]
    manager_role_names: tuple[str, ...]
    auto_sync_members: bool
    default_player_role: str
    activity_channel_id: int | None
    activity_ping_role_name: str


def get_settings() -> Settings:
    discord_token = os.getenv("DISCORD_TOKEN", "").strip()
    firebase_credentials_path = os.getenv("FIREBASE_CREDENTIALS_PATH", "").strip()
    firebase_project_id = os.getenv("FIREBASE_PROJECT_ID", "mate-dac22").strip() or "mate-dac22"

    raw_guild_id = os.getenv("DISCORD_GUILD_ID", "").strip()
    raw_history_limit = os.getenv("HISTORY_DEFAULT_LIMIT", "10").strip()
    raw_logo_path = os.getenv("DISCORD_LOGO_PATH", "").strip()
    raw_manager_role_ids = os.getenv("DISCORD_MANAGER_ROLE_IDS", "").strip()
    raw_manager_role_names = os.getenv("DISCORD_MANAGER_ROLE_NAMES", "GM").strip()
    raw_auto_sync_members = os.getenv("DISCORD_AUTO_SYNC_MEMBERS", "true").strip()
    raw_default_player_role = os.getenv("DEFAULT_PLAYER_ROLE", "player").strip()
    raw_activity_channel_id = os.getenv("ACTIVITY_CHANNEL_ID", "").strip()
    raw_activity_ping_role_name = os.getenv("ACTIVITY_PING_ROLE_NAME", "Mafia sindical").strip()

    missing_vars: list[str] = []
    if not discord_token:
        missing_vars.append("DISCORD_TOKEN")
    if not firebase_credentials_path:
        missing_vars.append("FIREBASE_CREDENTIALS_PATH")

    if missing_vars:
        joined = ", ".join(missing_vars)
        raise ValueError(f"Faltan variables de entorno requeridas: {joined}")

    discord_guild_id: int | None = None
    if raw_guild_id:
        try:
            discord_guild_id = int(raw_guild_id)
        except ValueError as exc:
            raise ValueError("DISCORD_GUILD_ID debe ser un numero entero.") from exc

    try:
        history_default_limit = int(raw_history_limit)
    except ValueError as exc:
        raise ValueError("HISTORY_DEFAULT_LIMIT debe ser un numero entero.") from exc

    if history_default_limit <= 0:
        raise ValueError("HISTORY_DEFAULT_LIMIT debe ser mayor a 0.")

    discord_logo_path: Path | None = None
    if raw_logo_path:
        candidate = Path(raw_logo_path)
        discord_logo_path = candidate if candidate.is_absolute() else (BASE_DIR / candidate)
    else:
        default_logo = BASE_DIR / "Mafia logo.png"
        if default_logo.is_file():
            discord_logo_path = default_logo

    manager_role_ids: list[int] = []
    if raw_manager_role_ids:
        for item in raw_manager_role_ids.split(","):
            clean_item = item.strip()
            if not clean_item:
                continue
            try:
                manager_role_ids.append(int(clean_item))
            except ValueError as exc:
                raise ValueError(
                    "DISCORD_MANAGER_ROLE_IDS debe tener IDs numericos separados por coma."
                ) from exc

    manager_role_names: list[str] = []
    for item in raw_manager_role_names.split(","):
        clean_item = item.strip()
        if clean_item:
            manager_role_names.append(clean_item.lower())

    auto_sync_members = raw_auto_sync_members.lower() in {"1", "true", "yes", "on"}
    default_player_role = raw_default_player_role or "player"

    activity_channel_id: int | None = None
    if raw_activity_channel_id:
        try:
            activity_channel_id = int(raw_activity_channel_id)
        except ValueError as exc:
            raise ValueError("ACTIVITY_CHANNEL_ID debe ser un numero entero.") from exc
    activity_ping_role_name = raw_activity_ping_role_name or "Mafia sindical"

    return Settings(
        discord_token=discord_token,
        firebase_credentials_path=Path(firebase_credentials_path),
        firebase_project_id=firebase_project_id,
        discord_guild_id=discord_guild_id,
        history_default_limit=history_default_limit,
        discord_logo_path=discord_logo_path,
        manager_role_ids=tuple(manager_role_ids),
        manager_role_names=tuple(manager_role_names),
        auto_sync_members=auto_sync_members,
        default_player_role=default_player_role,
        activity_channel_id=activity_channel_id,
        activity_ping_role_name=activity_ping_role_name,
    )
