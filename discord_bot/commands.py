from __future__ import annotations

from datetime import timedelta
from pathlib import Path
import unicodedata

import discord
from discord import app_commands
from discord.ext import commands

from models.activity import Activity
from services.activity_service import ActivityService
from services.balance_service import BalanceService
from services.player_service import PlayerService
from utils.errors import (
    AppError,
    InsufficientBalanceError,
    PlayerAlreadyLinkedError,
    PlayerNameAmbiguousError,
    PlayerNotFoundError,
    PlayerNotLinkedError,
    ValidationError,
)
from utils.time_utils import format_utc, utc_now

ACTIVITY_TYPES: tuple[str, ...] = (
    "Grupales",
    "Azules",
    "Dorados",
    "Estatica",
    "Aranas",
    "Rastreo",
    "Open World",
    "Hellgates 2v2",
    "Hellgates 3v3",
    "Hellgates 5v5",
    "Profundidades Grupo de 2",
    "Profundidades Grupo de 3",
    "Arenas 2v2",
    "Arenas 3v3",
    "Arenas 4v4",
    "Arenas 5v5",
    "Gankeo",
    "Pocho Gankeo",
    "Pelea",
    "Pocho Pelea",
    "Scrim",
    "Avaloniana",
    "Roaming",
)

BALANCE_ALLOWED_ACTIVITY_KEYS = {
    "grupales",
    "avaloniana",
    "avalonianas",
    "estatica",
    "estaticas",
    "roaming",
    "romaing",
}


