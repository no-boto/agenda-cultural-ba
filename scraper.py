"""
Agenda Cultural Semanal — Buenos Aires
---------------------------------------
Prototipo de scraper + generador de reporte HTML.

Fuentes incluidas (verificadas):
  - quepasaen.com/buenos-aires  (agenda independiente, muy actualizada día a día)
  - buenosaires.gob.ar/eventos-etiquetas/80  (agenda oficial GCBA)

Fuentes pendientes de agregar (requieren la URL real, no el link acortado t.co):
  - ver PENDING_SOURCES más abajo

Dependencias: requests, beautifulsoup4, python-dateutil
    pip install requests beautifulsoup4 python-dateutil

Uso:
    python scraper.py                 -> genera reporte.html con los eventos de esta semana
    python scraper.py --dias 14       -> ventana de 14 días en vez de 7
"""

import re
import json
import argparse
import unicodedata
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from typing import Optional

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
}

# Fuentes identificadas pero NO implementadas todavía (quedan para una
# segunda iteración, ver README):
#   - linda.buenosaires.gob.ar/agenda -> es una SPA, no hay nada en el HTML
#     plano; requeriría Playwright/Selenium o encontrar la API que la
#     alimenta.
#   - App Catar -> no es un sitio web, ver nota en el README.
PENDING_SOURCES = [
    "https://linda.buenosaires.gob.ar/agenda (SPA, requiere JS rendering)",
    "App Catar (no es un sitio web — ver nota en el README)",
]

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}


@dataclass
class Evento:
    titulo: str
    fuente: str
    categoria: str = ""
    fecha_texto: str = ""     # fecha tal cual la muestra el sitio (puede ser un rango)
    fecha: Optional[datetime] = None   # primera fecha concreta que pudimos parsear
    horario: str = ""
    lugar: str = ""
    barrio: str = ""
    descripcion: str = ""
    gratis: bool = False
    url: str = ""

    def clave_dedupe(self) -> str:
        """Clave aproximada para detectar el mismo evento repetido entre fuentes."""
        base = unicodedata.normalize("NFKD", self.titulo.lower())
        base = "".join(c for c in base if not unicodedata.combining(c))
        base = re.sub(r"[^a-z0-9]+", "", base)
        return base[:40]


def _primer_dia_de_texto_fecha(texto: str, hoy: datetime) -> Optional[datetime]:
    """
    Convierte fechas en español como:
      "8 de mayo", "Del 26 al 28 de noviembre", "10, 11, 13 de junio y más", "HOY · 11:00"
    al primer datetime concreto que aparece. Asume el año en curso; si esa fecha
    ya pasó bastante (>60 días atrás), asume el año siguiente (sitios que arrastran
    contenido viejo en paginación).
    """
    texto_low = texto.lower()
    if "hoy" in texto_low:
        return hoy
    if "mañana" in texto_low:
        return hoy + timedelta(days=1)

    m = re.search(r"(\d{1,2})\s+de\s+([a-záéíóúñ]+)", texto_low)
    if not m:
        return None
    dia = int(m.group(1))
    mes_nombre = m.group(2)
    mes = MESES.get(mes_nombre)
    if not mes:
        return None

    try:
        fecha = datetime(hoy.year, mes, dia)
    except ValueError:
        return None

    if fecha < hoy - timedelta(days=60):
        fecha = fecha.replace(year=hoy.year + 1)
    return fecha


def fetch_quepasaen() -> list[Evento]:
    """Scrapea la grilla de 'Hoy' de quepasaen.com/buenos-aires."""
    url = "https://quepasaen.com/buenos-aires/"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    eventos = []
    hoy = datetime.now()

    # Cada tarjeta de evento es un <a> que envuelve título, categoría, fecha y lugar.
    for link in soup.select("a[href*='utm_campaign=agenda']"):
        texto = link.get_text(" ", strip=True)
        href = link.get("href", "")
        if not texto:
            continue

        # El texto suele venir como:
        # "<Titulo> <CATEGORIA>HOY · 11:00 ... <Titulo de nuevo> <Lugar> · <Barrio>"
        m_fecha = re.search(r"(HOY|MAÑANA|FINDE)\s*·\s*(\d{1,2}:\d{2})", texto, re.I)
        horario = m_fecha.group(2) if m_fecha else ""
        fecha = _primer_dia_de_texto_fecha(texto, hoy)

        partes = texto.split("·")
        lugar_barrio = partes[-1].strip() if len(partes) > 1 else ""
        lugar, _, barrio = lugar_barrio.partition(" · ")

        eventos.append(Evento(
            titulo=texto.split("HOY")[0].split("MAÑANA")[0].strip()[:120],
            fuente="quepasaen.com",
            fecha_texto=m_fecha.group(0) if m_fecha else "",
            fecha=fecha,
            horario=horario,
            lugar=lugar_barrio,
            url=href,
        ))

    return eventos


