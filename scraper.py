"""
Agenda Cultural — Buenos Aires
------------------------------
Scraper multi-fuente + geocodificador CABA. Los datos se insertan en plantilla.html,
que los muestra por día, en línea de tiempo, en calendario y en mapa.
"""

import os
import re
import html
import json
import time
import argparse
import unicodedata
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, asdict, replace
from typing import Optional
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

try:
    from zoneinfo import ZoneInfo
    TZ_BA = ZoneInfo("America/Argentina/Buenos_Aires")
except Exception:
    TZ_BA = timezone(timedelta(hours=-3))

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)   # el sitemap de Qué Hay

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-AR,es;q=0.9,en;q=0.8",
}

DIAS_NOMBRE_A_NUM = {
    "lunes": 0, "lun": 0,
    "martes": 1, "mar": 1,
    "miercoles": 2, "miércoles": 2, "mie": 2, "mié": 2,
    "jueves": 3, "jue": 3,
    "viernes": 4, "vie": 4,
    "sabado": 5, "sábado": 5, "sab": 5, "sáb": 5,
    "domingo": 6, "dom": 6,
}

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}

MESES_ABREV = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12,
}

# Diccionario de espacios culturales, salas, estadios y clubes de CABA
LUGARES_CABA: dict[str, tuple[float, float, str]] = {
    "under club": (-34.586, -58.4402, "Under Club (Palermo)"),
    "niceto club": (-34.5867, -58.4369, "Niceto Club (Palermo)"),
    "niceto bar": (-34.5869, -58.4371, "Niceto Bar (Palermo)"),
    "la tangente": (-34.5852, -58.4351, "La Tangente (Palermo)"),
    "makena": (-34.5855, -58.4378, "Makena Cantina Club (Palermo)"),
    "lucille": (-34.5841, -58.4342, "Club Lucille (Palermo)"),
    "thelonious": (-34.5819, -58.4235, "Thelonious Club (Palermo)"),
    "bebop club": (-34.5885, -58.4264, "Bebop Club (Palermo)"),
    "strummer bar": (-34.5879, -58.4344, "Strummer Bar (Palermo)"),
    "crobar": (-34.5712, -58.4198, "Crobar (Palermo)"),
    "mandarine park": (-34.5618, -58.4045, "Mandarine Park (Costanera)"),
    "punta carrasco": (-34.5641, -58.4022, "Punta Carrasco (Costanera)"),
    "moscu": (-34.5996, -58.4381, "Moscú Espacio Cultural (Villa Crespo)"),
    "moscú": (-34.5996, -58.4381, "Moscú Espacio Cultural (Villa Crespo)"),
    "planetario": (-34.5697, -58.4116, "Planetario Galileo Galilei (Palermo)"),
    "hipodromo de palermo": (-34.5679, -58.4238, "Hipódromo de Palermo"),
    "hipódromo de palermo": (-34.5679, -58.4238, "Hipódromo de Palermo"),
    "campo argentino de polo": (-34.5707, -58.4268, "Campo Argentino de Polo"),
    "malba": (-34.5768, -58.4034, "MALBA (Palermo)"),
    "movistar arena": (-34.5944, -58.4478, "Movistar Arena (Villa Crespo)"),
    "estadio obras": (-34.5453, -58.4581, "Estadio Obras Sanitarias (Núñez)"),
    "obras sanitarias": (-34.5453, -58.4581, "Estadio Obras Sanitarias (Núñez)"),
    "river plate": (-34.5453, -58.4498, "Estadio Monumental (Núñez)"),
    "monumental": (-34.5453, -58.4498, "Estadio Monumental (Núñez)"),
    "velez": (-34.6354, -58.5207, "Estadio Vélez Sarsfield (Liniers)"),
    "vélez": (-34.6354, -58.5207, "Estadio Vélez Sarsfield (Liniers)"),
    "ferro": (-34.6186, -58.4475, "Estadio Ferro (Caballito)"),
    "luna park": (-34.6022, -58.3686, "Estadio Luna Park (San Nicolás)"),
    "teatro colon": (-34.6011, -58.3831, "Teatro Colón (San Nicolás)"),
    "teatro colón": (-34.6011, -58.3831, "Teatro Colón (San Nicolás)"),
    "teatro san martin": (-34.6042, -58.3887, "Teatro San Martín (Corrientes)"),
    "teatro san martín": (-34.6042, -58.3887, "Teatro San Martín (Corrientes)"),
    "complejo teatral": (-34.6042, -58.3887, "Complejo Teatral de Buenos Aires"),
    "teatro regio": (-34.5815, -58.4468, "Teatro Regio (Colegiales)"),
    "teatro alvear": (-34.6041, -58.3901, "Teatro Presidente Alvear (Corrientes)"),
    "teatro de la ribera": (-34.6388, -58.3612, "Teatro de la Ribera (La Boca)"),
    "cine teatro el plata": (-34.6584, -58.5015, "Cine Teatro El Plata (Mataderos)"),
    "teatro gran rex": (-34.6034, -58.3788, "Teatro Gran Rex (Corrientes)"),
    "gran rex": (-34.6034, -58.3788, "Teatro Gran Rex (Corrientes)"),
    "teatro opera": (-34.6036, -58.3792, "Teatro Ópera (Corrientes)"),
    "teatro ópera": (-34.6036, -58.3792, "Teatro Ópera (Corrientes)"),
    "paseo la plaza": (-34.6044, -58.3899, "Paseo La Plaza (Corrientes)"),
    "teatro astros": (-34.6039, -58.3775, "Teatro Astros (Corrientes)"),
    "teatro metropolitan": (-34.6041, -58.3855, "Teatro Metropolitan (Corrientes)"),
    "teatro picadero": (-34.6052, -58.3924, "Teatro Picadero (Balvanera)"),
    "teatro maipo": (-34.6025, -58.3779, "Teatro Maipo (Microcentro)"),
    "teatro cervantes": (-34.5991, -58.3845, "Teatro Nacional Cervantes"),
    "teatro nacional cervantes": (-34.5991, -58.3845, "Teatro Nacional Cervantes"),
    "teatro coliseo": (-34.5964, -58.3818, "Teatro Coliseo (Retiro)"),
    "teatro vorterix": (-34.5801, -58.4510, "Teatro Vorterix (Colegiales)"),
    "vorterix": (-34.5801, -58.4510, "Teatro Vorterix (Colegiales)"),
    "groove": (-34.5808, -58.4216, "Groove (Palermo)"),
    "el teatro flores": (-34.6323, -58.4746, "El Teatro Flores"),
    "teatro flores": (-34.6323, -58.4746, "El Teatro Flores"),
    "uniclub": (-34.6032, -58.4136, "Uniclub (Abasto)"),
    "ciudad cultural konex": (-34.6054, -58.4109, "Ciudad Cultural Konex (Abasto)"),
    "konex": (-34.6054, -58.4109, "Ciudad Cultural Konex (Abasto)"),
    "el emergente": (-34.6024, -58.4148, "El Emergente (Abasto)"),
    "cafe vinilo": (-34.5962, -58.4281, "Café Vinilo (Villa Crespo)"),
    "café vinilo": (-34.5962, -58.4281, "Café Vinilo (Villa Crespo)"),
    "timbre 4": (-34.6224, -58.4158, "Timbre 4 (Boedo)"),
    "galpon de guevara": (-34.5882, -58.4495, "El Galpón de Guevara (Chacarita)"),
    "galpón de guevara": (-34.5882, -58.4495, "El Galpón de Guevara (Chacarita)"),
    "art media": (-34.5906, -58.4479, "C Complejo Art Media (Chacarita)"),
    "complejo art media": (-34.5906, -58.4479, "C Complejo Art Media (Chacarita)"),
    "centro cultural recoleta": (-34.5863, -58.3917, "Centro Cultural Recoleta"),
    "cc recoleta": (-34.5863, -58.3917, "Centro Cultural Recoleta"),
    "bellas artes": (-34.5839, -58.3931, "Museo Nacional de Bellas Artes (Recoleta)"),
    "palacio libertad": (-34.6033, -58.3698, "Palacio Libertad / ex CCK (San Nicolás)"),
    "centro cultural kirchner": (-34.6033, -58.3698, "Palacio Libertad / ex CCK"),
    "cck": (-34.6033, -58.3698, "Palacio Libertad / ex CCK"),
    "centro cultural borges": (-34.5993, -58.3748, "Centro Cultural Borges (Retiro)"),
    "centro cultural san martin": (-34.6053, -58.3883, "Centro Cultural San Martín"),
    "centro cultural san martín": (-34.6053, -58.3883, "Centro Cultural San Martín"),
    "usina del arte": (-34.6288, -58.3563, "Usina del Arte (La Boca)"),
    "fundacion proa": (-34.6394, -58.3619, "Fundación Proa (La Boca)"),
    "fundación proa": (-34.6394, -58.3619, "Fundación Proa (La Boca)"),
    "museo moderno": (-34.6214, -58.3702, "Museo Moderno (San Telmo)"),
    "museum live": (-34.6148, -58.3725, "Museum Live (San Telmo)"),
    "bahrein": (-34.6028, -58.3774, "Bahrein (Microcentro)"),
    "requiem": (-34.6085, -58.3812, "Réquiem Club (Monserrat)"),
    "réquiem": (-34.6085, -58.3812, "Réquiem Club (Monserrat)"),
    "espacio cendas": (-34.5979, -58.4252, "Auditorio Espacio Cendas (Villa Crespo)"),
    "borges 1975": (-34.5855, -58.4278, "Borges 1975 (Palermo)"),
    "arkham": (-34.5912, -58.4368, "Arkham Multiespacio (Palermo)"),
    "la trastienda": (-34.6126, -58.3712, "La Trastienda (San Telmo)"),
    "nd teatro": (-34.5988, -58.3815, "ND Teatro (Retiro)"),
    "auditorio belgrano": (-34.5621, -58.4564, "Auditorio de Belgrano"),
    "teatro astral": (-34.6042, -58.3891, "Teatro Astral (Corrientes)"),
    "teatro lola membrives": (-34.6043, -58.3912, "Teatro Lola Membrives (Corrientes)"),
    "teatro liceo": (-34.6091, -58.3865, "Teatro Liceo (Congreso)"),
    "sala siranush": (-34.5931, -58.4315, "Sala Siranush (Palermo)"),
    "deseo": (-34.5845, -58.4698, "Deseo Club (Chorroarín 1040)"),
    "cc matienzo": (-34.5861, -58.4422, "Club Cultural Matienzo (Villa Crespo)"),
    "club cultural matienzo": (-34.5861, -58.4422, "Club Cultural Matienzo (Villa Crespo)"),
}

