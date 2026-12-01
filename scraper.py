"""
Agenda Cultural Semanal — Buenos Aires
---------------------------------------
Scraper multi-fuente + generador de reporte HTML moderno con Tailwind CSS.
"""

import re
import html
import json
import argparse
import unicodedata
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, asdict
from typing import Optional

import requests
from bs4 import BeautifulSoup

try:
    from zoneinfo import ZoneInfo
    TZ_BA = ZoneInfo("America/Argentina/Buenos_Aires")
except Exception:
    TZ_BA = timezone(timedelta(hours=-3))

try:
    from efemerides import efemeride_del_dia
except ImportError:
    def efemeride_del_dia(fecha: datetime, cantidad: int = 1) -> list[str]:
        return []


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
}

DIAS_SEMANA = ("Lun", "Mar", "Mie", "Jue", "Vie", "Sab", "Dom")

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}

MESES_ABREV = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12,
}


def ahora_ba() -> datetime:
    """Devuelve datetime actual en hora oficial de Buenos Aires (naive para comparaciones)."""
    return datetime.now(TZ_BA).replace(tzinfo=None)


def fetch_soup(url: str, timeout: int = 20) -> BeautifulSoup:
    """
    Descarga una página y fuerza UTF-8 cuando el servidor omite charset,
    evitando caracteres corruptos (mojibake) como 'Â·' o 'dÃas'.
    """
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    content_type = resp.headers.get("Content-Type", "").lower()
    if "charset=" not in content_type:
        try:
            texto = resp.content.decode("utf-8")
        except UnicodeDecodeError:
            texto = resp.content.decode(resp.apparent_encoding or "utf-8", errors="replace")
    else:
        texto = resp.text

    texto = texto.replace("\xa0", " ")
    return BeautifulSoup(texto, "html.parser")


def normalizar_categoria(raw_cat: str = "", titulo: str = "", fuente: str = "") -> str:
    """Unifica categorías heterogéneas en etiquetas claras para el filtro."""
    texto = f"{raw_cat} {titulo} {fuente}".lower()

    if "bombo" in fuente or any(k in texto for k in ("rave", "electrónica", "electronica", "techno", "house", "dj ", "fiesta", "club")):
        return "Fiestas y Electrónica"
    if any(k in texto for k in ("recital", "concierto", "música", "musica", "banda", "show en vivo", "jazz", "rock", "folklore", "tango", "sinfónica", "orquesta")) or fuente in ("pogo.ar", "limones.ar"):
        return "Música y Recitales"
    if any(k in texto for k in ("teatro", "obra", "danza", "escénic", "escenic", "comedia", "stand up", "dramaturgia", "ballet", "musical")) or fuente in ("complejoteatral.gob.ar", "alternativateatral.com"):
        return "Teatro y Artes Escénicas"
    if any(k in texto for k in ("cine", "película", "pelicula", "proyección", "proyeccion", "audiovisual", "documental", "festival de cine")):
        return "Cine y Audiovisual"
    if any(k in texto for k in ("muestra", "exposición", "exposicion", "museo", "galería", "galeria", "arte", "fotografía", "fotografia", "pintura", "escultura")):
        return "Arte y Exposiciones"
    if any(k in texto for k in ("feria", "gastronom", "degustación", "degustacion", "mercado", "comida", "café", "vino")):
        return "Ferias y Gastronomía"
    return "Cultura y Paseos"


@dataclass
class Evento:
    titulo: str
    fuente: str
    categoria: str = ""
    fecha_texto: str = ""
    fecha: Optional[datetime] = None
    horario: str = ""
    lugar: str = ""
    barrio: str = ""
    precio: str = ""
    gratis: bool = False
    url: str = ""

    def clave_dedupe(self) -> str:
        base = unicodedata.normalize("NFKD", self.titulo.lower())
        base = "".join(c for c in base if not unicodedata.combining(c))
        base = re.sub(r"[^a-z0-9]+", "", base)
        return base[:40]


def _extraer_horario(texto: str) -> str:
    """Extrae el primer horario válido tipo 20:30 o 19:00 hs."""
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\s*(?:hs?|hrs?)?\b", texto, re.I)
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    return ""


def _primer_dia_de_texto_fecha(texto: str, hoy: datetime) -> Optional[datetime]:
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
    url = "https://quepasaen.com/buenos-aires/"
    soup = fetch_soup(url)
    eventos = []
    hoy = ahora_ba()

    for link in soup.select("a[href*='utm_campaign=agenda']"):
        texto = link.get_text(" ", strip=True)
        href = link.get("href", "") or url
        if not texto:
            continue

        m_fecha = re.search(r"(HOY|MAÑANA|FINDE)\s*·\s*(\d{1,2}:\d{2})", texto, re.I)
        horario = _extraer_horario(m_fecha.group(2)) if m_fecha else _extraer_horario(texto)
        fecha = _primer_dia_de_texto_fecha(texto, hoy)

        partes = [p.strip() for p in texto.split("·") if p.strip()]
        lugar_barrio = partes[-1] if len(partes) > 1 else ""
        titulo_limpio = re.split(r"\b(?:HOY|MAÑANA|FINDE)\b", texto, maxsplit=1, flags=re.I)[0].strip()

        eventos.append(Evento(
            titulo=titulo_limpio[:130] or texto[:130],
            fuente="quepasaen.com",
            categoria=normalizar_categoria("", titulo_limpio, "quepasaen.com"),
            fecha_texto=m_fecha.group(0) if m_fecha else "",
            fecha=fecha,
            horario=horario,
            lugar=lugar_barrio,
            gratis="gratis" in texto.lower(),
            url=href,
        ))
    return eventos


