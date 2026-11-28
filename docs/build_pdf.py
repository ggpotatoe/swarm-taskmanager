"""Builds docs/dokumentacio.pdf from the evidence files.

Usage: python docs/build_pdf.py
Needs: reportlab (pip install reportlab==4.2.5)
Inputs: docs/assets/*.txt, docs/assets/*.png, evidence/test-*.log
"""
import os
import textwrap
from datetime import date

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ASSETS = os.path.join(HERE, "assets")
OUT = os.path.join(HERE, "dokumentacio.pdf")

REPO_URL = os.getenv("REPO_URL", "https://github.com/ggpotatoe/swarm-taskmanager")
PUBLIC_URL = os.getenv("PUBLIC_URL", "https://&lt;aktuális&gt;.trycloudflare.com (a bemutatón frissítve)")

# --- fonts: Arial/Consolas cover Hungarian ő/ű (built-in Helvetica does not) ---
FONTS = r"C:\Windows\Fonts"
pdfmetrics.registerFont(TTFont("Body", os.path.join(FONTS, "arial.ttf")))
pdfmetrics.registerFont(TTFont("Body-Bold", os.path.join(FONTS, "arialbd.ttf")))
pdfmetrics.registerFont(TTFont("Mono", os.path.join(FONTS, "consola.ttf")))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold")

INK = colors.HexColor("#1d2733")
MUTED = colors.HexColor("#5b6775")
ACCENT = colors.HexColor("#1f6f8b")
LINE = colors.HexColor("#d5dde5")
SOFT = colors.HexColor("#eef3f7")
OK = colors.HexColor("#1e7d4f")

st = {
    "title": ParagraphStyle("title", fontName="Body-Bold", fontSize=22, leading=27, textColor=INK, spaceAfter=4),
    "sub": ParagraphStyle("sub", fontName="Body", fontSize=10.5, leading=14, textColor=MUTED, spaceAfter=14),
    "h1": ParagraphStyle("h1", fontName="Body-Bold", fontSize=14, leading=18, textColor=ACCENT, spaceBefore=14, spaceAfter=6, keepWithNext=1),
    "h2": ParagraphStyle("h2", fontName="Body-Bold", fontSize=11, leading=14, textColor=INK, spaceBefore=8, spaceAfter=4, keepWithNext=1),
    "p": ParagraphStyle("p", fontName="Body", fontSize=9.5, leading=13.5, textColor=INK, spaceAfter=5, alignment=TA_LEFT),
    "li": ParagraphStyle("li", fontName="Body", fontSize=9.5, leading=13.5, textColor=INK, leftIndent=12, bulletIndent=2, spaceAfter=2),
    "cell": ParagraphStyle("cell", fontName="Body", fontSize=8.5, leading=11, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="Body-Bold", fontSize=8.5, leading=11, textColor=INK),
    "code": ParagraphStyle("code", fontName="Mono", fontSize=6.4, leading=8, textColor=INK),
    "cap": ParagraphStyle("cap", fontName="Body", fontSize=8, leading=10, textColor=MUTED, spaceBefore=3, spaceAfter=8),
}

W = A4[0] - 4 * cm  # usable width


def P(text, style="p"):
    return Paragraph(text, st[style])


def bullets(items):
    return [Paragraph(t, st["li"], bulletText="•") for t in items]


def code(text, width_chars=132):
    lines = []
    for raw in text.rstrip().splitlines():
        lines.extend(textwrap.wrap(raw, width_chars, replace_whitespace=False,
                                   drop_whitespace=False, subsequent_indent="    ") or [""])
    # one table row per 15-line chunk, so long outputs can break across pages
    chunks = [lines[i:i + 15] for i in range(0, len(lines), 15)]
    box = Table([[Preformatted("\n".join(c), st["code"])] for c in chunks], colWidths=[W])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), SOFT),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, 0), 5), ("BOTTOMPADDING", (0, -1), (-1, -1), 5),
    ]))
    return box


