"""
Agenda Cultural Semanal — Buenos Aires
---------------------------------------
Scraper multi-fuente + geocodificador CABA + generador de web interactiva
con Tailwind CSS, filtros en tiempo real y mapa interactivo Leaflet.
"""

import os
import re
import html
import json
import time
import hashlib
import argparse
import unicodedata
from concurrent.futures import ThreadPoolExecutor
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


def limpiar_lugar(texto: str) -> str:
    """Limpia nombres de salas/lugares y descarta basura como '.', '-', 'CABA' suelto."""
    if not texto:
        return ""
    s = re.sub(r"\s+", " ", texto).strip(" ·|-•,.;:")
    s = re.sub(r",?\s*(?:CABA|Capital Federal|Ciudad Autónoma de Buenos Aires|Buenos Aires|Argentina)$", "", s, flags=re.I).strip(" ·|-•,.;:")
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
        "folklore", "tango", "sinfonica", "orquesta", "acustico", "opera",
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
        "pintura", "escultura", "instalacion*",
    )),
]

CATEGORIA_POR_FUENTE = {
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


def _primer_dia_de_texto_fecha(texto: str, hoy: datetime) -> Optional[datetime]:
    """
    Parsea fechas y rangos en español. Las fechas explícitas tienen prioridad sobre
    los días recurrentes, y estos sobre 'hoy' / 'mañana':
      - 'Del 28 de noviembre al 5 de diciembre' (si hoy está dentro del rango, devuelve hoy)
      - 'Viernes 4, sábado 5 y domingo 6 de diciembre', '4 y 5 de diciembre', '8 de mayo'
      - 'Desde el 21 de enero. Jueves a sábados' (ya estrenado: próximo día de función)
      - 'Jueves a domingos', 'Todos los viernes', 'Sábados por la mañana'
      - 'HOY', 'MAÑANA'
    """
    if not texto:
        return None
    norm = _sin_acentos(texto)
    hoy_base = hoy.replace(hour=0, minute=0, second=0, microsecond=0)

    # 1) Rango entre dos meses: "del 28 de noviembre al 6 de diciembre"
    m = re.search(r"(\d{1,2})\s+de\s+([a-z]+)\s+(?:al|hasta(?:\s+el)?)\s+(\d{1,2})\s+de\s+([a-z]+)", norm)
    if m and MESES.get(m.group(2)) and MESES.get(m.group(4)):
        d1, mes1, d2, mes2 = int(m.group(1)), MESES[m.group(2)], int(m.group(3)), MESES[m.group(4)]
        try:
            for anio in (hoy_base.year - 1, hoy_base.year):
                if datetime(anio, mes1, d1) <= hoy_base <= datetime(anio + (mes2 < mes1), mes2, d2):
                    return hoy_base
            return _fecha_cercana(d1, mes1, hoy_base)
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
            if "al" in m.group(1) and fechas[0] <= hoy_base <= fechas[-1]:
                return hoy_base
            ya_estreno = fechas[0] < hoy_base and bool(
                re.search(r"(?:desde\s+el|a\s+partir\s+del)\s*$", norm[:m.start()])
            )
            if not ya_estreno:
                return next((f for f in fechas if f >= hoy_base), fechas[0])

    # 3) Días recurrentes: "Jueves a domingos", "Viernes y sábados"
    dias = _dias_de_semana(norm)
    for offset in range(7):
        candidata = hoy_base + timedelta(days=offset)
        if candidata.weekday() in dias:
            return candidata

    # 4) Relativas. "por la mañana" es un momento del día, no el día siguiente
    if ya_estreno or re.search(r"\bhoy\b", norm):
        return hoy_base
    if re.search(r"(?<!\bla )\bmanana\b", norm):
        return hoy_base + timedelta(days=1)
    return None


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


def _json_ld_evento(soup: BeautifulSoup) -> dict:
    """Devuelve el primer objeto schema.org de tipo evento de la página."""
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            datos = json.loads(script.string or "")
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


def fetch_pogo_finde(dias: int = 7) -> list[Evento]:
    """Listados de CABA en pogo.ar, con la ficha de cada evento que entra en la semana."""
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

    def completar(ev: Evento) -> bool:
        try:
            _aplicar_ficha_pogo(ev, fetch_soup(ev.url, timeout=12))
            return True
        except Exception:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        fallidas = list(pool.map(completar, a_completar)).count(False)
    if fallidas:
        print(f"[aviso] pogo: {fallidas} de {len(a_completar)} fichas no se pudieron leer")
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


def fetch_limones() -> list[Evento]:
    """Agenda independiente de recitales."""
    return _parsear_limones(fetch_soup("https://limones.ar/"))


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


def fetch_gcba(paginas: int = 3) -> list[Evento]:
    """Scrapea agenda oficial del GCBA con soporte para rangos de fecha."""
    urls_base = [
        "https://buenosaires.gob.ar/eventos-etiquetas/80",
        "https://buenosaires.gob.ar/cultura/agenda",
    ]
    eventos = []
    hoy = ahora_ba()

    for base in urls_base:
        for pagina in range(paginas):
            url = base if pagina == 0 else f"{base}?page={pagina}"
            try:
                soup = fetch_soup(url)
            except Exception:
                break

            enlaces = soup.select("h3 a[href], .card a[href], .views-row a[href], a[href*='/descubrir/'], a[href*='/eventos/']")
            for enlace in enlaces:
                titulo = re.sub(r"\s+", " ", enlace.get_text(" ", strip=True)).strip()
                href = enlace.get("href", "")
                if not titulo or len(titulo) < 4 or not href:
                    continue
                if any(skip in href for skip in ("/eventos-etiquetas/", "javascript:", "#")):
                    continue

                bloque = enlace.find_parent(["article", "div", "li"]) or enlace.parent
                for _ in range(2):
                    if bloque and bloque.parent and len(bloque.get_text(strip=True)) < 40:
                        bloque = bloque.parent

                texto_bloque = bloque.get_text(" | ", strip=True) if bloque else titulo
                fecha = _primer_dia_de_texto_fecha(texto_bloque, hoy)
                horario = _extraer_horario(texto_bloque)
                precio, gratis = _extraer_precio(texto_bloque)

                lugar = ""
                for seg in texto_bloque.split("|"):
                    seg_s = seg.strip()
                    if seg_s != titulo and any(k in seg_s.lower() for k in ("centro cultural", "teatro", "museo", "usina", "planetario", "parque", "anfiteatro", "av.", "calle")):
                        lugar = limpiar_lugar(seg_s)
                        break

                eventos.append(Evento(
                    titulo=titulo[:130],
                    fuente="buenosaires.gob.ar",
                    categoria=normalizar_categoria(texto_bloque.split(titulo)[0], titulo, "buenosaires.gob.ar"),
                    fecha_texto=texto_bloque[:80],
                    fecha=fecha,
                    horario=horario,
                    lugar=lugar,
                    precio=precio,
                    gratis=gratis,
                    url=href if href.startswith("http") else f"https://buenosaires.gob.ar{href}",
                ))
    return eventos


def fetch_turismo_semana() -> list[Evento]:
    """Scrapea agenda semanal y findexxl del Ente de Turismo GCBA."""
    urls = [
        "https://turismo.buenosaires.gob.ar/es/node/72732",
        "https://turismo.buenosaires.gob.ar/es/findexxl/BuenosAiresCultural",
    ]
    hoy = ahora_ba()
    eventos = []

    for url in urls:
        try:
            soup = fetch_soup(url)
        except Exception:
            continue

        for bloque in soup.select("div, article, section"):
            texto = bloque.get_text(" | ", strip=True)
            if "Cuándo?" not in texto and "¿Cuándo?" not in texto:
                continue
            titulo_tag = bloque.find(["h2", "h3", "h4", "strong"])
            if not titulo_tag:
                continue

            titulo = re.sub(r"\s+", " ", titulo_tag.get_text(" ", strip=True)).strip()[:130]
            if len(titulo) < 4:
                continue

            m_cuando = re.search(r"¿?Cuándo\?\s*([^|]+)", texto)
            m_donde = re.search(r"¿?Dónde\?\s*([^|]+)", texto)
            cuando_txt = m_cuando.group(1).strip() if m_cuando else ""
            donde_txt = limpiar_lugar(m_donde.group(1)) if m_donde else ""

            link_tag = bloque.find("a", href=True)
            href = link_tag["href"] if link_tag else url
            if href and not href.startswith("http"):
                href = f"https://turismo.buenosaires.gob.ar{href}"

            precio, gratis = _extraer_precio(texto)

            eventos.append(Evento(
                titulo=titulo,
                fuente="turismo.buenosaires.gob.ar",
                categoria=normalizar_categoria(texto[:150], titulo, "turismo.buenosaires.gob.ar"),
                fecha_texto=cuando_txt,
                fecha=_primer_dia_de_texto_fecha(cuando_txt, hoy) if cuando_txt else None,
                horario=_extraer_horario(cuando_txt) or _extraer_horario(texto),
                lugar=donde_txt,
                precio=precio,
                gratis=gratis,
                url=href or url,
            ))
    return eventos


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
            url=href if href.startswith("http") else f"https://wearebombo.com{href}",
        ))
    return eventos


