import discord
from discord.ext import commands
from discord import Interaction, ButtonStyle
from discord.ui import View, Button, Select
import aiohttp
import asyncio
import json
import os
from datetime import datetime

# ---------------- CONFIG ----------------
TOKEN = os.environ.get("DISCORD_TOKEN")
STAFF_ROLE_ID = 1477489243491405834
LOG_CHANNEL_ID = 1487674773604401254
TRANSCRIPT_CHANNEL_ID = 1487674773604401254  # Cambia este ID al canal de transcripts
WELCOME_CHANNEL_ID = 1477494235736313986
ALLOWED_USERS = [1330782751036542998]

# ---------------- INTENTS ----------------
intents = discord.Intents.all()
intents.members = True
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree

# ---------------- DATA ----------------
open_tickets = {}
HISTORY_FILE = "infractions.json"
infractions = {}

# ---------------- UTIL ----------------
def load_infractions():
    global infractions
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r") as f:
            infractions = json.load(f)
            for user_id in infractions:
                for entry in infractions[user_id]:
                    entry["date"] = datetime.fromisoformat(entry["date"])

def save_infractions():
    data = {}
    for user_id in infractions:
        data[user_id] = []
        for entry in infractions[user_id]:
            data[user_id].append({
                "date": entry["date"].isoformat(),
                "reason": entry["reason"]
            })
    with open(HISTORY_FILE, "w") as f:
        json.dump(data, f, indent=4)

async def send_general_log(embed):
    try:
        channel = bot.get_channel(LOG_CHANNEL_ID) or await bot.fetch_channel(LOG_CHANNEL_ID)
        if channel:
            await channel.send(embed=embed)
    except Exception as e:
        print(f"Error enviando log: {e}")

# ---------------- TICKET TYPES ----------------
TICKET_TYPES = {
    "Comprar": {"emoji": "🛒", "color": discord.Color.green()},
    "Ayuda":   {"emoji": "❓", "color": discord.Color.blurple()},
    "Partner": {"emoji": "🤝", "color": discord.Color.gold()},
}

# ---------------- TICKET SELECT (DROPDOWN) ----------------
class TicketSelect(Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="Comprar",  emoji="🛒", description="Abre un ticket para realizar una compra"),
            discord.SelectOption(label="Ayuda",    emoji="❓", description="Abre un ticket de soporte"),
            discord.SelectOption(label="Partner",  emoji="🤝", description="Abre un ticket para ser partner"),
        ]
        super().__init__(
            placeholder="Selecciona una opción...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="ticket_select"
        )

    async def callback(self, interaction: discord.Interaction):
        await open_ticket(interaction, self.values[0])

class TicketView(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketSelect())

class TicketButtons(View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(Button(label="🙋 Reclamar", style=ButtonStyle.primary,   custom_id="claim_ticket"))
        self.add_item(Button(label="🔒 Cerrar",   style=ButtonStyle.danger,    custom_id="close_ticket"))

# ---------------- OPEN TICKET ----------------
async def open_ticket(interaction: discord.Interaction, ticket_type: str):
    user  = interaction.user
    guild = interaction.guild

    if user.id in open_tickets:
        ch = open_tickets[user.id].get("channel")
        await interaction.response.send_message(
            f"❌ Ya tienes un ticket abierto: {ch.mention if ch else 'desconocido'}",
            ephemeral=True
        )
        return

    info       = TICKET_TYPES.get(ticket_type, {"emoji": "🎫", "color": discord.Color.blurple()})
    emoji      = info["emoji"]
    color      = info["color"]
    staff_role = guild.get_role(STAFF_ROLE_ID)

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(read_messages=False),
        user:               discord.PermissionOverwrite(read_messages=True, send_messages=True),
        staff_role:         discord.PermissionOverwrite(read_messages=True, send_messages=True),
    }

    category = await guild.create_category(f"{emoji} {ticket_type}", overwrites=overwrites)
    channel  = await guild.create_text_channel(
        f"ticket-{user.name}",
        category=category,
        overwrites=overwrites
    )

    open_tickets[user.id] = {"channel": channel, "category": category, "type": ticket_type}

    embed = discord.Embed(
        title=f"{emoji} Ticket de {ticket_type}",
        description=(
            f"Hola {user.mention}, gracias por contactarnos.\n\n"
            f"Un miembro del staff te atenderá en breve.\n"
            f"Usa los botones de abajo para gestionar el ticket."
        ),
        color=color,
        timestamp=datetime.now()
    )
    embed.set_thumbnail(url=guild.icon.url if guild.icon else None)
    embed.set_footer(text="Woods Shop | Tickets", icon_url=bot.user.display_avatar.url)

    await channel.send(embed=embed, view=TicketButtons())
    await interaction.response.send_message(f"✅ Tu ticket fue creado: {channel.mention}", ephemeral=True)

    log_embed = discord.Embed(
        title="🎫 Ticket Abierto",
        description=f"**Usuario:** {user.mention}\n**Tipo:** {emoji} {ticket_type}\n**Canal:** {channel.mention}",
        color=discord.Color.green(),
        timestamp=datetime.now()
    )
    log_embed.set_thumbnail(url=user.display_avatar.url)
    log_embed.set_footer(text="Woods Shop Logs")
    await send_general_log(log_embed)

