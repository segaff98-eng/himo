"""/setup — собирает сервер по config.py: роли, категории, каналы, панели.

/setup ничего не удаляет. Старые каналы убирает отдельная /cleanup (с подтверждением).
"""
import asyncio
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

import config
from storage import embed, get_channel, get_role, store
from cogs.community import RolesView, VerifyView
from cogs.tickets import TicketPanelView

ICON = Path(__file__).resolve().parents[2] / "icons" / "icon.png"

MOD_PERMS = discord.Permissions(
    kick_members=True, ban_members=True, manage_messages=True, moderate_members=True,
    manage_nicknames=True, move_members=True, mute_members=True, deafen_members=True,
    view_audit_log=True, manage_threads=True,
)
ROLE_PERMS = {
    "admin": discord.Permissions(administrator=True),
    "mod": MOD_PERMS,
    "none": discord.Permissions.none(),
}

ALLOW = dict(view_channel=True, send_messages=True, connect=True, speak=True)


def build_overwrites(guild: discord.Guild, access: str, readonly: bool = False):
    everyone = guild.default_role
    member, mod, admin = (get_role(guild, k) for k in ("member", "mod", "admin"))
    ow: dict = {guild.me: discord.PermissionOverwrite(manage_channels=True, manage_messages=True, **ALLOW)}

    if access == "staff":
        ow[everyone] = discord.PermissionOverwrite(view_channel=False)
    elif access == "members" and config.VERIFICATION:
        ow[everyone] = discord.PermissionOverwrite(view_channel=False)
        if member:
            ow[member] = discord.PermissionOverwrite(view_channel=True, connect=True)
    else:
        ow[everyone] = discord.PermissionOverwrite(view_channel=True)

    for staff in (mod, admin, get_role(guild, "owner")):
        if staff:
            ow[staff] = discord.PermissionOverwrite(**ALLOW)

    if readonly:
        ow[everyone].update(send_messages=False, create_public_threads=False, create_private_threads=False)
        if member and member in ow:
            ow[member].update(send_messages=False)
    return ow


def build_panels(ch, icon_url=None) -> list:
    """Панели сервера: [(ключ канала, embeds, view)]. ch(key) → упоминание канала."""
    panels = []

    hello = embed(config.WELCOME_TITLE, config.WELCOME_TEXT)
    hello.add_field(name="i. правила", value=f"прочитай {ch('rules')} и нажми кнопку", inline=True)
    hello.add_field(name="ii. роли", value=f"выбери себя в {ch('roles')}", inline=True)
    hello.add_field(name="iii. говори", value=f"дальше — {ch('chat')}", inline=True)
    hello.add_field(name="🕸 где что", inline=False, value=(
        f"{ch('edits')} — твои эдиты из himo\n"
        f"{ch('music')} — что играет в наушниках\n"
        f"{ch('ideas')} — идеи треков и фич, с голосованием\n"
        f"{ch('tickets')} — если что-то не так\n"
        f"**🕸 создать комнату** — свой голосовой, исчезает, когда все уйдут\n"
        f"{ch('commands')} — `/rank` `/daily` `/ship` `/шар` `/опрос`"))
    if icon_url:
        hello.set_thumbnail(url=icon_url)
    panels.append(("welcome", [hello], None))

    rules = embed("⛓ правила", color=config.COLOR_DARK)
    for i, (title, text) in enumerate(config.RULES, 1):
        rules.add_field(name=f"{i}. {title}", value=text, inline=False)
    rules.add_field(name="\u200b", value="нарушение → предупреждение → тайм-аут → бан.\n"
                    "незнание правил не освобождает.", inline=False)
    if config.VERIFICATION:
        rules.description = "прочитал — нажми кнопку внизу. остальное откроется."
    panels.append(("rules", [rules], VerifyView() if config.VERIFICATION else None))

    roles = embed("🥀 кто ты",
                  "\n".join(f"{e} **{n.split(' ', 1)[-1]}** — {d}" for n, e, d in config.SELF_ROLES.values())
                  + "\n\nменять можно сколько угодно. пустой выбор снимает всё.")
    lvl = embed("🩸 уровни",
                "\n".join(f"`lv.{l:>2}` → **{n}**" for l, (n, _) in sorted(config.LEVEL_ROLES.items()))
                + "\n\nопыт капает за сообщения. свой — `/rank`, топ — `/top`.",
                color=config.COLOR_DARK)
    panels.append(("roles", [roles, lvl], RolesView()))

    tickets = embed("⛓ тикеты",
                    "жалоба, вопрос к админам или сотрудничество.\n"
                    "нажми кнопку — откроется закрытый канал. видят только ты и надзор.")
    panels.append(("tickets", [tickets], TicketPanelView()))
    return panels