# Coordenadas de los principales barrios de CABA como respaldo
BARRIOS_CABA: dict[str, tuple[float, float]] = {
    "palermo": (-34.5781, -58.4265),
    "recoleta": (-34.5875, -58.3972),
    "san telmo": (-34.6212, -58.3731),
    "villa crespo": (-34.5986, -58.4388),
    "chacarita": (-34.5875, -58.4535),
    "colegiales": (-34.5754, -58.4485),
    "belgrano": (-34.5627, -58.4582),
    "nunez": (-34.5446, -58.4628),
    "núñez": (-34.5446, -58.4628),
    "almagro": (-34.6095, -58.4215),
    "caballito": (-34.6186, -58.4422),
    "boedo": (-34.6298, -58.4168),
    "abasto": (-34.6038, -58.4115),
    "balvanera": (-34.6097, -58.4015),
    "san nicolas": (-34.6037, -58.3816),
    "san nicolás": (-34.6037, -58.3816),
    "microcentro": (-34.6035, -58.3765),
    "monserrat": (-34.6118, -58.3822),
    "retiro": (-34.5922, -58.3768),
    "puerto madero": (-34.6115, -58.3625),
    "la boca": (-34.6345, -58.3632),
    "barracas": (-34.6458, -58.3752),
    "flores": (-34.6285, -58.4625),
    "floresta": (-34.6282, -58.4845),
    "villa urquiza": (-34.5735, -58.4875),
    "saavedra": (-34.5542, -58.4885),
    "coglhan": (-34.5605, -58.4745),
    "coghlan": (-34.5605, -58.4745),
    "villa devoto": (-34.6005, -58.5125),
    "villa del parque": (-34.6048, -58.4915),
    "paternal": (-34.5975, -58.4685),
    "la paternal": (-34.5975, -58.4685),
    "parque chacabuco": (-34.6355, -58.4425),
    "parque patricios": (-34.6378, -58.4015),
    "constitucion": (-34.6278, -58.3815),
    "constitución": (-34.6278, -58.3815),
    "san cristobal": (-34.6235, -58.3985),
    "san cristóbal": (-34.6235, -58.3985),
    "liniers": (-34.6442, -58.5215),
    "mataderos": (-34.6585, -58.5025),
    "costanera": (-34.5612, -58.4045),
}


def ahora_ba() -> datetime:
    """Devuelve datetime actual en hora oficial de Buenos Aires (naive para comparaciones)."""
    return datetime.now(TZ_BA).replace(tzinfo=None)


MAX_REINTENTOS = 3


def fetch_soup(url: str, timeout: int = 20) -> BeautifulSoup:
    """
    Descarga una página y fuerza UTF-8 cuando el servidor omite charset,
    evitando caracteres corruptos (mojibake) como 'Â·' o 'dÃas'.
    Si el sitio pide esperar (429), respeta Retry-After y reintenta.
    """
    for _ in range(MAX_REINTENTOS):
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        if resp.status_code != 429:
            break
        espera = resp.headers.get("Retry-After", "")
        time.sleep(min(int(espera) if espera.isdigit() else 10, 60) + 1)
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


def limpiar_lugar(texto: str) -> str:
    """Limpia nombres de salas/lugares y descarta basura como '.', '-', 'CABA' suelto."""
    if not texto:
        return ""
    s = re.sub(r"\s+", " ", texto).strip(" ·|-•,.;:/")
    s = re.sub(r"(?<!\bde)(?<!\bde ),?\s*(?:CABA|Capital Federal|Ciudad Autónoma de Buenos Aires|Buenos Aires|Argentina)$", "", s, flags=re.I).strip(" ·|-•,.;:/")
    # Si solo contiene signos de puntuación o tiene menos de 2 letras/números, descartar
    if len(re.sub(r"[^a-zA-Z0-9áéíóúÁÉÍÓÚñÑ]", "", s)) < 2:
        return ""
    return s[:95]


def _sin_acentos(texto: str) -> str:
    base = unicodedata.normalize("NFKD", (texto or "").lower())
    return "".join(c for c in base if not unicodedata.combining(c))


# Se evalúan en orden, sobre texto sin acentos y por palabra completa (plural opcional).
# Un "*" al final busca por prefijo.
CATEGORIAS_PALABRAS: list[tuple[str, tuple[str, ...]]] = [
    ("Fiestas y Electrónica", (
        "rave", "electronica", "techno", "house", "dj", "fiesta", "cachengue", "bresh",
    )),
    ("Teatro y Artes Escénicas", (
        "teatro", "stand up", "stand-up", "standup", "comedy", "comedia", "obra", "danza",
        "escenic*", "dramaturgia", "ballet", "musical", "unipersonal", "impro",
    )),
    ("Música y Recitales", (
        "recital", "recitales", "concierto", "musica", "banda", "show en vivo", "jazz", "rock",
        "folklore", "tango", "milonga", "tributo", "sinfonica", "orquesta", "acustico", "opera",
    )),
    ("Cine y Audiovisual", (
        "cine", "pelicula", "proyeccion*", "audiovisual", "audiovisuales", "documental",
        "documentales", "cortometraje",
    )),
    ("Ferias y Gastronomía", (
        "feria", "gastronom*", "degustacion*", "mercado", "comida", "cafe", "vino", "cerveza",
    )),
    ("Charlas, Talleres y Literatura", (
        "taller", "talleres", "charla", "conferencia", "literatura", "libro", "lectura",
        "poesia", "visita guiada", "recorrido",
    )),
    ("Arte y Exposiciones", (
        "muestra", "exposicion*", "museo", "galeria", "fotogaleria", "arte", "fotografia",
        "pintura", "escultura", "instalacion*", "inmersiv*",
    )),
]

CATEGORIA_POR_FUENTE = {
    "teatrocolon.org.ar": "Música y Recitales",
    "wearebombo.com": "Fiestas y Electrónica",
    "pogo.ar": "Música y Recitales",
    "limones.ar": "Música y Recitales",
    "complejoteatral.gob.ar": "Teatro y Artes Escénicas",
    "alternativateatral.com": "Teatro y Artes Escénicas",
}


def _categoria_por_palabras(texto: str) -> str:
    # "Arte y cultura" es la etiqueta genérica del GCBA: no aporta información
    norm = _sin_acentos(texto).replace("arte y cultura", " ")
    for categoria, palabras in CATEGORIAS_PALABRAS:
        for palabra in palabras:
            patron = re.escape(palabra[:-1]) if palabra.endswith("*") else re.escape(palabra) + r"s?\b"
            if re.search(r"\b" + patron, norm):
                return categoria
    return ""


def normalizar_categoria(raw_cat: str = "", titulo: str = "", fuente: str = "") -> str:
    """Unifica categorías heterogéneas: manda la etiqueta de la web, luego el título y por último la fuente."""
    # El GCBA junta dos categorías en una etiqueta: es feria solo si lo dice el título
    if "ferias y exposiciones" in raw_cat.lower():
        if "celebra" in titulo.lower():   # "BA Celebra Italia": ferias de colectividades
            return "Ferias y Gastronomía"
        return _categoria_por_palabras(titulo) or "Arte y Exposiciones"
    return (
        _categoria_por_palabras(raw_cat)
        or _categoria_por_palabras(titulo)
        or CATEGORIA_POR_FUENTE.get(fuente, "Cultura y Paseos")
    )


@dataclass
class Evento:
    titulo: str
    fuente: str
    categoria: str = ""
    fecha_texto: str = ""
    fecha: Optional[datetime] = None
    horario: str = ""
    lugar: str = ""
    direccion: str = ""
    barrio: str = ""
    precio: str = ""
    gratis: bool = False
    pago: bool = False   # la fuente dice que se paga, pero no cuánto
    entradas: str = ""   # enlace a la ticketera
    gratis_hasta: str = ""   # "Gratis hasta las 2:00"; después se paga
    url: str = ""
    lat: Optional[float] = None
    lng: Optional[float] = None
    ubicacion_aprox: bool = False

    def clave_titulo(self) -> str:
        return re.sub(r"[^a-z0-9]+", "", _sin_acentos(self.titulo))[:42]


