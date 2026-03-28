from __future__ import annotations

import asyncio
from pathlib import Path

import discord
from discord.ext import commands

from discord_bot.commands import BalanceCommands
from models.activity import Activity
from services.activity_service import ActivityService
from services.balance_service import BalanceService
from services.player_service import PlayerService
from utils.time_utils import utc_now


class GuildBalanceBot(commands.Bot):
    def __init__(
        self,
        player_service: PlayerService,
        balance_service: BalanceService,
        activity_service: ActivityService,
        history_default_limit: int,
        guild_id: int | None,
        logo_path: Path | None,
        manager_role_ids: tuple[int, ...],
        manager_role_names: tuple[str, ...],
        auto_sync_members: bool,
        default_player_role: str,
        activity_channel_id: int | None,
        activity_ping_role_name: str,
    ):
        intents = discord.Intents.none()
        intents.guilds = True
        intents.members = auto_sync_members

        super().__init__(command_prefix=commands.when_mentioned, intents=intents)
        self.player_service = player_service
        self.balance_service = balance_service
        self.activity_service = activity_service
        self.history_default_limit = history_default_limit
        self.guild_id = guild_id
        self.logo_path = logo_path
        self.manager_role_ids = manager_role_ids
        self.manager_role_names = manager_role_names
        self.auto_sync_members = auto_sync_members
        self.default_player_role = default_player_role
        self.activity_channel_id = activity_channel_id
        self.activity_ping_role_name = activity_ping_role_name
        self._activity_closer_task: asyncio.Task | None = None

    async def setup_hook(self) -> None:
        await self.add_cog(
            BalanceCommands(
                bot=self,
                player_service=self.player_service,
                balance_service=self.balance_service,
                activity_service=self.activity_service,
                history_default_limit=self.history_default_limit,
                logo_path=self.logo_path,
                manager_role_ids=self.manager_role_ids,
                manager_role_names=self.manager_role_names,
                default_player_role=self.default_player_role,
                activity_channel_id=self.activity_channel_id,
                activity_ping_role_name=self.activity_ping_role_name,
            )
        )

        if self.guild_id:
            guild = discord.Object(id=self.guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            print(f"[Discord] {len(synced)} comandos sincronizados para guild {self.guild_id}.")
            if self.application_id is not None:
                try:
                    await self.http.bulk_upsert_global_commands(
                        self.application_id,
                        payload=[],
                    )
                    print("[Discord] Comandos globales limpiados (evita duplicados con guild).")
                except Exception as exc:
                    print(f"[Discord] No se pudo limpiar comandos globales: {exc}")
        else:
            synced = await self.tree.sync()
            print(f"[Discord] {len(synced)} comandos globales sincronizados.")

    async def on_ready(self) -> None:
        user = self.user
        if user is None:
            return
        print(f"[Discord] Bot conectado como {user} (ID: {user.id})")

        if self._activity_closer_task is None or self._activity_closer_task.done():
            self._activity_closer_task = asyncio.create_task(self._activity_closer_loop())

        if self.auto_sync_members:
            if self.guild_id:
                guild = self.get_guild(self.guild_id)
                if guild is not None:
                    try:
                        created, skipped = await self.sync_members_in_guild(guild)
                        print(
                            "[Discord] Sincronizacion inicial miembros completada "
                            f"(creados: {created}, existentes/saltados: {skipped})."
                        )
                    except Exception as exc:
                        print(f"[Discord] Error en sincronizacion inicial de miembros: {exc}")
                else:
                    print("[Discord] No se pudo cargar el guild para sincronizacion inicial.")
            else:
                print(
                    "[Discord] DISCORD_GUILD_ID no configurado. "
                    "No se ejecuta sincronizacion automatica inicial."
                )

    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if not self.auto_sync_members:
            return
        if self.guild_id and after.guild.id != self.guild_id:
            return

        was_eligible = self._is_member_eligible(before)
        is_eligible = self._is_member_eligible(after)
        if not is_eligible:
            return
        if not was_eligible or before.display_name != after.display_name:
            try:
                self.player_service.ensure_player_for_discord_user(
                    discord_user_id=str(after.id),
                    display_name=after.display_name,
                    player_role=self.default_player_role,
                )
            except Exception as exc:
                print(f"[Discord] Error auto-sincronizando miembro {after.id}: {exc}")

    async def sync_members_in_guild(self, guild: discord.Guild) -> tuple[int, int]:
        created = 0
        skipped = 0
        async for member in guild.fetch_members(limit=None):
            if not self._is_member_eligible(member):
                skipped += 1
                continue

            _, was_created = self.player_service.ensure_player_for_discord_user(
                discord_user_id=str(member.id),
                display_name=member.display_name,
                player_role=self.default_player_role,
            )
            if was_created:
                created += 1
            else:
                skipped += 1
        return created, skipped

    async def _activity_closer_loop(self) -> None:
        while not self.is_closed():
            try:
                closed_count = await self.close_due_activities()
                if closed_count > 0:
                    print(f"[Discord] Actividades cerradas por tiempo: {closed_count}")
            except Exception as exc:
                print(f"[Discord] Error cerrando actividades vencidas: {exc}")
            await asyncio.sleep(60)

    async def close_due_activities(self) -> int:
        due_activities = self.activity_service.get_due_open_activities(utc_now(), limit=50)
        closed_count = 0
        for activity in due_activities:
            if await self._close_activity_thread(activity):
                self.activity_service.mark_closed(activity.id, reason="time_expired")
                closed_count += 1
        return closed_count

    async def _close_activity_thread(self, activity: Activity) -> bool:
        thread = await self._fetch_thread(activity.thread_id)
        if thread is None:
            return True
        if not isinstance(thread, discord.Thread):
            return True
        if thread.archived and thread.locked:
            return True
        await thread.edit(
            archived=True,
            locked=True,
            reason=f"Actividad {activity.id} cerrada por tiempo.",
        )
        return True

    async def _fetch_thread(self, thread_id: str) -> discord.abc.GuildChannel | discord.Thread | None:
        try:
            numeric_id = int(thread_id)
        except ValueError:
            return None
        channel = self.get_channel(numeric_id)
        if channel is not None:
            return channel
        try:
            return await self.fetch_channel(numeric_id)
        except Exception:
            return None

    @staticmethod
    def _is_member_eligible(member: discord.Member) -> bool:
        if member.bot:
            return False
        non_default_roles = [role for role in member.roles if role != member.guild.default_role]
        return bool(non_default_roles)


def create_bot(
    player_service: PlayerService,
    balance_service: BalanceService,
    activity_service: ActivityService,
    history_default_limit: int,
    guild_id: int | None = None,
    logo_path: Path | None = None,
    manager_role_ids: tuple[int, ...] = (),
    manager_role_names: tuple[str, ...] = ("gm",),
    auto_sync_members: bool = True,
    default_player_role: str = "player",
    activity_channel_id: int | None = None,
    activity_ping_role_name: str = "Mafia sindical",
) -> GuildBalanceBot:
    return GuildBalanceBot(
        player_service=player_service,
        balance_service=balance_service,
        activity_service=activity_service,
        history_default_limit=history_default_limit,
        guild_id=guild_id,
        logo_path=logo_path,
        manager_role_ids=manager_role_ids,
        manager_role_names=manager_role_names,
        auto_sync_members=auto_sync_members,
        default_player_role=default_player_role,
        activity_channel_id=activity_channel_id,
        activity_ping_role_name=activity_ping_role_name,
    )