def fetch_gcba(paginas: int = 3) -> list[Evento]:
    base = "https://buenosaires.gob.ar/eventos-etiquetas/80"
    eventos = []
    hoy = ahora_ba()

    for pagina in range(paginas):
        url = base if pagina == 0 else f"{base}?page={pagina}"
        try:
            soup = fetch_soup(url)
        except Exception:
            break

        for enlace in soup.select("h3 a[href*='/descubrir/']"):
            titulo = enlace.get_text(strip=True)
            href = enlace.get("href", "")
            bloque = enlace.find_parent()
            for _ in range(3):
                if bloque and bloque.parent:
                    bloque = bloque.parent

            texto_bloque = bloque.get_text(" | ", strip=True) if bloque else ""
            fecha = _primer_dia_de_texto_fecha(texto_bloque, hoy)
            horario = _extraer_horario(texto_bloque)

            eventos.append(Evento(
                titulo=titulo,
                fuente="buenosaires.gob.ar",
                categoria=normalizar_categoria(texto_bloque, titulo, "buenosaires.gob.ar"),
                fecha_texto=texto_bloque[:80],
                fecha=fecha,
                horario=horario,
                gratis="gratis" in texto_bloque.lower() or "libre" in texto_bloque.lower(),
                url=href if href.startswith("http") else f"https://buenosaires.gob.ar{href}",
            ))
    return eventos


def fetch_pogo_finde() -> list[Evento]:
    """
    Parsea pogo.ar separando limpiamente título, lugar, horario y precio,
    evitando que los textos auxiliares contaminen el título.
    """
    url = "https://pogo.ar/ciudad/caba/este-finde/"
    soup = fetch_soup(url)
    eventos = []

    for link in soup.select("a[href*='/evento/']"):
        href = link.get("href", "")
        full_url = href if href.startswith("http") else f"https://pogo.ar{href}"

        m_fecha = re.search(r"(\d{4})-(\d{2})-(\d{2})/?$", href)
        fecha = (
            datetime(int(m_fecha.group(1)), int(m_fecha.group(2)), int(m_fecha.group(3)))
            if m_fecha else None
        )

        # Inspeccionamos cada fragmento de texto hijo del enlace por separado
        fragmentos = [s.strip() for s in link.stripped_strings if s.strip()]
        if not fragmentos:
            continue

        horario = ""
        precio = ""
        gratis = False
        textos_utiles = []

        for frag in fragmentos:
            frag_norm = re.sub(r"\s+", " ", frag).strip()
            frag_low = frag_norm.lower()

            # Descartar separadores y etiquetas redundantes
            if frag_norm in ("·", "|", "-", "•"):
                continue
            if frag_low in ("caba", "capital federal", "buenos aires"):
                continue
            # Fecha corta ej: "4 dic" o "12 ene"
            if re.match(r"^\d{1,2}\s+[a-záéíóú]{3,4}\.?$", frag_low):
                continue
            # Cuenta regresiva ej: "En 4 días", "Hoy", "Mañana"
            if re.match(r"^(?:en\s+\d+\s+d[ií]as?|hoy|mañana)$", frag_low):
                continue
            # Horario ej: "23:59 hs"
            m_hr = re.match(r"^(\d{1,2}:\d{2})\s*(?:hs?|hrs?)?$", frag_low)
            if m_hr:
                horario = _extraer_horario(m_hr.group(1))
                continue
            # Precio ej: "Desde $ 8.000" o "Gratis"
            if "gratis" in frag_low or "entrada libre" in frag_low:
                gratis = True
                continue
            if re.match(r"^(?:desde\s*)?\$\s*[\d.,]+", frag_low):
                precio = frag_norm
                continue

            textos_utiles.append(frag_norm)

        # Fallback por si toda la tarjeta vino en un único nodo de texto plano
        if len(textos_utiles) == 1:
            unico = textos_utiles[0]
            if not horario:
                horario = _extraer_horario(unico)
            m_p = re.search(r"(Desde\s*\$\s*[\d.,]+)", unico, re.I)
            if m_p and not precio:
                precio = m_p.group(1)
            limpio = re.sub(r"^\d{1,2}\s+[a-záéíóú]{3,4}\b", "", unico, flags=re.I)
            limpio = re.sub(r"\bEn\s+\d+\s+d[ií]as?\b", "", limpio, flags=re.I)
            limpio = re.sub(r"\b\d{1,2}:\d{2}\s*(?:hs?|hrs?)?\b", "", limpio, flags=re.I)
            limpio = re.sub(r"·?\s*Desde\s*\$\s*[\d.,]+", "", limpio, flags=re.I)
            limpio = re.sub(r"·?\s*CABA\b", "", limpio, flags=re.I)
            limpio = re.sub(r"\s*·\s*", " · ", limpio).strip(" ·-")
            titulo = limpio
            lugar = ""
        elif len(textos_utiles) >= 2:
            titulo = textos_utiles[0]
            lugar = textos_utiles[1]
        else:
            continue

        if not titulo:
            continue

        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="pogo.ar",
            categoria=normalizar_categoria("", titulo, "pogo.ar"),
            fecha=fecha,
            horario=horario,
            lugar=lugar[:90],
            precio=precio,
            gratis=gratis,
            url=full_url,
        ))
    return eventos