def _extraer_horario(texto: str) -> str:
    """Extrae horarios como '20:30', '20.30 h', '23:00 hs' o '20 h'."""
    if not texto:
        return ""
    m = re.search(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\s*(?:hs?|hrs?)?\b", texto, re.I)
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    m_hora_sola = re.search(r"\b([01]?\d|2[0-3])(?:\s+a\s+\d{1,2})?\s*(?:horas?|hs|hrs|h)\b", texto, re.I)
    if m_hora_sola:
        return f"{int(m_hora_sola.group(1)):02d}:00"
    return ""


def _extraer_precio(texto: str) -> tuple[str, bool]:
    """Detecta si es gratis o extrae el precio en pesos ($ 8.000, Desde $15.000)."""
    if not texto:
        return "", False
    low = texto.lower()
    if any(w in low for w in ("gratis", "entrada libre", "libre y gratuita", "sin costo", "gratuito", "gratuita")):
        return "", True
    m = re.search(r"((?:desde\s*)?\$\s*[\d.,]+)", texto, re.I)
    if m:
        precio = re.sub(r"\s+", " ", m.group(1)).strip()
        return precio, False
    return "", False


def _fecha_cercana(dia: int, mes: int, hoy: datetime) -> datetime:
    """Elige el año que deja la fecha más razonable respecto de hoy (cruce diciembre/enero)."""
    f = datetime(hoy.year, mes, dia)
    if f < hoy - timedelta(days=60):
        return f.replace(year=hoy.year + 1)
    if f > hoy + timedelta(days=300):
        return f.replace(year=hoy.year - 1)
    return f


_RE_DIA_SEMANA = r"(lunes|martes|miercoles|jueves|viernes|sabado|domingo)s?"


def _dias_de_semana(texto_norm: str) -> set[int]:
    """'martes a viernes. domingos' -> {1, 2, 3, 4, 6}. Espera texto sin acentos."""
    # "mar" se omite: casi siempre es el sustantivo y no la abreviatura de martes
    dias = {
        num for nombre, num in DIAS_NOMBRE_A_NUM.items()
        if nombre != "mar" and re.search(rf"\b{nombre}s?\b", texto_norm)
    }
    for ini, fin in re.findall(rf"\b{_RE_DIA_SEMANA}\s+a\s+{_RE_DIA_SEMANA}\b", texto_norm):
        actual, ultimo = DIAS_NOMBRE_A_NUM[ini], DIAS_NOMBRE_A_NUM[fin]
        while actual != ultimo:
            dias.add(actual)
            actual = (actual + 1) % 7
    return dias


def _primer_dia_de_texto_fecha(texto: str, hoy: datetime, relativas: bool = True) -> Optional[datetime]:
    """
    Parsea fechas y rangos en español. Las fechas explícitas tienen prioridad sobre
    los días recurrentes, y estos sobre 'hoy' / 'mañana':
      - 'Del 28 de noviembre al 5 de diciembre' (si hoy está dentro del rango, devuelve hoy)
      - 'Viernes 4, sábado 5 y domingo 6 de diciembre', '4 y 5 de diciembre', '8 de mayo'
      - 'Desde el 21 de enero. Jueves a sábados' (ya estrenado: próximo día de función)
      - 'Jueves a domingos', 'Todos los viernes', 'Sábados por la mañana'
      - 'HOY', 'MAÑANA' (se ignoran con relativas=False)
    """
    if not texto:
        return None
    # "viernes 4 al domingo 6 de diciembre" -> "4 al 6 de diciembre"
    norm = re.sub(rf"\b{_RE_DIA_SEMANA}\s+(?=\d)", "", _sin_acentos(texto))
    hoy_base = hoy.replace(hour=0, minute=0, second=0, microsecond=0)
    dias = _dias_de_semana(norm)

    def primer_dia_del_rango(ini: datetime, fin: datetime) -> datetime:
        dia = max(ini, hoy_base)
        while dia <= fin:
            if not dias or dia.weekday() in dias:
                return dia
            dia += timedelta(days=1)
        return ini

    # 1) Rango entre dos meses: "del 28 de noviembre al 6 de diciembre"
    m = re.search(r"(\d{1,2})\s+de\s+([a-z]+)\s+(?:al|hasta(?:\s+el)?)\s+(\d{1,2})\s+de\s+([a-z]+)", norm)
    if m and MESES.get(m.group(2)) and MESES.get(m.group(4)):
        d1, mes1, d2, mes2 = int(m.group(1)), MESES[m.group(2)], int(m.group(3)), MESES[m.group(4)]
        try:
            for anio in (hoy_base.year - 1, hoy_base.year):
                ini, fin = datetime(anio, mes1, d1), datetime(anio + (mes2 < mes1), mes2, d2)
                if ini <= hoy_base <= fin:
                    return primer_dia_del_rango(ini, fin)
            ini = _fecha_cercana(d1, mes1, hoy_base)
            return primer_dia_del_rango(ini, datetime(ini.year + (mes2 < mes1), mes2, d2))
        except ValueError:
            pass

    # 2) Fecha, lista o rango en un mes: "4, 5 y 6 de diciembre" / "del 2 al 8 de diciembre"
    ya_estreno = False
    m = re.search(r"((?:\d{1,2}\s*(?:,|y|al|a)\s*)*\d{1,2})\s+de\s+([a-z]+)", norm)
    if m and MESES.get(m.group(2)):
        fechas = []
        for d in re.findall(r"\d{1,2}", m.group(1)):
            try:
                fechas.append(_fecha_cercana(int(d), MESES[m.group(2)], hoy_base))
            except ValueError:
                continue
        if fechas:
            if "al" in m.group(1) and len(fechas) >= 2:
                return primer_dia_del_rango(fechas[0], fechas[-1])
            ya_estreno = fechas[0] < hoy_base and bool(
                re.search(r"(?:desde\s+el|a\s+partir\s+del)\s*$", norm[:m.start()])
            )
            if not ya_estreno:
                return next((f for f in fechas if f >= hoy_base), fechas[0])

    # 3) Días recurrentes: "Jueves a domingos", "Viernes y sábados"
    for offset in range(7):
        candidata = hoy_base + timedelta(days=offset)
        if candidata.weekday() in dias:
            return candidata

    # 4) Relativas. "por la mañana" es un momento del día, no el día siguiente
    if ya_estreno or (relativas and re.search(r"\bhoy\b", norm)):
        return hoy_base
    if relativas and re.search(r"(?<!\bla )\bmanana\b", norm):
        return hoy_base + timedelta(days=1)
    return None


def expandir_fechas(eventos: list["Evento"], hoy: datetime, dias: int) -> list["Evento"]:
    """Convierte 'del 4 al 8 de enero' o 'sábados y domingos' en una función por cada día del período."""
    hoy = hoy.replace(hour=0, minute=0, second=0, microsecond=0)
    ventana = [hoy + timedelta(days=n) for n in range(dias + 1)]
    resultado = []
    for ev in eventos:
        fechas = [
            d for d in ventana if _primer_dia_de_texto_fecha(ev.fecha_texto, d, relativas=False) == d
        ] if ev.fecha_texto else []
        resultado += [replace(ev, fecha=d) for d in fechas] or [ev]
    return resultado


def _texto_de(nodo, selector: str) -> str:
    hallado = nodo.select_one(selector)
    return re.sub(r"\s+", " ", hallado.get_text(" ", strip=True)).strip() if hallado else ""


def _parsear_listado_pogo(soup: BeautifulSoup) -> list[Evento]:
    """Tarjetas 'tarjeta-show' de los listados de pogo.ar (título, sala y fecha)."""
    eventos = []
    for link in soup.select("a[href*='/evento/']"):
        href = link.get("href", "")
        titulo = _texto_de(link, ".tj-titulo, .tj-nombre")
        if not titulo:
            continue

        fecha = None
        m_fecha = re.search(r"(\d{4})-(\d{2})-(\d{2})/?$", href)
        if m_fecha:
            try:
                fecha = datetime(*map(int, m_fecha.groups()))
            except ValueError:
                pass

        datos = _texto_de(link, ".tj-datos")
        precio, gratis = _extraer_precio(datos)
        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="pogo.ar",
            categoria=normalizar_categoria("", titulo, "pogo.ar"),
            fecha=fecha,
            horario=_extraer_horario(datos),
            lugar=limpiar_lugar(_texto_de(link, ".tj-lugar").split("·")[0]),
            precio=precio,
            gratis=gratis,
            url=href if href.startswith("http") else f"https://pogo.ar{href}",
        ))
    return eventos


POGO_CATEGORIAS = {
    "DanceEvent": "Fiestas y Electrónica",
    "MusicEvent": "Música y Recitales",
    "ComedyEvent": "Teatro y Artes Escénicas",
    "TheaterEvent": "Teatro y Artes Escénicas",
}


def _escape_json(m: re.Match) -> str:
    """Quita la barra de los escapes que JSON no admite (Passline escribe \\')."""
    return m.group(0) if m.group(1) in '"\\/bfnrtu' else m.group(1)


def _json_ld_evento(soup: BeautifulSoup) -> dict:
    """Devuelve el primer objeto schema.org de tipo evento de la página."""
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            datos = json.loads(re.sub(r"\\(.)", _escape_json, script.string or ""), strict=False)
        except ValueError:
            continue
        for item in datos if isinstance(datos, list) else [datos]:
            if isinstance(item, dict) and str(item.get("@type", "")).endswith("Event"):
                return item
    return {}


def _aplicar_ficha_pogo(ev: Evento, soup: BeautifulSoup) -> None:
    """Completa el evento con el JSON-LD de su ficha. Lo que la ficha no informa queda vacío."""
    datos = _json_ld_evento(soup)
    if not datos:
        return

    ev.titulo = (_texto_de(soup, "h1") or datos.get("name") or ev.titulo)[:130]
    inicio = datos.get("startDate") or ""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}))?", inicio)
    if m:
        ev.fecha = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        ev.horario = m.group(4) or ev.horario

    lugar = datos.get("location") or {}
    ev.lugar = limpiar_lugar(lugar.get("name") or "") or ev.lugar
    ev.direccion = limpiar_lugar((lugar.get("address") or {}).get("streetAddress") or "")
    coords = lugar.get("geo") or {}
    if coords.get("latitude") and coords.get("longitude"):
        ev.lat, ev.lng = float(coords["latitude"]), float(coords["longitude"])

    ev.entradas = (datos.get("offers") or {}).get("url") or ""
    precio = (datos.get("offers") or {}).get("price")
    if precio:
        ev.precio = f"Desde $ {float(precio):,.0f}".replace(",", ".")
    for texto in soup.stripped_strings:
        if texto.lower() == "más en":  # empiezan los eventos relacionados
            break
        if texto.lower() == "gratis":
            ev.gratis = True
        elif not ev.precio and re.fullmatch(r"(?:desde\s*)?\$\s*[\d.,]+", texto.strip(), re.I):
            ev.precio = texto.strip()

    ev.categoria = POGO_CATEGORIAS.get(datos["@type"]) or normalizar_categoria("", ev.titulo)


# pogo.ar corta las ráfagas de más de unas 30 fichas con un 429
PAUSA_POGO = 0.5


def fetch_pogo_finde(dias: int = 7) -> list[Evento]:
    """Listados de CABA en pogo.ar, con la ficha de cada evento del período."""
    por_url: dict[str, Evento] = {}
    errores = []
    for url in ("https://pogo.ar/ciudad/caba/este-finde/", "https://pogo.ar/ciudad/caba/"):
        try:
            for ev in _parsear_listado_pogo(fetch_soup(url)):
                por_url.setdefault(ev.url, ev)
        except requests.RequestException as exc:
            errores.append(exc)
    if errores and not por_url:
        raise errores[0]

    eventos = list(por_url.values())
    a_completar = filtrar_semana(eventos, dias) + [e for e in eventos if not e.fecha]

    fallidas = []
    for ev in a_completar:
        try:
            _aplicar_ficha_pogo(ev, fetch_soup(ev.url, timeout=12))
        except Exception as exc:
            fallidas.append(exc)
        time.sleep(PAUSA_POGO)
    if fallidas:
        print(f"[aviso] pogo: {len(fallidas)} de {len(a_completar)} fichas no se pudieron leer ({fallidas[0]})")
    return eventos


def _parsear_limones(soup: BeautifulSoup) -> list[Evento]:
    eventos = []
    for link in soup.select("a[href*='/recital/']"):
        # aria-label: "Artista · sáb, 26 dic 2026 · [invitados ·] Sala"
        etiqueta = [p.strip() for p in link.get("aria-label", "").split(" · ")]
        imagen = link.select_one("img.artist-mark")
        titulo = etiqueta[0] or (imagen.get("alt", "") if imagen else "") or _texto_de(link, "h4")
        if not titulo:
            continue

        sala = link.select_one(".home-card-venue-name")
        lugar = (sala.get("title") or sala.get_text(" ", strip=True)) if sala else ""
        if not lugar and len(etiqueta) >= 3:
            lugar = etiqueta[-1]

        href = link.get("href", "")
        fecha = None
        tiempo = link.select_one("time[datetime]")
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", tiempo["datetime"] if tiempo else href)
        if m:
            try:
                fecha = datetime(*map(int, m.groups()))
            except ValueError:
                pass

        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="limones.ar",
            fecha=fecha,
            lugar=limpiar_lugar(lugar),
            categoria="Música y Recitales",
            url=href if href.startswith("http") else f"https://limones.ar{href}",
        ))
    return eventos


