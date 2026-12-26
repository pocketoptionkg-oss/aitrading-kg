# -*- coding: utf-8 -*-
"""Баскычтардын түсү жана Premium-значоктору (Bot API 9.4: style, icon_custom_emoji_id), 26.12.

Түс бардык ботторго ачык. Өз значок — боттун ЭЭСИНДЕ Telegram Premium болсо гана; Telegram четке какса, бот ошол эле
билдирүүнү значоксуз кайра жөнөтөт. Админ значокту ADMIN PANEL → «🎨 Значки» ичинен тандайт: kv icons = {"⭐": "<id>"}.
Өчүрүү: TG_BTN_STYLE=0.
"""
import os
import re

ON = os.environ.get("TG_BTN_STYLE", "1") != "0"
STYLES = (("success", re.compile(r"^(menu:join$|join:(uid|chk|inv)$|adm:ok:|jna:ok:|cra:ok:|https://t\.me/\+)")),
          ("danger", re.compile(r"^(adm:(stop|no):|jna:(no|free):|cra:no:|ico:off$)")),
          ("primary", re.compile(r"^(sig:fut$|menu:register$|sendid:|crs:inv$)")))
VS = "\ufe0f"                                             # «⭐» менен «⭐️» — бир эле белги


def lead(text):
    """Баскычтын башындагы эмодзи (бириккен эмодзи менен кошо) же бош сап."""
    m = re.match(r"^([^\w\s«(\[<]+)\s", text or "")
    return m.group(1).replace(VS, "") if m else ""


def plain(text):
    e = lead(text)
    return re.sub(r"^\S+\s+", "", text, count=1) if e else text


def paint(kb, icons, green=(), blue=()):
    """Клавиатуранын көчүрмөсүн кайтарат: (клавиатура, значок колдонулдубу)."""
    if not ON or not isinstance(kb, dict) or not ("inline_keyboard" in kb or "keyboard" in kb):
        return kb, False
    used = False
    out = dict(kb)
    for key in ("inline_keyboard", "keyboard"):
        rows = []
        for row in kb.get(key) or []:
            new = []
            for b in row:
                b = dict(b) if isinstance(b, dict) else {"text": b}
                t = b.get("text") or ""
                if "style" not in b:
                    if key == "keyboard":
                        st = "success" if t in green else "primary" if t in blue else None
                    else:
                        v = b.get("callback_data") or b.get("url") or ""
                        st = next((s for s, rx in STYLES if rx.search(v)), None)
                    if st:
                        b["style"] = st
                ic = (icons or {}).get(lead(t))
                if ic:
                    b.update(text=plain(t), icon_custom_emoji_id=str(ic))
                    used = True
                new.append(b)
            rows.append(new)
        if key in kb:
            out[key] = rows
    return out, used


def custom_emoji(m):
    """Билдирүүдөгү биринчи Premium-эмодзинин id'си."""
    for e in (m.get("entities") or []) + (m.get("caption_entities") or []):
        if e.get("type") == "custom_emoji" and re.fullmatch(r"\d{5,25}", str(e.get("custom_emoji_id") or "")):
            return str(e["custom_emoji_id"])
    return None