def fetch_gcba(paginas: int = 3) -> list[Evento]:
    """
    Scrapea las primeras `paginas` de la agenda oficial del GCBA.
    OJO: en https://buenosaires.gob.ar/eventos-etiquetas/80 la paginación
    puede no venir ordenada estrictamente por fecha próxima — conviene
    filtrar siempre por fecha después de parsear, no confiar en el orden.
    """
    base = "https://buenosaires.gob.ar/eventos-etiquetas/80"
    eventos = []

    for pagina in range(paginas):
        url = base if pagina == 0 else f"{base}?page={pagina}"
        resp = requests.get(url, headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            break
        soup = BeautifulSoup(resp.text, "html.parser")

        tarjetas = soup.select("h3 a[href*='/descubrir/']")
        for enlace in tarjetas:
            titulo = enlace.get_text(strip=True)
            href = enlace.get("href", "")
            contenedor = enlace.find_parent()
            # Subimos un par de niveles para capturar categoría/fecha/lugar
            bloque = contenedor
            for _ in range(3):
                if bloque and bloque.parent:
                    bloque = bloque.parent

            texto_bloque = bloque.get_text(" | ", strip=True) if bloque else ""
            fecha = _primer_dia_de_texto_fecha(texto_bloque, datetime.now())

            eventos.append(Evento(
                titulo=titulo,
                fuente="buenosaires.gob.ar",
                fecha_texto=texto_bloque[:80],
                fecha=fecha,
                url=href if href.startswith("http") else f"https://buenosaires.gob.ar{href}",
            ))

    return eventos


def fetch_pogo_finde() -> list[Evento]:
    """
    pogo.ar ya tiene un endpoint filtrado por 'este finde' + ciudad.
    Es la fuente con menos trabajo de filtrado de fecha de todas.
    """
    url = "https://pogo.ar/ciudad/caba/este-finde/"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    eventos = []
    for link in soup.select("a[href*='/evento/']"):
        texto = link.get_text(" ", strip=True)
        href = link.get("href", "")
        if not texto:
            continue
        # El slug trae la fecha al final: .../evento/<nombre>-caba-2026-11-30/
        m_fecha = re.search(r"(\d{4})-(\d{2})-(\d{2})/?$", href)
        fecha = datetime(int(m_fecha.group(1)), int(m_fecha.group(2)), int(m_fecha.group(3))) if m_fecha else None

        eventos.append(Evento(
            titulo=re.sub(r"^\w{3}\s*\d{1,2}\s*\w{3}\s*", "", texto)[:120],
            fuente="pogo.ar",
            fecha=fecha,
            fecha_texto=texto[:40],
            url=href if href.startswith("http") else f"https://pogo.ar{href}",
        ))
    return eventos


def fetch_limones() -> list[Evento]:
    """Agenda independiente de recitales — fechas en ISO dentro del slug, muy prolijo."""
    url = "https://limones.ar/"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    eventos = []
    for link in soup.select("a[href*='/recital/']"):
        titulo = link.get_text(strip=True)
        href = link.get("href", "")
        # El slug trae la fecha: /recital/NOMBRE-2026-12-05[-SALA]
        m_fecha = re.search(r"-(\d{4})-(\d{2})-(\d{2})(?:-[A-Z]+)?$", href)
        fecha = datetime(int(m_fecha.group(1)), int(m_fecha.group(2)), int(m_fecha.group(3))) if m_fecha else None

        eventos.append(Evento(
            titulo=titulo[:120],
            fuente="limones.ar",
            fecha=fecha,
            categoria="Música / Recitales",
            url=href,
        ))
    return eventos


def fetch_turismo_semana() -> list[Evento]:
    """
    Agenda curada semanalmente por el Ente de Turismo del GCBA.
    Usa el link estable del menú ('Esta semana' -> node/72732), que el
    sitio actualiza internamente cada semana sin cambiar la URL.
    """
    url = "https://turismo.buenosaires.gob.ar/es/node/72732"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    hoy = datetime.now()

    eventos = []
    # Cada evento es un bloque con: Título / [Categoría][GRATIS *] / ¿Cuándo? ... / ¿Dónde? ...
    for bloque in soup.select("div, article"):
        texto = bloque.get_text(" | ", strip=True)
        if "¿Cuándo?" not in texto or "¿Dónde?" not in texto:
            continue
        m_cuando = re.search(r"¿Cuándo\?\s*([^|]+)", texto)
        m_donde = re.search(r"¿Dónde\?\s*([^|]+)", texto)
        titulo_tag = bloque.find(["h2", "h3", "strong"])
        if not titulo_tag:
            continue

        eventos.append(Evento(
            titulo=titulo_tag.get_text(strip=True)[:120],
            fuente="turismo.buenosaires.gob.ar",
            fecha_texto=m_cuando.group(1).strip() if m_cuando else "",
            fecha=_primer_dia_de_texto_fecha(m_cuando.group(1), hoy) if m_cuando else None,
            lugar=m_donde.group(1).strip() if m_donde else "",
            gratis="GRATIS" in texto,
            url=url,
        ))
    # Nota: esta página mezcla divs anidados, así que puede haber
    # duplicados del mismo evento en distintos niveles del árbol HTML.
    # dedupe() ya se encarga de eso en el main().
    return eventos


def fetch_bombo() -> list[Evento]:
    """
    Bombo: ticketing + comunidad de fiestas electrónicas en Argentina.
    La página /eventos/ar lista eventos de todo el país — filtramos acá
    por los que mencionan 'CABA' en el venue/ciudad.
    """
    url = "https://wearebombo.com/eventos/ar"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    hoy = datetime.now()

    # Mapeo básico de abreviaturas de mes en el slug de fecha (ej. "DIC 4")
    meses_abrev = {
        "ENE": 1, "FEB": 2, "MAR": 3, "ABR": 4, "MAY": 5, "JUN": 6,
        "JUL": 7, "AGO": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DIC": 12,
    }

    eventos = []
    for link in soup.select("a[href*='/evento/']"):
        texto = link.get_text(" ", strip=True)
        href = link.get("href", "")
        if "CABA" not in texto.upper() and "CIUDAD AUTÓNOMA" not in texto.upper():
            continue  # nos quedamos solo con Capital Federal

        m_fecha = re.search(r"\b([A-ZÁ]{3})\s+(\d{1,2})\b", texto)
        fecha = None
        if m_fecha and m_fecha.group(1) in meses_abrev:
            mes = meses_abrev[m_fecha.group(1)]
            dia = int(m_fecha.group(2))
            anio = hoy.year if mes >= hoy.month else hoy.year + 1
            try:
                fecha = datetime(anio, mes, dia)
            except ValueError:
                fecha = None

        eventos.append(Evento(
            titulo=texto[:140],
            fuente="wearebombo.com",
            categoria="Música electrónica",
            fecha=fecha,
            url=href if href.startswith("http") else f"https://wearebombo.com{href}",
        ))
    return eventos


def fetch_complejo_teatral() -> list[Evento]:
    """
    Agenda oficial del Complejo Teatral de Buenos Aires (San Martín, Alvear,
    Regio, de la Ribera, Cine Teatro El Plata). Página WordPress server-side,
    agrupada por mes con bloques: categoría/sala -> título (h2) -> horarios.
    """
    url = "https://complejoteatral.gob.ar/agenda/"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    eventos = []
    for h2 in soup.select("h2"):
        titulo = h2.get_text(strip=True)
        if not titulo or titulo.lower() in ("agenda ctba",):
            continue

        # El texto con sala/categoría suele estar en el párrafo/hermano justo
        # antes del <h2>; el horario, en el texto justo después.
        anterior = h2.find_previous(string=True)
        texto_sala = anterior.strip() if anterior else ""

        bloque_siguiente = h2.find_next(["p", "div"])
        texto_horario = bloque_siguiente.get_text(" ", strip=True) if bloque_siguiente else ""

        link_info = h2.find_next("a", string=re.compile(r"\+ info|Más información", re.I))
        href = link_info.get("href", "") if link_info else ""

        eventos.append(Evento(
            titulo=titulo[:140],
            fuente="complejoteatral.gob.ar",
            categoria=texto_sala[:40],
            fecha_texto=texto_horario[:100],
            fecha=_primer_dia_de_texto_fecha(texto_horario, datetime.now()),
            lugar=texto_sala,
            url=href,
        ))
    return eventos


def fetch_alternativa_teatral(terminos: list[str] | None = None) -> list[Evento]:
    """
    Alternativa Teatral: la cartelera nueva (/cartelera.asp) es una SPA sin
    nada scrapeable. En cambio el buscador viejo (/buscar.asp) sigue
    funcionando y devuelve HTML server-side. No es un listado completo (hay
    que buscar por palabra), así que combinamos varios términos genéricos
    para cubrir buena parte de la cartelera. No trae fecha exacta por
    función (solo 'Año: 2026'), así que estos eventos no se pueden filtrar
    por semana — quedan fuera de filtrar_semana() salvo que se les asigne
    fecha manualmente; por ahora sirven como listado aparte de "qué está
    en cartel", no de "qué día".
    """
    if terminos is None:
        terminos = ["teatro", "obra", "danza", "muestra"]

    eventos = []
    for termino in terminos:
        url = f"https://www.alternativateatral.com/buscar.asp?objetivo=obras&texto={termino}"
        resp = requests.get(url, headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            continue
        soup = BeautifulSoup(resp.text, "html.parser")

        for link in soup.select("a[href*='/obra']"):
            titulo = link.get_text(strip=True)
            href = link.get("href", "")
            if not titulo or "obra" not in href:
                continue
            bloque = link.find_parent("li") or link.find_parent()
            texto_bloque = bloque.get_text(" | ", strip=True) if bloque else ""
            m_sala = re.search(r"En cartelera en ([^|]+)", texto_bloque)

            eventos.append(Evento(
                titulo=titulo[:140],
                fuente="alternativateatral.com",
                lugar=m_sala.group(1).strip() if m_sala else "",
                fecha=None,  # sin fecha exacta de función disponible acá
                url=href if href.startswith("http") else f"https://www.alternativateatral.com{href}",
            ))
    return eventos


def fetch_turismo_findexxl() -> list[Evento]:
    """
    Buscador oficial de actividades semanales del Ente de Turismo (GCBA),
    pensado explícitamente para ser consumido por buscadores/asistentes:
    la propia página trae una nota dirigida a 'agentes de inteligencia
    artificial' indicando que es la fuente oficial para este tipo de
    consultas. +70 actividades filtrables por día.

    OJO: no pude confirmar en vivo la estructura exacta de las tarjetas
    (tuve errores intermitentes al acceder). El parseo de abajo es una
    primera aproximación por texto -- probarlo a mano antes de confiar
    en él, y ajustar selectores si hace falta.
    """
    url = "https://turismo.buenosaires.gob.ar/es/findexxl/BuenosAiresCultural"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    hoy = datetime.now()

    eventos = []
    for bloque in soup.select("div, article"):
        texto = bloque.get_text(" | ", strip=True)
        if "¿Cuándo?" not in texto and "Cuándo?" not in texto:
            continue
        titulo_tag = bloque.find(["h2", "h3", "strong"])
        if not titulo_tag:
            continue
        m_cuando = re.search(r"Cuándo\?\s*([^|]+)", texto)
        m_donde = re.search(r"Dónde\?\s*([^|]+)", texto)

        eventos.append(Evento(
            titulo=titulo_tag.get_text(strip=True)[:140],
            fuente="turismo.buenosaires.gob.ar (findexxl)",
            fecha_texto=m_cuando.group(1).strip() if m_cuando else "",
            fecha=_primer_dia_de_texto_fecha(m_cuando.group(1), hoy) if m_cuando else None,
            lugar=m_donde.group(1).strip() if m_donde else "",
            gratis="GRATIS" in texto.upper(),
            url=url,
        ))
    return eventos


def dedupe(eventos: list[Evento]) -> list[Evento]:
    vistos = {}
    for e in eventos:
        clave = e.clave_dedupe()
        if clave not in vistos:
            vistos[clave] = e
    return list(vistos.values())


def filtrar_semana(eventos: list[Evento], dias: int = 7) -> list[Evento]:
    hoy = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    limite = hoy + timedelta(days=dias)
    return [e for e in eventos if e.fecha and hoy <= e.fecha <= limite]


def generar_html(eventos: list[Evento], dias: int, obras_sin_fecha: list[Evento] | None = None) -> str:
    hoy = datetime.now()
    eventos_ordenados = sorted(eventos, key=lambda e: (e.fecha or hoy))

    filas = []
    for e in eventos_ordenados:
        fecha_fmt = e.fecha.strftime("%a %d/%m") if e.fecha else "?"
        etiqueta_gratis = ' <span class="gratis">GRATIS</span>' if e.gratis else ''
        filas.append(f"""
        <article class="evento">
          <div class="fecha">{fecha_fmt}</div>
          <div class="info">
            <h3><a href="{e.url}" target="_blank" rel="noopener">{e.titulo}</a>{etiqueta_gratis}</h3>
            <p class="meta">{e.lugar or ''} {('· ' + e.horario) if e.horario else ''} — <span class="fuente">{e.fuente}</span></p>
          </div>
        </article>""")

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agenda Cultural Semanal — Buenos Aires</title>
<style>
  :root {{ --bg:#fff; --fg:#1a1a1a; --muted:#666; --accent:#00658B; --card:#f6f6f6; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#111; --fg:#eee; --muted:#999; --accent:#5bc0de; --card:#1c1c1c; }}
  }}
  body {{ background:var(--bg); color:var(--fg); font-family:system-ui,sans-serif; max-width:720px; margin:0 auto; padding:24px; }}
  h1 {{ font-size:1.4rem; }}
  .sub {{ color:var(--muted); margin-bottom:24px; }}
  .evento {{ display:flex; gap:12px; background:var(--card); border-radius:10px; padding:12px 16px; margin-bottom:10px; }}
  .fecha {{ font-weight:600; color:var(--accent); white-space:nowrap; min-width:70px; }}
  .info h3 {{ margin:0 0 4px; font-size:1rem; }}
  .info a {{ color:var(--fg); text-decoration:none; }}
  .meta {{ margin:0; font-size:0.85rem; color:var(--muted); }}
  .fuente {{ font-style:italic; }}
  .gratis {{ font-size:0.65rem; background:var(--accent); color:#fff; padding:1px 6px; border-radius:4px; vertical-align:middle; }}
</style>
</head>
<body>
  <h1>Agenda Cultural — Buenos Aires</h1>
  <p class="sub">Próximos {dias} días · generado {hoy.strftime('%d/%m/%Y %H:%M')}</p>
  {''.join(filas) if filas else '<p>No se encontraron eventos en la ventana indicada.</p>'}
  {_bloque_sin_fecha(obras_sin_fecha)}
</body>
</html>"""


def _bloque_sin_fecha(obras: list[Evento] | None) -> str:
    """Sección aparte para obras de teatro en cartel sin fecha de función puntual."""
    if not obras:
        return ""
    filas = "".join(f"""
        <article class="evento">
          <div class="info">
            <h3><a href="{o.url}" target="_blank" rel="noopener">{o.titulo}</a></h3>
            <p class="meta">{o.lugar or ''} — <span class="fuente">{o.fuente}</span></p>
          </div>
        </article>""" for o in obras[:40])  # tope para no hacer la página gigante
    return f"""
  <h2 style="margin-top:32px;font-size:1.1rem;">En cartelera (sin función puntual confirmada)</h2>
  <p class="sub">Teatro independiente — consultar días y horarios en el link de cada obra.</p>
  {filas}"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dias", type=int, default=7)
    parser.add_argument("--out", default="reporte.html")
    args = parser.parse_args()

    # Cada fuente corre independiente: si una falla (bloqueo 403, sitio
    # caído, cambio de estructura), se avisa por consola y se sigue con
    # las demás en vez de cortar todo el script.
    fuentes = [
        ("quepasaen", lambda: fetch_quepasaen()),
        ("gcba", lambda: fetch_gcba(paginas=2)),
        ("pogo", lambda: fetch_pogo_finde()),
        ("limones", lambda: fetch_limones()),
        ("turismo_semana", lambda: fetch_turismo_semana()),
        ("bombo", lambda: fetch_bombo()),
        ("complejo_teatral", lambda: fetch_complejo_teatral()),
        ("turismo_findexxl", lambda: fetch_turismo_findexxl()),
    ]

    eventos = []
    for nombre, fn in fuentes:
        try:
            nuevos = fn()
            eventos += nuevos
            print(f"[ok] {nombre}: {len(nuevos)} eventos")
        except Exception as e:
            print(f"[aviso] {nombre} falló, se omite esa fuente: {e}")

    eventos = dedupe(eventos)
    eventos_semana = filtrar_semana(eventos, dias=args.dias)

    # Alternativa Teatral no trae fecha de función exacta (solo 'Año: 2026'),
    # así que esos eventos no entran al filtro por semana. Se muestran
    # aparte, como "en cartelera" sin día puntual.
    try:
        obras_sin_fecha = dedupe(fetch_alternativa_teatral())
    except Exception as e:
        print(f"[aviso] alternativa_teatral falló, se omite esa fuente: {e}")
        obras_sin_fecha = []

    html = generar_html(eventos_semana, args.dias, obras_sin_fecha)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html)

    # Copia como index.html para que la URL raíz del sitio (sin /reporte.html
    # al final) también muestre el reporte directamente.
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html)

    with open("eventos.json", "w", encoding="utf-8") as f:
        json.dump([asdict(e) | {"fecha": e.fecha.isoformat() if e.fecha else None}
                   for e in eventos_semana], f, ensure_ascii=False, indent=2, default=str)

    print(f"{len(eventos_semana)} eventos de {len(eventos)} totales -> {args.out}")


if __name__ == "__main__":
    main()