def _aplicar_ficha_limones(ev: Evento, soup: BeautifulSoup) -> None:
    enlace = soup.select_one("a.ticket-link[href^='http']")
    ev.entradas = enlace["href"] if enlace else ""
    direccion = ((_json_ld_evento(soup).get("location") or {}).get("address") or {}).get("streetAddress") or ""
    ev.direccion = ev.direccion or limpiar_lugar(direccion)


def fetch_limones() -> list[Evento]:
    """Agenda independiente de recitales, con la ficha de cada uno."""
    eventos = _parsear_limones(fetch_soup("https://limones.ar/"))
    fallidas = 0
    for ev in eventos:
        try:
            _aplicar_ficha_limones(ev, fetch_soup(ev.url, timeout=12))
        except Exception:
            fallidas += 1   # queda con los datos del listado
        time.sleep(PAUSA_POGO)
    if fallidas:
        print(f"[aviso] limones: {fallidas} de {len(eventos)} fichas no se pudieron leer")
    return eventos


def fetch_quepasaen() -> list[Evento]:
    """Scrapea quepasaen.com/buenos-aires usando selectores amplios."""
    url = "https://quepasaen.com/buenos-aires/"
    soup = fetch_soup(url)
    eventos = []
    hoy = ahora_ba()
    vistos_href = set()

    for link in soup.select("a[href]"):
        href = link.get("href", "")
        if not href or href in vistos_href:
            continue
        if not any(seg in href for seg in ("/evento/", "/eventos/", "utm_campaign=agenda", "/buenos-aires/")):
            continue
        if href.rstrip("/") == url.rstrip("/"):
            continue

        texto = link.get_text(" ", strip=True)
        if not texto or len(texto) < 6:
            continue

        vistos_href.add(href)
        full_url = href if href.startswith("http") else f"https://quepasaen.com{href}"

        m_fecha = re.search(r"(HOY|MAÑANA|FINDE)\s*·\s*(\d{1,2}:\d{2})", texto, re.I)
        horario = _extraer_horario(m_fecha.group(2)) if m_fecha else _extraer_horario(texto)
        fecha = _primer_dia_de_texto_fecha(texto, hoy)
        precio, gratis = _extraer_precio(texto)

        partes = [p.strip() for p in texto.split("·") if p.strip()]
        lugar_barrio = limpiar_lugar(partes[-1]) if len(partes) > 1 else ""
        titulo_limpio = re.split(r"\b(?:HOY|MAÑANA|FINDE)\b", texto, maxsplit=1, flags=re.I)[0].strip()

        eventos.append(Evento(
            titulo=titulo_limpio[:130] or texto[:130],
            fuente="quepasaen.com",
            categoria=normalizar_categoria(texto, titulo_limpio, "quepasaen.com"),
            fecha_texto=m_fecha.group(0) if m_fecha else "",
            fecha=fecha,
            horario=horario,
            lugar=lugar_barrio,
            precio=precio,
            gratis=gratis,
            url=full_url,
        ))
    return eventos


# Secciones vigentes de la agenda de la Ciudad (ferias, cine, teatro, muestras, planetario, FIBA...)
SECCIONES_GCBA = range(74, 89)
PAUSA_GCBA = 0.3


def _puede_estar_vigente(fechas: str, hoy: datetime, dias: int) -> bool:
    """Descarta por la tarjeta lo que seguro ya pasó; 'y más' esconde fechas que solo muestra la ficha."""
    if "y más" in fechas:
        return True
    hoy = hoy.replace(hour=0, minute=0, second=0, microsecond=0)
    fecha = _primer_dia_de_texto_fecha(fechas, hoy, relativas=False)
    return bool(fecha) and hoy <= fecha <= hoy + timedelta(days=dias)


def _parsear_ficha_linda(html_ficha: str, etiquetas: str, url: str) -> list[Evento]:
    """Ficha de linda.buenosaires.gob.ar: lista todas las fechas que faltan, con año y hora."""
    # Los datos vienen como JSON escapado dentro de los <script>
    datos = html_ficha.replace('\\"', '"')
    horas: dict[datetime, str] = {}
    for fecha, hora in re.findall(
            r'"children":"(\d\d/\d\d/\d{4})".{0,260}?"children":\["(\d\d:\d\d)"', datos, re.S):
        dia = datetime.strptime(fecha, "%d/%m/%Y")
        horas[dia] = min(hora, horas.get(dia, hora))

    soup = BeautifulSoup(html_ficha, "html.parser")
    if not horas or not soup.h1:
        return []
    titulo = re.sub(r"\s+", " ", soup.h1.get_text(" ", strip=True))
    textos = [t for t in soup.stripped_strings]
    lugar = direccion = ""
    if "Ubicación" in textos:
        siguientes = textos[textos.index("Ubicación") + 1:][:2]
        lugar, direccion = (siguientes + ["", ""])[:2]
        if direccion == "Agregar a Favoritos":
            direccion = ""
    barrio = re.search(r'"barrioActual":"([^"]*)"', datos)
    punto = re.search(r'"latitud":(-?[\d.]+),"longitud":(-?[\d.]+)', datos)

    return [Evento(
        titulo=titulo[:130],
        fuente="buenosaires.gob.ar",
        categoria=normalizar_categoria(etiquetas, titulo, "buenosaires.gob.ar"),
        fecha=dia,
        horario=horas[dia],
        lugar=limpiar_lugar(lugar),
        direccion=direccion,
        barrio=barrio.group(1) if barrio else "",
        gratis="Libre y gratuita" in textos,
        pago="Con entrada paga" in textos,
        lat=float(punto.group(1)) if punto else None,
        lng=float(punto.group(2)) if punto else None,
        url=url,
    ) for dia in sorted(horas)]


def fetch_gcba(dias: int, paginas: int = 3) -> list[Evento]:
    """Agenda oficial de la Ciudad: las secciones dan las tarjetas y cada ficha, todas sus fechas."""
    hoy = ahora_ba()
    tarjetas: dict[str, str] = {}
    for seccion in SECCIONES_GCBA:
        for pagina in range(paginas):
            time.sleep(PAUSA_GCBA)
            try:
                soup = fetch_soup(f"https://buenosaires.gob.ar/eventos-etiquetas/{seccion}?page={pagina}")
            except requests.RequestException:
                break
            nodos = [n for n in soup.select(".card-body") if n.select_one("a.card-title-link[href]")]
            for nodo in nodos:
                if _puede_estar_vigente(_texto_de(nodo, ".calendar-today"), hoy, dias):
                    href = nodo.select_one("a.card-title-link")["href"]
                    tarjetas[href] = " ".join(b.get_text(strip=True) for b in nodo.select(".badge"))
            if len(nodos) < 9:
                break

    eventos, fallas, primer_error = [], 0, None
    for href, etiquetas in tarjetas.items():
        time.sleep(PAUSA_GCBA)
        url = requests.compat.urljoin("https://buenosaires.gob.ar", href)
        try:
            eventos += _parsear_ficha_linda(str(fetch_soup(url)), etiquetas, url)
        except requests.RequestException as exc:
            fallas += 1
            primer_error = primer_error or exc
    print(f"[info] gcba: {len(tarjetas)} fichas, {fallas} sin leer" + (f" ({primer_error})" if fallas else ""))
    return eventos


_DIAS_SEMANA = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")


def _horario_del_dia(texto: str, dia: datetime) -> str:
    """Hora de inicio para ese día en textos como 'Sábado, 20 h. Domingo, 17 h.'; vacío si no lo menciona."""
    un_dia = r"\b(" + "|".join(_DIAS_SEMANA) + r")s?\b"
    del_dia_habitual = ""
    for tramo in re.split(r"\.\s+", _sin_acentos(texto)):
        nombrados = [_DIAS_SEMANA.index(n) for n in re.findall(un_dia, tramo)]
        fechas = [int(n) for _, n in re.findall(un_dia + r" (\d{1,2})\b", tramo)]
        # Sin las fechas ("domingo 27"), el primer número es la hora de inicio
        sin_fechas = re.sub(un_dia + r" \d{1,2}\b", "", tramo)
        hora = re.search(r"\b([01]?\d|2[0-3])(?:[:.]([0-5]\d))?\b", sin_fechas)
        if not hora or not re.search(r"\d ?h", sin_fechas):
            continue
        inicio = f"{int(hora[1]):02d}:{hora[2] or '00'}"
        if fechas:
            if dia.day in fechas:
                return inicio
            continue
        dias = set(nombrados)
        if re.search(un_dia + " a " + un_dia, tramo):
            desde, hasta = nombrados[:2]
            dias |= {(desde + n) % 7 for n in range((hasta - desde) % 7 + 1)}
        if "fines de semana" in tramo:
            dias |= {5, 6}
        if "todos los dias" in tramo:
            dias = set(range(7))
        if dia.weekday() in dias:
            del_dia_habitual = del_dia_habitual or inicio
    return del_dia_habitual


