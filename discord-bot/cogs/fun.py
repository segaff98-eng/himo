"""Развлекательные команды в стиле Himo."""
import hashlib
import random

import discord
from discord import app_commands
from discord.ext import commands

import config
from storage import embed

ANSWERS = ["Однозначно да ✦", "Звёзды говорят да 🌙", "Скорее да", "Спроси позже…",
           "Даже не думай", "Нет 💀", "50 на 50", "Сто процентов", "Сомневаюсь", "Гиас говорит: да 👁"]


class Fun(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(description="Совместимость двух людей 💜")
    async def ship(self, interaction: discord.Interaction, first: discord.Member,
                   second: discord.Member | None = None) -> None:
        second = second or interaction.user
        ids = "".join(sorted([str(first.id), str(second.id)]))
        pct = int(hashlib.md5(ids.encode()).hexdigest(), 16) % 101  # всегда одинаково для пары
        bar = "💜" * (pct // 10) + "🖤" * (10 - pct // 10)
        verdict = ("Это судьба ✦" if pct > 85 else "Есть искра 🔥" if pct > 60 else
                   "Можно попробовать" if pct > 35 else "Лучше остаться друзьями 💀")
        name = first.display_name[: len(first.display_name) // 2] + second.display_name[len(second.display_name) // 2:]
        await interaction.response.send_message(embed=embed(
            f"💘 {first.display_name} × {second.display_name}",
            f"**{pct}%** · {verdict}\n{bar}\nИмя пары: **{name}**"))

    @app_commands.command(name="шар", description="Магический шар ответит на вопрос")
    async def ball(self, interaction: discord.Interaction, вопрос: str) -> None:
        await interaction.response.send_message(embed=embed(
            f"🔮 {вопрос[:200]}", f"**{random.choice(ANSWERS)}**", config.COLOR_DARK))

    @app_commands.command(name="монетка", description="Орёл или решка")
    async def coin(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(f"🪙 **{random.choice(['Орёл', 'Решка'])}**")

    @app_commands.command(name="ролл", description="Случайное число")
    async def roll(self, interaction: discord.Interaction, до: app_commands.Range[int, 2, 1_000_000] = 100) -> None:
        await interaction.response.send_message(f"🎲 {interaction.user.mention} выкинул **{random.randint(1, до)}** из {до}")

    @app_commands.command(name="опрос", description="Быстрый опрос с вариантами через ;")
    @app_commands.describe(вопрос="Вопрос", варианты="Например: Да;Нет;Не знаю (до 10)")
    async def poll(self, interaction: discord.Interaction, вопрос: str, варианты: str = "Да;Нет") -> None:
        opts = [o.strip() for o in варианты.split(";") if o.strip()][:10]
        nums = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
        e = embed(f"📊 {вопрос[:240]}", "\n".join(f"{nums[i]} {o}" for i, o in enumerate(opts)))
        e.set_author(name=interaction.user.display_name, icon_url=interaction.user.display_avatar.url)
        await interaction.response.send_message(embed=e)
        msg = await interaction.original_response()
        for i in range(len(opts)):
            await msg.add_reaction(nums[i])


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Fun(bot))