def fetch_bombo() -> list[Evento]:
    """Bombo: fiestas electrónicas en CABA."""
    return _parsear_bombo(fetch_soup("https://wearebombo.com/eventos/ar"))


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
    return _parsear_complejo_teatral(fetch_soup("https://complejoteatral.gob.ar/agenda/"), ahora_ba())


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

def _jitter_coords(lat: float, lng: float, seed_str: str, radio: float = 0.0022) -> tuple[float, float]:
    """Aplica un desplazamiento determinístico mínimo para evitar superposición exacta de pines."""
    h = hashlib.md5(seed_str.encode("utf-8")).hexdigest()
    dx = ((int(h[:4], 16) / 65535.0) - 0.5) * 2 * radio
    dy = ((int(h[4:8], 16) / 65535.0) - 0.5) * 2 * radio
    return round(lat + dx, 6), round(lng + dy, 6)


MAX_CONSULTAS_NOMINATIM = 40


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
        coords = (ev.lat, ev.lng) if ev.lat is not None else salas_conocidas.get(_sin_acentos(ev.lugar))
        if not coords:
            coords = next(
                ((lat, lng) for clave, (lat, lng, _) in LUGARES_CABA.items() if _contiene_nombre(ev.lugar, clave)),
                None,
            )

        consulta = ev.direccion or limpiar_lugar(ev.lugar)
        es_barrio = _sin_acentos(consulta) in BARRIOS_CABA
        if not coords and consulta and not es_barrio:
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
            ev.lat, ev.lng = _jitter_coords(coords[0], coords[1], ev.titulo, radio=0.0004)
            ev.ubicacion_aprox = False
            continue

        for barrio, (lat, lng) in BARRIOS_CABA.items():
            if _contiene_nombre(f"{ev.lugar} {ev.direccion}", barrio):
                ev.lat, ev.lng = _jitter_coords(lat, lng, ev.titulo, radio=0.0035)
                ev.ubicacion_aprox = True
                break

    if cache_modificado:
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)