def _parsear_turismo(soup: BeautifulSoup, hoy: datetime) -> list[Evento]:
    """'Qué hacer esta semana': la agenda viene como JSON y vale hasta el domingo que anuncia el título."""
    hoy = hoy.replace(hour=0, minute=0, second=0, microsecond=0)
    guion = next((t.get_text() for t in soup.select("script") if '"nombre_actividad"' in t.get_text()), "")
    semana = re.search(r"Desde el .{3,40}? al (?:\w+ )?(\d{1,2}) de (" + "|".join(MESES) + r")\b",
                       soup.get_text(" ", strip=True), re.I)
    if not guion or not semana:
        return []
    actividades, _ = json.JSONDecoder(strict=False).raw_decode(guion[guion.index("[{"):])
    mes = MESES[semana.group(2).lower()]
    # El año no figura: es el que deja el domingo más cerca de hoy
    fin = min((datetime(a, mes, int(semana.group(1))) for a in (hoy.year - 1, hoy.year, hoy.year + 1)),
              key=lambda d: abs(d - hoy))

    eventos = []
    for a in actividades:
        campo = {k: re.sub(r"\s+", " ", html.unescape(str(v or ""))).strip() for k, v in a.items()}
        nombres = campo.get("dias_filtro", "").split(",")
        dias_semana = {_DIAS_SEMANA.index(n) for n in nombres if n in _DIAS_SEMANA}
        tipo = campo.get("categoria_actividad_filtro", "")
        # Deportes y paseos que están siempre (miradores, bus turístico): no son agenda
        if tipo == "Deporte" or len(dias_semana) == 7:
            continue
        titulo = campo.get("nombre_actividad", "")[:130]
        try:
            inicio = datetime.strptime(campo.get("fecha_inicio", ""), "%Y-%m-%d")
        except ValueError:
            inicio = hoy
        lugar = limpiar_lugar(campo.get("proveedor", ""))
        try:
            punto = float(campo["latitud"]), float(campo["longitud"])
        except (KeyError, ValueError):
            punto = None, None
        if "distintos puntos" in lugar.lower():
            punto = None, None
        if _sin_acentos(titulo) == _sin_acentos(lugar):   # un museo en general, no un evento
            continue
        dia = max(hoy, inicio, fin - timedelta(days=6))
        while titulo and dia <= fin:
            if dia.weekday() in dias_semana:
                eventos.append(Evento(
                    titulo=titulo,
                    fuente="turismo.buenosaires.gob.ar",
                    categoria="Cultura y Paseos" if tipo == "Visita guiada"
                    else normalizar_categoria(tipo.replace("Artes visuales", "Muestra"), titulo),
                    fecha=dia,
                    horario=_horario_del_dia(campo.get("dias_horarios", ""), dia),
                    lugar=lugar,
                    direccion=campo.get("calle_altura", ""),
                    barrio=campo.get("barrio", ""),
                    # La web marca como gratis algunas propuestas que se venden en ticketeras
                    gratis=campo.get("precio_filtro") == "0"
                    and not re.search(r"ticket|passline|entradas", campo.get("url_boton", "")),
                    lat=punto[0], lng=punto[1],
                    url=campo.get("url_boton", ""),
                ))
            dia += timedelta(days=1)
    return eventos


def fetch_turismo_semana() -> list[Evento]:
    return _parsear_turismo(fetch_soup("https://turismo.buenosaires.gob.ar/es/article/que-hacer-esta-semana"), ahora_ba())


def _parsear_bombo(soup: BeautifulSoup) -> list[Evento]:
    eventos = []
    for link in soup.select("a[href*='/evento/']"):
        titulo_tag = link.select_one("span[title]")
        tiempo = link.select_one("time[datetime]")
        lugar = next(
            (t for t in link.stripped_strings if re.search(r"·\s*(?:CABA|Ciudad Autónoma)", t, re.I)), "")
        if not (titulo_tag and tiempo and lugar):
            continue
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})", tiempo["datetime"])
        href = link.get("href", "")
        eventos.append(Evento(
            titulo=titulo_tag["title"][:130],
            fuente="wearebombo.com",
            categoria="Fiestas y Electrónica",
            fecha=datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None,
            horario=m.group(4) if m else "",
            lugar=limpiar_lugar(lugar.rsplit("·", 1)[0]),
            entradas=requests.compat.urljoin("https://wearebombo.com", href),
            url=requests.compat.urljoin("https://wearebombo.com", href),
        ))
    return eventos


def fetch_bombo() -> list[Evento]:
    """Bombo: fiestas electrónicas en CABA."""
    return _parsear_bombo(fetch_soup("https://wearebombo.com/eventos/ar"))


def _ofertas(soup: BeautifulSoup) -> list[dict]:
    """Entradas de la ficha: las del JSON-LD o, en Passline, las de su tabla."""
    entradas = []
    for fila in soup.select("#tabla_tickets_sin_codigo tr"):
        nombre, valor, cantidad = ([c.get_text(" ", strip=True) for c in fila.select("td")] + [""] * 3)[:3]
        # la misma tabla vende bebidas, vasos y estacionamiento
        if not nombre or re.search(r"no incluye (?:el )?ingreso|\beco ?vaso|parking|estacionamiento|cochera", nombre, re.I):
            continue
        monto, libre = re.match(r"\$\s*([\d.]+)", valor), "liberada" in valor.lower()
        if monto or libre:
            titulo = next(fila.select("td")[0].stripped_strings)
            entradas.append({
                "name": titulo,
                "detalle": nombre,
                "price": monto.group(1).replace(".", "") if monto else "",
                "libre": libre,
                "availability": "SoldOut" if "agotado" in cantidad.lower() else "InStock",
            })
    if entradas:
        return entradas
    ofertas = _json_ld_evento(soup).get("offers") or []
    return ofertas if isinstance(ofertas, list) else [ofertas]


def _precio_ofertas(soup: BeautifulSoup) -> str:
    """Entrada individual más barata que todavía se vende; los combos exigen ir de a varios."""
    # precio 0 no es gratis: Venti lo pone siempre
    ofertas = [o for o in _ofertas(soup) if float(o.get("price") or 0) > 0]
    en_venta = [o for o in ofertas if not str(o.get("availability", "")).endswith("SoldOut")]
    if not en_venta:
        return "Agotado" if ofertas else ""
    individuales = [o for o in en_venta if not re.search(r"combo|pax|\b\d ?x ?\d\b", str(o.get("name", "")), re.I)]
    minimo = min(float(o["price"]) for o in individuales or en_venta)
    return f"Desde $ {minimo:,.0f}".replace(",", ".")


def _es_gratis(soup: BeautifulSoup) -> bool:
    """Todas las entradas son libres; las de cumpleaños no son para cualquiera."""
    ofertas = [o for o in _ofertas(soup) if not re.search(r"cumplea", o.get("detalle", ""), re.I)]
    return bool(ofertas) and all(o.get("libre") for o in ofertas)


def _gratis_hasta(soup: BeautifulSoup) -> str:
    """'Gratis hasta las 2:30' si quedan entradas libres con hora límite de ingreso."""
    limites: dict[bool, list[tuple[int, int]]] = {}
    for o in _ofertas(soup):
        detalle = o.get("detalle", "")
        if not o.get("libre") or o.get("availability") == "SoldOut" or re.search(r"cumplea", detalle, re.I):
            continue
        m = re.search(r"(?:hasta|\bh/)\s*(las?\s+)?(\d{1,2})(?:[:.](\d{2}))?\s*(hs?\b|a\.?m|p\.?m)?", detalle, re.I)
        if not m or not (m.group(1) or m.group(3) or m.group(4)):   # "hasta 4 entradas" no es una hora
            continue
        hora = int(m.group(2)) + (12 if (m.group(4) or "").lower().startswith("p") and int(m.group(2)) < 12 else 0)
        if hora == 12 and (m.group(4) or "").lower().startswith("a"):
            hora = 0
        if hora < 24:
            solo_damas = bool(re.search(r"dama|mujer|chicas|ladies", detalle, re.I))
            limites.setdefault(solo_damas, []).append((hora, int(m.group(3) or 0)))
    if not limites:
        return ""
    solo_damas = False not in limites
    # la madrugada va después de la noche
    hora, minuto = max(limites[solo_damas], key=lambda x: ((x[0] - 12) % 24, x[1]))
    return f"{'Damas gratis' if solo_damas else 'Gratis'} hasta {'la' if hora == 1 else 'las'} {hora}:{minuto:02d}"


def _inicio_ticketera(soup: BeautifulSoup) -> Optional[datetime]:
    """Fecha y hora de Buenos Aires que informa la ficha, si trae hora."""
    # Passline: "Sábado 26 de Diciembre 2026 - 23:55 hrs."
    m = re.search(r"(\d{1,2}) de (\w+) (\d{4}) - (\d{1,2}):(\d{2})", _texto_de(soup, "#li_fecha_inicio"))
    if m and _sin_acentos(m.group(2)) in MESES:
        return datetime(int(m.group(3)), MESES[_sin_acentos(m.group(2))], int(m.group(1)), int(m.group(4)), int(m.group(5)))
    texto = str(_json_ld_evento(soup).get("startDate") or "")
    if "T" not in texto:
        return None
    try:
        inicio = datetime.fromisoformat(re.sub(r"\.\d+", "", texto).replace("Z", "+00:00"))
    except ValueError:
        return None
    return inicio.astimezone(TZ_BA).replace(tzinfo=None) if inicio.tzinfo else inicio


def _hora_ticketera(soup: BeautifulSoup, fecha: Optional[datetime]) -> str:
    """La hora, solo si la ficha habla del mismo día que el evento."""
    inicio = _inicio_ticketera(soup)
    return inicio.strftime("%H:%M") if inicio and fecha and inicio.date() == fecha.date() else ""


# Pausa entre fichas de cada ticketera; Venti pide 10 segundos en su robots.txt
TICKETERAS = {"wearebombo.com": 0.5, "www.allaccess.com.ar": 1, "www.passline.com": 1, "venti.live": 10,
              "entradas.cckonex.org": 1}
LECTURAS_A_LA_VEZ = {"www.passline.com": 3}   # tarda unos 4 segundos por ficha


def _conviene_leer(ev: Evento, sitio: str) -> bool:
    """Falta la hora o el precio, o es una fiesta de Passline, que suelen ser gratis hasta cierta hora."""
    return sitio in TICKETERAS and (
        not ev.horario or not (ev.precio or ev.gratis)
        or (sitio == "www.passline.com" and ev.categoria == "Fiestas y Electrónica"))


def _completar_con_ficha(ev: Evento, soup: BeautifulSoup) -> tuple[bool, bool, bool]:
    """Llena lo que falta e informa si aportó hora, precio y 'gratis hasta'."""
    sin_hora, sin_precio = not ev.horario, not (ev.precio or ev.gratis)
    if sin_hora:
        ev.horario = _hora_ticketera(soup, ev.fecha)
    ev.gratis_hasta = _gratis_hasta(soup)
    if ev.gratis_hasta:
        ev.gratis = False
    if not (ev.precio or ev.gratis):
        ev.precio = _precio_ofertas(soup)
        ev.gratis = not ev.gratis_hasta and _es_gratis(soup)
    return sin_hora and bool(ev.horario), sin_precio and bool(ev.precio or ev.gratis), bool(ev.gratis_hasta)