def table(rows, widths, header=True):
    data = [[Paragraph(str(c), st["cellb" if header and i == 0 else "cell"]) for c in r]
            for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), SOFT))
    t.setStyle(TableStyle(style))
    return t


def read(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):  # PowerShell 5.1 Tee-Object writes UTF-16
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


# ---------------------------------------------------------------- diagram
def architecture_diagram():
    d = Drawing(W, 250)

    def box(x, y, w, h, title, sub="", fill=colors.white, stroke=INK, bold=True):
        d.add(Rect(x, y, w, h, rx=5, ry=5, fillColor=fill, strokeColor=stroke, strokeWidth=0.9))
        d.add(String(x + w / 2, y + h / 2 + (3 if sub else -3), title, fontName="Body-Bold" if bold else "Body",
                     fontSize=8.5, fillColor=INK, textAnchor="middle"))
        if sub:
            d.add(String(x + w / 2, y + h / 2 - 9, sub, fontName="Body", fontSize=7, fillColor=MUTED, textAnchor="middle"))

    def arrow(x1, y1, x2, y2, label=""):
        d.add(Line(x1, y1, x2, y2, strokeColor=MUTED, strokeWidth=0.9))
        import math
        a = math.atan2(y2 - y1, x2 - x1)
        s = 5
        d.add(Polygon([x2, y2, x2 - s * math.cos(a - 0.4), y2 - s * math.sin(a - 0.4),
                       x2 - s * math.cos(a + 0.4), y2 - s * math.sin(a + 0.4)],
                      fillColor=MUTED, strokeColor=MUTED))
        if label:
            d.add(String((x1 + x2) / 2, (y1 + y2) / 2 + 4, label, fontName="Body", fontSize=6.5,
                         fillColor=MUTED, textAnchor="middle"))

    # outside world
    box(0, 205, 80, 34, "Felhasználó", "böngésző / mobil")
    box(110, 205, 110, 34, "Cloudflare", "Quick Tunnel (HTTPS)")
    box(250, 205, 90, 34, "localhost:8080", "Swarm ingress")
    arrow(80, 222, 110, 222)
    arrow(220, 222, 250, 222)

    # swarm boundary
    d.add(Rect(0, 0, W, 190, rx=6, ry=6, fillColor=None, strokeColor=ACCENT, strokeWidth=1.1, strokeDashArray=[4, 3]))
    d.add(String(W - 8, 178, "Docker Swarm stack: projekt  (1 manager node)", fontName="Body-Bold", fontSize=8,
                 fillColor=ACCENT, textAnchor="end"))

    # frontend network
    d.add(Rect(10, 70, 300, 100, rx=5, ry=5, fillColor=colors.HexColor("#f4f8fb"), strokeColor=LINE))
    d.add(String(16, 160, "overlay: frontend", fontName="Body", fontSize=7, fillColor=MUTED))
    # backend network
    d.add(Rect(165, 8, W - 175, 120, rx=5, ry=5, fillColor=None, strokeColor=colors.HexColor("#b9c6d2"),
               strokeDashArray=[2, 2]))
    d.add(String(171, 12, "overlay: backend (internal)", fontName="Body", fontSize=7, fillColor=MUTED))

    box(25, 115, 95, 34, "web #1", "nginx 1.27.3", fill=colors.white)
    box(25, 77, 95, 34, "web #2", "nginx 1.27.3", fill=colors.white)
    box(185, 115, 105, 34, "api #1", "FastAPI / Python 3.12", fill=colors.white)
    box(185, 77, 105, 34, "api #2", "FastAPI / Python 3.12", fill=colors.white)
    box(340, 50, 110, 40, "db", "PostgreSQL 16.6", fill=colors.white)
    box(340, 14, 110, 26, "volume: db-data", bold=False, fill=SOFT)
    box(W - 100, 135, 90, 26, "secret: db_password", bold=False, fill=colors.HexColor("#fff7e6"))

    arrow(295, 205, 75, 151, "")
    arrow(120, 132, 185, 132, "/api/* → api:8000")
    arrow(120, 94, 185, 94)
    arrow(290, 125, 340, 80)
    d.add(String(345, 94, "db:5432", fontName="Body", fontSize=6.5, fillColor=MUTED))
    arrow(290, 92, 340, 66)
    d.add(Line(395, 50, 395, 40, strokeColor=MUTED))
    return d