def fetch_limones() -> list[Evento]:
    url = "https://limones.ar/"
    soup = fetch_soup(url)
    eventos = []

    for link in soup.select("a[href*='/recital/']"):
        titulo = link.get_text(strip=True)
        href = link.get("href", "")
        if not titulo:
            continue

        full_url = href if href.startswith("http") else f"https://limones.ar{href}"
        m_fecha = re.search(r"-(\d{4})-(\d{2})-(\d{2})(?:-[A-Za-z0-9]+)?$", href)
        fecha = (
            datetime(int(m_fecha.group(1)), int(m_fecha.group(2)), int(m_fecha.group(3)))
            if m_fecha else None
        )

        contenedor = link.find_parent(["li", "article", "div"]) or link.parent
        texto_ctx = contenedor.get_text(" | ", strip=True) if contenedor else ""
        horario = _extraer_horario(texto_ctx)

        # Intentar extraer sala si aparece separada en el contenedor
        lugar = ""
        if contenedor:
            partes = [p.strip() for p in texto_ctx.split("|") if p.strip() and p.strip() != titulo]
            for p in partes:
                if not re.match(r"^\d{1,2}[/-]\d{1,2}", p) and not re.match(r"^\d{1,2}:\d{2}", p) and len(p) < 60:
                    lugar = p
                    break

        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="limones.ar",
            fecha=fecha,
            horario=horario,
            lugar=lugar,
            categoria="Música y Recitales",
            url=full_url,
        ))
    return eventos


def fetch_turismo_semana() -> list[Evento]:
    url = "https://turismo.buenosaires.gob.ar/es/node/72732"
    soup = fetch_soup(url)
    hoy = ahora_ba()
    eventos = []

    for bloque in soup.select("div, article"):
        texto = bloque.get_text(" | ", strip=True)
        if "¿Cuándo?" not in texto or "¿Dónde?" not in texto:
            continue
        m_cuando = re.search(r"¿Cuándo\?\s*([^|]+)", texto)
        m_donde = re.search(r"¿Dónde\?\s*([^|]+)", texto)
        titulo_tag = bloque.find(["h2", "h3", "strong"])
        if not titulo_tag:
            continue

        titulo = titulo_tag.get_text(strip=True)[:130]
        cuando_txt = m_cuando.group(1).strip() if m_cuando else ""
        link_tag = bloque.find("a", href=True)
        href = link_tag["href"] if link_tag else url
        if href and not href.startswith("http"):
            href = f"https://turismo.buenosaires.gob.ar{href}"

        eventos.append(Evento(
            titulo=titulo,
            fuente="turismo.buenosaires.gob.ar",
            categoria=normalizar_categoria(texto[:120], titulo, "turismo.buenosaires.gob.ar"),
            fecha_texto=cuando_txt,
            fecha=_primer_dia_de_texto_fecha(cuando_txt, hoy) if cuando_txt else None,
            horario=_extraer_horario(cuando_txt),
            lugar=m_donde.group(1).strip() if m_donde else "",
            gratis="GRATIS" in texto.upper(),
            url=href or url,
        ))
    return eventos


def fetch_bombo() -> list[Evento]:
    url = "https://wearebombo.com/eventos/ar"
    soup = fetch_soup(url)
    hoy = ahora_ba()
    eventos = []

    for link in soup.select("a[href*='/evento/']"):
        texto = link.get_text(" ", strip=True)
        href = link.get("href", "")
        if "CABA" not in texto.upper() and "CIUDAD AUTÓNOMA" not in texto.upper():
            continue

        m_fecha = re.search(r"\b([A-Za-zÁÉÍÓÚáéíóú]{3})\s+(\d{1,2})\b", texto)
        fecha = None
        if m_fecha and m_fecha.group(1).lower() in MESES_ABREV:
            mes = MESES_ABREV[m_fecha.group(1).lower()]
            dia = int(m_fecha.group(2))
            anio = hoy.year if mes >= hoy.month else hoy.year + 1
            try:
                fecha = datetime(anio, mes, dia)
            except ValueError:
                fecha = None

        horario = _extraer_horario(texto)
        titulo_limpio = re.sub(r"\b[A-ZÁÉÍÓÚ]{3}\s+\d{1,2}\b", "", texto).strip()

        eventos.append(Evento(
            titulo=titulo_limpio[:130] or texto[:130],
            fuente="wearebombo.com",
            categoria="Fiestas y Electrónica",
            fecha=fecha,
            horario=horario,
            lugar="CABA",
            url=href if href.startswith("http") else f"https://wearebombo.com{href}",
        ))
    return eventos


