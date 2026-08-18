import os
import json
import logging
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")

DATA_FILE = "lfm_data.json"

# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------

CLASSES = [
    "Barbarian",
    "Bloodmage",
    "Chronomancer",
    "Cultist",
    "Felsworn",
    "Guardian",
    "Knight of Xoroth",
    "Necromancer",
    "Primalist",
    "Pyromancer",
    "Ranger",
    "Reaper",
    "Runemaster",
    "Starcaller",
    "Stormbringer",
    "Sun Cleric",
    "Templar",
    "Tinker",
    "Venomancer",
    "Witch Doctor",
    "Witch Hunter",
]

ROLES = [
    "Tank",
    "Healer",
    "DPS",
    "Support",
]

CONTENT = [
    "Leveling",
    "Mythic+",
    "Raider",
    "PvP",
]

CATEGORY_NAMES = {
    "classe": set(CLASSES),
    "role": set(ROLES),
    "conteudo": set(CONTENT),
}

# ---------------------------------------------------------------------------
# LFM CONFIGURATION
# ---------------------------------------------------------------------------

RAIDS = [
    "Molten Core",
    "Onyxia's Lair",
    "Blackwing Lair",
    "Zul'Gurub",
    "Ruínas de Ahn'Qiraj",
    "Templo de Ahn'Qiraj",
    "Naxxramas",
]

RAID_DIFFICULTIES = ["Normal", "Heroic", "Mythic"]

MYTHIC_KEYS = [str(n) for n in range(2, 21)]

PVP_BRACKETS = ["10 a 19", "20 a 29", "30 a 39", "40 a 49", "50 a 59", "60"]

PVP_MODES = ["Battleground", "2v2", "3v3"]

LFM_CONTENT_TAG = {
    "mythic": "Mythic+",
    "raid": "Raider",
    "pvp": "PvP",
    "leveling": "Leveling",
}

LFM_CONTENT_LABEL = {
    "mythic": "Mythic+",
    "raid": "Raid",
    "pvp": "PvP",
    "leveling": "Leveling",
}

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("vanguard-bot")

intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

# Global dictionary to track active LFM posts in memory: {message_id: LFMPost}
active_posts: dict[int, "LFMPost"] = {}

# ---------------------------------------------------------------------------
# PERSISTENCE HELPERS (JSON)
# ---------------------------------------------------------------------------

def save_lfm_data():
    """Saves all active LFM posts to a local JSON file."""
    data = {}
    for msg_id, post in active_posts.items():
        data[str(msg_id)] = post.to_dict()
    
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        log.error("Failed to save LFM data: %s", e)


async def load_lfm_data():
    """Loads active LFM posts from JSON on startup and attaches dynamic views."""
    if not os.path.exists(DATA_FILE):
        return

    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        log.error("Failed to read LFM data file: %s", e)
        return

    for msg_id_str, post_data in data.items():
        msg_id = int(msg_id_str)
        post = await LFMPost.from_dict(post_data, bot)
        if post:
            active_posts[msg_id] = post
            # Re-attach event listeners for persistent buttons on existing messages
            if not (post.closed or post.canceled):
                bot.add_view(LFMOpenView(post), message_id=msg_id)

    log.info("Restored %d LFM post(s) from persistence file.", len(active_posts))


# ---------------------------------------------------------------------------
# PERMISSION & UTILITY FUNCTIONS
# ---------------------------------------------------------------------------

def is_admin_or_officer(interaction: discord.Interaction) -> bool:
    if not isinstance(interaction.user, discord.Member):
        return False

    if interaction.user.guild_permissions.administrator:
        return True

    officer_names = {"Liutenant", "Commander"}
    return any(r.name in officer_names for r in interaction.user.roles)


def selected_values(
    classe: Optional[str],
    role: Optional[str],
    conteudo: Optional[str],
) -> list[str]:
    return [x for x in (classe, role, conteudo) if x is not None]


def member_matches(
    member: discord.Member,
    classe: Optional[str],
    role: Optional[str],
    conteudo: Optional[str],
) -> bool:
    role_names = {r.name for r in member.roles}
    filters = selected_values(classe, role, conteudo)
    return all(value in role_names for value in filters)


