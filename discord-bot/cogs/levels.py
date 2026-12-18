"""Уровни за активность, /rank, /top, /daily."""
import random
import time

import discord
from discord import app_commands
from discord.ext import commands

import config
from storage import embed, get_channel, store

DAILY_XP = 150
DAY = 20 * 3600  # можно забирать раз в 20 часов


def need(level: int) -> int:
    """Сколько опыта нужно, чтобы перейти с level на level+1."""
    return 5 * level ** 2 + 50 * level + 100


def level_of(xp: int) -> tuple[int, int, int]:
    lvl = 0
    while xp >= need(lvl):
        xp -= need(lvl)
        lvl += 1
    return lvl, xp, need(lvl)


def bar(cur: int, total: int, size: int = 14) -> str:
    filled = round(size * cur / total)
    return "▰" * filled + "▱" * (size - filled)


class Levels(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.last: dict[int, float] = {}

    def user(self, uid: int) -> dict:
        return store.data["xp"].setdefault(str(uid), {"xp": 0, "daily": 0})

    async def give(self, member: discord.Member, amount: int, channel=None) -> None:
        u = self.user(member.id)
        before = level_of(u["xp"])[0]
        u["xp"] += amount
        after = level_of(u["xp"])[0]
        store.save()
        if after <= before:
            return
        got = None
        for lvl, (name, _c) in sorted(config.LEVEL_ROLES.items()):
            if lvl <= after and (role := discord.utils.get(member.guild.roles, name=name)) and role not in member.roles:
                await member.add_roles(role, reason=f"Уровень {after}")
                got = role
        where = get_channel(member.guild, "commands") or channel
        if where:
            text = config.LEVEL_UP_TEXT.format(mention=member.mention, level=after)
            if got:
                text += f"\nновая роль: {got.mention}"
            await where.send(embed=embed(description=text),
                             allowed_mentions=discord.AllowedMentions(users=True, roles=False))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        now = time.monotonic()
        if now - self.last.get(message.author.id, 0) < config.XP_COOLDOWN:
            return
        self.last[message.author.id] = now
        await self.give(message.author, random.randint(config.XP_MIN, config.XP_MAX), message.channel)

    @app_commands.command(description="Твой уровень и прогресс")
    @app_commands.guild_only()
    async def rank(self, interaction: discord.Interaction, user: discord.Member | None = None) -> None:
        user = user or interaction.user
        xp = self.user(user.id)["xp"]
        lvl, cur, total = level_of(xp)
        ranking = sorted(store.data["xp"].items(), key=lambda kv: kv[1]["xp"], reverse=True)
        place = next((i for i, (uid, _) in enumerate(ranking, 1) if uid == str(user.id)), "—")
        e = embed(f"🕷 {user.display_name}",
                  f"**Уровень {lvl}** · место **#{place}**\n`{bar(cur, total)}` {cur}/{total} XP\n"
                  f"Всего опыта: {xp}")
        e.set_thumbnail(url=user.display_avatar.url)
        await interaction.response.send_message(embed=e)

    @app_commands.command(description="Топ-10 самых активных")
    @app_commands.guild_only()
    async def top(self, interaction: discord.Interaction) -> None:
        ranking = sorted(store.data["xp"].items(), key=lambda kv: kv[1]["xp"], reverse=True)[:10]
        medals = ["🥇", "🥈", "🥉"] + [f"`{i}.`" for i in range(4, 11)]
        lines = [f"{medals[i]} <@{uid}> — ур. {level_of(d['xp'])[0]} · {d['xp']} XP"
                 for i, (uid, d) in enumerate(ranking)]
        await interaction.response.send_message(
            embed=embed("🕸 топ himora", "\n".join(lines) or "пока пусто. тишина"),
            allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(description="Ежедневный бонус опыта")
    @app_commands.guild_only()
    async def daily(self, interaction: discord.Interaction) -> None:
        u = self.user(interaction.user.id)
        left = u["daily"] + DAY - time.time()
        if left > 0:
            h, m = int(left // 3600), int(left % 3600 // 60)
            return await interaction.response.send_message(f"⏳ рано. следующий через {h} ч {m} мин", ephemeral=True)
        u["daily"] = time.time()
        await interaction.response.send_message(embed=embed(description=f"🕯 {interaction.user.mention} забрал **+{DAILY_XP} xp**"))
        await self.give(interaction.user, DAILY_XP, interaction.channel)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Levels(bot))