# ---------------------------------------------------------------- content
def build():
    story = []
    story += [
        P("Swarm Task Manager", "title"),
        P("Docker Swarm projektfeladat – Felhőszámítás &nbsp;·&nbsp; Dokumentáció &nbsp;·&nbsp; "
          f"{date.today().strftime('%Y.%m.%d.')}", "sub"),
        table([
            ["Repository", REPO_URL],
            ["Nyilvános URL", PUBLIC_URL],
            ["Docker Hub image-ek", "ggpotatoe/swarm-taskmanager-api:1.0.0<br/>ggpotatoe/swarm-taskmanager-web:1.0.0"],
            ["Környezet", "Windows 11, Docker Desktop 28.5.1, egy node-os Swarm (manager)"],
        ], [3.6 * cm, W - 3.6 * cm], header=False),
    ]

    # 1. Áttekintés
    story += [
        P("1. Az alkalmazás célja", "h1"),
        P("Egyszerű, többfelhasználós feladatkezelő webalkalmazás. A felhasználó a webes felületen új feladatot "
          "hozhat létre, a feladatokat listázhatja, késznek jelölheti és törölheti. Az adatok PostgreSQL adatbázisban, "
          "tartós volume-on tárolódnak. Minden feladatnál látszik, melyik API-replika hozta létre, így a Swarm "
          "terheléselosztása a felületen is megfigyelhető."),
    ]

    # 2. Architektúra
    story += [
        P("2. Architektúra", "h1"),
        KeepTogether([architecture_diagram(),
                      P("1. ábra – A stack felépítése: csak a <b>web</b> szolgáltatás 8080-as portja publikált; "
                        "a db csak a belső backend hálózaton érhető el.", "cap")]),
        P("2.1 Szolgáltatások szerepe", "h2"),
        table([
            ["Service", "Image", "Replika", "Szerep"],
            ["web", "ggpotatoe/swarm-taskmanager-web:1.0.0 (saját Dockerfile, nginx:1.27.3-alpine alapon)", "2",
             "Statikus felület (HTML/JS) kiszolgálása, egyetlen HTTP belépési pont; a <font face='Mono'>/api/*</font> "
             "kéréseket név alapján továbbítja az <font face='Mono'>api</font> szolgáltatásnak."],
            ["api", "ggpotatoe/swarm-taskmanager-api:1.0.0 (saját Dockerfile, python:3.12.8-slim alapon)", "2",
             "FastAPI REST API: feladatok CRUD műveletei, validáció, adatbázis-kapcsolat (psycopg pool), "
             "<font face='Mono'>/health</font> végpont DB-ellenőrzéssel. Állapotmentes."],
            ["db", "postgres:16.6-alpine", "1",
             "Tartós adattárolás a <font face='Mono'>db-data</font> named volume-on; csak a backend hálózaton érhető el."],
        ], [1.6 * cm, 5.2 * cm, 1.7 * cm, W - 8.5 * cm]),
        P("2.2 REST API", "h2"),
        table([
            ["Metódus és útvonal", "Leírás"],
            ["GET /api/tasks", "Feladatok listája (legújabb elöl)"],
            ["POST /api/tasks", "Új feladat létrehozása <font face='Mono'>{\"title\": \"...\"}</font>"],
            ["PATCH /api/tasks/{id}", "Kész / nincs kész állapot módosítása"],
            ["DELETE /api/tasks/{id}", "Feladat törlése"],
            ["GET /api/health, /api/info", "Állapotellenőrzés (DB ping) és a válaszoló replika azonosítója"],
        ], [4.8 * cm, W - 4.8 * cm]),
    ]

    # 3. Hálózat, adattárolás, biztonság
    story += [
        P("3. Hálózat, adattárolás és biztonság", "h1"),
        *bullets([
            "<b>Szolgáltatásfelderítés név alapján:</b> a Swarm beépített DNS-e oldja fel az <font face='Mono'>api</font> "
            "és <font face='Mono'>db</font> neveket (virtuális IP, beépített terheléselosztás).",
            "<b>Két overlay hálózat:</b> <font face='Mono'>frontend</font> (web ↔ api) és <font face='Mono'>backend</font> "
            "(api ↔ db, <font face='Mono'>internal: true</font>). A web nem éri el az adatbázist, a backend hálózatnak "
            "nincs kimenő kapcsolata.",
            "<b>Egyetlen publikált port:</b> 8080 (web, ingress routing mesh). Az api és a db nincs publikálva.",
            "<b>Titokkezelés:</b> az adatbázis-jelszó Docker secret (<font face='Mono'>db_password</font>), véletlenszerűen "
            "generálva, a konténerekben <font face='Mono'>/run/secrets/db_password</font> fájlként érhető el "
            "(<font face='Mono'>POSTGRES_PASSWORD_FILE</font>, <font face='Mono'>DB_PASSWORD_FILE</font>). "
            "A repository nem tartalmaz jelszót; a <font face='Mono'>secrets/</font> mappa git-ignored.",
            "<b>Tartós tárolás:</b> <font face='Mono'>db-data</font> named volume; a db a "
            "<font face='Mono'>node.role == manager</font> constrainttel ugyanazon a node-on marad.",
            "<b>Konténer-hardening:</b> az API nem root felhasználóval fut (uid 10001), minden szolgáltatásnak van "
            "CPU/memória limitje, minden image-verzió rögzített (nincs <font face='Mono'>latest</font>).",
            "<b>Megbízhatóság:</b> healthcheck mindhárom szolgáltatáson, <font face='Mono'>restart_policy: any</font>, "
            "rolling update <font face='Mono'>start-first</font> sorrenddel és automatikus rollbackkel; az API "
            "induláskor újrapróbálkozik, amíg az adatbázis el nem érhető.",
        ]),
    ]

    # 4. Telepítés
    story += [
        P("4. Telepítés", "h1"),
        P("4.1 Image-ek építése és feltöltése (Docker Hub)", "h2"),
        code("docker build -t ggpotatoe/swarm-taskmanager-api:1.0.0 ./api\n"
             "docker build -t ggpotatoe/swarm-taskmanager-web:1.0.0 ./web\n"
             "docker login\n"
             "docker push ggpotatoe/swarm-taskmanager-api:1.0.0\n"
             "docker push ggpotatoe/swarm-taskmanager-web:1.0.0"),
        P("4.2 Swarm inicializálás, secret, stack deploy (manager node-on)", "h2"),
        code("docker swarm init\n"
             "# véletlen jelszó közvetlenül a secretbe - nem kerül fájlba\n"
             "$b = New-Object byte[] 24; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)\n"
             "([Convert]::ToBase64String($b) -replace '[+/=]','') | docker secret create db_password -\n"
             "docker stack deploy -c stack.yml projekt --with-registry-auth\n"
             "docker stack services projekt\n"
             "docker stack ps projekt"),
        P("4.3 Nyilvános elérés", "h2"),
        code("cloudflared tunnel --url http://localhost:8080"),
        P("A Cloudflare Quick Tunnel a helyi Swarm ingress portját (8080) teszi elérhetővé egy ideiglenes "
          "<font face='Mono'>https://*.trycloudflare.com</font> címen. A konténerek a saját gépen futnak; a gépnek és "
          "a tunnelnek a bemutató alatt működnie kell, a bemutató után a tunnel leállításra kerül."),
        P("4.4 A futó stack állapota", "h2"),
        code(read(os.path.join(ASSETS, "deploy-status.txt"))),
        P("1. kimenet – Swarm node, szolgáltatások, taskok, secret, hálózatok és volume a telepítés után.", "cap"),
    ]

    # 5. Tesztek
    story += [
        P("5. Tesztek és eredmények", "h1"),
        P("A teszteket a <font face='Mono'>scripts/test.ps1</font> szkript automatikusan lefuttatja, a kimenetet az "
          "<font face='Mono'>evidence/</font> mappába menti. Az alábbi kimenetek ebből a naplóból származnak."),
        table([
            ["Teszt", "Végrehajtás", "Eredmény"],
            ["Funkcionális", "Feladat létrehozása (POST /api/tasks és webes felület), majd visszaolvasás",
             "<font color='#1e7d4f'><b>SIKERES</b></font> – a feladat megjelent a listában"],
            ["Terheléselosztás", "10 × GET /api/info", "<font color='#1e7d4f'><b>SIKERES</b></font> – 5/5 arányban "
             "két különböző api replika válaszolt"],
            ["Skálázás", "docker service scale projekt_api=3", "<font color='#1e7d4f'><b>SIKERES</b></font> – 3/3 "
             "replika Running"],
            ["Hibatűrés", "docker rm -f &lt;api konténer&gt;", "<font color='#1e7d4f'><b>SIKERES</b></font> – a régi "
             "task „Failed, exit 137”, a Swarm új taskot indított, újra 3/3"],
            ["Perzisztencia", "docker service update --force projekt_db (új db konténer)",
             "<font color='#1e7d4f'><b>SIKERES</b></font> – új konténer-ID, az adatok megmaradtak"],
            ["Perzisztencia (stack)", "docker stack rm projekt, majd újra stack deploy",
             "<font color='#1e7d4f'><b>SIKERES</b></font> – a volume megmaradt, a korábbi feladatok visszatöltődtek"],
            ["Külső elérés", "Nyilvános trycloudflare URL megnyitása mobilinternetről",
             "A bemutatón élőben ellenőrizve"],
        ], [3.0 * cm, 6.4 * cm, W - 9.4 * cm]),
    ]

    shot = os.path.join(ASSETS, "ui.png")
    if os.path.exists(shot):
        from reportlab.lib.utils import ImageReader
        iw, ih = ImageReader(shot).getSize()
        w = W * 0.9
        story += [
            KeepTogether([P("5.1 Webes felület", "h2"), Image(shot, width=w, height=w * ih / iw),
                          P("1. képernyőkép – A feladatkezelő felülete: a feladatok mellett látszik, melyik api "
                            "replika hozta létre őket; alul a kérést kiszolgáló replika.", "cap")]),
        ]

    for name, title in [("functional.txt", "5.2 Funkcionális teszt és terheléselosztás"),
                        ("scaling.txt", "5.3 Skálázás és hibatűrés"), ("persistence.txt", "5.4 Perzisztencia")]:
        path = os.path.join(ASSETS, name)
        if os.path.exists(path):
            story += [P(title, "h2"), code(read(path))]

    # 6. Korlátozások
    story += [
        P("6. Ismert korlátozások", "h1"),
        *bullets([
            "Egy node-os Swarm (Docker Desktop): a hibatűrés task-szintű, node kiesését nem tolerálja.",
            "Az adatbázis egy replikás, <font face='Mono'>local</font> driverű volume-mal; több node esetén a "
            "placement constraint tartja a volume-ot tartalmazó node-on (replikáció/backup nincs).",
            "A TryCloudflare URL ideiglenes, minden indításkor változik, nincs rendelkezésre állási garancia.",
            "Nincs felhasználókezelés és autentikáció – demóalkalmazás, kizárólag tesztadatokkal.",
        ]),
    ]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Body", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(2 * cm, 1.2 * cm, "Swarm Task Manager – Docker Swarm projektfeladat")
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, str(doc.page))
        canvas.setStrokeColor(LINE)
        canvas.line(2 * cm, 1.5 * cm, A4[0] - 2 * cm, 1.5 * cm)
        canvas.restoreState()

    doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                            bottomMargin=2 * cm, title="Swarm Task Manager – dokumentáció",
                            author="ggpotatoe", subject="Docker Swarm projektfeladat")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print("written:", OUT)


if __name__ == "__main__":
    build()