def _fusionar(destino: Evento, otro: Evento) -> None:
    for campo in ("horario", "lugar", "direccion", "precio"):
        if not getattr(destino, campo):
            setattr(destino, campo, getattr(otro, campo))
    if destino.lat is None:
        destino.lat, destino.lng = otro.lat, otro.lng
    destino.gratis = destino.gratis or otro.gratis


def _es_el_mismo(a: Evento, b: Evento) -> bool:
    """Mismo día y mismo título; o, entre webs distintas, las palabras de uno contenidas en el otro y la misma sala."""
    if a.fecha != b.fecha:
        return False
    ta, tb = a.clave_titulo(), b.clave_titulo()
    if ta == tb:
        return True
    if a.fuente == b.fuente or min(len(ta), len(tb)) < 5:
        return False
    palabras_a, palabras_b = (set(re.findall(r"[a-z0-9]+", _sin_acentos(e.titulo))) for e in (a, b))
    if not (palabras_a <= palabras_b or palabras_b <= palabras_a):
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
        "Charlas, Talleres y Literatura": "bg-teal-500/15 text-teal-700 dark:text-teal-300 border-teal-500/30",
    }
    return estilos.get(cat, "bg-slate-500/15 text-slate-700 dark:text-slate-300 border-slate-500/30")


