"""Настройка сервера через Discord REST API без запуска бота.

То же, что /setup, но одним скриптом:
  python remote_setup.py plan                 — показать, что изменится
  python remote_setup.py apply [--icon]       — роли, каналы, панели (--icon: иконка Himo)
  python remote_setup.py friend <ник>         — выдать роль правой руки
  python remote_setup.py cleanup              — список старых каналов
  python remote_setup.py cleanup --yes        — удалить их

Токен берётся из DISCORD_TOKEN, сервер — из GUILD_ID (или единственный сервер бота / «Himora»).
"""
import asyncio
import base64
import json
import os
import sys
import time
from pathlib import Path

import discord
import requests
from dotenv import load_dotenv

import config
from storage import store

load_dotenv()
API = "https://discord.com/api/v10"
S = requests.Session()
S.headers["Authorization"] = f"Bot {os.getenv('DISCORD_TOKEN', 'placeholder')}"
ICON = Path(__file__).resolve().parent.parent / "icons" / "icon.png"

TEXT, VOICE, CATEGORY = 0, 2, 4


def api(method: str, path: str, **kw):
    for _ in range(6):
        r = S.request(method, API + path, timeout=30, **kw)
        if r.status_code == 429:
            time.sleep(float(r.json().get("retry_after", 1)) + 0.2)
            continue
        if r.status_code >= 400:
            raise SystemExit(f"{method} {path} → {r.status_code}: {r.text[:400]}")
        return r.json() if r.content else None
    raise SystemExit(f"{method} {path}: слишком много повторов (rate limit)")


def find_guild() -> dict:
    gid = os.getenv("GUILD_ID")
    if gid and gid.strip("0"):
        return api("GET", f"/guilds/{gid}")
    guilds = api("GET", "/users/@me/guilds")
    pick = [g for g in guilds if "himora" in g["name"].lower()] or guilds
    if len(pick) != 1:
        raise SystemExit("Не понял, какой сервер: " + ", ".join(g["name"] for g in guilds))
    return api("GET", f"/guilds/{pick[0]['id']}")


def ow(target_id, kind: int, **perms) -> dict:
    allow, deny = discord.PermissionOverwrite(**perms).pair()
    return {"id": str(target_id), "type": kind, "allow": str(allow.value), "deny": str(deny.value)}