def completar_desde_ticketeras(eventos: list[Evento]) -> None:
    """Completa la hora, el precio y el ingreso gratis con la ficha de la ticketera."""
    por_sitio: dict[str, dict[str, list[Evento]]] = {}
    for ev in eventos:
        sitio = urlparse(ev.entradas).netloc
        if _conviene_leer(ev, sitio):
            por_sitio.setdefault(sitio, {}).setdefault(ev.entradas, []).append(ev)

    def leer_sitio(sitio: str) -> str:
        def leer_ficha(url: str):
            try:
                soup = fetch_soup(url)
                return [_completar_con_ficha(ev, soup) for ev in por_sitio[sitio][url]]
            except Exception as exc:
                return exc
            finally:
                time.sleep(TICKETERAS[sitio])

        with ThreadPoolExecutor(LECTURAS_A_LA_VEZ.get(sitio, 1)) as lectores:
            resultados = list(lectores.map(leer_ficha, por_sitio[sitio]))
        fallas = [r for r in resultados if isinstance(r, Exception)]
        horas, precios, libres = (
            sum(aporte[n] for r in resultados if not isinstance(r, Exception) for aporte in r) for n in range(3))
        return (f"[info] {sitio}: {len(resultados)} fichas, {horas} horas y {precios} precios completados, "
                f"{libres} gratis hasta cierta hora, {len(fallas)} sin leer" + (f" ({str(fallas[-1])[:160]})" if fallas else ""))

    if por_sitio:
        with ThreadPoolExecutor(len(por_sitio)) as hilos:   # cada sitio a su ritmo
            for linea in hilos.map(leer_sitio, por_sitio):
                print(linea)


def _parsear_colon(soup: BeautifulSoup, anio: int) -> list[Evento]:
    eventos = []
    for item in soup.select(".calendar-item[id^='day-']"):
        m = re.fullmatch(r"day-(\d+)-(\d+)", item["id"])
        titulo = _texto_de(item, "h1")
        if not m or not titulo:
            continue
        hora = re.search(r"(\d{1,2})[.:](\d{2})", _texto_de(item, ".day-hour"))
        comprar, info = item.select_one("a.red[href^='http']"), item.select_one("a.grey[href^='http']")
        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="teatrocolon.org.ar",
            categoria=normalizar_categoria(_texto_de(item, ".category"), titulo, "teatrocolon.org.ar"),
            fecha=datetime(anio, int(m.group(2)), int(m.group(1))),
            horario=f"{int(hora.group(1)):02d}:{hora.group(2)}" if hora else "",
            lugar="Teatro Colón",
            entradas=comprar["href"] if comprar else "",
            url=info["href"] if info else "https://teatrocolon.org.ar/calendario/",
        ))
    return eventos


def fetch_colon() -> list[Evento]:
    """Calendario del Teatro Colón: este mes y el próximo."""
    hoy = ahora_ba()
    proximo = hoy.replace(day=1) + timedelta(days=32)
    return [ev for mes in (hoy, proximo) for ev in _parsear_colon(
        fetch_soup(f"https://teatrocolon.org.ar/calendario/?a={mes.year}&mes={mes.month}"), mes.year)]


KONEX_CATEGORIAS = {"Ideas": "Charlas", "Festivales": "Música"}


def _parsear_konex(soup: BeautifulSoup) -> list[Evento]:
    eventos = []
    for tarjeta in soup.select(".show_top"):
        titulo, enlace = _texto_de(tarjeta, ".nombre"), tarjeta.select_one("a[href^='http']")
        if not titulo or not enlace:
            continue
        cuando = _texto_de(tarjeta, ".informacion strong")
        categoria = _texto_de(tarjeta, ".categoria")
        horas = _texto_de(tarjeta, ".informacion").replace(cuando, "", 1)
        # "Puertas 18 hs | Show 19 hs": importa la del show
        m = re.search(r"(?:show|proyecci[oó]n)\s+(\d{1,2})(?::(\d{2}))?", horas, re.I) or re.search(r"(\d{1,2})(?::(\d{2}))?", horas)
        eventos += [Evento(
            titulo=titulo[:130],
            fuente="cckonex.org",
            categoria=normalizar_categoria(KONEX_CATEGORIAS.get(categoria, categoria), titulo),
            fecha_texto=fechas.strip(),
            horario=f"{int(m.group(1)):02d}:{m.group(2) or '00'}" if m else "",
            lugar="Ciudad Cultural Konex",
            direccion="Sarmiento 3131, Balvanera",
            entradas=enlace["href"],
            url=enlace["href"],
        ) for fechas in cuando.split("|")]   # "20 y 27 de diciembre | 31 de enero"
    return eventos


def fetch_konex() -> list[Evento]:
    return _parsear_konex(fetch_soup("https://www.cckonex.org/shows/"))


def _parsear_moderno(soup: BeautifulSoup, hoy: datetime) -> list[Evento]:
    eventos = []
    for item in soup.select(".jet-listing-grid__item"):
        enlace = item.select_one("h2 a[href]")
        texto = " ".join(item.get_text(" ").split())
        if not enlace or re.search(r"Modalidad:\s*Virtual", texto):
            continue
        titulo = enlace.get_text(" ", strip=True)
        for dia, mes, hora, minuto in re.findall(r"(\d{1,2}) de (\w+)\s+(\d{1,2}):(\d{2}) h", texto):
            if _sin_acentos(mes) not in MESES:
                continue
            eventos.append(Evento(
                titulo=titulo[:130],
                fuente="museomoderno.org",
                categoria=normalizar_categoria("Museos", titulo),
                fecha=_fecha_cercana(int(dia), MESES[_sin_acentos(mes)], hoy),
                horario=f"{int(hora):02d}:{minuto}",
                lugar="Museo Moderno",
                direccion="Av. San Juan 350, San Telmo",
                url=enlace["href"],
            ))
    return eventos


def fetch_moderno() -> list[Evento]:
    hoy = ahora_ba().replace(hour=0, minute=0, second=0, microsecond=0)
    return _parsear_moderno(fetch_soup("https://museomoderno.org/agenda/"), hoy)


# Qué Hay pide no usar su /api/: se leen el sitemap y las fichas, que son públicos.
# El sitemap quita cada evento apenas empieza.
PAUSA_QUEHAY = 0.5
LECTORES_QUEHAY = 3   # unas 740 fichas por mes: cerca de 7 minutos


def _categoria_quehay(titulo: str, descripcion: str, lugar: str, horario: str, entradas: str) -> str:
    """La ficha no trae categoría: manda el título y luego la descripción, sin el nombre de la sala ("Café Berlín")."""
    if re.search(r"\bferia(?:s|r)?\b", _sin_acentos(titulo)):
        return "Ferias y Gastronomía"
    for texto, texto_es_titulo in ((titulo, True), (descripcion, False)):
        if lugar:
            texto = re.sub(re.escape(lugar), " ", texto, flags=re.I)
        # "Exposiciones y Conferencias" es un rubro de Passline que usan recitales de todo tipo
        texto = re.sub(r"caf[eé] concert|exposiciones y conferencias", " ", texto, flags=re.I)
        categoria = _categoria_por_palabras(texto)
        # Un café o una cerveza nombrados al pasar en la descripción no hacen una feria
        if categoria and (texto_es_titulo or categoria != "Ferias y Gastronomía"):
            return categoria
    de_noche = horario >= "23:00" or "" < horario < "05:00"
    if de_noche and urlparse(entradas).netloc in ("www.passline.com", "venti.live"):
        return "Fiestas y Electrónica"   # boliches que solo publican su nombre y la fecha
    return "Cultura y Paseos"


def _parsear_ficha_quehay(soup: BeautifulSoup, url: str) -> Optional[Evento]:
    datos = _json_ld_evento(soup)
    if not datos.get("name") or not datos.get("startDate"):
        return None
    inicio = datetime.fromisoformat(datos["startDate"].replace("Z", "+00:00"))
    if inicio.tzinfo:
        inicio = inicio.astimezone(TZ_BA).replace(tzinfo=None)
    horario = inicio.strftime("%H:%M")
    if horario == "00:00":   # así carga los "horario a confirmar"; las trasnoches van a las 23:55 o 23:59
        horario = ""
    lugar = datos.get("location") or {}
    sala = limpiar_lugar(lugar.get("name") or "")
    coords = lugar.get("geo") or {}
    oferta = datos.get("offers") or {}
    precio = oferta.get("price")
    entradas = oferta.get("url") or ""
    if urlparse(entradas).netloc == "quehay.site":   # sin ticketera, la oferta apunta a la misma ficha
        entradas = ""
    return Evento(
        titulo=datos["name"][:130],
        fuente="quehay.site",
        categoria=_categoria_quehay(datos["name"], datos.get("description") or "", sala, horario, entradas),
        fecha=inicio.replace(hour=0, minute=0, second=0, microsecond=0),
        horario=horario,
        lugar=sala,
        direccion=limpiar_lugar((lugar.get("address") or {}).get("streetAddress") or ""),
        precio=f"Desde $ {float(precio):,.0f}".replace(",", ".") if precio else "",
        gratis=precio == 0,
        entradas=entradas,
        url=url,
        lat=coords.get("latitude"),
        lng=coords.get("longitude"),
    )


def fetch_quehay(dias: int) -> list[Evento]:
    """Agenda de CABA de quehay.site. La dirección de cada ficha termina en la fecha: solo se leen las del período."""
    hoy = ahora_ba().date()
    desde, hasta = hoy.isoformat(), (hoy + timedelta(days=dias)).isoformat()
    urls = []
    for loc in fetch_soup("https://quehay.site/caba/sitemap.xml").select("loc"):
        url = loc.get_text(strip=True)
        m = re.search(r"/caba/evento/.*-(\d{4}-\d{2}-\d{2})$", url)
        if m and desde <= m.group(1) <= hasta:
            urls.append(url)

    def leer(url: str):
        try:
            return _parsear_ficha_quehay(fetch_soup(url), url)
        except Exception as exc:
            return exc
        finally:
            time.sleep(PAUSA_QUEHAY)

    with ThreadPoolExecutor(LECTORES_QUEHAY) as lectores:
        resultados = list(lectores.map(leer, urls))
    fallidas = [r for r in resultados if isinstance(r, Exception)]
    if fallidas:
        print(f"[aviso] quehay: {len(fallidas)} de {len(urls)} fichas no se pudieron leer ({fallidas[0]})")
    return [r for r in resultados if isinstance(r, Evento)]


def _parsear_complejo_teatral(soup: BeautifulSoup, hoy: datetime) -> list[Evento]:
    url_agenda = "https://complejoteatral.gob.ar/agenda/"
    eventos = []
    for bloque in soup.select("div.col"):
        titulo = _texto_de(bloque, "h2")
        cuando = _texto_de(bloque, ".date")
        if not titulo or not cuando or len(bloque.select("h2")) != 1:
            continue
        enlace = bloque.select_one("a[href*='/produccion/']") or bloque.select_one(".buttons a[href]")
        precio, gratis = _extraer_precio(bloque.get_text(" | ", strip=True))
        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="complejoteatral.gob.ar",
            categoria=normalizar_categoria(_texto_de(bloque, ".category"), "", "complejoteatral.gob.ar"),
            fecha_texto=cuando[:100],
            fecha=_primer_dia_de_texto_fecha(cuando, hoy),
            horario=_extraer_horario(cuando),
            lugar=limpiar_lugar(_texto_de(bloque, ".place")) or "Complejo Teatral de Buenos Aires",
            precio=precio,
            gratis=gratis,
            url=enlace["href"] if enlace else url_agenda,
        ))
    return eventos


