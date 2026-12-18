"""Верификация, выбор ролей, приветствия и полезные команды."""
import discord
from discord import app_commands
from discord.ext import commands

import config
from storage import embed, get_channel, get_role


class VerifyView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Принимаю правила", emoji="💜", style=discord.ButtonStyle.primary,
                       custom_id="himora:verify")
    async def verify(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        role = get_role(interaction.guild, "member")
        if role is None:
            return await interaction.response.send_message("Роль участника не найдена — попроси админа сделать /setup.", ephemeral=True)
        if role in interaction.user.roles:
            return await interaction.response.send_message("Ты уже участник ✦", ephemeral=True)
        await interaction.user.add_roles(role, reason="Принял правила")
        chat = get_channel(interaction.guild, "chat")
        await interaction.response.send_message(
            f"Добро пожаловать 💜 Сервер открыт" + (f" — залетай в {chat.mention}" if chat else ""), ephemeral=True)


class RolesSelect(discord.ui.Select):
    def __init__(self) -> None:
        options = [discord.SelectOption(label=name.split(" ", 1)[-1], value=key, emoji=emoji, description=desc)
                   for key, (name, emoji, desc) in config.SELF_ROLES.items()]
        super().__init__(custom_id="himora:roles", placeholder="✦ Выбери роли…",
                         min_values=0, max_values=len(options), options=options)

    async def callback(self, interaction: discord.Interaction) -> None:
        guild, member = interaction.guild, interaction.user
        wanted = set(self.values)
        add, remove = [], []
        for key, (name, _e, _d) in config.SELF_ROLES.items():
            role = discord.utils.get(guild.roles, name=name)
            if role is None:
                continue
            if key in wanted and role not in member.roles:
                add.append(role)
            elif key not in wanted and role in member.roles:
                remove.append(role)
        if add:
            await member.add_roles(*add, reason="Сам выбрал роли")
        if remove:
            await member.remove_roles(*remove, reason="Сам выбрал роли")
        parts = []
        if add:
            parts.append("➕ " + ", ".join(r.mention for r in add))
        if remove:
            parts.append("➖ " + ", ".join(r.mention for r in remove))
        await interaction.response.send_message("\n".join(parts) or "Без изменений", ephemeral=True)


class RolesView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(RolesSelect())


class EmbedModal(discord.ui.Modal, title="✦ Красивое сообщение"):
    head = discord.ui.TextInput(label="Заголовок", max_length=256, required=False)
    body = discord.ui.TextInput(label="Текст", style=discord.TextStyle.paragraph, max_length=4000)
    image = discord.ui.TextInput(label="Ссылка на картинку (необязательно)", required=False)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        e = embed(self.head.value or None, self.body.value)
        if self.image.value:
            e.set_image(url=self.image.value)
        await interaction.channel.send(embed=e)
        await interaction.response.send_message("Отправил ✦", ephemeral=True)


class Community(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        guild = member.guild
        if member.bot:
            if role := get_role(guild, "bots"):
                await member.add_roles(role)
            return
        if not config.VERIFICATION and (role := get_role(guild, "member")):
            await member.add_roles(role)

        channel = get_channel(guild, "welcome")
        if channel is None:
            return
        rules = get_channel(guild, "rules")
        e = embed(description=(
            f"### ✦ {member.mention}, добро пожаловать в {config.SERVER_NAME}\n"
            f"Ты у нас **#{guild.member_count}** 💜\n"
            + (f"Начни с {rules.mention} — там кнопка, которая откроет сервер." if rules else "")))
        e.set_thumbnail(url=member.display_avatar.url)
        await channel.send(content=member.mention, embed=e,
                           allowed_mentions=discord.AllowedMentions(users=True))

    # ── команды ──
    @app_commands.command(description="Информация о сервере")
    @app_commands.guild_only()
    async def serverinfo(self, interaction: discord.Interaction) -> None:
        g = interaction.guild
        humans = sum(not m.bot for m in g.members)
        e = embed(f"✦ {g.name}")
        if g.icon:
            e.set_thumbnail(url=g.icon.url)
        e.add_field(name="Участники", value=f"{humans} 👤 · {g.member_count - humans} 🤖")
        e.add_field(name="Каналы", value=f"{len(g.text_channels)} 💬 · {len(g.voice_channels)} 🔊")
        e.add_field(name="Бусты", value=f"{g.premium_subscription_count} · ур. {g.premium_tier}")
        e.add_field(name="Создан", value=discord.utils.format_dt(g.created_at, "D"))
        e.add_field(name="Владелец", value=g.owner.mention if g.owner else "—")
        await interaction.response.send_message(embed=e)

    @app_commands.command(description="Показать аватарку")
    async def avatar(self, interaction: discord.Interaction, user: discord.Member | None = None) -> None:
        user = user or interaction.user
        e = embed(f"✦ {user.display_name}")
        e.set_image(url=user.display_avatar.with_size(1024).url)
        await interaction.response.send_message(embed=e)

    @app_commands.command(description="Отправить красивое сообщение в стиле сервера")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.guild_only()
    async def embed(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(EmbedModal())

    @app_commands.command(description="Удалить последние сообщения в канале")
    @app_commands.describe(amount="Сколько сообщений (1–100)")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.guild_only()
    async def clear(self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 100]) -> None:
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=amount)
        await interaction.followup.send(f"🧹 Удалено: {len(deleted)}", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    bot.add_view(VerifyView())
    bot.add_view(RolesView())
    await bot.add_cog(Community(bot))
