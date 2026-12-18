"""«➕ Создать войс»: зашёл — получил личный голосовой, вышли все — он удалился."""
import discord
from discord.ext import commands

from storage import get_channel, store


class Voice(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before, after) -> None:
        guild = member.guild
        hub = get_channel(guild, "create_voice")
        temp = store.data["temp_voice"]

        if hub and after.channel and after.channel.id == hub.id:
            ow = dict(hub.category.overwrites) if hub.category else {}
            ow[member] = discord.PermissionOverwrite(manage_channels=True, move_members=True,
                                                     mute_members=True, connect=True, view_channel=True)
            channel = await guild.create_voice_channel(
                f"🎧 {member.display_name}", category=hub.category, overwrites=ow,
                reason="Личный войс")
            temp.append(channel.id)
            store.save()
            await member.move_to(channel)

        if before.channel and before.channel.id in temp and not before.channel.members:
            temp.remove(before.channel.id)
            store.save()
            try:
                await before.channel.delete(reason="Личный войс опустел")
            except discord.NotFound:
                pass

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        # Подчистить пустые личные войсы, оставшиеся после перезапуска
        temp = store.data["temp_voice"]
        for cid in list(temp):
            ch = self.bot.get_channel(cid)
            if ch is None or not ch.members:
                temp.remove(cid)
                if ch:
                    await ch.delete(reason="Личный войс опустел")
        store.save()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Voice(bot))