class Remote:
    def __init__(self, dry: bool) -> None:
        self.dry = dry
        self.log: list[str] = []
        self.guild = find_guild()
        self.gid = self.guild["id"]
        self.me = api("GET", "/users/@me")
        self.refresh()

    def refresh(self) -> None:
        self.roles = api("GET", f"/guilds/{self.gid}/roles")
        self.channels = api("GET", f"/guilds/{self.gid}/channels")

    def role(self, name):
        return next((r for r in self.roles if r["name"] == name), None)

    def role_id(self, key):
        r = self.role(config.ROLES[key]["name"])
        return r["id"] if r else None

    # ── роли ──
    def ensure_role(self, name, color=0, hoist=False, perms=0, mentionable=False):
        body = {"name": name, "color": color, "hoist": hoist, "mentionable": mentionable,
                "permissions": str(perms)}
        r = self.role(name)
        if r:
            return r
        self.log.append(f"+ роль {name}")
        if self.dry:
            return {"id": f"new:{name}", "name": name}
        r = api("POST", f"/guilds/{self.gid}/roles", json=body)
        self.roles.append(r)
        return r

    def setup_roles(self) -> None:
        from cogs.setup import ROLE_PERMS
        ordered = []
        for key in ("owner", "admin", "mod", "editor"):
            c = config.ROLES[key]
            ordered.append(self.ensure_role(c["name"], c["color"], c["hoist"], ROLE_PERMS[c["perms"]].value))
        for lvl in sorted(config.LEVEL_ROLES, reverse=True):
            name, color = config.LEVEL_ROLES[lvl]
            ordered.append(self.ensure_role(name, color, hoist=lvl >= 35))
        for name, _e, _d in config.SELF_ROLES.values():
            ordered.append(self.ensure_role(name, mentionable=name.startswith(("🔔", "🕯"))))
        for key in ("bots", "member"):
            c = config.ROLES[key]
            ordered.append(self.ensure_role(c["name"], c["color"], c["hoist"], ROLE_PERMS[c["perms"]].value))
        if self.dry:
            return
        member = api("GET", f"/guilds/{self.gid}/members/{self.me['id']}")
        top = max((r["position"] for r in self.roles if r["id"] in member["roles"]), default=1)
        payload = [{"id": r["id"], "position": max(1, top - 1 - i)} for i, r in enumerate(ordered)]
        try:
            api("PATCH", f"/guilds/{self.gid}/roles", json=payload)
        except SystemExit as e:
            self.log.append(f"⚠ роли не упорядочены (подними роль бота наверх): {e}")

    # ── каналы ──
    def overwrites(self, access: str, readonly: bool = False) -> list[dict]:
        everyone = self.gid
        member, mod, admin, owner = (self.role_id(k) for k in ("member", "mod", "admin", "owner"))
        staff = dict(view_channel=True, send_messages=True, connect=True, speak=True)
        out = {"bot": ow(self.me["id"], 1, manage_channels=True, manage_messages=True, **staff)}
        e_perm: dict = {}
        if access == "staff" or (access == "members" and config.VERIFICATION):
            e_perm["view_channel"] = False
        else:
            e_perm["view_channel"] = True
        if readonly:
            e_perm.update(send_messages=False, create_public_threads=False, create_private_threads=False)
        out["everyone"] = ow(everyone, 0, **e_perm)
        if access == "members" and config.VERIFICATION and member:
            m_perm = dict(view_channel=True, connect=True)
            if readonly:
                m_perm["send_messages"] = False
            out["member"] = ow(member, 0, **m_perm)
        for rid in (mod, admin, owner):
            if rid and not rid.startswith("new:"):
                out[rid] = ow(rid, 0, **staff)
        return [v for v in out.values() if not v["id"].startswith("new:")]

    def chan_by(self, *, cid=None, name=None, kind=None):
        for c in self.channels:
            if (cid and c["id"] == str(cid)) or (name and c["name"] == name and (kind is None or c["type"] == kind)):
                return c
        return None

    def setup_channels(self) -> None:
        cat_pos = 0
        for cat_spec in config.LAYOUT:
            body = {"name": cat_spec["name"], "type": CATEGORY,
                    "permission_overwrites": self.overwrites(cat_spec["access"]), "position": cat_pos}
            cat_pos += 1
            cat = self.chan_by(name=cat_spec["name"], kind=CATEGORY)
            if cat is None:
                self.log.append(f"+ категория {cat_spec['name']}")
                cat = {"id": "new"} if self.dry else api("POST", f"/guilds/{self.gid}/channels", json=body)
            elif not self.dry:
                api("PATCH", f"/channels/{cat['id']}", json=body)

            for pos, spec in enumerate(cat_spec["channels"]):
                voice = spec.get("type") == "voice"
                body = {"name": spec["name"], "type": VOICE if voice else TEXT, "position": pos,
                        "permission_overwrites": self.overwrites(cat_spec["access"], spec.get("readonly", False))}
                if cat["id"] != "new":
                    body["parent_id"] = cat["id"]
                if not voice:
                    body.update(topic=spec.get("topic"), rate_limit_per_user=spec.get("slowmode", 0))
                ch = self.chan_by(cid=store.data["channels"].get(spec["key"])) or \
                    self.chan_by(name=spec["name"].lower() if not voice else spec["name"])
                if ch is None:
                    self.log.append(f"+ канал {spec['name']}")
                    if self.dry:
                        continue
                    ch = api("POST", f"/guilds/{self.gid}/channels", json=body)
                elif not self.dry:
                    body.pop("type")
                    ch = api("PATCH", f"/channels/{ch['id']}", json=body)
                store.data["channels"][spec["key"]] = int(ch["id"])
        if not self.dry:
            store.save()
            # новая структура — наверх, старое уезжает вниз
            ours = [c for c in config.LAYOUT]
            self.refresh()
            payload = [{"id": c["id"], "position": i} for i, spec in enumerate(ours)
                       if (c := self.chan_by(name=spec["name"], kind=CATEGORY))]
            api("PATCH", f"/guilds/{self.gid}/channels", json=payload)

    # ── люди ──
    def members(self) -> list[dict]:
        out, after = [], "0"
        while True:
            page = api("GET", f"/guilds/{self.gid}/members", params={"limit": 1000, "after": after})
            out += page
            if len(page) < 1000:
                return out
            after = page[-1]["user"]["id"]

    def give(self, uid, rid, reason) -> None:
        api("PUT", f"/guilds/{self.gid}/members/{uid}/roles/{rid}", headers={"X-Audit-Log-Reason": reason})

    def setup_members(self) -> None:
        if self.dry:
            self.log.append(f"~ роль {config.ROLES['member']['name']} всем, {config.ROLES['owner']['name']} владельцу")
            return
        member, bots, owner = self.role_id("member"), self.role_id("bots"), self.role_id("owner")
        n = 0
        for m in self.members():
            rid = bots if m["user"].get("bot") else member
            if rid and rid not in m["roles"]:
                self.give(m["user"]["id"], rid, "Himora setup"); n += 1
            if m["user"]["id"] == self.guild["owner_id"] and owner and owner not in m["roles"]:
                self.give(m["user"]["id"], owner, "владелец сервера")
                self.log.append(f"{config.ROLES['owner']['name']} → владельцу")
        if n:
            self.log.append(f"роли выданы {n} участникам")

    # ── панели ──
    def setup_panels(self) -> None:
        from cogs.setup import build_panels
        cid = store.data["channels"]
        ch = lambda k: f"<#{cid[k]}>" if k in cid else f"#{k}"
        icon = (f"https://cdn.discordapp.com/icons/{self.gid}/{self.guild['icon']}.png"
                if self.guild.get("icon") else None)

        async def build():
            return [(k, [e.to_dict() for e in embeds], view.to_components() if view else [])
                    for k, embeds, view in build_panels(ch, icon)]
        for key, embeds, components in asyncio.run(build()):
            if key not in cid:
                continue
            body = {"embeds": embeds, "components": components}
            mid = store.data["panels"].get(key)
            if self.dry:
                self.log.append(f"~ панель в {key}")
                continue
            try:
                if not mid:
                    raise SystemExit
                api("PATCH", f"/channels/{cid[key]}/messages/{mid}", json=body)
            except SystemExit:
                msg = api("POST", f"/channels/{cid[key]}/messages", json=body)
                store.data["panels"][key] = int(msg["id"])
        store.save()

    def set_icon(self) -> None:
        data = "data:image/png;base64," + base64.b64encode(ICON.read_bytes()).decode()
        if not self.dry:
            api("PATCH", f"/guilds/{self.gid}", json={"icon": data})
        self.log.append("иконка сервера → Himo")

    # ── прочее ──
    def friend(self, query: str) -> None:
        found = api("GET", f"/guilds/{self.gid}/members/search", params={"query": query, "limit": 5})
        if len(found) != 1:
            names = ", ".join(f"{m['user']['username']} ({m.get('nick') or m['user'].get('global_name')})" for m in found)
            raise SystemExit(f"Нашёл {len(found)}: {names or 'никого'} — уточни ник")
        u = found[0]["user"]
        self.give(u["id"], self.role_id("admin"), "правая рука")
        self.log.append(f"{config.ROLES['admin']['name']} → {u['username']}")

    def cleanup(self, really: bool) -> None:
        keep = {str(v) for v in store.data["channels"].values()} | {str(v) for v in store.data["temp_voice"]}
        if not keep:
            raise SystemExit("Сначала apply.")
        cats = {c["name"] for c in config.LAYOUT}
        protected = {self.guild.get(k) for k in ("rules_channel_id", "public_updates_channel_id", "safety_alerts_channel_id")}
        doomed = [c for c in self.channels if c["type"] != CATEGORY and c["id"] not in keep
                  and not c["name"].startswith("🎫┃") and c["id"] not in protected]
        doomed_ids = {c["id"] for c in doomed}
        for c in self.channels:
            if c["type"] == CATEGORY and c["name"] not in cats and all(
                    x["id"] in doomed_ids for x in self.channels if x.get("parent_id") == c["id"]):
                doomed.append(c)
        for c in sorted(doomed, key=lambda c: c["type"] == CATEGORY):
            self.log.append(f"{'удалил' if really else 'удалю'} {'📁' if c['type'] == CATEGORY else '#'} {c['name']}")
            if really:
                api("DELETE", f"/channels/{c['id']}", headers={"X-Audit-Log-Reason": "Himora cleanup"})
        if not doomed:
            self.log.append("лишнего нет")


def main() -> None:
    args = sys.argv[1:] or ["plan"]
    cmd = args[0]
    r = Remote(dry=cmd == "plan")
    print(f"сервер: {r.guild['name']} ({r.gid})")
    if cmd in ("plan", "apply"):
        r.setup_roles(); r.refresh()
        r.setup_channels(); r.refresh()
        r.setup_members()
        if "--icon" in args:
            r.set_icon()
        r.setup_panels()
    elif cmd == "friend":
        r.friend(" ".join(args[1:]))
    elif cmd == "cleanup":
        r.cleanup("--yes" in args)
    elif cmd == "show":
        for c in sorted(r.channels, key=lambda c: (c.get("parent_id") or c["id"], c["type"] != CATEGORY, c["position"])):
            print(("📁 " if c["type"] == CATEGORY else "   ") + c["name"])
        print("роли:", ", ".join(x["name"] for x in sorted(r.roles, key=lambda x: -x["position"])))
    print("\n".join(r.log) or "без изменений")


if __name__ == "__main__":
    main()