# ---------------- EVENTS ----------------
@bot.event
async def on_ready():
    print(f"Bot listo! Conectado como {bot.user}")
    bot.add_view(TicketView())
    bot.add_view(TicketButtons())
    load_infractions()
    try:
        await tree.sync()
    except Exception as e:
        print(f"Error sincronizando slash commands: {e}")

@bot.event
async def on_member_join(member):
    # Bienvenida
    try:
        channel = bot.get_channel(WELCOME_CHANNEL_ID) or await bot.fetch_channel(WELCOME_CHANNEL_ID)
    except Exception as e:
        print(f"Error canal bienvenida: {e}")
        channel = None

    if channel:
        embed = discord.Embed(
            title="¡Bienvenido!",
            description=(
                f"¡Hola {member.mention}, bienvenido al servidor!\n"
                f"Recuerda pasar por #✅｜ᴠᴇʀɪꜰɪᴄᴀᴄɪᴏɴ para verificarte."
            ),
            color=discord.Color.red()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_image(url="https://media.discordapp.net/attachments/1449920969798848619/1490507550603350046/D4699DC9-33C5-4FF4-B726-DA0C6FF2441A.png")
        embed.set_footer(text="Powered by Woods Shop", icon_url=bot.user.display_avatar.url)
        await channel.send(embed=embed)

    # Log
    log_embed = discord.Embed(
        title="📥 Miembro Unido",
        description=f"**Usuario:** {member.mention} (`{member.name}`)\n**Cuenta creada:** <t:{int(member.created_at.timestamp())}:R>",
        color=discord.Color.green(),
        timestamp=datetime.now()
    )
    log_embed.set_thumbnail(url=member.display_avatar.url)
    log_embed.set_footer(text="Woods Shop Logs")
    await send_general_log(log_embed)

@bot.event
async def on_member_remove(member):
    log_embed = discord.Embed(
        title="📤 Miembro Salió",
        description=f"**Usuario:** {member.mention} (`{member.name}`)",
        color=discord.Color.red(),
        timestamp=datetime.now()
    )
    log_embed.set_thumbnail(url=member.display_avatar.url)
    log_embed.set_footer(text="Woods Shop Logs")
    await send_general_log(log_embed)

@bot.event
async def on_message_delete(message):
    if message.author.bot:
        return
    log_embed = discord.Embed(
        title="🗑️ Mensaje Eliminado",
        description=f"**Autor:** {message.author.mention}\n**Canal:** {message.channel.mention}\n**Contenido:** {message.content or '[sin texto]'}",
        color=discord.Color.orange(),
        timestamp=datetime.now()
    )
    log_embed.set_footer(text="Woods Shop Logs")
    await send_general_log(log_embed)

@bot.event
async def on_message_edit(before, after):
    if before.author.bot or before.content == after.content:
        return
    log_embed = discord.Embed(
        title="✏️ Mensaje Editado",
        description=f"**Autor:** {before.author.mention}\n**Canal:** {before.channel.mention}",
        color=discord.Color.yellow(),
        timestamp=datetime.now()
    )
    log_embed.add_field(name="Antes", value=before.content or "[sin texto]", inline=False)
    log_embed.add_field(name="Después", value=after.content or "[sin texto]", inline=False)
    log_embed.set_footer(text="Woods Shop Logs")
    await send_general_log(log_embed)

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    await bot.process_commands(message)

# ---------------- INTERACTIONS ----------------
@bot.event
async def on_interaction(interaction: discord.Interaction):
    if not isinstance(interaction, discord.Interaction):
        return
    if interaction.type != discord.InteractionType.component:
        return
    if interaction.response.is_done():
        return

    custom_id  = interaction.data.get("custom_id")
    if custom_id not in ("claim_ticket", "close_ticket"):
        return

    user       = interaction.user
    channel    = interaction.channel
    guild      = interaction.guild
    staff_role = guild.get_role(STAFF_ROLE_ID)

    # ---- RECLAMAR ----
    if custom_id == "claim_ticket":
        if staff_role not in user.roles:
            await interaction.response.send_message("❌ Solo el staff puede reclamar tickets.", ephemeral=True)
            return

        embed = discord.Embed(
            title="🙋 Ticket Reclamado",
            description=f"Este ticket será atendido por {user.mention}.\n\nPor favor, ten paciencia mientras te ayudamos.",
            color=discord.Color.green(),
            timestamp=datetime.now()
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.set_footer(text="Woods Shop | Tickets", icon_url=bot.user.display_avatar.url)
        await interaction.response.send_message(embed=embed)

        log_embed = discord.Embed(
            title="🙋 Ticket Reclamado",
            description=f"**Staff:** {user.mention}\n**Canal:** {channel.mention}",
            color=discord.Color.blue(),
            timestamp=datetime.now()
        )
        log_embed.set_footer(text="Woods Shop Logs")
        await send_general_log(log_embed)

    # ---- CERRAR ----
    elif custom_id == "close_ticket":
        if staff_role not in user.roles:
            await interaction.response.send_message("❌ Solo el staff puede cerrar tickets.", ephemeral=True)
            return

        await interaction.response.send_message("🔒 Cerrando ticket y generando transcript...", ephemeral=True)

        # Transcript
        messages = []
        async for msg in channel.history(limit=None, oldest_first=True):
            content = msg.content or ("[Embed]" if msg.embeds else "[Archivo]")
            messages.append(f"[{msg.created_at.strftime('%d/%m/%Y %H:%M')}] {msg.author}: {content}")

        filename = f"transcript-{channel.name}.txt"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(f"TRANSCRIPT — {channel.name}\n")
            f.write(f"Cerrado por: {user.name}\n")
            f.write(f"Fecha: {datetime.now().strftime('%d/%m/%Y %H:%M')}\n")
            f.write("=" * 50 + "\n\n")
            f.write("\n".join(messages))

        try:
            tr_channel = bot.get_channel(TRANSCRIPT_CHANNEL_ID) or await bot.fetch_channel(TRANSCRIPT_CHANNEL_ID)
            if tr_channel:
                tr_embed = discord.Embed(
                    title="📋 Transcript de Ticket",
                    description=(
                        f"**Canal:** `{channel.name}`\n"
                        f"**Cerrado por:** {user.mention}\n"
                        f"**Fecha:** {datetime.now().strftime('%d/%m/%Y %H:%M')}"
                    ),
                    color=discord.Color.orange(),
                    timestamp=datetime.now()
                )
                tr_embed.set_footer(text="Woods Shop | Transcripts", icon_url=bot.user.display_avatar.url)
                await tr_channel.send(embed=tr_embed, file=discord.File(filename))
        except Exception as e:
            print(f"Error enviando transcript: {e}")

        if os.path.exists(filename):
            os.remove(filename)

        log_embed = discord.Embed(
            title="🔒 Ticket Cerrado",
            description=f"**Canal:** `{channel.name}`\n**Cerrado por:** {user.mention}",
            color=discord.Color.red(),
            timestamp=datetime.now()
        )
        log_embed.set_footer(text="Woods Shop Logs")
        await send_general_log(log_embed)

        # Limpiar open_tickets
        for uid, data in list(open_tickets.items()):
            if data["channel"].id == channel.id:
                del open_tickets[uid]
                break

        category = channel.category

        # Borrar canal
        await channel.delete()

        # Borrar categoría si está vacía
        if category:
            try:
                if len(category.channels) == 0:
                    await category.delete()
            except Exception as e:
                print(f"Error borrando categoría: {e}")

# ---------------- COMANDO !embed ----------------
@bot.command(name="embed")
async def embed_cmd(ctx):
    staff_role = ctx.guild.get_role(STAFF_ROLE_ID)
    if staff_role not in ctx.author.roles:
        return await ctx.send("❌ No tienes permiso para usar este comando.", delete_after=5)

    def check(m):
        return m.author == ctx.author and m.channel == ctx.channel

    async def ask(prompt):
        q = await ctx.send(prompt)
        try:
            msg = await bot.wait_for("message", check=check, timeout=60)
            try: await q.delete()
            except: pass
            try: await msg.delete()
            except: pass
            return msg.content
        except asyncio.TimeoutError:
            await ctx.send("⏰ Tiempo agotado.", delete_after=5)
            return "cancel"

    e = discord.Embed()
    preview = None

    async def update_preview():
        nonlocal preview
        if preview:
            try: await preview.delete()
            except: pass
        preview = await ctx.send("🔹 **Vista previa:**", embed=e)

    # Título
    r = await ask("📝 **Título** (o `skip`):")
    if r == "cancel": return
    if r.lower() != "skip": e.title = r
    await update_preview()

    # Descripción
    r = await ask("📄 **Descripción** (o `skip`):")
    if r == "cancel": return
    if r.lower() != "skip": e.description = r
    await update_preview()

    # Color
    r = await ask("🎨 **Color** en HEX `#FF0000` o nombre (`red`, `blue`, `green`, `gold`, `purple`, `orange`, `black`):")
    if r == "cancel": return
    try:
        if r.startswith("#"):
            e.color = discord.Color(int(r[1:], 16))
        else:
            colors = {
                "red":    discord.Color.red(),    "blue":   discord.Color.blue(),
                "green":  discord.Color.green(),  "gold":   discord.Color.gold(),
                "purple": discord.Color.purple(), "orange": discord.Color.orange(),
                "black":  discord.Color.from_rgb(0, 0, 0),
            }
            e.color = colors.get(r.lower(), discord.Color.blurple())
    except:
        e.color = discord.Color.blurple()
    await update_preview()

    # Autor
    r = await ask("✍️ **Autor** del embed (o `skip`):")
    if r == "cancel": return
    if r.lower() != "skip": e.set_author(name=r, icon_url=ctx.author.display_avatar.url)
    await update_preview()

    # Thumbnail
    r = await ask("🖼️ **Thumbnail** — URL de imagen pequeña (o `skip`):")
    if r == "cancel": return
    if r.lower() != "skip": e.set_thumbnail(url=r)
    await update_preview()

    # Imagen principal
    r = await ask("🖼️ **Imagen principal** — URL de imagen grande (o `skip`):")
    if r == "cancel": return
    if r.lower() != "skip": e.set_image(url=r)
    await update_preview()

    # Footer
    r = await ask("📎 **Footer** — texto al pie (o `skip`):")
    if r == "cancel": return
    if r.lower() != "skip":
        e.set_footer(text=r, icon_url=bot.user.display_avatar.url)
    await update_preview()

    # Timestamp
    r = await ask("⏰ ¿Mostrar fecha/hora actual en el embed? (`sí`/`no`):")
    if r == "cancel": return
    if r.lower() == "sí": e.timestamp = datetime.now()
    await update_preview()

    # Campos
    while True:
        r = await ask("➕ ¿Agregar un **campo**? (`sí` / `no`):")
        if r == "cancel": return
        if r.lower() != "sí": break
        fname = await ask("🏷️ **Nombre** del campo:")
        if fname == "cancel": return
        fval = await ask("📝 **Valor** del campo:")
        if fval == "cancel": return
        finl = await ask("↔️ ¿Inline? (`sí`/`no`):")
        if finl == "cancel": return
        e.add_field(name=fname, value=fval, inline=finl.lower() == "sí")
        await update_preview()

    # Canal destino
    r = await ask("📢 **Canal destino** — menciona el canal `#canal` o escribe `aquí`:")
    if r == "cancel": return
    target = ctx.channel
    if r.lower() != "aquí":
        try:
            target = ctx.guild.get_channel(int(r.strip("<#>")))
        except:
            target = ctx.channel

    if preview:
        try: await preview.delete()
        except: pass

    await target.send(embed=e)
    if target != ctx.channel:
        await ctx.send(f"✅ Embed enviado a {target.mention}!", delete_after=5)

# ---------------- COMANDO !ticket ----------------
@bot.command(name="ticket")
async def ticket_cmd(ctx):
    staff_role = ctx.guild.get_role(STAFF_ROLE_ID)
    if staff_role not in ctx.author.roles:
        await ctx.send("❌ No tienes permisos.", delete_after=5)
        return
    embed = discord.Embed(
        title="🎫 Sistema de Tickets",
        description="Selecciona el tipo de ticket en el menú de abajo.\nNuestro equipo te atenderá lo antes posible.",
        color=discord.Color.blurple(),
        timestamp=datetime.now()
    )
    embed.set_thumbnail(url=ctx.guild.icon.url if ctx.guild.icon else None)
    embed.set_footer(text="Powered by Woods Shop", icon_url=bot.user.display_avatar.url)
    await ctx.send(embed=embed, view=TicketView())

# ---------------- SLASH COMMANDS ----------------
@tree.command(name="ticket", description="Mostrar panel de tickets")
async def ticket_slash(interaction: Interaction):
    embed = discord.Embed(
        title="🎫 Sistema de Tickets",
        description="Selecciona el tipo de ticket en el menú de abajo.\nNuestro equipo te atenderá lo antes posible.",
        color=discord.Color.blurple(),
        timestamp=datetime.now()
    )
    embed.set_thumbnail(url=interaction.guild.icon.url if interaction.guild.icon else None)
    embed.set_footer(text="Powered by Woods Shop", icon_url=bot.user.display_avatar.url)
    await interaction.response.send_message(embed=embed, view=TicketView())

@tree.command(name="methods", description="Mostrar métodos de pago")
async def methods(interaction: Interaction):
    embed = discord.Embed(
        title="💳 Métodos de Pago",
        description="Selecciona tu método preferido:",
        color=discord.Color.green(),
        timestamp=datetime.now()
    )
    embed.add_field(name="🍎 ApplePay", value="DM para más info", inline=False)
    embed.add_field(name="💵 CashApp",  value="$SergioDager",     inline=False)
    embed.set_footer(text="Woods Shop", icon_url=bot.user.display_avatar.url)
    await interaction.response.send_message(embed=embed, ephemeral=True)

@tree.command(name="lookup", description="Buscar información de una IP")
async def lookup(interaction: Interaction, ip: str):
    staff_role = interaction.guild.get_role(STAFF_ROLE_ID)
    if staff_role not in interaction.user.roles:
        await interaction.response.send_message("❌ No tienes permisos.", ephemeral=True)
        return
    await interaction.response.defer()
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://ipapi.co/{ip}/json/") as r:
                data = await r.json()
        embed = discord.Embed(title=f"🌐 IP: {ip}", color=discord.Color.orange(), timestamp=datetime.now())
        embed.add_field(name="ISP",           value=data.get("org","—"),          inline=False)
        embed.add_field(name="Ciudad",        value=data.get("city","—"),         inline=True)
        embed.add_field(name="Región",        value=data.get("region","—"),       inline=True)
        embed.add_field(name="País",          value=data.get("country_name","—"), inline=True)
        embed.add_field(name="Código Postal", value=data.get("postal","—"),       inline=True)
        embed.add_field(name="Zona Horaria",  value=data.get("timezone","—"),     inline=True)
        embed.add_field(name="Coordenadas",   value=f"{data.get('latitude','?')}, {data.get('longitude','?')}", inline=False)
        embed.set_footer(text="Woods Shop", icon_url=bot.user.display_avatar.url)
        await interaction.followup.send(embed=embed)
    except Exception as e:
        await interaction.followup.send(f"❌ Error: {e}")

# ---------------- RUN ----------------
async def main():
    while True:
        try:
            async with bot:
                await bot.start(TOKEN)
        except Exception as e:
            print(f"Error crítico: {e}. Reiniciando en 5s...")
            await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(main())