class BalanceCommands(commands.Cog):
    def __init__(
        self,
        bot: commands.Bot,
        player_service: PlayerService,
        balance_service: BalanceService,
        activity_service: ActivityService,
        history_default_limit: int = 10,
        logo_path: Path | None = None,
        manager_role_ids: tuple[int, ...] = (),
        manager_role_names: tuple[str, ...] = ("gm",),
        default_player_role: str = "player",
        activity_channel_id: int | None = None,
        activity_ping_role_name: str = "Mafia sindical",
    ):
        self.bot = bot
        self.player_service = player_service
        self.balance_service = balance_service
        self.activity_service = activity_service
        self.history_default_limit = history_default_limit
        self.logo_path = logo_path if logo_path and logo_path.is_file() else None
        self.manager_role_ids = set(manager_role_ids)
        self.manager_role_names = {name.lower() for name in manager_role_names if name.strip()}
        self.default_player_role = default_player_role or "player"
        self.activity_channel_id = activity_channel_id
        self.activity_ping_role_name = activity_ping_role_name or "Mafia sindical"

    async def _autocomplete_activity_loot(
        self,
        interaction: discord.Interaction,
        current: str,
    ) -> list[app_commands.Choice[str]]:
        selected_activity = getattr(interaction.namespace, "tipo_actividad", None)
        if isinstance(selected_activity, app_commands.Choice):
            selected_activity = selected_activity.value
        activity_name = str(selected_activity or "").strip()

        loot_options = ["Split", "Grupo"]
        if activity_name and self._is_balance_allowed_for_activity(activity_name):
            loot_options.append("Balance")

        query = current.lower().strip()
        return [
            app_commands.Choice(name=loot, value=loot)
            for loot in loot_options
            if not query or query in loot.lower()
        ][:25]

    @app_commands.command(name="balance", description="Muestra tu balance actual.")
    @app_commands.describe(
        usuario=(
            "Usuario de Discord para consultar. Si no se indica, "
            "usa tu cuenta vinculada."
        )
    )
    async def balance(
        self,
        interaction: discord.Interaction,
        usuario: discord.Member | None = None,
    ) -> None:
        target_user = usuario or interaction.user

        try:
            player = self.player_service.get_player_by_discord_user(str(target_user.id))
            balance = self.balance_service.get_balance(player.id)
        except PlayerNotLinkedError:
            if usuario is None:
                message = (
                    "No tenes un jugador vinculado. Pedi a un GM que ejecute "
                    "`/vincular <id o nombre> <usuario>`."
                )
            else:
                message = f"El usuario {target_user.mention} no tiene un jugador vinculado."
            await self._reply(
                interaction,
                title="Usuario no vinculado",
                description=message,
            )
            return
        except (PlayerNotFoundError, AppError) as exc:
            await self._reply(interaction, title="Error", description=str(exc), error=True)
            return

        await self._reply(
            interaction,
            title="Balance actual",
            description=(
                f"Usuario: {target_user.mention}\n"
                f"Jugador: **{player.name}** (`{player.id}`)\n"
                f"Balance actual: **{balance.current_balance:.2f}**"
            ),
        )

    @app_commands.command(name="historial", description="Muestra tus ultimos movimientos.")
    @app_commands.describe(limit="Cantidad de movimientos a mostrar (max 20).")
    async def historial(
        self,
        interaction: discord.Interaction,
        limit: int | None = None,
    ) -> None:
        discord_user_id = str(interaction.user.id)
        resolved_limit = limit if limit is not None else self.history_default_limit
        if resolved_limit < 1 or resolved_limit > 20:
            await self._reply(
                interaction,
                title="Limite invalido",
                description="El limite debe estar entre 1 y 20.",
                error=True,
            )
            return

        try:
            player = self.player_service.get_player_by_discord_user(discord_user_id)
            movements = self.balance_service.get_history(player.id, limit=resolved_limit)
        except PlayerNotLinkedError:
            await self._reply(
                interaction,
                title="Usuario no vinculado",
                description=(
                    "No tenes un jugador vinculado. Pedi a un GM que ejecute "
                    "`/vincular <id o nombre> <usuario>`."
                ),
            )
            return
        except (PlayerNotFoundError, AppError) as exc:
            await self._reply(interaction, title="Error", description=str(exc), error=True)
            return

        if not movements:
            await self._reply(
                interaction,
                title="Historial",
                description="Todavia no hay movimientos para tu jugador.",
            )
            return

        lines = [f"Ultimos {len(movements)} movimientos de **{player.name}**:"]
        for movement in movements:
            symbol = "SUMA" if movement.movement_type == "credit" else "RESTA"
            lines.append(
                f"- {symbol} {movement.amount:.2f} | {movement.reason} | "
                f"{movement.created_by} | {format_utc(movement.created_at)}"
            )

        message = "\n".join(lines)
        if len(message) > 3900:
            message = message[:3900] + "\n..."

        await self._reply(interaction, title="Historial", description=message)

    @app_commands.command(
        name="vincular",
        description="Vincula un jugador con una cuenta de Discord (solo GM/roles autorizados).",
    )
    @app_commands.describe(
        player_identifier="ID o nombre exacto del jugador.",
        usuario="Usuario de Discord al que se vincula el jugador.",
    )
    async def vincular(
        self,
        interaction: discord.Interaction,
        player_identifier: str,
        usuario: discord.Member,
    ) -> None:
        if not self._has_management_access(interaction):
            await self._reply(
                interaction,
                title="Permisos insuficientes",
                description=self._manager_permissions_message(),
                error=True,
            )
            return

        discord_user_id = str(usuario.id)

        try:
            player = self.player_service.link_discord_user(player_identifier, discord_user_id)
        except PlayerNameAmbiguousError as exc:
            await self._reply(interaction, title="Error", description=str(exc), error=True)
            return
        except (ValidationError, PlayerAlreadyLinkedError, PlayerNotFoundError) as exc:
            await self._reply(interaction, title="Error", description=str(exc), error=True)
            return

        await self._reply(
            interaction,
            title="Vinculacion exitosa",
            description=(
                f"El usuario {usuario.mention} quedo vinculado al jugador "
                f"**{player.name}** (`{player.id}`)."
            ),
        )

    @app_commands.command(
        name="crear_jugador",
        description="Crea un jugador nuevo (solo GM/roles autorizados).",
    )
    @app_commands.describe(
        name="Nombre del jugador.",
        role="Rol interno del jugador (ej: player, capo, etc).",
        usuario="Si se indica, vincula inmediatamente este Discord user al jugador.",
    )
    async def crear_jugador(
        self,
        interaction: discord.Interaction,
        name: str,
        role: str | None = None,
        usuario: discord.Member | None = None,
    ) -> None:
        if not self._has_management_access(interaction):
            await self._reply(
                interaction,
                title="Permisos insuficientes",
                description=self._manager_permissions_message(),
                error=True,
            )
            return

        resolved_role = role.strip() if role else self.default_player_role
        discord_user_id = str(usuario.id) if usuario is not None else None

        try:
            player = self.player_service.create_player(
                name=name,
                role=resolved_role,
                discord_user_id=discord_user_id,
            )
        except AppError as exc:
            await self._reply(interaction, title="Error", description=str(exc), error=True)
            return

        linked_text = usuario.mention if usuario is not None else "sin vincular"
        await self._reply(
            interaction,
            title="Jugador creado",
            description=(
                f"Se creo el jugador **{player.name}**.\n"
                f"ID: `{player.id}`\n"
                f"Role: `{player.role}`\n"
                f"Discord: {linked_text}\n"
                "Balance inicial: **0.00**"
            ),
        )

    @app_commands.command(
        name="eliminar_jugador",
        description="Elimina jugador y balance (solo GM/roles autorizados).",
    )
    @app_commands.describe(
        player_identifier="ID o nombre exacto del jugador.",
        borrar_historial="Si se activa, borra tambien historial de movimientos.",
    )
    async def eliminar_jugador(
        self,
        interaction: discord.Interaction,
        player_identifier: str,
        borrar_historial: bool = True,
    ) -> None:
        if not self._has_management_access(interaction):
            await self._reply(
                interaction,
                title="Permisos insuficientes",
                description=self._manager_permissions_message(),
                error=True,
            )
            return

        try:
            player = self.player_service.find_player_by_identifier(player_identifier)
            result = self.player_service.delete_player(
                player_identifier=player_identifier,
                delete_movements=borrar_historial,
            )
        except AppError as exc:
            await self._reply(interaction, title="Error", description=str(exc), error=True)
            return

        await self._reply(
            interaction,
            title="Jugador eliminado",
            description=(
                f"Se elimino **{player.name}** (`{player.id}`).\n"
                f"Movimientos eliminados: **{result['deleted_movements']}**"
            ),
        )

    @app_commands.command(
        name="sincronizar_miembros",
        description="Sincroniza miembros con roles a players (solo GM/roles autorizados).",
    )
    async def sincronizar_miembros(self, interaction: discord.Interaction) -> None:
        if not self._has_management_access(interaction):
            await self._reply(
                interaction,
                title="Permisos insuficientes",
                description=self._manager_permissions_message(),
                error=True,
            )
            return
        if interaction.guild is None:
            await self._reply(
                interaction,
                title="Guild requerido",
                description="Este comando solo funciona dentro de un servidor.",
                error=True,
            )
            return

        sync_method = getattr(self.bot, "sync_members_in_guild", None)
        if sync_method is None:
            await self._reply(
                interaction,
                title="Error",
                description="La version actual del bot no soporta sincronizacion de miembros.",
                error=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        created, skipped = await sync_method(interaction.guild)
        await self._reply(
            interaction,
            title="Sincronizacion completada",
            description=(
                f"Jugadores creados: **{created}**\n"
                f"Existentes/saltados: **{skipped}**"
            ),
        )

    @app_commands.command(
        name="nueva_actividad",
        description="Crea una actividad y abre un hilo con plantilla.",
    )
    @app_commands.describe(
        tipo_actividad="Tipo de actividad.",
        titulo="Descripcion corta de la actividad (ej: 8.1 8.2 desde portal).",
        loot="Tipo de loot de la actividad.",
        horas_abierta="Tiempo en horas que estara abierta (2/12/24).",
        detalle="Detalle adicional opcional.",
    )
    @app_commands.choices(
        tipo_actividad=[
            app_commands.Choice(name="Grupales", value="Grupales"),
            app_commands.Choice(name="Azules", value="Azules"),
            app_commands.Choice(name="Dorados", value="Dorados"),
            app_commands.Choice(name="Estatica", value="Estatica"),
            app_commands.Choice(name="Aranas", value="Aranas"),
            app_commands.Choice(name="Rastreo", value="Rastreo"),
            app_commands.Choice(name="Open World", value="Open World"),
            app_commands.Choice(name="Hellgates 2v2", value="Hellgates 2v2"),
            app_commands.Choice(name="Hellgates 3v3", value="Hellgates 3v3"),
            app_commands.Choice(name="Hellgates 5v5", value="Hellgates 5v5"),
            app_commands.Choice(
                name="Profundidades Grupo de 2",
                value="Profundidades Grupo de 2",
            ),
            app_commands.Choice(
                name="Profundidades Grupo de 3",
                value="Profundidades Grupo de 3",
            ),
            app_commands.Choice(name="Arenas 2v2", value="Arenas 2v2"),
            app_commands.Choice(name="Arenas 3v3", value="Arenas 3v3"),
            app_commands.Choice(name="Arenas 4v4", value="Arenas 4v4"),
            app_commands.Choice(name="Arenas 5v5", value="Arenas 5v5"),
            app_commands.Choice(name="Gankeo", value="Gankeo"),
            app_commands.Choice(name="Pocho Gankeo", value="Pocho Gankeo"),
            app_commands.Choice(name="Pelea", value="Pelea"),
            app_commands.Choice(name="Pocho Pelea", value="Pocho Pelea"),
            app_commands.Choice(name="Scrim", value="Scrim"),
            app_commands.Choice(name="Avaloniana", value="Avaloniana"),
            app_commands.Choice(name="Roaming", value="Roaming"),
        ],
        horas_abierta=[
            app_commands.Choice(name="2 horas", value=2),
            app_commands.Choice(name="12 horas", value=12),
            app_commands.Choice(name="24 horas", value=24),
        ],
    )
    @app_commands.autocomplete(loot=_autocomplete_activity_loot)
    async def nueva_actividad(
        self,
        interaction: discord.Interaction,
        tipo_actividad: app_commands.Choice[str],
        titulo: str,
        loot: str,
        horas_abierta: app_commands.Choice[int],
        detalle: str | None = None,
    ) -> None:
        if interaction.guild is None:
            await self._reply(
                interaction,
                title="Guild requerido",
                description="Este comando solo funciona dentro de un servidor.",
                error=True,
            )
            return

        try:
            target_channel = await self._get_activity_target_channel(interaction.guild)
        except AppError as exc:
            await self._reply(interaction, title="Error", description=str(exc), error=True)
            return

        await interaction.response.defer(ephemeral=True)

        clean_title = titulo.strip()
        if not clean_title:
            await self._reply(
                interaction,
                title="Titulo invalido",
                description="El titulo de la actividad es obligatorio.",
                error=True,
            )
            return

        resolved_activity_type = tipo_actividad.value
        if resolved_activity_type not in ACTIVITY_TYPES:
            await self._reply(
                interaction,
                title="Actividad invalida",
                description="El tipo de actividad no es valido.",
                error=True,
            )
            return

        try:
            resolved_loot_type = self._validate_loot_for_activity(
                resolved_activity_type,
                loot,
            )
        except ValidationError as exc:
            await self._reply(
                interaction,
                title="Loot invalido",
                description=str(exc),
                error=True,
            )
            return

        close_at = utc_now() + timedelta(hours=horas_abierta.value)
        ping_text = self._resolve_activity_ping_text(interaction.guild)
        roster_text = self._default_roster_for_activity(resolved_activity_type)
        metadata: dict = {}
        if detalle and detalle.strip():
            metadata["detalle"] = detalle.strip()

        thread_name = self._build_activity_thread_name(resolved_activity_type, clean_title)
        try:
            thread = await self._create_activity_thread(
                channel=target_channel,
                thread_name=thread_name,
                created_by=interaction.user,
            )
        except Exception as exc:
            await self._reply(
                interaction,
                title="Error creando hilo",
                description=f"No se pudo crear el hilo: {exc}",
                error=True,
            )
            return

        activity = self.activity_service.create_activity(
            activity_type=resolved_activity_type,
            title=clean_title,
            loot_type=resolved_loot_type,
            created_by=str(interaction.user.id),
            created_by_name=interaction.user.display_name,
            guild_id=str(interaction.guild.id),
            channel_id=str(target_channel.id),
            thread_id=str(thread.id),
            open_hours=horas_abierta.value,
            close_at=close_at,
            ping_text=ping_text,
            roster_text=roster_text,
            participants=[],
            metadata=metadata,
        )

        template_content = self._build_activity_template(activity)
        try:
            template_message = await thread.send(template_content)
            self.activity_service.set_template_message_id(activity.id, str(template_message.id))
        except Exception as exc:
            await self._reply(
                interaction,
                title="Actividad creada con advertencia",
                description=(
                    f"Se creo la actividad `{activity.id}`, pero no pude enviar plantilla al hilo: {exc}"
                ),
                error=True,
            )
            return

        await self._reply(
            interaction,
            title="Actividad creada",
            description=(
                f"Actividad ID: `{activity.id}`\n"
                f"Hilo: {thread.mention}\n"
                f"Loot: **{activity.loot_type}**\n"
                f"Cierre: **{format_utc(activity.close_at)}**"
            ),
        )

    @app_commands.command(
        name="editar_actividad",
        description="Edita una actividad (creador o GM/roles autorizados).",
    )
    @app_commands.describe(
        activity_id="Opcional: ID de actividad. Si no se indica, toma el hilo actual.",
        titulo="Nuevo titulo de actividad.",
        loot="Nuevo tipo de loot.",
        horas_abierta="Nuevo tiempo de cierre contado desde ahora.",
        composicion="Composicion personalizada (reemplaza la plantilla de roles).",
        detalle="Detalle adicional de la actividad.",
    )
    @app_commands.choices(
        loot=[
            app_commands.Choice(name="Split", value="Split"),
            app_commands.Choice(name="Grupo", value="Grupo"),
            app_commands.Choice(name="Balance", value="Balance"),
        ],
        horas_abierta=[
            app_commands.Choice(name="2 horas", value=2),
            app_commands.Choice(name="12 horas", value=12),
            app_commands.Choice(name="24 horas", value=24),
        ],
    )
    async def editar_actividad(
        self,
        interaction: discord.Interaction,
        activity_id: str | None = None,
        titulo: str | None = None,
        loot: app_commands.Choice[str] | None = None,
        horas_abierta: app_commands.Choice[int] | None = None,
        composicion: str | None = None,
        detalle: str | None = None,
    ) -> None:
        try:
            activity = self._resolve_activity_for_edit(interaction, activity_id)
        except AppError as exc:
            await self._reply(interaction, title="Error", description=str(exc), error=True)
            return

        if not self._can_edit_activity(interaction, activity):
            await self._reply(
                interaction,
                title="Permisos insuficientes",
                description=(
                    "Solo el creador de la actividad o un GM/rol autorizado puede editarla."
                ),
                error=True,
            )
            return

        updates: dict = {}
        if titulo is not None and titulo.strip():
            updates["title"] = titulo.strip()
        if loot is not None:
            try:
                updates["loot_type"] = self._validate_loot_for_activity(
                    activity.activity_type,
                    loot.value,
                )
            except ValidationError as exc:
                await self._reply(
                    interaction,
                    title="Loot invalido",
                    description=str(exc),
                    error=True,
                )
                return
        if horas_abierta is not None:
            updates["open_hours"] = horas_abierta.value
            updates["close_at"] = utc_now() + timedelta(hours=horas_abierta.value)
        if composicion is not None and composicion.strip():
            updates["roster_text"] = composicion.strip()
        if detalle is not None:
            metadata = dict(activity.metadata or {})
            metadata["detalle"] = detalle.strip()
            updates["metadata"] = metadata

        if not updates:
            await self._reply(
                interaction,
                title="Sin cambios",
                description="No indicaste ningun campo para editar.",
                error=True,
            )
            return

        updated_activity = self.activity_service.update_activity(activity.id, updates)
        thread = await self._fetch_activity_thread(updated_activity.thread_id)
        if isinstance(thread, discord.Thread):
            if "title" in updates:
                new_name = self._build_activity_thread_name(
                    updated_activity.activity_type,
                    updated_activity.title,
                )
                await thread.edit(name=new_name)

            template = self._build_activity_template(updated_activity)
            template_message = await self._fetch_activity_template_message(
                thread, updated_activity.template_message_id
            )
            if template_message is not None:
                await template_message.edit(content=template)
            else:
                sent_message = await thread.send(template)
                self.activity_service.set_template_message_id(
                    updated_activity.id, str(sent_message.id)
                )

        await self._reply(
            interaction,
            title="Actividad actualizada",
            description=(
                f"Actividad ID: `{updated_activity.id}`\n"
                f"Loot: **{updated_activity.loot_type}**\n"
                f"Cierre: **{format_utc(updated_activity.close_at)}**"
            ),
        )

    @app_commands.command(
        name="acreditar",
        description="Suma balance a un jugador (solo GM/roles autorizados).",
    )
    @app_commands.describe(
        player_identifier="ID o nombre exacto del jugador.",
        amount="Monto a sumar (debe ser mayor a 0).",
        reason="Motivo del movimiento.",
    )
    async def acreditar(
        self,
        interaction: discord.Interaction,
        player_identifier: str,
        amount: app_commands.Range[float, 0.01, 999999999.0],
        reason: str,
    ) -> None:
        if not self._has_management_access(interaction):
            await self._reply(
                interaction,
                title="Permisos insuficientes",
                description=self._manager_permissions_message(),
                error=True,
            )
            return

        try:
            player = self.player_service.find_player_by_identifier(player_identifier)
            new_balance = self.balance_service.add_balance(
                player_id=player.id,
                amount=amount,
                reason=reason,
                created_by=f"discord:{interaction.user.id}",
            )
        except AppError as exc:
            await self._reply(interaction, title="Error", description=str(exc), error=True)
            return

        await self._reply(
            interaction,
            title="Movimiento registrado",
            description=(
                f"Se acredito **{amount:.2f}** a **{player.name}**.\n"
                f"Nuevo balance: **{new_balance:.2f}**"
            ),
        )

    @app_commands.command(
        name="debitar",
        description="Resta balance a un jugador (solo GM/roles autorizados).",
    )
    @app_commands.describe(
        player_identifier="ID o nombre exacto del jugador.",
        amount="Monto a restar (debe ser mayor a 0).",
        reason="Motivo del movimiento.",
    )
    async def debitar(
        self,
        interaction: discord.Interaction,
        player_identifier: str,
        amount: app_commands.Range[float, 0.01, 999999999.0],
        reason: str,
    ) -> None:
        if not self._has_management_access(interaction):
            await self._reply(
                interaction,
                title="Permisos insuficientes",
                description=self._manager_permissions_message(),
                error=True,
            )
            return

        try:
            player = self.player_service.find_player_by_identifier(player_identifier)
            new_balance = self.balance_service.subtract_balance(
                player_id=player.id,
                amount=amount,
                reason=reason,
                created_by=f"discord:{interaction.user.id}",
            )
        except InsufficientBalanceError as exc:
            await self._reply(interaction, title="Fondos insuficientes", description=str(exc), error=True)
            return
        except AppError as exc:
            await self._reply(interaction, title="Error", description=str(exc), error=True)
            return

        await self._reply(
            interaction,
            title="Movimiento registrado",
            description=(
                f"Se debito **{amount:.2f}** a **{player.name}**.\n"
                f"Nuevo balance: **{new_balance:.2f}**"
            ),
        )

    def _resolve_activity_for_edit(
        self, interaction: discord.Interaction, activity_id: str | None
    ) -> Activity:
        if activity_id and activity_id.strip():
            return self.activity_service.get_activity_by_id(activity_id.strip())

        if isinstance(interaction.channel, discord.Thread):
            activity = self.activity_service.get_activity_by_thread_id(str(interaction.channel.id))
            if activity is not None:
                return activity

        raise ValidationError(
            "No pude resolver la actividad. Indica `activity_id` o usa el comando dentro del hilo."
        )

    def _can_edit_activity(self, interaction: discord.Interaction, activity: Activity) -> bool:
        if self._has_management_access(interaction):
            return True
        return str(interaction.user.id) == activity.created_by

    async def _get_activity_target_channel(
        self, guild: discord.Guild
    ) -> discord.TextChannel | discord.ForumChannel:
        if self.activity_channel_id is None:
            raise ValidationError("ACTIVITY_CHANNEL_ID no esta configurado en .env.")

        channel = guild.get_channel(self.activity_channel_id)
        if channel is None:
            try:
                fetched = await guild.fetch_channel(self.activity_channel_id)
                channel = fetched
            except Exception as exc:
                raise ValidationError(
                    f"No pude cargar el canal de actividades ({self.activity_channel_id})."
                ) from exc

        if isinstance(channel, (discord.TextChannel, discord.ForumChannel)):
            return channel
        raise ValidationError(
            "El canal de actividades debe ser un TextChannel o ForumChannel."
        )

    def _resolve_activity_ping_text(self, guild: discord.Guild) -> str:
        target_name = self.activity_ping_role_name.lower().strip()
        for role in guild.roles:
            if role.name.lower() == target_name:
                return role.mention
        return f"@{self.activity_ping_role_name}"

    def _build_activity_thread_name(self, activity_type: str, title: str) -> str:
        name = f"{activity_type} | {title}".strip()
        if len(name) <= 95:
            return name
        return name[:95]

    @staticmethod
    def _normalize_activity_key(value: str) -> str:
        normalized = unicodedata.normalize("NFKD", value or "")
        without_accents = "".join(
            char for char in normalized if not unicodedata.combining(char)
        )
        return without_accents.strip().lower()

    def _is_balance_allowed_for_activity(self, activity_type: str) -> bool:
        return self._normalize_activity_key(activity_type) in BALANCE_ALLOWED_ACTIVITY_KEYS

    def _validate_loot_for_activity(self, activity_type: str, loot_type: str) -> str:
        clean_loot = loot_type.strip().title()
        if clean_loot not in {"Split", "Grupo", "Balance"}:
            raise ValidationError("Loot invalido. Valores permitidos: Split, Grupo, Balance.")
        if clean_loot == "Balance" and not self._is_balance_allowed_for_activity(activity_type):
            raise ValidationError(
                "El loot `Balance` solo esta habilitado para: Grupales, Avaloniana, "
                "Estatica y Roaming."
            )
        return clean_loot

    def _default_roster_for_activity(self, activity_type: str) -> str:
        if self._normalize_activity_key(activity_type) == "grupales":
            return self._default_grupales_roster()
        return (
            "Composicion pendiente.\n"
            "Edita este bloque con `/editar_actividad composicion:<texto>`."
        )

    def _default_grupales_roster(self) -> str:
        return "\n".join(
            [
                "Tanque: 🛡️ -",
                "Healer: 🍀 -",
                "Sc: 💀 -",
                "Flami: 🔥 -",
                "Badon: 🏹 -",
                "DPS extra: 👽 -",
            ]
        )

    def _build_activity_template(self, activity: Activity) -> str:
        detail_line = ""
        if isinstance(activity.metadata, dict):
            detail = str(activity.metadata.get("detalle", "")).strip()
            if detail:
                detail_line = f"Detalle: {detail}\n"

        return (
            f"**{activity.activity_type}** | **{activity.title}**\n"
            f"Loot: **{activity.loot_type}**\n"
            f"Actividad ID: `{activity.id}`\n"
            f"Creada por: <@{activity.created_by}>\n"
            f"Creada: {format_utc(activity.created_at)}\n"
            f"Cierre: {format_utc(activity.close_at)} ({activity.open_hours}h)\n"
            f"{detail_line}"
            f"{activity.ping_text}\n\n"
            f"**Composicion**\n"
            f"{activity.roster_text}"
        )

    async def _create_activity_thread(
        self,
        *,
        channel: discord.TextChannel | discord.ForumChannel,
        thread_name: str,
        created_by: discord.abc.User,
    ) -> discord.Thread:
        reason = f"Nueva actividad creada por {created_by.id}"

        if isinstance(channel, discord.TextChannel):
            starter_message = await channel.send(
                f"Nueva actividad creada por {created_by.mention}: **{thread_name}**"
            )
            return await starter_message.create_thread(
                name=thread_name,
                auto_archive_duration=1440,
                reason=reason,
            )

        created = await channel.create_thread(
            name=thread_name,
            content=f"Nueva actividad creada por {created_by.mention}",
            auto_archive_duration=1440,
            reason=reason,
        )
        return created.thread

    async def _fetch_activity_thread(self, thread_id: str) -> discord.Thread | None:
        try:
            numeric_id = int(thread_id)
        except ValueError:
            return None
        channel = self.bot.get_channel(numeric_id)
        if isinstance(channel, discord.Thread):
            return channel
        try:
            fetched = await self.bot.fetch_channel(numeric_id)
        except Exception:
            return None
        if isinstance(fetched, discord.Thread):
            return fetched
        return None

    async def _fetch_activity_template_message(
        self,
        thread: discord.Thread,
        message_id: str | None,
    ) -> discord.Message | None:
        if not message_id:
            return None
        try:
            return await thread.fetch_message(int(message_id))
        except Exception:
            return None

    def _has_management_access(self, interaction: discord.Interaction) -> bool:
        if interaction.guild is None:
            return False

        member = interaction.user
        if isinstance(member, discord.Member):
            for role in member.roles:
                if role.id in self.manager_role_ids:
                    return True
                if role.name.lower() in self.manager_role_names:
                    return True
        return False

    def _manager_permissions_message(self) -> str:
        names = ", ".join(sorted(self.manager_role_names)) if self.manager_role_names else "GM"
        return (
            "Este comando es solo para el rol de gestion. "
            f"Roles permitidos por configuracion: `{names}` "
            "(o IDs en `DISCORD_MANAGER_ROLE_IDS`)."
        )

    async def _reply(
        self,
        interaction: discord.Interaction,
        title: str,
        description: str,
        error: bool = False,
    ) -> None:
        embed = discord.Embed(
            title=title,
            description=description,
            color=discord.Color.red() if error else discord.Color.blue(),
        )

        if self.logo_path is None:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        logo_file = discord.File(str(self.logo_path), filename="logo.png")
        embed.set_thumbnail(url="attachment://logo.png")
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, file=logo_file, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, file=logo_file, ephemeral=True)
