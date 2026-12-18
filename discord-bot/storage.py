"""Простое JSON-хранилище (id каналов, панелей, опыт участников)."""
import json
import os
from pathlib import Path

import discord

import config

DATA = Path(__file__).parent / "data" / "state.json"


class Store:
    def __init__(self) -> None:
        self.data: dict = {"channels": {}, "panels": {}, "xp": {}, "temp_voice": []}
        if DATA.exists():
            self.data.update(json.loads(DATA.read_text(encoding="utf-8")))

    def save(self) -> None:
        DATA.parent.mkdir(exist_ok=True)
        tmp = DATA.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, DATA)


store = Store()


def _channel_spec(key: str) -> dict | None:
    for cat in config.LAYOUT:
        for ch in cat["channels"]:
            if ch["key"] == key:
                return ch
    return None


def get_channel(guild: discord.Guild, key: str):
    """Канал по ключу из config.LAYOUT: сначала по сохранённому id, потом по имени."""
    cid = store.data["channels"].get(key)
    if cid and (ch := guild.get_channel(cid)):
        return ch
    spec = _channel_spec(key)
    if spec:
        return discord.utils.get(guild.channels, name=spec["name"])
    return None


def get_role(guild: discord.Guild, key: str) -> discord.Role | None:
    spec = config.ROLES.get(key)
    return discord.utils.get(guild.roles, name=spec["name"]) if spec else None


def embed(title: str | None = None, description: str | None = None,
          color: int = config.COLOR) -> discord.Embed:
    e = discord.Embed(title=title, description=description, color=color)
    e.set_footer(text=config.FOOTER)
    return e
