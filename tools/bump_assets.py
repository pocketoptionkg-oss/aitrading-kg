"""Бир версия бардык ассеттерге (P0, 06.12.2026).

Ар бир чыгарылыштан мурун ишке киргизүү керек — колдонуучу эски жана жаңы JS'тин аралашмасын албасын:
  python tools/bump_assets.py            → версия = бүгүнкү күн + тамга (20261206a, кайра иштетсе 20261206b …)
  python tools/bump_assets.py 20261206c  → так версия

Эмне өзгөрөт:
  * site/*.html — бардык жергиликтүү assets/css/*.css жана assets/js/*.js шилтемелерине ?v=<версия>
    (версиясы жоктор да, эскилери да бирдей болот);
  * site/sw.js — кэштин аты VERSION = "aitrading-<версия>" (эски кэш активдешүүдө өчүрүлөт).
Динамикалык жүктөлгөн файлдар (chartbox, access, alerts …) версияны main.js'тин өз шилтемесинен алат (window.AT_V).
"""
import datetime
import glob
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
SW = os.path.join(ROOT, "sw.js")
ASSET = re.compile(r'((?:href|src)="assets/(?:css|js)/[^"?]+\.(?:css|js))(?:\?v=[^"]*)?"')
SW_VER = re.compile(r'var VERSION = "aitrading-[^"]*";')


def next_version():
    day = datetime.date.today().strftime("%Y%m%d")
    cur = SW_VER.search(open(SW, encoding="utf-8").read())
    m = re.search(r'aitrading-(\d{8})([a-z])"', cur.group(0)) if cur else None
    if m and m.group(1) == day and m.group(2) < "z":
        return day + chr(ord(m.group(2)) + 1)
    return day + "a"


def main():
    ver = sys.argv[1] if len(sys.argv) > 1 else next_version()
    assert re.fullmatch(r"[0-9A-Za-z._-]+", ver), ver
    total = 0
    for p in sorted(glob.glob(os.path.join(ROOT, "*.html"))):
        s = open(p, encoding="utf-8").read()
        s2, n = ASSET.subn(lambda m: '%s?v=%s"' % (m.group(1), ver), s)
        if s2 != s:
            open(p, "w", encoding="utf-8", newline="\n").write(s2)
        total += n
    s = open(SW, encoding="utf-8").read()
    s2, n = SW_VER.subn('var VERSION = "aitrading-%s";' % ver, s)
    assert n == 1, "sw.js: VERSION табылган жок"
    open(SW, "w", encoding="utf-8", newline="\n").write(s2)
    print("версия %s: %d шилтеме, sw.js кэши aitrading-%s" % (ver, total, ver))


if __name__ == "__main__":
    main()