def fetch_complejo_teatral() -> list[Evento]:
    """Agenda oficial del Complejo Teatral de Buenos Aires."""
    soup = fetch_soup("https://complejoteatral.gob.ar/agenda/")
    eventos = _parsear_complejo_teatral(soup, ahora_ba())
    if not eventos:   # pasa de a ratos: dejar en el registro qué respondió la web
        raise ValueError(f"sin eventos: {len(str(soup))} caracteres, {len(soup.select('h2'))} h2, "
                         f"{len(soup.select('.date'))} fechas, título {_texto_de(soup, 'title')!r}")
    return eventos


def fetch_recoleta() -> list[Evento]:
    """Agenda del Centro Cultural Recoleta (exposiciones, música, cine, talleres)."""
    url = "https://centroculturalrecoleta.org/agenda"
    soup = fetch_soup(url)
    hoy = ahora_ba()
    eventos = []

    for link in soup.select("a[href*='/agenda/'], article a[href]"):
        href = link.get("href", "")
        if not href or href.rstrip("/") == url.rstrip("/"):
            continue
        contenedor = link.find_parent(["article", "div", "li"]) or link
        texto = contenedor.get_text(" | ", strip=True)
        h_tag = contenedor.find(["h2", "h3", "h4"])
        titulo = (h_tag.get_text(" ", strip=True) if h_tag else link.get_text(" ", strip=True)).strip()
        if not titulo or len(titulo) < 4:
            continue

        fecha = _primer_dia_de_texto_fecha(texto, hoy)
        horario = _extraer_horario(texto)
        precio, gratis = _extraer_precio(texto)
        if not precio:
            gratis = True  # La gran mayoría de actividades en CC Recoleta son gratuitas

        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="centroculturalrecoleta.org",
            categoria=normalizar_categoria(texto[:120], titulo, "centroculturalrecoleta.org"),
            fecha=fecha,
            horario=horario,
            lugar="Centro Cultural Recoleta",
            precio=precio,
            gratis=gratis,
            url=href if href.startswith("http") else f"https://centroculturalrecoleta.org{href}",
        ))
    return eventos


def fetch_palacio_libertad() -> list[Evento]:
    """Agenda del Palacio Libertad / ex CCK."""
    url = "https://palaciolibertad.gob.ar/agenda/"
    soup = fetch_soup(url)
    hoy = ahora_ba()
    eventos = []

    for art in soup.select("article, .evento, .card, a[href*='/agenda/']"):
        link = art if art.name == "a" else art.find("a", href=True)
        if not link:
            continue
        href = link.get("href", "")
        if not href or href.rstrip("/") == url.rstrip("/"):
            continue
        texto = art.get_text(" | ", strip=True)
        h_tag = art.find(["h2", "h3", "h4"])
        titulo = (h_tag.get_text(" ", strip=True) if h_tag else link.get_text(" ", strip=True)).strip()
        if not titulo or len(titulo) < 4:
            continue

        fecha = _primer_dia_de_texto_fecha(texto, hoy)
        horario = _extraer_horario(texto)
        precio, gratis = _extraer_precio(texto)
        if not precio:
            gratis = True

        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="palaciolibertad.gob.ar",
            categoria=normalizar_categoria(texto[:120], titulo, "palaciolibertad.gob.ar"),
            fecha=fecha,
            horario=horario,
            lugar="Palacio Libertad (ex CCK)",
            precio=precio,
            gratis=gratis,
            url=href if href.startswith("http") else f"https://palaciolibertad.gob.ar{href}",
        ))
    return eventos


def fetch_alternativa_teatral(terminos: list[str] | None = None) -> list[Evento]:
    """Alternativa Teatral — corrige el selector sin barra inicial ('obra12345-...')."""
    if terminos is None:
        terminos = ["teatro", "comedia", "danza", "musical"]

    eventos = []
    for termino in terminos:
        url = f"https://www.alternativateatral.com/buscar.asp?objetivo=obras&texto={termino}"
        try:
            soup = fetch_soup(url)
        except Exception:
            continue

        for link in soup.select("a[href*='obra']"):
            href = link.get("href", "")
            if not re.search(r"(?:^|/)obra\d+", href):
                continue
            titulo = re.sub(r"\s+", " ", link.get_text(" ", strip=True)).strip()
            if not titulo or len(titulo) < 3:
                continue

            bloque = link.find_parent("li") or link.find_parent("div") or link.parent
            texto_bloque = bloque.get_text(" | ", strip=True) if bloque else ""
            m_sala = re.search(r"En cartelera en ([^|]+)", texto_bloque, re.I)
            sala = limpiar_lugar(m_sala.group(1)) if m_sala else ""
            horario = _extraer_horario(texto_bloque)

            full_url = href if href.startswith("http") else f"https://www.alternativateatral.com/{href.lstrip('/')}"
            eventos.append(Evento(
                titulo=titulo[:130],
                fuente="alternativateatral.com",
                categoria="Teatro y Artes Escénicas",
                lugar=sala,
                horario=horario,
                fecha=None,
                url=full_url,
            ))
    return eventos


# ---------------------------------------------------------------------------
# Geocodificación de eventos en CABA para el mapa interactivo
# ---------------------------------------------------------------------------

MAX_CONSULTAS_NOMINATIM = 90


def _consultar_nominatim(consulta: str) -> Optional[tuple[float, float]]:
    """Busca una sala o dirección dentro de CABA en OpenStreetMap."""
    r = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={
            "q": f"{consulta}, Ciudad Autónoma de Buenos Aires, Argentina",
            "format": "json",
            "limit": 1,
            "viewbox": "-58.5315,-34.7052,-58.3351,-34.5265",
            "bounded": 1,
        },
        headers={"User-Agent": "AgendaCulturalBA/2.0"},
        timeout=6,
    )
    r.raise_for_status()
    datos = r.json()
    return (float(datos[0]["lat"]), float(datos[0]["lon"])) if datos else None


def _contiene_nombre(texto: str, nombre: str) -> bool:
    return bool(re.search(rf"\b{re.escape(_sin_acentos(nombre))}\b", _sin_acentos(texto)))


def _sin_sala_fija(ev: Evento) -> bool:
    """'Distintos puntos', 'Varias sedes', 'Lugar a confirmar': buscarlos daría un pin inventado en el centro."""
    return bool(re.search(
        r"\b(?:distint|diferent|divers|vari)[oa]?e?s (?:puntos|lugares|sedes|espacios|barrios|salas)\b"
        r"|\ba (?:confirmar|definir)\b|\bsecret (?:location|place)\b", _sin_acentos(ev.lugar)))


_OTRAS_CIUDADES = r"(?:mar del plata|punta del este|pinamar|villa gesell|carilo)"


def _es_fuera_de_la_ciudad(ev: Evento) -> bool:
    """Las ticketeras mezclan shows de otras ciudades con salas homónimas (Vorterix de Mar del Plata)."""
    return bool(re.search(rf"\b{_OTRAS_CIUDADES}\b", _sin_acentos(ev.lugar))
                or re.search(rf"\ben (?:{_OTRAS_CIUDADES}|rio de janeiro|montevideo)\b", _sin_acentos(ev.titulo)))


def geocodificar_eventos(eventos: list[Evento], cache_path: str = "geocode_cache.json") -> None:
    """
    Ubica cada evento por, en orden: coordenadas de la propia fuente, otra función en la
    misma sala, diccionario de salas, Nominatim (con caché) y centro del barrio.
    Si nada alcanza, queda sin coordenadas: no se muestra un pin inventado.
    """
    cache: dict[str, list[float]] = {}
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                cache = json.load(f)
        except (OSError, ValueError):
            cache = {}

    salas_conocidas = {
        _sin_acentos(ev.lugar): (ev.lat, ev.lng) for ev in eventos if ev.lugar and ev.lat is not None
    }
    consultas = 0
    cache_modificado = False

    for ev in eventos:
        sin_sala = _sin_sala_fija(ev)
        if sin_sala:
            ev.lat = ev.lng = None
        coords = None if sin_sala else (ev.lat, ev.lng) if ev.lat is not None else salas_conocidas.get(_sin_acentos(ev.lugar))
        if not coords and not sin_sala:
            coords = next(
                ((lat, lng) for clave, (lat, lng, _) in LUGARES_CABA.items() if _contiene_nombre(ev.lugar, clave)),
                None,
            )

        consulta = ev.direccion or limpiar_lugar(ev.lugar)
        es_barrio = _sin_acentos(consulta) in BARRIOS_CABA
        if not coords and consulta and not es_barrio and not sin_sala:
            clave_cache = consulta.lower()
            if clave_cache not in cache and consultas < MAX_CONSULTAS_NOMINATIM:
                if consultas:
                    time.sleep(1.0)  # límite de uso de Nominatim: 1 consulta por segundo
                consultas += 1
                try:
                    cache[clave_cache] = list(_consultar_nominatim(consulta) or [])
                    cache_modificado = True
                except (requests.RequestException, ValueError, KeyError):
                    pass
            coords = cache.get(clave_cache)

        if coords:
            ev.lat, ev.lng = coords[0], coords[1]
            ev.ubicacion_aprox = False
            continue

        for barrio, (lat, lng) in BARRIOS_CABA.items():
            if _contiene_nombre(f"{ev.lugar} {ev.direccion}", barrio):
                ev.lat, ev.lng = lat, lng
                ev.ubicacion_aprox = True
                break

    if cache_modificado:
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)


def _fusionar(destino: Evento, otro: Evento) -> None:
    for campo in ("horario", "lugar", "direccion", "precio", "entradas", "gratis_hasta"):
        if not getattr(destino, campo):
            setattr(destino, campo, getattr(otro, campo))
    if destino.lat is None:
        destino.lat, destino.lng = otro.lat, otro.lng
    destino.gratis = destino.gratis or otro.gratis
    destino.pago = destino.pago or otro.pago


_GENERICAS = set("a al con de del el en exposicion la las lo los muestra para por un una y".split())


def _palabras_distintivas(e: Evento) -> set[str]:
    """Palabras del título (sin plural) que no son la sala ni relleno."""
    titulo, lugar = ({p.rstrip("s") for p in re.findall(r"[a-z0-9]+", _sin_acentos(x))} for x in (e.titulo, e.lugar))
    return titulo - lugar - {g.rstrip("s") for g in _GENERICAS}


