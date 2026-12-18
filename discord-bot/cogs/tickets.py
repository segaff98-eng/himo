"""Тикеты: кнопка → приватный канал с человеком и командой сервера."""
import asyncio

import discord
from discord.ext import commands

import config
from storage import embed, get_channel, get_role


class TicketControlView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Закрыть тикет", emoji="🔒", style=discord.ButtonStyle.danger,
                       custom_id="himora:ticket_close")
    async def close(self, interaction: discord.Interaction, _b: discord.ui.Button) -> None:
        await interaction.response.send_message("🔒 Тикет закроется через 5 секунд…")
        if logs := get_channel(interaction.guild, "logs"):
            await logs.send(embed=embed("🎫 Тикет закрыт",
                                        f"`{interaction.channel.name}` закрыл {interaction.user.mention}",
                                        config.COLOR_WARN))
        await asyncio.sleep(5)
        await interaction.channel.delete(reason=f"Тикет закрыл {interaction.user}")


class TicketPanelView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Открыть тикет", emoji="🎫", style=discord.ButtonStyle.primary,
                       custom_id="himora:ticket_open")
    async def open(self, interaction: discord.Interaction, _b: discord.ui.Button) -> None:
        guild, user = interaction.guild, interaction.user
        name = f"🎫・{user.name}"[:90].lower()
        if existing := discord.utils.get(guild.text_channels, name=name):
            return await interaction.response.send_message(f"У тебя уже открыт тикет: {existing.mention}", ephemeral=True)

        panel = get_channel(guild, "tickets")
        ow = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        for key in ("mod", "admin"):
            if role := get_role(guild, key):
                ow[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True)
        channel = await guild.create_text_channel(
            name, overwrites=ow, category=panel.category if panel else None,
            topic=f"Тикет {user} · {user.id}")
        mod = get_role(guild, "mod")
        await channel.send(
            content=f"{user.mention} {mod.mention if mod else ''}",
            embed=embed("🎫 Тикет открыт",
                        "Опиши, что случилось — команда скоро ответит.\nКогда всё решится, нажми кнопку ниже."),
            view=TicketControlView())
        await interaction.response.send_message(f"Готово: {channel.mention}", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    bot.add_view(TicketPanelView())
    bot.add_view(TicketControlView())
