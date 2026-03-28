# Guild Balance Backend (Python + Firestore + Discord)

Modulo backend para gestionar balances de jugadores y consultas desde Discord.

## Estructura

```text
.
|-- config/
|   |-- __init__.py
|   `-- settings.py
|-- discord_bot/
|   |-- __init__.py
|   |-- bot.py
|   `-- commands.py
|-- firebase/
|   |-- __init__.py
|   `-- client.py
|-- models/
|   |-- __init__.py
|   |-- activity.py
|   |-- balance.py
|   |-- movement.py
|   `-- player.py
|-- services/
|   |-- activity_service.py
|   |-- __init__.py
|   |-- balance_service.py
|   `-- player_service.py
|-- utils/
|   |-- __init__.py
|   |-- errors.py
|   `-- time_utils.py
|-- .env.example
|-- main.py
`-- requirements.txt
```

## Colecciones Firestore

### `players`

- `id`
- `name`
- `discord_user_id`
- `role`
- `created_at`

### `balances`

- `player_id`
- `current_balance`
- `updated_at`

### `balance_movements`

- `id`
- `player_id`
- `amount`
- `type` (`credit` o `debit`)
- `reason`
- `created_by`
- `created_at`

### `activities`

- `id`
- `activity_type`
- `title`
- `loot_type`
- `status` (`open` o `closed`)
- `created_by`
- `created_by_name`
- `guild_id`
- `channel_id`
- `thread_id`
- `template_message_id`
- `open_hours`
- `created_at`
- `updated_at`
- `close_at`
- `closed_at`
- `ping_text`
- `roster_text`
- `participants`
- `metadata`

## Comandos de Discord

- `/balance [usuario]` devuelve el balance del usuario vinculado (si no pasas `usuario`, usa el tuyo).
- `/historial [limit]` devuelve movimientos recientes del usuario vinculado.
- `/vincular <player_id_o_nombre> <usuario>` vincula un jugador a un usuario de Discord (solo GM/roles autorizados).
- `/crear_jugador <name> [role] [usuario]` crea jugador nuevo y opcionalmente lo vincula (solo GM/roles autorizados).
- `/eliminar_jugador <player_id_o_nombre> [borrar_historial]` elimina jugador/balance (solo GM/roles autorizados).
- `/acreditar <player_id_o_nombre> <amount> <reason>` solo GM/roles autorizados.
- `/debitar <player_id_o_nombre> <amount> <reason>` solo GM/roles autorizados.
- `/sincronizar_miembros` sincroniza miembros con roles de Discord a players (solo GM/roles autorizados).
- `/nueva_actividad <tipo_actividad> <titulo> <loot> <horas_abierta> [detalle]` crea actividad y abre hilo.
- `/editar_actividad [activity_id] [titulo] [loot] [horas_abierta] [composicion] [detalle]` edita actividad (creador o GM).

## Configuracion local

1. Crear entorno virtual:

```bash
python -m venv .venv
```

2. Activar entorno virtual:

- PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

3. Instalar dependencias:

```bash
pip install -r requirements.txt
```

4. Copiar `.env.example` a `.env` y completar valores:

- `DISCORD_TOKEN`
- `FIREBASE_CREDENTIALS_PATH`
- Opcional: `DISCORD_GUILD_ID`
- Opcional: `DISCORD_LOGO_PATH` (ejemplo: `./Mafia logo.png`)
- Opcional: `DISCORD_MANAGER_ROLE_IDS` (IDs de rol separados por coma)
- Opcional: `DISCORD_MANAGER_ROLE_NAMES` (nombres de rol separados por coma, default `GM`)
- Opcional: `DISCORD_AUTO_SYNC_MEMBERS` (`true/false`)
- Opcional: `DEFAULT_PLAYER_ROLE` (default: `player`)
- Opcional: `ACTIVITY_CHANNEL_ID` (canal donde se crean hilos de actividades)
- Opcional: `ACTIVITY_PING_ROLE_NAME` (rol a mencionar, default: `Mafia sindical`)

5. Guardar tu Service Account en JSON:

- En Firebase Console: `Project Settings` -> `Service accounts`
- Click en `Generate new private key`
- Guardar el archivo como `serviceAccount.json` en la raiz del proyecto (o ajustar path en `.env`)

6. Ejecutar el bot:

```bash
python main.py
```

Si existe `DISCORD_LOGO_PATH` (o detecta `Mafia logo.png` en la raiz), las respuestas del bot usan ese logo como thumbnail en los embeds.

### Control de permisos por roles

- `DISCORD_MANAGER_ROLE_NAMES` define los nombres de rol permitidos para comandos de gestion.
- `DISCORD_MANAGER_ROLE_IDS` permite agregar permisos por ID de rol.
- Comandos de gestion: `/crear_jugador`, `/eliminar_jugador`, `/vincular`, `/acreditar`, `/debitar`, `/sincronizar_miembros`.
- Si no configuras nada extra, queda habilitado el rol `GM`.

### Auto-sincronizacion de miembros

- Si `DISCORD_AUTO_SYNC_MEMBERS=true`, el bot crea player automaticamente cuando un miembro:
  - no es bot
  - tiene al menos un rol distinto de `@everyone`
- Tambien actualiza nombre del player segun `display_name`.
- El comando `/sincronizar_miembros` permite forzar sincronizacion manual.

### Actividades

- Cualquier miembro del servidor puede crear actividades con `/nueva_actividad`.
- Cada actividad crea un hilo y guarda registro en Firestore (`activities`) con `activity_id` y `thread_id`.
- El bot cierra automaticamente hilos cuando vencen las horas configuradas (2/12/24).
- `loot_type` soportado: `Split`, `Grupo`, `Balance`.
- `Balance` solo se permite para: `Grupales`, `Avaloniana`, `Estatica` y `Roaming`.

## Crear bot en Discord Developer Portal

1. Ir a https://discord.com/developers/applications
2. Crear una aplicacion nueva.
3. Ir a `Bot` -> `Add Bot`.
4. Copiar token y colocarlo en `DISCORD_TOKEN`.
5. En `Privileged Gateway Intents` no hace falta activar mensajes para este modulo.
   - Activar `Server Members Intent` para auto-sincronizar miembros por roles.
6. Ir a `OAuth2` -> `URL Generator`:
   - `Scopes`: `bot`, `applications.commands`
   - `Bot Permissions`: `Send Messages`
7. Abrir la URL generada e invitar bot al servidor.

## Nota sobre indices Firestore

La consulta de historial usa filtro por `player_id` + orden por `created_at`.
Si Firestore pide indice compuesto al primer uso, crear el indice sugerido desde el link del error.