class Setup(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # ── роли ──
    async def ensure_role(self, guild, name, color=0, hoist=False, perms=None, mentionable=False):
        role = discord.utils.get(guild.roles, name=name)
        if role:
            return role, False
        role = await guild.create_role(
            name=name, colour=discord.Colour(color), hoist=hoist, mentionable=mentionable,
            permissions=perms or discord.Permissions.none(), reason="Himora /setup")
        return role, True

    async def setup_roles(self, guild: discord.Guild, log: list[str]) -> None:
        ordered = []
        for key in ("owner", "admin", "mod", "editor"):
            r = config.ROLES[key]
            role, new = await self.ensure_role(guild, r["name"], r["color"], r["hoist"], ROLE_PERMS[r["perms"]])
            ordered.append(role); log += [f"роль {role.name}"] if new else []
        for lvl in sorted(config.LEVEL_ROLES, reverse=True):
            name, color = config.LEVEL_ROLES[lvl]
            role, new = await self.ensure_role(guild, name, color, hoist=lvl >= 35)
            ordered.append(role); log += [f"роль {name}"] if new else []
        for name, _emoji, _desc in config.SELF_ROLES.values():
            role, new = await self.ensure_role(guild, name, mentionable=name.startswith(("🔔", "🕯")))
            ordered.append(role); log += [f"роль {name}"] if new else []
        for key in ("bots", "member"):
            r = config.ROLES[key]
            role, new = await self.ensure_role(guild, r["name"], r["color"], r["hoist"], ROLE_PERMS[r["perms"]])
            ordered.append(role); log += [f"роль {role.name}"] if new else []

        # Выстраиваем по порядку под ролью бота
        top = guild.me.top_role.position
        positions = {role: max(1, top - 1 - i) for i, role in enumerate(ordered) if role < guild.me.top_role}
        try:
            await guild.edit_role_positions(positions, reason="Himora /setup")
        except discord.HTTPException:
            log.append("⚠ не удалось упорядочить роли — подними роль бота выше")

    # ── каналы ──
    async def setup_channels(self, guild: discord.Guild, log: list[str]) -> None:
        for cat_spec in config.LAYOUT:
            cat_ow = build_overwrites(guild, cat_spec["access"])
            category = discord.utils.get(guild.categories, name=cat_spec["name"])
            if category is None:
                category = await guild.create_category(cat_spec["name"], overwrites=cat_ow, reason="Himora /setup")
                log.append(f"категория {category.name}")
            else:
                await category.edit(overwrites=cat_ow)

            for spec in cat_spec["channels"]:
                ow = build_overwrites(guild, cat_spec["access"], spec.get("readonly", False))
                ch = get_channel(guild, spec["key"])
                voice = spec.get("type") == "voice"
                if ch is None:
                    if voice:
                        ch = await category.create_voice_channel(spec["name"], overwrites=ow)
                    else:
                        ch = await category.create_text_channel(
                            spec["name"], overwrites=ow, topic=spec.get("topic"),
                            slowmode_delay=spec.get("slowmode", 0))
                    log.append(f"канал {ch.name}")
                else:
                    kwargs = dict(overwrites=ow, category=category)
                    if not voice:
                        kwargs.update(topic=spec.get("topic"), slowmode_delay=spec.get("slowmode", 0))
                    await ch.edit(**kwargs)
                store.data["channels"][spec["key"]] = ch.id
        store.save()

    # ── панели ──
    async def post_panel(self, guild, key, embeds, view=None):
        channel = get_channel(guild, key)
        if channel is None:
            return
        mid = store.data["panels"].get(key)
        if mid:
            try:
                msg = await channel.fetch_message(mid)
                await msg.edit(embeds=embeds, view=view)
                return
            except discord.NotFound:
                pass
        msg = await channel.send(embeds=embeds, view=view)
        store.data["panels"][key] = msg.id
        store.save()

    async def setup_panels(self, guild: discord.Guild) -> None:
        ch = lambda k: (c.mention if (c := get_channel(guild, k)) else f"#{k}")
        for key, embeds, view in build_panels(ch, guild.icon.url if guild.icon else None):
            await self.post_panel(guild, key, embeds, view)

    @app_commands.command(name="setup", description="Собрать/обновить оформление сервера по шаблону Himora")
    @app_commands.describe(himo_icon="Поставить иконку Himo аватаркой сервера")
    @app_commands.default_permissions(administrator=True)
    @app_commands.guild_only()
    async def setup_cmd(self, interaction: discord.Interaction, himo_icon: bool = False) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        log: list[str] = []
        try:
            await self.setup_roles(guild, log)
            await self.setup_channels(guild, log)

            # Существующие люди не должны потерять доступ после включения верификации
            member_role, bots_role = get_role(guild, "member"), get_role(guild, "bots")
            given = 0
            for m in guild.members:
                target = bots_role if m.bot else member_role
                if target and target not in m.roles and target < guild.me.top_role:
                    await m.add_roles(target, reason="Himora /setup")
                    given += 1
                    await asyncio.sleep(0.3)
            if given:
                log.append(f"выдал роли {given} участникам")
            owner_role = get_role(guild, "owner")
            if owner_role and guild.owner and owner_role not in guild.owner.roles and owner_role < guild.me.top_role:
                await guild.owner.add_roles(owner_role, reason="владелец сервера")
                log.append(f"{owner_role.name} → {guild.owner.display_name}")

            edits = {}
            if himo_icon and ICON.exists():
                edits["icon"] = ICON.read_bytes()
            if afk := get_channel(guild, "afk"):
                edits.update(afk_channel=afk, afk_timeout=900)
            if edits:
                await guild.edit(**edits, reason="Himora /setup")

            await self.setup_panels(guild)
        except discord.Forbidden:
            await interaction.followup.send(
                "❌ Не хватает прав. Дай боту **Администратора** и перетащи его роль на самый верх "
                "(Настройки сервера → Роли), потом повтори `/setup`.", ephemeral=True)
            return

        done = "\n".join(f"• {x}" for x in log[:40]) or "всё уже было на месте — обновил права и панели"
        await interaction.followup.send(embed=embed("🕸 готово", done, config.COLOR_OK), ephemeral=True)


    @app_commands.command(name="правая_рука", description="Выдать или снять роль правой руки (только владелец)")
    @app_commands.guild_only()
    async def right_hand(self, interaction: discord.Interaction, user: discord.Member) -> None:
        guild = interaction.guild
        if interaction.user.id != guild.owner_id:
            return await interaction.response.send_message("только владелец сервера.", ephemeral=True)
        role = get_role(guild, "admin")
        if role is None:
            return await interaction.response.send_message("сначала /setup", ephemeral=True)
        if role in user.roles:
            await user.remove_roles(role, reason="снял владелец")
            text = f"{role.mention} снята с {user.mention}"
        else:
            await user.add_roles(role, reason="выдал владелец")
            text = f"{user.mention} теперь {role.mention}"
        await interaction.response.send_message(embed=embed(description=text),
                                                allowed_mentions=discord.AllowedMentions.none())

    # ── очистка старого ──
    @app_commands.command(name="cleanup", description="Удалить старые каналы, которых нет в новой структуре")
    @app_commands.default_permissions(administrator=True)
    @app_commands.guild_only()
    async def cleanup(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        keep_ids = set(store.data["channels"].values()) | set(store.data["temp_voice"])
        if not keep_ids:
            return await interaction.response.send_message(
                "Сначала запусти `/setup` — иначе удалять нечего сравнивать.", ephemeral=True)
        layout_cats = {c["name"] for c in config.LAYOUT}
        protected = {guild.rules_channel, guild.public_updates_channel, guild.safety_alerts_channel}

        doomed = []
        for ch in guild.channels:
            if isinstance(ch, discord.CategoryChannel):
                if ch.name in layout_cats:
                    continue
            elif ch.id in keep_ids or ch.name.startswith("🎫┃") or ch in protected:
                continue
            doomed.append(ch)
        # категории удаляем только если в них не осталось нужных каналов
        doomed = [c for c in doomed if not isinstance(c, discord.CategoryChannel)
                  or all(sub in doomed for sub in c.channels)]
        if not doomed:
            return await interaction.response.send_message("Лишнего нет 🕷", ephemeral=True)

        listing = "\n".join(f"• {'📁' if isinstance(c, discord.CategoryChannel) else '#'} {c.name}" for c in doomed)
        view = ConfirmView(interaction.user)
        await interaction.response.send_message(
            embed=embed(f"🗑 Удалить {len(doomed)} шт.?",
                        listing[:3800] + "\n\n**Это нельзя отменить.** Сообщения в этих каналах пропадут.",
                        config.COLOR_WARN),
            view=view, ephemeral=True)
        await view.wait()
        if not view.ok:
            return await interaction.edit_original_response(content="Отменено — ничего не удалено.", embed=None, view=None)

        failed = []
        for ch in sorted(doomed, key=lambda c: isinstance(c, discord.CategoryChannel)):
            try:
                await ch.delete(reason=f"Himora /cleanup — {interaction.user}")
            except discord.HTTPException:
                failed.append(ch.name)
        text = f"Удалено: {len(doomed) - len(failed)}"
        if failed:
            text += "\nНе смог удалить (системные каналы сообщества?): " + ", ".join(failed)
        try:
            await interaction.edit_original_response(content=None, embed=embed("🕸 чисто", text, config.COLOR_OK), view=None)
        except discord.HTTPException:
            pass  # канал, где вызвали команду, тоже удалён


class ConfirmView(discord.ui.View):
    def __init__(self, author: discord.abc.User) -> None:
        super().__init__(timeout=60)
        self.author, self.ok = author, False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author.id

    @discord.ui.button(label="Да, удалить", style=discord.ButtonStyle.danger, emoji="🗑")
    async def yes(self, interaction: discord.Interaction, _b: discord.ui.Button) -> None:
        self.ok = True
        await interaction.response.defer()
        self.stop()

    @discord.ui.button(label="Отмена", style=discord.ButtonStyle.secondary)
    async def no(self, interaction: discord.Interaction, _b: discord.ui.Button) -> None:
        await interaction.response.defer()
        self.stop()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Setup(bot))