def _render_tarjeta_evento(e: Evento, dia_iso: str, idx: int) -> str:
    titulo_esc = html.escape(e.titulo, quote=True)
    lugar_limpio = limpiar_lugar(e.lugar)
    lugar_esc = html.escape(lugar_limpio, quote=True)
    fuente_esc = html.escape(e.fuente, quote=True)
    cat_esc = html.escape(e.categoria or "Cultura y Paseos", quote=True)
    precio_esc = html.escape(e.precio, quote=True)
    url_esc = html.escape(e.url or "#", quote=True)
    search_blob = html.escape(
        f"{e.titulo} {lugar_limpio} {e.fuente} {e.categoria}".lower(),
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
        f'<span class="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold '
        f'bg-amber-500/10 text-amber-700 dark:text-amber-300 border border-amber-500/25">{precio_esc}</span>'
        if e.precio and not e.gratis else ""
    )

    lugar_html = (
        f'<span class="inline-flex items-center gap-1 text-xs text-slate-600 dark:text-slate-400">'
        f'<svg class="w-3.5 h-3.5 shrink-0 text-slate-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">'
        f'<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"/>'
        f'<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"/></svg>'
        f'{lugar_esc}</span>'
        if lugar_limpio else ""
    )

    cat_clase = _badge_categoria_clase(e.categoria)
    boton_mapa = (
        f'<button type="button" onclick="verEnMapa({idx}); event.stopPropagation();" '
        f'class="relative z-10 inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium '
        f'bg-sky-500/10 text-sky-700 dark:text-sky-300 hover:bg-sky-500/20 transition"><span>Mapa</span></button>'
        if e.lat is not None else ""
    )

    return f"""
    <article class="evento-card group relative rounded-2xl bg-white dark:bg-slate-900/90 border border-slate-200/80 dark:border-slate-800 p-4 shadow-sm hover:shadow-md hover:border-sky-400/60 dark:hover:border-sky-500/50 transition-all duration-150"
       data-idx="{idx}"
       data-dia="{dia_iso}"
       data-fuente="{fuente_esc}"
       data-categoria="{cat_esc}"
       data-gratis="{'1' if e.gratis else '0'}"
       data-search="{search_blob}">
      <div class="flex items-start gap-3.5">
        <div class="flex flex-col items-center justify-center min-w-[76px] px-2.5 py-2 rounded-xl bg-slate-100/90 dark:bg-slate-800/90 border border-slate-200/60 dark:border-slate-700/60 text-center shrink-0">
          <span class="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{dia_label}</span>
          {horario_html}
        </div>
        <div class="flex-1 min-w-0">
          <div class="flex items-start justify-between gap-2">
            <a href="{url_esc}" target="_blank" rel="noopener noreferrer"
               class="text-base font-semibold text-slate-900 dark:text-slate-100 group-hover:text-sky-600 dark:group-hover:text-sky-400 transition-colors leading-snug after:absolute after:inset-0">
              {titulo_esc}
            </a>
            <svg class="w-4 h-4 shrink-0 text-slate-400 group-hover:text-sky-500 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-transform mt-1" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14"/>
            </svg>
          </div>
          <div class="mt-1.5 flex flex-wrap items-center gap-2">
            {lugar_html}
            {gratis_html}
            {precio_html}
          </div>
          <div class="mt-2.5 flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-medium border {cat_clase}">
                {cat_esc}
              </span>
              <span class="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-medium bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
                {fuente_esc}
              </span>
            </div>
            {boton_mapa}
          </div>
        </div>
      </div>
    </article>"""