def format_member_list(members: list[discord.Member], limit: int = 50) -> str:
    if not members:
        return "Nenhum membro encontrado."

    shown = members[:limit]
    text = "\n".join(f"• {m.mention} — `{m.display_name}`" for m in shown)

    if len(members) > limit:
        text += f"\n• ... e mais {len(members) - limit} membro(s)."

    return text


def filter_summary(
    classe: Optional[str],
    role: Optional[str],
    conteudo: Optional[str],
) -> str:
    parts = []
    if classe:
        parts.append(f"Classe: **{classe}**")
    if role:
        parts.append(f"Função: **{role}**")
    if conteudo:
        parts.append(f"Conteúdo: **{conteudo}**")
    return " • ".join(parts)


def make_options(values: list[str]) -> list[discord.SelectOption]:
    return [discord.SelectOption(label=v, value=v) for v in values[:25]]


# ---------------------------------------------------------------------------
# AUTOCOMPLETE
# ---------------------------------------------------------------------------

async def class_autocomplete(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    return [
        app_commands.Choice(name=x, value=x)
        for x in CLASSES
        if current.lower() in x.lower()
    ][:25]


async def role_autocomplete(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    return [
        app_commands.Choice(name=x, value=x)
        for x in ROLES
        if current.lower() in x.lower()
    ][:25]


async def content_autocomplete(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    return [
        app_commands.Choice(name=x, value=x)
        for x in CONTENT
        if current.lower() in x.lower()
    ][:25]


# ---------------------------------------------------------------------------
# /lfm — DATA MODELS & PERSISTENCE
# ---------------------------------------------------------------------------

class LFMSlot:
    __slots__ = ("role", "vagas", "classe", "filled")

    def __init__(self, role: str, vagas: int, classe: Optional[str]):
        self.role = role
        self.vagas = vagas
        self.classe = classe
        self.filled: list[tuple[discord.Member, str]] = []

    def label(self) -> str:
        classe_txt = self.classe if self.classe else "Qualquer classe"
        vaga_txt = "vaga" if self.vagas == 1 else "vagas"
        return f"**{self.role}** — {self.vagas} {vaga_txt} ({classe_txt})"

    def has_room(self) -> bool:
        return len(self.filled) < self.vagas

    def roster_line(self) -> str:
        classe_txt = self.classe if self.classe else "Qualquer classe"
        names = ", ".join(f"{m.display_name} ({c})" for m, c in self.filled) or "—"
        return f"**{self.role}** ({classe_txt}) — {len(self.filled)}/{self.vagas}\n   {names}"

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "vagas": self.vagas,
            "classe": self.classe,
            "filled": [(m.id, c) for m, c in self.filled],
        }

    @classmethod
    async def from_dict(cls, data: dict, guild: discord.Guild) -> "LFMSlot":
        slot = cls(data["role"], data["vagas"], data.get("classe"))
        for member_id, c in data.get("filled", []):
            member = guild.get_member(member_id)
            if member is None:
                try:
                    member = await guild.fetch_member(member_id)
                except discord.HTTPException:
                    member = None
            if member:
                slot.filled.append((member, c))
        return slot


class LFMSession:
    def __init__(self, author: discord.Member, guild: discord.Guild):
        self.author = author
        self.guild = guild
        self.content_type: Optional[str] = None
        self.mythic_key: Optional[str] = None
        self.raid: Optional[str] = None
        self.raid_difficulty: Optional[str] = None
        self.pvp_bracket: Optional[str] = None
        self.pvp_mode: Optional[str] = None
        self.slots: list[LFMSlot] = []

    def content_tag(self) -> str:
        return LFM_CONTENT_TAG[self.content_type]

    def details_text(self) -> str:
        if self.content_type == "mythic":
            return f"Mythic+ **+{self.mythic_key}**"
        if self.content_type == "raid":
            return f"Raid **{self.raid}** — {self.raid_difficulty}"
        if self.content_type == "pvp":
            return f"PvP **{self.pvp_mode}** — Bracket {self.pvp_bracket}"
        if self.content_type == "leveling":
            return "Leveling"
        return "—"

    def slots_text(self) -> str:
        if not self.slots:
            return "_Nenhuma vaga adicionada ainda._"
        return "\n".join(f"• {s.label()}" for s in self.slots)

    def to_dict(self) -> dict:
        return {
            "author_id": self.author.id,
            "guild_id": self.guild.id,
            "content_type": self.content_type,
            "mythic_key": self.mythic_key,
            "raid": self.raid,
            "raid_difficulty": self.raid_difficulty,
            "pvp_bracket": self.pvp_bracket,
            "pvp_mode": self.pvp_mode,
            "slots": [s.to_dict() for s in self.slots],
        }


class LFMPost:
    def __init__(self, session: LFMSession):
        self.session = session
        self.message: Optional[discord.Message] = None
        self.closed = False
        self.canceled = False

    def find_open_slot(self, role: str, classe: str) -> Optional[LFMSlot]:
        for slot in self.session.slots:
            if slot.role == role and slot.classe == classe and slot.has_room():
                return slot
        for slot in self.session.slots:
            if slot.role == role and slot.classe is None and slot.has_room():
                return slot
        return None

    def open_roles(self) -> list[str]:
        return sorted({s.role for s in self.session.slots if s.has_room()})

    def is_full(self) -> bool:
        return all(not s.has_room() for s in self.session.slots)

    def already_joined(self, member: discord.Member) -> bool:
        return any(
            m == member for slot in self.session.slots for m, _ in slot.filled
        )

    def remove_member(self, member_id: int) -> None:
        for slot in self.session.slots:
            slot.filled = [(m, c) for m, c in slot.filled if m.id != member_id]

    def roster_text(self) -> str:
        return "\n".join(s.roster_line() for s in self.session.slots)

    def status_label(self) -> str:
        if self.canceled:
            return "❌ Cancelado"
        if self.closed:
            return "🔒 Encerrado"
        if self.is_full():
            return "✅ Grupo completo"
        return "🟢 Aberto"

    def build_embed(self) -> discord.Embed:
        color = discord.Color.green()
        if self.canceled:
            color = discord.Color.red()
        elif self.closed:
            color = discord.Color.dark_grey()
        elif self.is_full():
            color = discord.Color.gold()

        embed = discord.Embed(
            title=f"🔎 LFM — {LFM_CONTENT_LABEL[self.session.content_type]}  [{self.status_label()}]",
            description=self.session.details_text(),
            color=color,
        )
        embed.add_field(name="Vagas", value=self.roster_text(), inline=False)
        embed.set_footer(text=f"Líder: {self.session.author.display_name}")
        return embed

    async def refresh_message(self):
        if not self.message:
            return
        active = not (self.closed or self.canceled)
        view = LFMOpenView(self) if active else None
        try:
            await self.message.edit(embed=self.build_embed(), view=view)
        except discord.HTTPException:
            log.warning("Falha ao atualizar mensagem do LFM %s", self.message.id)
        
        save_lfm_data()

    def to_dict(self) -> dict:
        return {
            "session": self.session.to_dict(),
            "channel_id": self.message.channel.id if self.message else None,
            "message_id": self.message.id if self.message else None,
            "closed": self.closed,
            "canceled": self.canceled,
        }

    @classmethod
    async def from_dict(cls, data: dict, bot_instance: commands.Bot) -> Optional["LFMPost"]:
        guild_id = data["session"]["guild_id"]
        guild = bot_instance.get_guild(guild_id)
        if not guild:
            try:
                guild = await bot_instance.fetch_guild(guild_id)
            except discord.HTTPException:
                return None

        author_id = data["session"]["author_id"]
        author = guild.get_member(author_id)
        if not author:
            try:
                author = await guild.fetch_member(author_id)
            except discord.HTTPException:
                return None

        session = LFMSession(author=author, guild=guild)
        session.content_type = data["session"]["content_type"]
        session.mythic_key = data["session"].get("mythic_key")
        session.raid = data["session"].get("raid")
        session.raid_difficulty = data["session"].get("raid_difficulty")
        session.pvp_bracket = data["session"].get("pvp_bracket")
        session.pvp_mode = data["session"].get("pvp_mode")

        for slot_data in data["session"]["slots"]:
            slot = await LFMSlot.from_dict(slot_data, guild)
            session.slots.append(slot)

        post = cls(session)
        post.closed = data.get("closed", False)
        post.canceled = data.get("canceled", False)

        channel_id = data.get("channel_id")
        message_id = data.get("message_id")
        if channel_id and message_id:
            channel = bot_instance.get_channel(channel_id)
            if channel:
                try:
                    post.message = await channel.fetch_message(message_id)
                except discord.HTTPException:
                    pass

        return post


def lfm_is_leader(post: "LFMPost", interaction: discord.Interaction) -> bool:
    return interaction.user == post.session.author or is_admin_or_officer(interaction)


# ---------------------------------------------------------------------------
# INTERACTIVE VIEWS
# ---------------------------------------------------------------------------

class InterestRoleSelect(discord.ui.Select):
    def __init__(self, parent_view: "InterestConfirmView", post: LFMPost):
        self.parent_view = parent_view
        open_roles = post.open_roles()
        if open_roles:
            options = make_options(open_roles)
        else:
            options = [discord.SelectOption(label="Nenhuma vaga aberta", value="__none__")]
        super().__init__(placeholder="Função desejada", options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
        self.parent_view.chosen_role = self.values[0]
        await interaction.response.defer()


class InterestClassSelect(discord.ui.Select):
    def __init__(self, parent_view: "InterestConfirmView", member: discord.Member):
        self.parent_view = parent_view
        member_classes = [r.name for r in member.roles if r.name in CLASSES]
        if member_classes:
            options = make_options(member_classes)
        else:
            options = [discord.SelectOption(label="Você não possui tag de classe", value="__none__")]
        super().__init__(placeholder="Sua classe", options=options, row=1)

    async def callback(self, interaction: discord.Interaction):
        self.parent_view.chosen_classe = self.values[0]
        await interaction.response.defer()


class InterestConfirmView(discord.ui.View):
    def __init__(self, post: LFMPost, member: discord.Member):
        super().__init__(timeout=120)
        self.post = post
        self.member = member
        self.chosen_role: Optional[str] = None
        self.chosen_classe: Optional[str] = None
        self.add_item(InterestRoleSelect(self, post))
        self.add_item(InterestClassSelect(self, member))

    @discord.ui.button(label="✅ Confirmar", style=discord.ButtonStyle.success, row=2)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        if (
            not self.chosen_role
            or not self.chosen_classe
            or self.chosen_role == "__none__"
            or self.chosen_classe == "__none__"
        ):
            await interaction.response.send_message(
                "⚠️ Selecione uma função e uma classe válidas.", ephemeral=True
            )
            return

        if self.post.closed or self.post.canceled:
            await interaction.response.send_message(
                "❌ Este LFM não está mais recebendo inscrições.", ephemeral=True
            )
            return

        if self.post.already_joined(self.member):
            await interaction.response.send_message(
                "⚠️ Você já está inscrito nesse LFM.", ephemeral=True
            )
            return

        slot = self.post.find_open_slot(self.chosen_role, self.chosen_classe)
        if not slot:
            await interaction.response.send_message(
                f"❌ Não há vaga aberta para **{self.chosen_role}** / "
                f"**{self.chosen_classe}** nesse LFM.",
                ephemeral=True,
            )
            return

        slot.filled.append((self.member, self.chosen_classe))
        await interaction.response.edit_message(
            content=f"✅ Você entrou como **{self.chosen_classe} ({self.chosen_role})**!",
            view=None,
        )
        await self.post.refresh_message()


class KickSelect(discord.ui.Select):
    def __init__(self, post: LFMPost):
        self.post = post
        options = []
        for slot in post.session.slots:
            for m, c in slot.filled:
                options.append(
                    discord.SelectOption(
                        label=f"{m.display_name} — {slot.role}/{c}", value=str(m.id)
                    )
                )
        super().__init__(placeholder="Jogador a remover", options=options[:25])

    async def callback(self, interaction: discord.Interaction):
        member_id = int(self.values[0])
        self.post.remove_member(member_id)
        await interaction.response.edit_message(content="✅ Jogador removido do grupo.", view=None)
        await self.post.refresh_message()


class KickSelectView(discord.ui.View):
    def __init__(self, post: LFMPost):
        super().__init__(timeout=60)
        self.add_item(KickSelect(post))


class LFMOpenView(discord.ui.View):
    def __init__(self, post: LFMPost):
        super().__init__(timeout=None)
        self.post = post

    @discord.ui.button(label="🙋 Tenho Interesse", style=discord.ButtonStyle.success, custom_id="lfm_interest_btn")
    async def interest(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.post.closed or self.post.canceled:
            await interaction.response.send_message(
                "❌ Este LFM não está mais recebendo inscrições.", ephemeral=True
            )
            return
        if not isinstance(interaction.user, discord.Member):
            return
        if interaction.user == self.post.session.author:
            await interaction.response.send_message(
                "⚠️ Você é o líder desse LFM.", ephemeral=True
            )
            return
        if self.post.is_full():
            await interaction.response.send_message(
                "ℹ️ Esse grupo já está completo.", ephemeral=True
            )
            return

        view = InterestConfirmView(self.post, interaction.user)
        await interaction.response.send_message(
            "Selecione a função e a classe com que deseja participar:",
            view=view,
            ephemeral=True,
        )

    @discord.ui.button(label="🔒 Iniciar conteúdo", style=discord.ButtonStyle.primary, custom_id="lfm_start_btn")
    async def start(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not lfm_is_leader(self.post, interaction):
            await interaction.response.send_message(
                "❌ Apenas o líder do grupo pode iniciar o conteúdo.", ephemeral=True
            )
            return
        self.post.closed = True
        await interaction.response.edit_message(embed=self.post.build_embed(), view=None)
        save_lfm_data()

    @discord.ui.button(label="🥾 Remover jogador", style=discord.ButtonStyle.secondary, custom_id="lfm_kick_btn")
    async def kick(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not lfm_is_leader(self.post, interaction):
            await interaction.response.send_message(
                "❌ Apenas o líder do grupo pode remover jogadores.", ephemeral=True
            )
            return
        if not any(slot.filled for slot in self.post.session.slots):
            await interaction.response.send_message(
                "ℹ️ Ninguém entrou no grupo ainda.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            "Selecione quem deseja remover:", view=KickSelectView(self.post), ephemeral=True
        )

    @discord.ui.button(label="❌ Cancelar LFM", style=discord.ButtonStyle.danger, custom_id="lfm_cancel_btn")
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not lfm_is_leader(self.post, interaction):
            await interaction.response.send_message(
                "❌ Apenas o líder do grupo pode cancelar.", ephemeral=True
            )
            return
        self.post.canceled = True
        await interaction.response.edit_message(embed=self.post.build_embed(), view=None)
        save_lfm_data()


async def publish_lfm(interaction: discord.Interaction, session: LFMSession):
    post = LFMPost(session)

    await interaction.response.edit_message(
        content="✅ LFM publicado abaixo!", embed=None, view=None
    )

    channel = interaction.channel
    content_role = discord.utils.get(session.guild.roles, name=session.content_tag())

    if content_role:
        header = f"{content_role.mention} — {session.author.mention} está organizando um grupo!"
        allowed = discord.AllowedMentions(roles=[content_role], users=False, everyone=False)
    else:
        header = (
            f"**{LFM_CONTENT_LABEL[session.content_type]}** — "
            f"{session.author.mention} está organizando um grupo!"
        )
        allowed = discord.AllowedMentions(roles=False, users=False, everyone=False)

    message = await channel.send(
        content=header,
        embed=post.build_embed(),
        view=LFMOpenView(post),
        allowed_mentions=allowed,
    )
    post.message = message
    active_posts[message.id] = post
    save_lfm_data()


# ---- Step 1: Content Type Selection ----

class ContentTypeSelect(discord.ui.Select):
    def __init__(self, session: LFMSession):
        self.session = session
        options = [
            discord.SelectOption(label="Mythic+", value="mythic", emoji="🗝️"),
            discord.SelectOption(label="Raid", value="raid", emoji="🐉"),
            discord.SelectOption(label="PvP", value="pvp", emoji="⚔️"),
            discord.SelectOption(label="Leveling", value="leveling", emoji="🌱"),
        ]
        super().__init__(
            placeholder="Selecione o conteúdo...",
            options=options,
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        self.session.content_type = self.values[0]

        if self.session.content_type == "mythic":
            view = MythicKeyView(self.session)
            await interaction.response.edit_message(
                content="🗝️ Selecione a chave (Mythic+) desejada:", view=view
            )
        elif self.session.content_type == "raid":
            view = RaidSelectView(self.session)
            await interaction.response.edit_message(
                content="🐉 Selecione a raid:", view=view
            )
        elif self.session.content_type == "pvp":
            view = PvPBracketView(self.session)
            await interaction.response.edit_message(
                content="⚔️ Selecione o bracket:", view=view
            )
        else:
            view = SlotBuilderView(self.session)
            await interaction.response.edit_message(
                content=view.status_text(), view=view
            )


class ContentTypeView(discord.ui.View):
    def __init__(self, session: LFMSession):
        super().__init__(timeout=300)
        self.add_item(ContentTypeSelect(session))


# ---- Mythic+ Branch ----

class MythicKeySelect(discord.ui.Select):
    def __init__(self, session: LFMSession):
        self.session = session
        super().__init__(
            placeholder="Chave (+2 a +20)", options=make_options(MYTHIC_KEYS)
        )

    async def callback(self, interaction: discord.Interaction):
        self.session.mythic_key = self.values[0]
        view = SlotBuilderView(self.session)
        await interaction.response.edit_message(content=view.status_text(), view=view)


class MythicKeyView(discord.ui.View):
    def __init__(self, session: LFMSession):
        super().__init__(timeout=300)
        self.add_item(MythicKeySelect(session))


# ---- Raid Branch ----

class RaidSelect(discord.ui.Select):
    def __init__(self, session: LFMSession):
        self.session = session
        super().__init__(placeholder="Raid", options=make_options(RAIDS))

    async def callback(self, interaction: discord.Interaction):
        self.session.raid = self.values[0]
        view = RaidDifficultyView(self.session)
        await interaction.response.edit_message(
            content=f"🐉 Raid: **{self.session.raid}**\nSelecione a dificuldade:",
            view=view,
        )


class RaidSelectView(discord.ui.View):
    def __init__(self, session: LFMSession):
        super().__init__(timeout=300)
        self.add_item(RaidSelect(session))


class RaidDifficultySelect(discord.ui.Select):
    def __init__(self, session: LFMSession):
        self.session = session
        super().__init__(
            placeholder="Dificuldade", options=make_options(RAID_DIFFICULTIES)
        )

    async def callback(self, interaction: discord.Interaction):
        self.session.raid_difficulty = self.values[0]
        view = SlotBuilderView(self.session)
        await interaction.response.edit_message(content=view.status_text(), view=view)


class RaidDifficultyView(discord.ui.View):
    def __init__(self, session: LFMSession):
        super().__init__(timeout=300)
        self.add_item(RaidDifficultySelect(session))


# ---- PvP Branch ----

class PvPBracketSelect(discord.ui.Select):
    def __init__(self, session: LFMSession):
        self.session = session
        super().__init__(placeholder="Bracket", options=make_options(PVP_BRACKETS))

    async def callback(self, interaction: discord.Interaction):
        self.session.pvp_bracket = self.values[0]
        view = PvPModeView(self.session)
        await interaction.response.edit_message(
            content=f"⚔️ Bracket: **{self.session.pvp_bracket}**\nSelecione o modo:",
            view=view,
        )


class PvPBracketView(discord.ui.View):
    def __init__(self, session: LFMSession):
        super().__init__(timeout=300)
        self.add_item(PvPBracketSelect(session))


class PvPModeSelect(discord.ui.Select):
    def __init__(self, session: LFMSession):
        self.session = session
        super().__init__(placeholder="Modo", options=make_options(PVP_MODES))

    async def callback(self, interaction: discord.Interaction):
        self.session.pvp_mode = self.values[0]
        view = SlotBuilderView(self.session)
        await interaction.response.edit_message(content=view.status_text(), view=view)


class PvPModeView(discord.ui.View):
    def __init__(self, session: LFMSession):
        super().__init__(timeout=300)
        self.add_item(PvPModeSelect(session))


# ---- Final Step: Slot Builder ----

class RoleSelect(discord.ui.Select):
    def __init__(self, parent_view: "SlotBuilderView"):
        self.parent_view = parent_view
        super().__init__(
            placeholder="Função", options=make_options(ROLES), row=0
        )

    async def callback(self, interaction: discord.Interaction):
        self.parent_view.pending_role = self.values[0]
        await interaction.response.defer()


class VagasSelect(discord.ui.Select):
    def __init__(self, parent_view: "SlotBuilderView"):
        self.parent_view = parent_view
        options = [discord.SelectOption(label=str(n), value=str(n)) for n in range(1, 6)]
        super().__init__(placeholder="Vagas", options=options, row=1)

    async def callback(self, interaction: discord.Interaction):
        self.parent_view.pending_vagas = int(self.values[0])
        await interaction.response.defer()


class ClasseSelect(discord.ui.Select):
    def __init__(self, parent_view: "SlotBuilderView"):
        self.parent_view = parent_view
        options = [
            discord.SelectOption(label="Qualquer classe", value="__any__")
        ] + make_options(CLASSES)
        super().__init__(
            placeholder="Classe (opcional)", options=options[:25], row=2
        )

    async def callback(self, interaction: discord.Interaction):
        value = self.values[0]
        self.parent_view.pending_classe = None if value == "__any__" else value
        await interaction.response.defer()


class SlotBuilderView(discord.ui.View):
    def __init__(self, session: LFMSession):
        super().__init__(timeout=300)
        self.session = session
        self.pending_role: Optional[str] = None
        self.pending_vagas: int = 1
        self.pending_classe: Optional[str] = None

        self.add_item(RoleSelect(self))
        self.add_item(VagasSelect(self))
        self.add_item(ClasseSelect(self))

    def status_text(self) -> str:
        return (
            "**Configurar vagas**\n"
            "Selecione a Função, o número de Vagas e (opcionalmente) uma Classe "
            "específica, depois clique em **Adicionar vaga**. Repita para quantas "
            "vagas quiser e clique em **Finalizar e Publicar** quando terminar.\n\n"
            f"**Vagas adicionadas até agora:**\n{self.session.slots_text()}"
        )

    @discord.ui.button(label="➕ Adicionar vaga", style=discord.ButtonStyle.primary, row=3)
    async def add_slot(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.pending_role:
            await interaction.response.send_message(
                "⚠️ Selecione uma função antes de adicionar.", ephemeral=True
            )
            return

        self.session.slots.append(
            LFMSlot(self.pending_role, self.pending_vagas, self.pending_classe)
        )
        self.pending_role = None
        self.pending_vagas = 1
        self.pending_classe = None

        await interaction.response.edit_message(content=self.status_text(), view=self)

    @discord.ui.button(label="✅ Finalizar e Publicar", style=discord.ButtonStyle.success, row=3)
    async def finish(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.session.slots:
            await interaction.response.send_message(
                "⚠️ Adicione pelo menos uma vaga antes de publicar.", ephemeral=True
            )
            return

        await publish_lfm(interaction, self.session)

    @discord.ui.button(label="❌ Cancelar", style=discord.ButtonStyle.danger, row=3)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="❌ LFM cancelado.", embed=None, view=None
        )


@bot.tree.command(
    name="lfm",
    description="Cria uma convocação (Looking For Member) para o seu grupo."
)
async def lfm(interaction: discord.Interaction):
    if not isinstance(interaction.guild, discord.Guild) or not isinstance(
        interaction.user, discord.Member
    ):
        await interaction.response.send_message(
            "❌ Este comando só pode ser usado dentro do servidor.",
            ephemeral=True,
        )
        return

    session = LFMSession(author=interaction.user, guild=interaction.guild)
    view = ContentTypeView(session)

    await interaction.response.send_message(
        "🔎 **Criar LFM**\nSelecione o tipo de conteúdo:",
        view=view,
        ephemeral=True,
    )


# ---------------------------------------------------------------------------
# /membros
# ---------------------------------------------------------------------------

@bot.tree.command(
    name="membros",
    description="Lista membros que possuem as tags selecionadas."
)
@app_commands.describe(
    classe="Classe do jogador.",
    role="Função do jogador.",
    conteudo="Conteúdo que o jogador quer jogar.",
)
@app_commands.autocomplete(classe=class_autocomplete)
@app_commands.autocomplete(role=role_autocomplete)
@app_commands.autocomplete(conteudo=content_autocomplete)
async def membros(
    interaction: discord.Interaction,
    classe: Optional[str] = None,
    role: Optional[str] = None,
    conteudo: Optional[str] = None,
):
    if not is_admin_or_officer(interaction):
        await interaction.response.send_message(
            "❌ Você não tem permissão para usar este comando.",
            ephemeral=True,
        )
        return

    filters = selected_values(classe, role, conteudo)

    if len(filters) < 1:
        await interaction.response.send_message(
            "❌ Informe pelo menos uma tag.",
            ephemeral=True,
        )
        return

    if not isinstance(interaction.guild, discord.Guild):
        await interaction.response.send_message(
            "❌ Este comando só pode ser usado dentro do servidor.",
            ephemeral=True,
        )
        return

    members = sorted(
        [
            m for m in interaction.guild.members
            if not m.bot and member_matches(m, classe, role, conteudo)
        ],
        key=lambda m: m.display_name.lower(),
    )

    summary = filter_summary(classe, role, conteudo)
    result = format_member_list(members)

    await interaction.response.send_message(
        f"📋 **Membros encontrados: {len(members)}**\n{summary}\n\n{result}",
        ephemeral=True,
    )


# ---------------------------------------------------------------------------
# /tags
# ---------------------------------------------------------------------------

@bot.tree.command(
    name="tags",
    description="Gerencia as tags de um membro. (Liutenant/Commander/Guild Master)"
)
@app_commands.describe(
    membro="Membro que terá as tags alteradas.",
    classe="Classe do jogador.",
    role="Função do jogador.",
    conteudo="Conteúdo que o jogador quer jogar.",
)
@app_commands.autocomplete(classe=class_autocomplete)
@app_commands.autocomplete(role=role_autocomplete)
@app_commands.autocomplete(conteudo=content_autocomplete)
async def tags(
    interaction: discord.Interaction,
    membro: discord.Member,
    classe: Optional[str] = None,
    role: Optional[str] = None,
    conteudo: Optional[str] = None,
):
    if not is_admin_or_officer(interaction):
        await interaction.response.send_message(
            "❌ Você não tem permissão para usar este comando.",
            ephemeral=True,
        )
        return

    filters = selected_values(classe, role, conteudo)

    if len(filters) < 1:
        await interaction.response.send_message(
            "❌ Informe pelo menos uma tag para alterar.",
            ephemeral=True,
        )
        return

    changes = []

    if classe:
        for name in CLASSES:
            role_obj = discord.utils.get(interaction.guild.roles, name=name)
            if role_obj:
                if name == classe:
                    if role_obj not in membro.roles:
                        await membro.add_roles(role_obj, reason="Atualização de tags pelo bot")
                        changes.append(f"+ {name}")
                else:
                    if role_obj in membro.roles:
                        await membro.remove_roles(role_obj, reason="Atualização de tags pelo bot")
                        changes.append(f"- {name}")

    if role:
        for name in ROLES:
            role_obj = discord.utils.get(interaction.guild.roles, name=name)
            if role_obj:
                if name == role:
                    if role_obj not in membro.roles:
                        await membro.add_roles(role_obj, reason="Atualização de tags pelo bot")
                        changes.append(f"+ {name}")
                else:
                    if role_obj in membro.roles:
                        await membro.remove_roles(role_obj, reason="Atualização de tags pelo bot")
                        changes.append(f"- {name}")

    if conteudo:
        for name in CONTENT:
            role_obj = discord.utils.get(interaction.guild.roles, name=name)
            if role_obj:
                if name == conteudo:
                    if role_obj not in membro.roles:
                        await membro.add_roles(role_obj, reason="Atualização de tags pelo bot")
                        changes.append(f"+ {name}")
                else:
                    if role_obj in membro.roles:
                        await membro.remove_roles(role_obj, reason="Atualização de tags pelo bot")
                        changes.append(f"- {name}")

    if not changes:
        changes.append("Nenhuma alteração necessária.")

    await interaction.response.send_message(
        f"✅ Tags atualizadas para {membro.mention}:\n" + "\n".join(changes),
        ephemeral=True,
    )


# ---------------------------------------------------------------------------
# READY / SYNC & RESTORE PERSISTENCE
# ---------------------------------------------------------------------------

@bot.event
async def on_ready():
    log.info("Bot conectado como %s", bot.user)

    # Reload saved LFM data and re-bind persistent UI elements
    await load_lfm_data()

    if GUILD_ID:
        guild = discord.Object(id=int(GUILD_ID))
        bot.tree.copy_global_to(guild=guild)
        synced = await bot.tree.sync(guild=guild)
        log.info("Comandos sincronizados no servidor: %d", len(synced))
    else:
        synced = await bot.tree.sync()
        log.info("Comandos globais sincronizados: %d", len(synced))


if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN não foi definido no arquivo .env")

bot.run(TOKEN)