def fetch_complejo_teatral() -> list[Evento]:
    url = "https://complejoteatral.gob.ar/agenda/"
    soup = fetch_soup(url)
    hoy = ahora_ba()
    eventos = []

    for h2 in soup.select("h2"):
        titulo = h2.get_text(strip=True)
        if not titulo or titulo.lower() in ("agenda ctba",):
            continue

        anterior = h2.find_previous(string=True)
        texto_sala = anterior.strip() if anterior else ""

        bloque_siguiente = h2.find_next(["p", "div"])
        texto_horario = bloque_siguiente.get_text(" ", strip=True) if bloque_siguiente else ""

        link_info = h2.find_next("a", string=re.compile(r"\+ info|Más información", re.I))
        href = link_info.get("href", "") if link_info else ""
        if href and not href.startswith("http"):
            href = f"https://complejoteatral.gob.ar{href}"

        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="complejoteatral.gob.ar",
            categoria="Teatro y Artes Escénicas",
            fecha_texto=texto_horario[:100],
            fecha=_primer_dia_de_texto_fecha(texto_horario, hoy),
            horario=_extraer_horario(texto_horario),
            lugar=texto_sala[:80],
            url=href or url,
        ))
    return eventos


def fetch_alternativa_teatral(terminos: list[str] | None = None) -> list[Evento]:
    if terminos is None:
        terminos = ["teatro", "obra", "danza", "muestra"]

    eventos = []
    for termino in terminos:
        url = f"https://www.alternativateatral.com/buscar.asp?objetivo=obras&texto={termino}"
        try:
            soup = fetch_soup(url)
        except Exception:
            continue

        for link in soup.select("a[href*='/obra']"):
            titulo = link.get_text(strip=True)
            href = link.get("href", "")
            if not titulo or "obra" not in href:
                continue
            bloque = link.find_parent("li") or link.find_parent()
            texto_bloque = bloque.get_text(" | ", strip=True) if bloque else ""
            m_sala = re.search(r"En cartelera en ([^|]+)", texto_bloque)

            eventos.append(Evento(
                titulo=titulo[:130],
                fuente="alternativateatral.com",
                categoria="Teatro y Artes Escénicas",
                lugar=m_sala.group(1).strip() if m_sala else "",
                fecha=None,
                url=href if href.startswith("http") else f"https://www.alternativateatral.com{href}",
            ))
    return eventos


def fetch_turismo_findexxl() -> list[Evento]:
    url = "https://turismo.buenosaires.gob.ar/es/findexxl/BuenosAiresCultural"
    soup = fetch_soup(url)
    hoy = ahora_ba()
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
        cuando_txt = m_cuando.group(1).strip() if m_cuando else ""

        link_tag = bloque.find("a", href=True)
        href = link_tag["href"] if link_tag else url
        if href and not href.startswith("http"):
            href = f"https://turismo.buenosaires.gob.ar{href}"

        titulo = titulo_tag.get_text(strip=True)[:130]
        eventos.append(Evento(
            titulo=titulo,
            fuente="turismo.buenosaires.gob.ar",
            categoria=normalizar_categoria(texto[:120], titulo, "turismo.buenosaires.gob.ar"),
            fecha_texto=cuando_txt,
            fecha=_primer_dia_de_texto_fecha(cuando_txt, hoy) if cuando_txt else None,
            horario=_extraer_horario(cuando_txt),
            lugar=m_donde.group(1).strip() if m_donde else "",
            gratis="GRATIS" in texto.upper(),
            url=href or url,
        ))
    return eventos


def dedupe(eventos: list[Evento]) -> list[Evento]:
    vistos: dict[str, Evento] = {}
    for e in eventos:
        clave = e.clave_dedupe()
        if not clave:
            continue
        if clave not in vistos:
            vistos[clave] = e
        else:
            # Si el duplicado tiene horario o lugar y el guardado no, enriquecemos
            existente = vistos[clave]
            if not existente.horario and e.horario:
                existente.horario = e.horario
            if not existente.lugar and e.lugar:
                existente.lugar = e.lugar
            if e.gratis:
                existente.gratis = True
    return list(vistos.values())


def filtrar_semana(eventos: list[Evento], dias: int = 7) -> list[Evento]:
    hoy = ahora_ba().replace(hour=0, minute=0, second=0, microsecond=0)
    limite = hoy + timedelta(days=dias)
    return [e for e in eventos if e.fecha and hoy <= e.fecha <= limite]


def formato_dia_es(fecha: datetime) -> str:
    """Devuelve 'Lun 01/12' usando exclusivamente abreviaturas en español."""
    return f"{DIAS_SEMANA[fecha.weekday()]} {fecha.strftime('%d/%m')}"


def _badge_categoria_clase(cat: str) -> str:
    estilos = {
        "Música y Recitales": "bg-violet-500/15 text-violet-700 dark:text-violet-300 border-violet-500/30",
        "Fiestas y Electrónica": "bg-fuchsia-500/15 text-fuchsia-700 dark:text-fuchsia-300 border-fuchsia-500/30",
        "Teatro y Artes Escénicas": "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30",
        "Arte y Exposiciones": "bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30",
        "Cine y Audiovisual": "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30",
        "Ferias y Gastronomía": "bg-orange-500/15 text-orange-700 dark:text-orange-300 border-orange-500/30",
    }
    return estilos.get(cat, "bg-slate-500/15 text-slate-700 dark:text-slate-300 border-slate-500/30")