def generar_html(eventos: list[Evento], dias: int, obras_sin_fecha: list[Evento] | None = None) -> str:
    hoy = ahora_ba()
    eventos_ordenados = sorted(
        eventos,
        key=lambda e: (e.fecha or hoy, e.horario or "99:99", e.titulo.lower()),
    )
    tope_obras = obras_sin_fecha[:40] if obras_sin_fecha else []
    todos_eventos = list(eventos_ordenados) + tope_obras

    # Geocodificar todos los eventos a mostrar
    geocodificar_eventos(todos_eventos)

    # Asignar índice único a cada evento para vincular tarjeta <-> pin del mapa
    idx_map = {id(ev): i for i, ev in enumerate(todos_eventos)}

    # Agrupar eventos con fecha por día calendario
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

    # Efemérides argentinas destacadas de hoy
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
              Efemérides Argentinas · {formato_dia_es(hoy)}
            </span>
            <span class="text-[11px] text-slate-500 dark:text-slate-400">Wikipedia / Archivo AR</span>
          </div>
          <ul class="space-y-1">{items_ef}</ul>
        </div>"""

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
    if tope_obras:
        pills_dias.append(
            f'<button type="button" data-dia-btn="sin-fecha" class="dia-pill px-3.5 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 hover:border-sky-400 transition">'
            f'En cartel <span class="opacity-65">({len(tope_obras)})</span></button>'
        )

    opts_fuentes = ['<option value="ALL">Todas las webs (' + str(len(fuentes_unicas)) + ')</option>'] + [
        f'<option value="{html.escape(f, quote=True)}">{html.escape(f)}</option>'
        for f in fuentes_unicas
    ]
    opts_categorias = ['<option value="ALL">Todos los tipos (' + str(len(categorias_unicas)) + ')</option>'] + [
        f'<option value="{html.escape(c, quote=True)}">{html.escape(c)}</option>'
        for c in categorias_unicas
    ]

    secciones_dias = []
    for dia_iso, info in grupos_por_dia.items():
        tarjetas_html = "\n".join(_render_tarjeta_evento(e, dia_iso, idx_map[id(e)]) for e in info["eventos"])
        ef_dia_html = (
            f'<p class="mt-1 text-xs text-slate-500 dark:text-slate-400 italic">{html.escape(info["efemeride"])}</p>'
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

    seccion_sin_fecha = ""
    if tope_obras:
        tarjetas_obras = "\n".join(_render_tarjeta_evento(o, "sin-fecha", idx_map[id(o)]) for o in tope_obras)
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

    # Serializar datos de mapa para JavaScript (escapando </ para seguridad dentro de <script>)
    eventos_mapa_json = []
    for i, e in enumerate(todos_eventos):
        dia_iso = e.fecha.strftime("%Y-%m-%d") if e.fecha else "sin-fecha"
        dia_lbl = formato_dia_es(e.fecha) if e.fecha else "En cartel"
        eventos_mapa_json.append({
            "idx": i,
            "titulo": e.titulo,
            "dia": dia_iso,
            "diaLabel": dia_lbl,
            "horario": f"{e.horario} hs" if e.horario else "Consultar hr",
            "lugar": limpiar_lugar(e.lugar) or "CABA",
            "fuente": e.fuente,
            "categoria": e.categoria or "Cultura y Paseos",
            "gratis": e.gratis,
            "precio": e.precio,
            "url": e.url or "#",
            "lat": e.lat,
            "lng": e.lng,
            "aprox": e.ubicacion_aprox,
        })
    mapa_json_str = json.dumps(eventos_mapa_json, ensure_ascii=False).replace("</", "<\\/")

    total_inicial = len(todos_eventos)
    total_mapa = sum(e.lat is not None for e in todos_eventos)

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
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" crossorigin=""/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" crossorigin=""></script>
<style>
  .no-scrollbar::-webkit-scrollbar {{ display: none; }}
  .no-scrollbar {{ -ms-overflow-style: none; scrollbar-width: none; }}
  .leaflet-popup-content-wrapper {{ border-radius: 14px; padding: 2px; }}
  .leaflet-popup-content {{ margin: 10px 12px; font-family: 'Inter', system-ui, sans-serif; }}
  html.dark .leaflet-tile-pane {{
    filter: invert(100%) hue-rotate(180deg) brightness(95%) contrast(90%);
  }}
</style>
</head>
<body class="bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 font-sans antialiased min-h-screen">

  <!-- Header Sticky -->
  <header class="sticky top-0 z-30 backdrop-blur-md bg-slate-50/85 dark:bg-slate-950/85 border-b border-slate-200/80 dark:border-slate-800/80">
    <div class="max-w-4xl mx-auto px-4 py-3.5 flex items-center justify-between gap-3">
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

  <main class="max-w-4xl mx-auto px-4 pb-16">
    {efemeride_hoy_html}

    <!-- Panel de Filtros -->
    <section class="mt-5 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 p-4 shadow-sm space-y-3.5">
      <!-- Buscador -->
      <div class="relative">
        <svg class="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/>
        </svg>
        <input id="filtro-texto" type="search" placeholder="Buscar artista, obra, sala, barrio o palabra clave..."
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

      <!-- Barra de estado + selector de vista Mapa / Lista -->
      <div class="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs text-slate-500 dark:text-slate-400">
        <div class="flex items-center gap-3">
          <span id="contador-global">Mostrando {total_inicial} de {total_inicial} eventos</span>
          <button id="limpiar-filtros" type="button" class="hidden font-semibold text-sky-600 dark:text-sky-400 hover:underline">
            Limpiar filtros
          </button>
        </div>

        <div class="inline-flex rounded-xl bg-slate-100 dark:bg-slate-800 p-0.5 border border-slate-200/70 dark:border-slate-700/70">
          <button type="button" data-vista="ambos" class="vista-btn px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-white dark:bg-slate-900 text-sky-600 dark:text-sky-400 shadow-sm">
            Mapa + Lista
          </button>
          <button type="button" data-vista="mapa" class="vista-btn px-2.5 py-1 rounded-lg text-[11px] font-semibold text-slate-600 dark:text-slate-400">
            Solo Mapa
          </button>
          <button type="button" data-vista="lista" class="vista-btn px-2.5 py-1 rounded-lg text-[11px] font-semibold text-slate-600 dark:text-slate-400">
            Solo Lista
          </button>
        </div>
      </div>
    </section>

    <!-- Mapa Interactivo Sincronizado con Filtros -->
    <section id="seccion-mapa" class="mt-5 rounded-2xl overflow-hidden bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 shadow-sm">
      <div class="px-4 py-2.5 border-b border-slate-200/80 dark:border-slate-800 flex items-center justify-between text-xs">
        <span class="font-semibold text-slate-700 dark:text-slate-200">Mapa interactivo CABA (eventos filtrados)</span>
        <span id="contador-mapa" class="text-slate-500 dark:text-slate-400">{total_mapa} ubicaciones</span>
      </div>
      <div id="mapa-caba" class="w-full h-[320px] sm:h-[380px] z-10"></div>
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
    Agenda Cultural Buenos Aires · Mapa por OpenStreetMap · Efemérides por Wikipedia (CC BY-SA)
  </footer>

<script>
  const EVENTOS_DATA = {mapa_json_str};

  const estado = {{
    dia: 'ALL',
    fuente: 'ALL',
    categoria: 'ALL',
    gratis: false,
    texto: '',
    vista: 'ambos',
  }};

  const tarjetas = Array.from(document.querySelectorAll('.evento-card'));
  const grupos = Array.from(document.querySelectorAll('.dia-grupo'));
  const diaBtns = Array.from(document.querySelectorAll('.dia-pill'));
  const vistaBtns = Array.from(document.querySelectorAll('.vista-btn'));
  const selFuente = document.getElementById('filtro-fuente');
  const selCategoria = document.getElementById('filtro-categoria');
  const btnGratis = document.getElementById('filtro-gratis');
  const inputTexto = document.getElementById('filtro-texto');
  const contadorGlobal = document.getElementById('contador-global');
  const contadorMapa = document.getElementById('contador-mapa');
  const btnLimpiar = document.getElementById('limpiar-filtros');
  const boxSinResultados = document.getElementById('sin-resultados');
  const seccionMapa = document.getElementById('seccion-mapa');
  const contenedorEventos = document.getElementById('contenedor-eventos');

  // Inicializar Mapa Leaflet (OpenStreetMap sin API Key)
  const map = L.map('mapa-caba', {{ scrollWheelZoom: false }}).setView([-34.6037, -58.3816], 12);
  L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19
  }}).addTo(map);

  const markersLayer = L.layerGroup().addTo(map);
  const markersByIdx = {{}};

  function colorPorCategoria(cat) {{
    if (cat.includes('Música')) return '#8b5cf6';
    if (cat.includes('Fiestas')) return '#d946ef';
    if (cat.includes('Teatro')) return '#f59e0b';
    if (cat.includes('Arte')) return '#0ea5e9';
    if (cat.includes('Cine')) return '#f43f5e';
    if (cat.includes('Ferias')) return '#f97316';
    return '#10b981';
  }}

  function escapeHtml(str) {{
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }}

  // Crear marcadores para todos los eventos
  EVENTOS_DATA.forEach(ev => {{
    if (ev.lat == null || ev.lng == null) return;
    const color = colorPorCategoria(ev.categoria);
    const marker = L.circleMarker([ev.lat, ev.lng], {{
      radius: 8,
      fillColor: color,
      color: '#ffffff',
      weight: 2,
      opacity: 1,
      fillOpacity: 0.9
    }});

    const badgePrecio = ev.gratis
      ? '<span style="background:#10b981;color:#fff;padding:1px 6px;border-radius:99px;font-size:10px;font-weight:700;">GRATIS</span>'
      : (ev.precio ? `<span style="background:#f59e0b;color:#fff;padding:1px 6px;border-radius:99px;font-size:10px;font-weight:700;">${{escapeHtml(ev.precio)}}</span>` : '');

    const notaAprox = ev.aprox ? '<div style="font-size:10px;color:#94a3b8;margin-top:2px;">* Ubicación aproximada en CABA</div>' : '';

    marker.bindPopup(`
      <div style="min-width:200px;max-width:260px;">
        <div style="font-size:11px;font-weight:700;color:#0284c7;margin-bottom:2px;">
          ${{escapeHtml(ev.diaLabel)}} · ${{escapeHtml(ev.horario)}}
        </div>
        <div style="font-size:13px;font-weight:700;color:#0f172a;line-height:1.3;margin-bottom:4px;">
          ${{escapeHtml(ev.titulo)}}
        </div>
        <div style="font-size:11px;color:#475569;margin-bottom:6px;">
          📍 ${{escapeHtml(ev.lugar)}} ${{badgePrecio}}
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <span style="font-size:10px;color:#64748b;">${{escapeHtml(ev.fuente)}}</span>
          <a href="${{escapeHtml(ev.url)}}" target="_blank" rel="noopener noreferrer"
             style="background:#0284c7;color:#fff;text-decoration:none;padding:4px 10px;border-radius:8px;font-size:11px;font-weight:600;">
            Ir a fuente ↗
          </a>
        </div>
        ${{notaAprox}}
      </div>
    `);
    markersByIdx[ev.idx] = marker;
  }});

  function verEnMapa(idx) {{
    const marker = markersByIdx[idx];
    if (!marker) return;
    if (estado.vista === 'lista') {{
      cambiarVista('ambos');
    }}
    seccionMapa.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
    setTimeout(() => {{
      map.invalidateSize();
      map.setView(marker.getLatLng(), 15, {{ animate: true }});
      marker.openPopup();
    }}, 250);
  }}

  function cambiarVista(nuevaVista) {{
    estado.vista = nuevaVista;
    vistaBtns.forEach(b => {{
      const activa = b.dataset.vista === nuevaVista;
      b.classList.toggle('bg-white', activa);
      b.classList.toggle('dark:bg-slate-900', activa);
      b.classList.toggle('text-sky-600', activa);
      b.classList.toggle('dark:text-sky-400', activa);
      b.classList.toggle('shadow-sm', activa);
      b.classList.toggle('text-slate-600', !activa);
      b.classList.toggle('dark:text-slate-400', !activa);
    }});

    seccionMapa.classList.toggle('hidden', nuevaVista === 'lista');
    contenedorEventos.classList.toggle('hidden', nuevaVista === 'mapa');
    const mapDiv = document.getElementById('mapa-caba');
    mapDiv.style.height = nuevaVista === 'mapa' ? '520px' : '340px';
    setTimeout(() => map.invalidateSize(), 100);
  }}

  vistaBtns.forEach(btn => {{
    btn.addEventListener('click', () => cambiarVista(btn.dataset.vista));
  }});

  // Toggle Dark / Light Mode
  document.getElementById('theme-toggle').addEventListener('click', () => {{
    const isDark = document.documentElement.classList.toggle('dark');
    localStorage.theme = isDark ? 'dark' : 'light';
  }});

  function aplicarFiltros() {{
    let visiblesTotal = 0;
    markersLayer.clearLayers();
    const boundsPts = [];

    tarjetas.forEach(card => {{
      const matchDia = estado.dia === 'ALL' || card.dataset.dia === estado.dia;
      const matchFuente = estado.fuente === 'ALL' || card.dataset.fuente === estado.fuente;
      const matchCat = estado.categoria === 'ALL' || card.dataset.categoria === estado.categoria;
      const matchGratis = !estado.gratis || card.dataset.gratis === '1';
      const matchTexto = !estado.texto || card.dataset.search.includes(estado.texto);

      const visible = matchDia && matchFuente && matchCat && matchGratis && matchTexto;
      card.classList.toggle('hidden', !visible);

      if (visible) {{
        visiblesTotal++;
        const idx = Number(card.dataset.idx);
        const mk = markersByIdx[idx];
        if (mk) {{
          markersLayer.addLayer(mk);
          boundsPts.push(mk.getLatLng());
        }}
      }}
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
    contadorMapa.textContent = `${{boundsPts.length}} ubicaciones`;
    boxSinResultados.classList.toggle('hidden', visiblesTotal > 0 || tarjetas.length === 0);

    if (boundsPts.length > 0 && !seccionMapa.classList.contains('hidden')) {{
      const bounds = L.latLngBounds(boundsPts);
      map.fitBounds(bounds, {{ padding: [30, 30], maxZoom: 14 }});
    }}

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

  // Render inicial de marcadores en el mapa
  aplicarFiltros();
</script>
</body>
</html>"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dias", type=int, default=7)
    parser.add_argument("--out", default="reporte.html")
    args = parser.parse_args()

    fuentes = [
        ("pogo", lambda: fetch_pogo_finde(args.dias)),
        ("limones", fetch_limones),
        ("bombo", fetch_bombo),
        ("quepasaen", fetch_quepasaen),
        ("gcba", lambda: fetch_gcba(paginas=2)),
        ("turismo", fetch_turismo_semana),
        ("complejo_teatral", fetch_complejo_teatral),
        ("recoleta", fetch_recoleta),
        ("palacio_libertad", fetch_palacio_libertad),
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
        print(f"[ok] alternativa_teatral: {len(obras_sin_fecha)} obras")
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