def _misma_entrada(a: Evento, b: Evento) -> bool:
    """Las dos webs mandan a comprar a la misma ficha, y no son dos funciones distintas del día."""
    enlaces = [urlparse(e.entradas) for e in (a, b)]
    fichas = [(u.netloc.removeprefix("www."), u.path.strip("/").lower()) for u in enlaces]
    return bool(fichas[0][1]) and fichas[0] == fichas[1] and (not a.horario or not b.horario or a.horario == b.horario)


def _es_el_mismo(a: Evento, b: Evento) -> bool:
    """Mismo día y mismo título; o, entre webs distintas, las palabras de uno contenidas en el otro y la misma sala."""
    if a.fecha != b.fecha:
        return False
    ta, tb = a.clave_titulo(), b.clave_titulo()
    if ta == tb:
        return True
    if a.fuente != b.fuente and _misma_entrada(a, b):
        return True
    if a.fuente == b.fuente or min(len(ta), len(tb)) < 5:
        return False
    palabras_a, palabras_b = _palabras_distintivas(a), _palabras_distintivas(b)
    if not palabras_a or not palabras_b or not (palabras_a <= palabras_b or palabras_b <= palabras_a):
        return False
    return bool(a.lugar and b.lugar) and (_contiene_nombre(a.lugar, b.lugar) or _contiene_nombre(b.lugar, a.lugar))


def dedupe(eventos: list[Evento]) -> list[Evento]:
    por_fecha: dict[Optional[datetime], list[Evento]] = {}
    unicos = []
    for e in eventos:
        if not e.clave_titulo():
            continue
        del_dia = por_fecha.setdefault(e.fecha, [])
        existente = next((u for u in del_dia if _es_el_mismo(u, e)), None)
        if existente:
            _fusionar(existente, e)
        else:
            del_dia.append(e)
            unicos.append(e)
    return unicos


def filtrar_semana(eventos: list[Evento], dias: int = 7) -> list[Evento]:
    hoy = ahora_ba().replace(hour=0, minute=0, second=0, microsecond=0)
    limite = hoy + timedelta(days=dias)
    return [e for e in eventos if e.fecha and hoy <= e.fecha <= limite]


def agrupar_varios_dias(eventos: list[Evento]) -> list[list[Evento]]:
    """Junta las funciones de un mismo evento (título y sala) que ocurre en dos o más fechas."""
    grupos: dict[tuple[str, str], list[Evento]] = {}
    for e in eventos:
        grupos.setdefault((e.clave_titulo(), _sin_acentos(e.lugar)), []).append(e)
    return [g for g in grupos.values() if len({e.fecha for e in g}) > 1]


def _url_segura(url: str) -> str:
    return url if re.match(r"https?://", url or "", re.I) else ""


_PALABRAS_MENORES = {
    "a", "al", "con", "de", "del", "e", "el", "en", "la", "las", "los", "o", "para", "por", "sin", "un", "una", "y",
}


def _sin_gritar(texto: str) -> str:
    """'EL CAMARÍN DE LAS MUSAS' → 'El Camarín de las Musas'. Solo toca textos enteros en mayúsculas."""
    if not texto.isupper():
        return texto

    def palabra(m: re.Match) -> str:
        p = m.group(0)
        if not re.search(r"[AEIOUÁÉÍÓÚÜ]", p) and len(p) > 1 or re.fullmatch(r"[IVX]{2,}", p):
            return p  # siglas y números romanos
        empieza = not re.search(r"\w", re.split(r"[:.,(|/]", texto[:m.start()])[-1])
        return p.lower() if p.lower() in _PALABRAS_MENORES and not empieza else p.capitalize()

    return re.sub(r"[^\W\d_]+", palabra, texto)


def _evento_para_pagina(e: Evento) -> dict:
    """Versión compacta del evento para el JSON embebido en la página; omite lo vacío."""
    datos = {
        # Un nombre corto en mayúsculas suele ser una marca ("NEMPLA"); una frase entera, no
        "t": _sin_gritar(e.titulo) if len(e.titulo.split()) > 3 else e.titulo,
        "f": e.fecha.strftime("%Y-%m-%d") if e.fecha else "",
        "h": e.horario,
        "l": limpiar_lugar(e.lugar),
        "d": e.direccion,
        "c": e.categoria or "Cultura y Paseos",
        "p": "" if e.gratis else e.precio,
        "gratis": e.gratis,
        "libre": e.gratis_hasta,
        "pago": e.pago and not (e.gratis or e.precio),
        "e": "" if e.horario and (e.gratis or e.precio) else _url_segura(e.entradas),
        "u": _url_segura(e.url),
        "w": e.fuente,
        "la": e.lat,
        "lo": e.lng,
        "aprox": e.ubicacion_aprox,
    }
    return {k: v for k, v in datos.items() if v not in ("", None, False)}


def datos_pagina(
    eventos: list[Evento], dias: int, obras: list[Evento], ahora: datetime,
) -> dict:
    ordenados = sorted(eventos, key=lambda e: (e.fecha, e.horario or "99:99", e.titulo.lower()))
    grupo_de = {id(e): n for n, grupo in enumerate(agrupar_varios_dias(ordenados)) for e in grupo}
    return {
        "desde": ahora.strftime("%Y-%m-%d"),
        "dias": dias,
        "actualizado": ahora.strftime("%d/%m a las %H:%M"),
        "eventos": [
            _evento_para_pagina(e) | ({"g": grupo_de[id(e)]} if id(e) in grupo_de else {}) for e in ordenados
        ],
        # Nominatim solo busca dentro de CABA: una obra sin ubicar suele ser de otra ciudad
        "obras": [
            _evento_para_pagina(o) | {"l": _sin_gritar(limpiar_lugar(o.lugar))} for o in obras if o.lat is not None
        ],
    }


PLANTILLA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plantilla.html")


def generar_html(
    eventos: list[Evento], dias: int, obras: list[Evento], ahora: datetime,
) -> str:
    datos = json.dumps(datos_pagina(eventos, dias, obras, ahora), ensure_ascii=False)
    with open(PLANTILLA, encoding="utf-8") as f:
        # Escapar "<" impide que un título cierre la etiqueta <script>
        return f.read().replace("__DATOS__", datos.replace("<", "\\u003c"))


MAX_OBRAS = 120
MIN_EVENTOS = 50


CACHE_FUENTES = "fuentes_cache.json"
DIAS_LECTURA_GUARDADA = 7


def _leer_guardado(cache_path) -> dict:
    try:
        with open(cache_path, encoding="utf-8") as f:
            guardado = json.load(f)
        return guardado if isinstance(guardado, dict) else {}
    except (OSError, ValueError):
        return {}


def _lectura_guardada(guardado: dict, nombre: str) -> tuple[list[Evento], Optional[datetime]]:
    """Última lectura buena de la fuente, si no tiene más de DIAS_LECTURA_GUARDADA días."""
    try:
        leido = datetime.fromisoformat(guardado[nombre]["leido"])
        if (ahora_ba().date() - leido.date()).days > DIAS_LECTURA_GUARDADA:
            return [], None
        return [
            Evento(**{**e, "fecha": datetime.fromisoformat(e["fecha"]) if e.get("fecha") else None})
            for e in guardado[nombre]["eventos"]
        ], leido
    except (KeyError, TypeError, ValueError):
        return [], None


def recolectar(fuentes, cache_path=CACHE_FUENTES) -> list[Evento]:
    """
    Lee cada fuente y, al final, reintenta una vez las que fallaron o vinieron vacías.
    Si tampoco responden, usa su última lectura buena.
    """
    guardado = _leer_guardado(cache_path)
    eventos = []
    pendientes = list(fuentes)
    for ultimo_intento in (False, True):
        fallidas = []
        for nombre, leer in pendientes:
            try:
                nuevos, error = leer(), "0 eventos"
            except Exception as exc:
                nuevos, error = [], exc
            if nuevos:
                eventos += nuevos
                guardado[nombre] = {
                    "leido": ahora_ba().isoformat(),
                    "eventos": [{**asdict(e), "fecha": e.fecha.isoformat() if e.fecha else None} for e in nuevos],
                }
                print(f"[ok] {nombre}: {len(nuevos)} eventos")
            elif ultimo_intento:
                print(f"[aviso] {nombre}: {error}")
                previos, leido = _lectura_guardada(guardado, nombre)
                if previos:
                    eventos += previos
                    print(f"[aviso] {nombre}: se usan {len(previos)} eventos leídos el {leido:%d/%m}")
            else:
                fallidas.append((nombre, leer))
        pendientes = fallidas
        if pendientes and not ultimo_intento:
            time.sleep(30)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(guardado, f, ensure_ascii=False)
    return eventos


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dias", type=int, default=30)
    parser.add_argument("--out", default="reporte.html")
    args = parser.parse_args()

    fuentes = [
        # primero las salas: ante un repetido vale su hora, y las demás completan lo que falte
        ("colon", fetch_colon),
        ("konex", fetch_konex),
        ("moderno", fetch_moderno),
        ("pogo", lambda: fetch_pogo_finde(args.dias)),
        ("limones", fetch_limones),
        ("bombo", fetch_bombo),
        ("quepasaen", fetch_quepasaen),
        ("gcba", lambda: fetch_gcba(args.dias)),
        ("turismo", fetch_turismo_semana),
        ("complejo_teatral", fetch_complejo_teatral),
        ("recoleta", fetch_recoleta),
        ("palacio_libertad", fetch_palacio_libertad),
        ("quehay", lambda: fetch_quehay(args.dias)),
    ]

    eventos = recolectar(fuentes)

    ahora = ahora_ba()
    eventos = [e for e in eventos if not _es_fuera_de_la_ciudad(e)]
    eventos = dedupe(expandir_fechas(eventos, ahora, args.dias))
    eventos_semana = filtrar_semana(eventos, dias=args.dias)

    try:
        obras_sin_fecha = dedupe(fetch_alternativa_teatral())[:MAX_OBRAS]
        print(f"[ok] alternativa_teatral: {len(obras_sin_fecha)} obras")
    except Exception as e:
        print(f"[aviso] alternativa_teatral falló, se omite esa fuente: {e}")
        obras_sin_fecha = []

    if len(eventos_semana) < MIN_EVENTOS:
        raise SystemExit(f"Solo {len(eventos_semana)} eventos: no se genera la página para no pisar la anterior")

    completar_desde_ticketeras(eventos_semana)
    geocodificar_eventos(eventos_semana + obras_sin_fecha)
    html_final = generar_html(eventos_semana, args.dias, obras_sin_fecha, ahora)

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