def _render_tarjeta_evento(e: Evento, dia_iso: str) -> str:
    titulo_esc = html.escape(e.titulo, quote=True)
    lugar_esc = html.escape(e.lugar, quote=True)
    fuente_esc = html.escape(e.fuente, quote=True)
    cat_esc = html.escape(e.categoria or "Cultura y Paseos", quote=True)
    precio_esc = html.escape(e.precio, quote=True)
    url_esc = html.escape(e.url or "#", quote=True)
    search_blob = html.escape(
        f"{e.titulo} {e.lugar} {e.fuente} {e.categoria}".lower(),
        quote=True,
    )

    dia_label = formato_dia_es(e.fecha) if e.fecha else "En cartel"
    horario_html = (
        f'<span class="text-sm font-bold text-sky-600 dark:text-sky-400">{html.escape(e.horario)} hs</span>'
        if e.horario else
        '<span class="text-xs font-medium text-slate-400 dark:text-slate-500">Consultar hr</span>'
    )

    gratis_html = (
        '<span class="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold '
        'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">GRATIS</span>'
        if e.gratis else ""
    )

    precio_html = (
        f'<span class="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium '
        f'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">{precio_esc}</span>'
        if e.precio and not e.gratis else ""
    )

    lugar_html = (
        f'<span class="inline-flex items-center gap-1 text-xs text-slate-600 dark:text-slate-400">'
        f'<svg class="w-3.5 h-3.5 shrink-0 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">'
        f'<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"/>'
        f'<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"/></svg>'
        f'{lugar_esc}</span>'
        if e.lugar else ""
    )

    cat_clase = _badge_categoria_clase(e.categoria)

    return f"""
    <a href="{url_esc}" target="_blank" rel="noopener noreferrer"
       class="evento-card group block rounded-2xl bg-white dark:bg-slate-900/90 border border-slate-200/80 dark:border-slate-800 p-4 shadow-sm hover:shadow-md hover:border-sky-400/60 dark:hover:border-sky-500/50 transition-all duration-150 active:scale-[0.99]"
       data-dia="{dia_iso}"
       data-fuente="{fuente_esc}"
       data-categoria="{cat_esc}"
       data-gratis="{'1' if e.gratis else '0'}"
       data-search="{search_blob}">
      <div class="flex items-start gap-3.5">
        <div class="flex flex-col items-center justify-center min-w-[74px] px-2.5 py-2 rounded-xl bg-slate-100/90 dark:bg-slate-800/90 border border-slate-200/60 dark:border-slate-700/60 text-center shrink-0">
          <span class="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{dia_label}</span>
          {horario_html}
        </div>
        <div class="flex-1 min-w-0">
          <div class="flex items-start justify-between gap-2">
            <h3 class="text-base font-semibold text-slate-900 dark:text-slate-100 group-hover:text-sky-600 dark:group-hover:text-sky-400 transition-colors leading-snug">
              {titulo_esc}
            </h3>
            <svg class="w-4 h-4 shrink-0 text-slate-400 group-hover:text-sky-500 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-transform mt-1" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"/>
            </svg>
          </div>
          <div class="mt-1.5 flex flex-wrap items-center gap-2">
            {lugar_html}
            {gratis_html}
            {precio_html}
          </div>
          <div class="mt-2.5 flex flex-wrap items-center gap-1.5">
            <span class="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-medium border {cat_clase}">
              {cat_esc}
            </span>
            <span class="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-medium bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
              {fuente_esc}
            </span>
          </div>
        </div>
      </div>
    </a>"""


