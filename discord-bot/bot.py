"""Himora — бот сервера. Запуск: python bot.py"""
import logging
import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("GUILD_ID") or 0)

EXTENSIONS = ["cogs.setup", "cogs.community", "cogs.levels",
              "cogs.tickets", "cogs.voice", "cogs.logs", "cogs.fun"]


class Himora(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.members = True          # приветствия, автороли
        intents.message_content = True  # логи изменённых сообщений
        super().__init__(command_prefix="!", intents=intents, help_command=None)

    async def setup_hook(self) -> None:
        for ext in EXTENSIONS:
            await self.load_extension(ext)
        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)   # команды появятся сразу
        else:
            await self.tree.sync()              # глобально — до часа ожидания

    async def on_ready(self) -> None:
        await self.change_presence(activity=discord.Activity(
            type=discord.ActivityType.listening, name="Himora 🕷 /rank"))
        logging.info("Вошёл как %s, серверов: %d", self.user, len(self.guilds))


if __name__ == "__main__":
    if not TOKEN or TOKEN.startswith("вставь"):
        raise SystemExit("Нет DISCORD_TOKEN: скопируй .env.example в .env и вставь токен бота.")
    Himora().run(TOKEN, log_handler=None)
