"""Логи в #логи + автореакции в #эдиты и #идеи."""
import discord
from discord.ext import commands

import config
from storage import embed, get_channel


class Logs(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def log(self, guild: discord.Guild, e: discord.Embed) -> None:
        if ch := get_channel(guild, "logs"):
            await ch.send(embed=e, allowed_mentions=discord.AllowedMentions.none())

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        guild = message.guild
        edits, ideas = get_channel(guild, "edits"), get_channel(guild, "ideas")
        if edits and message.channel.id == edits.id:
            await message.add_reaction("🖤")
            await message.add_reaction("🩸")
            await message.create_thread(name=f"💬 {message.author.display_name} · отзывы", auto_archive_duration=4320)
        elif ideas and message.channel.id == ideas.id:
            await message.add_reaction("👍")
            await message.add_reaction("👎")
            await message.create_thread(name=f"💡 {message.content[:40] or 'идея'}", auto_archive_duration=4320)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        e = embed("📥 Зашёл", f"{member.mention} · `{member}`\nАккаунт создан "
                  f"{discord.utils.format_dt(member.created_at, 'R')}", config.COLOR_OK)
        e.set_thumbnail(url=member.display_avatar.url)
        await self.log(member.guild, e)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        await self.log(member.guild, embed("📤 Вышел", f"{member.mention} · `{member}`", config.COLOR_WARN))

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        await self.log(message.guild, embed(
            "🗑 Сообщение удалено",
            f"{message.author.mention} в {message.channel.mention}\n>>> {message.content[:1500] or '*вложение*'}",
            config.COLOR_WARN))

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if before.author.bot or not before.guild or before.content == after.content:
            return
        e = embed("✏ Сообщение изменено", f"{before.author.mention} в {before.channel.mention} · [перейти]({after.jump_url})")
        e.add_field(name="Было", value=before.content[:1000] or "—", inline=False)
        e.add_field(name="Стало", value=after.content[:1000] or "—", inline=False)
        await self.log(before.guild, e)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Logs(bot))