def generar_html(eventos: list[Evento], dias: int, obras_sin_fecha: list[Evento] | None = None) -> str:
    hoy = ahora_ba()
    eventos_ordenados = sorted(
        eventos,
        key=lambda e: (e.fecha or hoy, e.horario or "99:99", e.titulo.lower()),
    )

    # Agrupar por día calendario
    grupos_por_dia: dict[str, dict] = {}
    for e in eventos_ordenados:
        if not e.fecha:
            continue
        dia_iso = e.fecha.strftime("%Y-%m-%d")
        if dia_iso not in grupos_por_dia:
            efem_list = efemeride_del_dia(e.fecha, cantidad=1)
            grupos_por_dia[dia_iso] = {
                "fecha": e.fecha,
                "label": formato_dia_es(e.fecha),
                "efemeride": efem_list[0] if efem_list else "",
                "eventos": [],
            }
        grupos_por_dia[dia_iso]["eventos"].append(e)

    # Efemérides destacada de hoy (hasta 2 líneas)
    efemerides_hoy = efemeride_del_dia(hoy, cantidad=2)
    efemeride_hoy_html = ""
    if efemerides_hoy:
        items_ef = "".join(
            f'<li class="text-xs sm:text-sm text-slate-700 dark:text-slate-300 leading-relaxed">• {html.escape(line)}</li>'
            for line in efemerides_hoy
        )
        efemeride_hoy_html = f"""
        <div class="mt-4 rounded-2xl bg-gradient-to-r from-sky-500/10 via-indigo-500/10 to-violet-500/10 border border-sky-500/20 p-4">
          <div class="flex items-center justify-between gap-2 mb-1.5">
            <span class="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-sky-700 dark:text-sky-300">
              <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253"/>
              </svg>
              Efemérides · {formato_dia_es(hoy)}
            </span>
            <span class="text-[11px] text-slate-500 dark:text-slate-400">Fuente: Wikipedia</span>
          </div>
          <ul class="space-y-1">{items_ef}</ul>
        </div>"""

    # Opciones dinámicas para filtros
    todos_eventos = list(eventos_ordenados) + (obras_sin_fecha[:40] if obras_sin_fecha else [])
    fuentes_unicas = sorted({e.fuente for e in todos_eventos if e.fuente})
    categorias_unicas = sorted({e.categoria or "Cultura y Paseos" for e in todos_eventos})

    pills_dias = [
        '<button type="button" data-dia-btn="ALL" class="dia-pill active px-3.5 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap bg-sky-600 text-white shadow-sm transition">Todos los días</button>'
    ]
    for dia_iso, info in grupos_por_dia.items():
        pills_dias.append(
            f'<button type="button" data-dia-btn="{dia_iso}" class="dia-pill px-3.5 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:border-sky-400 transition">'
            f'{info["label"]} <span class="opacity-65">({len(info["eventos"])})</span></button>'
        )
    if obras_sin_fecha:
        pills_dias.append(
            f'<button type="button" data-dia-btn="sin-fecha" class="dia-pill px-3.5 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:border-sky-400 transition">'
            f'En cartel <span class="opacity-65">({min(len(obras_sin_fecha), 40)})</span></button>'
        )

    opts_fuentes = ['<option value="ALL">Todas las webs</option>'] + [
        f'<option value="{html.escape(f, quote=True)}">{html.escape(f)}</option>'
        for f in fuentes_unicas
    ]
    opts_categorias = ['<option value="ALL">Todos los tipos</option>'] + [
        f'<option value="{html.escape(c, quote=True)}">{html.escape(c)}</option>'
        for c in categorias_unicas
    ]

    # Secciones por día
    secciones_dias = []
    for dia_iso, info in grupos_por_dia.items():
        tarjetas_html = "\n".join(_render_tarjeta_evento(e, dia_iso) for e in info["eventos"])
        ef_dia_html = (
            f'<p class="mt-1 text-xs text-slate-500 dark:text-slate-400 italic">📜 {html.escape(info["efemeride"])} <span class="not-italic opacity-75">(Wikipedia)</span></p>'
            if info["efemeride"] else ""
        )
        secciones_dias.append(f"""
        <section class="dia-grupo mb-8" data-dia="{dia_iso}">
          <div class="mb-3 pb-2 border-b border-slate-200 dark:border-slate-800">
            <div class="flex items-center justify-between">
              <h2 class="text-lg font-bold text-slate-900 dark:text-white tracking-tight">{info["label"]}</h2>
              <span class="dia-contador text-xs font-medium px-2.5 py-0.5 rounded-full bg-slate-200/70 dark:bg-slate-800 text-slate-600 dark:text-slate-400">{len(info["eventos"])} eventos</span>
            </div>
            {ef_dia_html}
          </div>
          <div class="space-y-3">
            {tarjetas_html}
          </div>
        </section>""")

    # Sección teatro en cartelera sin fecha exacta
    seccion_sin_fecha = ""
    if obras_sin_fecha:
        tope_obras = obras_sin_fecha[:40]
        tarjetas_obras = "\n".join(_render_tarjeta_evento(o, "sin-fecha") for o in tope_obras)
        seccion_sin_fecha = f"""
        <section class="dia-grupo mt-10 mb-8" data-dia="sin-fecha">
          <div class="mb-3 pb-2 border-b border-slate-200 dark:border-slate-800">
            <div class="flex items-center justify-between">
              <h2 class="text-lg font-bold text-slate-900 dark:text-white tracking-tight">En cartelera (sin fecha puntual)</h2>
              <span class="dia-contador text-xs font-medium px-2.5 py-0.5 rounded-full bg-slate-200/70 dark:bg-slate-800 text-slate-600 dark:text-slate-400">{len(tope_obras)} obras</span>
            </div>
            <p class="mt-1 text-xs text-slate-500 dark:text-slate-400">Teatro independiente — consultar días y funciones en cada enlace.</p>
          </div>
          <div class="space-y-3">
            {tarjetas_obras}
          </div>
        </section>"""

    total_inicial = len(todos_eventos)

    return f"""<!doctype html>
<html lang="es" class="scroll-smooth">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agenda Cultural — Buenos Aires</title>
<script src="https://cdn.tailwindcss.com"></script>
<script>
  tailwind.config = {{
    darkMode: 'class',
    theme: {{
      extend: {{
        fontFamily: {{
          sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        }}
      }}
    }}
  }};
  if (localStorage.theme === 'dark' || (!('theme' in localStorage) && window.matchMedia('(prefers-color-scheme: dark)').matches)) {{
    document.documentElement.classList.add('dark');
  }}
</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
  .no-scrollbar::-webkit-scrollbar {{ display: none; }}
  .no-scrollbar {{ -ms-overflow-style: none; scrollbar-width: none; }}
</style>
</head>
<body class="bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 font-sans antialiased min-h-screen">

  <!-- Header Sticky -->
  <header class="sticky top-0 z-30 backdrop-blur-md bg-slate-50/85 dark:bg-slate-950/85 border-b border-slate-200/80 dark:border-slate-800/80">
    <div class="max-w-3xl mx-auto px-4 py-3.5 flex items-center justify-between gap-3">
      <div>
        <div class="flex items-center gap-2">
          <h1 class="text-lg sm:text-xl font-extrabold tracking-tight bg-gradient-to-r from-sky-600 to-indigo-600 dark:from-sky-400 dark:to-indigo-400 bg-clip-text text-transparent">
            Agenda Cultural BA
          </h1>
          <span class="px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded-full bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/20">
            CABA
          </span>
        </div>
        <p class="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
          Próximos {dias} días · Actualizado {hoy.strftime('%d/%m/%Y %H:%M')} ART
        </p>
      </div>

      <button id="theme-toggle" type="button" aria-label="Cambiar tema"
        class="p-2.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300 hover:border-sky-400 transition">
        <svg id="icon-sun" class="w-4 h-4 hidden dark:block" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z"/>
        </svg>
        <svg id="icon-moon" class="w-4 h-4 block dark:hidden" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z"/>
        </svg>
      </button>
    </div>
  </header>

  <main class="max-w-3xl mx-auto px-4 pb-16">
    {efemeride_hoy_html}

    <!-- Panel de Filtros -->
    <section class="mt-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 p-4 shadow-sm space-y-3.5">
      <!-- Buscador -->
      <div class="relative">
        <svg class="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
        </svg>
        <input id="filtro-texto" type="search" placeholder="Buscar artista, obra, lugar o palabra clave..."
          class="w-full pl-10 pr-4 py-2.5 text-sm rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 focus:outline-none focus:ring-2 focus:ring-sky-500/40 focus:border-sky-500 transition">
      </div>

      <!-- Pills de Días -->
      <div class="flex items-center gap-2 overflow-x-auto no-scrollbar pb-1">
        {''.join(pills_dias)}
      </div>

      <!-- Selectores Web, Tipo de Evento y Gratis -->
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        <select id="filtro-categoria" aria-label="Filtrar por tipo de evento"
          class="w-full px-3 py-2 text-xs sm:text-sm rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-200 focus:outline-none focus:border-sky-500">
          {''.join(opts_categorias)}
        </select>

        <select id="filtro-fuente" aria-label="Filtrar por web fuente"
          class="w-full px-3 py-2 text-xs sm:text-sm rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-200 focus:outline-none focus:border-sky-500">
          {''.join(opts_fuentes)}
        </select>

        <button id="filtro-gratis" type="button" aria-pressed="false"
          class="w-full px-3 py-2 text-xs sm:text-sm font-medium rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300 hover:border-emerald-400 transition flex items-center justify-center gap-1.5">
          <span>Solo eventos gratis</span>
        </button>
      </div>

      <!-- Barra de estado de resultados -->
      <div class="flex items-center justify-between pt-1 text-xs text-slate-500 dark:text-slate-400">
        <span id="contador-global">Mostrando {total_inicial} de {total_inicial} eventos</span>
        <button id="limpiar-filtros" type="button" class="hidden font-semibold text-sky-600 dark:text-sky-400 hover:underline">
          Limpiar filtros
        </button>
      </div>
    </section>

    <!-- Listado de Eventos -->
    <div id="contenedor-eventos" class="mt-6">
      {''.join(secciones_dias) if secciones_dias else '<p class="text-sm text-slate-500 py-8 text-center">No se encontraron eventos programados para esta semana.</p>'}
      {seccion_sin_fecha}
    </div>

    <!-- Estado vacío al filtrar -->
    <div id="sin-resultados" class="hidden text-center py-14 px-4">
      <p class="text-base font-semibold text-slate-700 dark:text-slate-300">No hay eventos que coincidan con esos filtros</p>
      <p class="text-xs text-slate-500 dark:text-slate-400 mt-1">Probá cambiando el día, la web o limpiando la búsqueda.</p>
      <button type="button" onclick="resetearFiltros()" class="mt-4 px-4 py-2 rounded-xl bg-sky-600 text-white text-xs font-semibold hover:bg-sky-500 transition">
        Restablecer filtros
      </button>
    </div>
  </main>

  <footer class="border-t border-slate-200 dark:border-slate-800/80 py-6 text-center text-xs text-slate-500 dark:text-slate-400">
    Agenda Cultural Buenos Aires · Efemérides por Wikipedia (CC BY-SA)
  </footer>

<script>
  // Toggle Dark / Light Mode
  document.getElementById('theme-toggle').addEventListener('click', () => {{
    const isDark = document.documentElement.classList.toggle('dark');
    localStorage.theme = isDark ? 'dark' : 'light';
  }});

  const estado = {{
    dia: 'ALL',
    fuente: 'ALL',
    categoria: 'ALL',
    gratis: false,
    texto: '',
  }};

  const tarjetas = Array.from(document.querySelectorAll('.evento-card'));
  const grupos = Array.from(document.querySelectorAll('.dia-grupo'));
  const diaBtns = Array.from(document.querySelectorAll('.dia-pill'));
  const selFuente = document.getElementById('filtro-fuente');
  const selCategoria = document.getElementById('filtro-categoria');
  const btnGratis = document.getElementById('filtro-gratis');
  const inputTexto = document.getElementById('filtro-texto');
  const contadorGlobal = document.getElementById('contador-global');
  const btnLimpiar = document.getElementById('limpiar-filtros');
  const boxSinResultados = document.getElementById('sin-resultados');

  function aplicarFiltros() {{
    let visiblesTotal = 0;

    tarjetas.forEach(card => {{
      const matchDia = estado.dia === 'ALL' || card.dataset.dia === estado.dia;
      const matchFuente = estado.fuente === 'ALL' || card.dataset.fuente === estado.fuente;
      const matchCat = estado.categoria === 'ALL' || card.dataset.categoria === estado.categoria;
      const matchGratis = !estado.gratis || card.dataset.gratis === '1';
      const matchTexto = !estado.texto || card.dataset.search.includes(estado.texto);

      const visible = matchDia && matchFuente && matchCat && matchGratis && matchTexto;
      card.classList.toggle('hidden', !visible);
      if (visible) visiblesTotal++;
    }});

    grupos.forEach(grupo => {{
      const visiblesEnGrupo = grupo.querySelectorAll('.evento-card:not(.hidden)').length;
      grupo.classList.toggle('hidden', visiblesEnGrupo === 0);
      const badge = grupo.querySelector('.dia-contador');
      if (badge) {{
        badge.textContent = visiblesEnGrupo === 1 ? '1 evento' : `${{visiblesEnGrupo}} eventos`;
      }}
    }});

    contadorGlobal.textContent = `Mostrando ${{visiblesTotal}} de ${{tarjetas.length}} eventos`;
    boxSinResultados.classList.toggle('hidden', visiblesTotal > 0 || tarjetas.length === 0);

    const hayFiltrosActivos = (
      estado.dia !== 'ALL' ||
      estado.fuente !== 'ALL' ||
      estado.categoria !== 'ALL' ||
      estado.gratis ||
      estado.texto !== ''
    );
    btnLimpiar.classList.toggle('hidden', !hayFiltrosActivos);
  }}

  diaBtns.forEach(btn => {{
    btn.addEventListener('click', () => {{
      estado.dia = btn.dataset.diaBtn;
      diaBtns.forEach(b => {{
        const activo = b === btn;
        b.classList.toggle('bg-sky-600', activo);
        b.classList.toggle('text-white', activo);
        b.classList.toggle('bg-white', !activo);
        b.classList.toggle('dark:bg-slate-800', !activo);
        b.classList.toggle('text-slate-700', !activo);
        b.classList.toggle('dark:text-slate-300', !activo);
      }});
      aplicarFiltros();
    }});
  }});

  selFuente.addEventListener('change', e => {{
    estado.fuente = e.target.value;
    aplicarFiltros();
  }});

  selCategoria.addEventListener('change', e => {{
    estado.categoria = e.target.value;
    aplicarFiltros();
  }});

  btnGratis.addEventListener('click', () => {{
    estado.gratis = !estado.gratis;
    btnGratis.setAttribute('aria-pressed', String(estado.gratis));
    btnGratis.classList.toggle('bg-emerald-500/15', estado.gratis);
    btnGratis.classList.toggle('border-emerald-500', estado.gratis);
    btnGratis.classList.toggle('text-emerald-700', estado.gratis);
    btnGratis.classList.toggle('dark:text-emerald-300', estado.gratis);
    aplicarFiltros();
  }});

  inputTexto.addEventListener('input', e => {{
    estado.texto = e.target.value.trim().toLowerCase();
    aplicarFiltros();
  }});

  function resetearFiltros() {{
    estado.dia = 'ALL';
    estado.fuente = 'ALL';
    estado.categoria = 'ALL';
    estado.gratis = false;
    estado.texto = '';

    selFuente.value = 'ALL';
    selCategoria.value = 'ALL';
    inputTexto.value = '';
    btnGratis.setAttribute('aria-pressed', 'false');
    btnGratis.classList.remove('bg-emerald-500/15', 'border-emerald-500', 'text-emerald-700', 'dark:text-emerald-300');

    diaBtns.forEach(b => {{
      const activo = b.dataset.diaBtn === 'ALL';
      b.classList.toggle('bg-sky-600', activo);
      b.classList.toggle('text-white', activo);
      b.classList.toggle('bg-white', !activo);
      b.classList.toggle('dark:bg-slate-800', !activo);
      b.classList.toggle('text-slate-700', !activo);
      b.classList.toggle('dark:text-slate-300', !activo);
    }});

    aplicarFiltros();
  }}

  btnLimpiar.addEventListener('click', resetearFiltros);
</script>
</body>
</html>"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dias", type=int, default=7)
    parser.add_argument("--out", default="reporte.html")
    args = parser.parse_args()

    fuentes = [
        ("quepasaen", fetch_quepasaen),
        ("gcba", lambda: fetch_gcba(paginas=2)),
        ("pogo", fetch_pogo_finde),
        ("limones", fetch_limones),
        ("turismo_semana", fetch_turismo_semana),
        ("bombo", fetch_bombo),
        ("complejo_teatral", fetch_complejo_teatral),
        ("turismo_findexxl", fetch_turismo_findexxl),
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

    try:
        obras_sin_fecha = dedupe(fetch_alternativa_teatral())
    except Exception as e:
        print(f"[aviso] alternativa_teatral falló, se omite esa fuente: {e}")
        obras_sin_fecha = []

    html_final = generar_html(eventos_semana, args.dias, obras_sin_fecha)

    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html_final)

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html_final)

    with open("eventos.json", "w", encoding="utf-8") as f:
        json.dump(
            [asdict(e) | {"fecha": e.fecha.isoformat() if e.fecha else None} for e in eventos_semana],
            f,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

    print(f"{len(eventos_semana)} eventos de {len(eventos)} totales -> {args.out}")


if __name__ == "__main__":
    main()
