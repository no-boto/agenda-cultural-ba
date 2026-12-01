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
from concurrent.futures import ThreadPoolExecutor, as_completed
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
    "under club": (-34.5858, -58.4357, "Under Club (Palermo)"),
    "niceto club": (-34.5867, -58.4369, "Niceto Club (Palermo)"),
    "niceto bar": (-34.5869, -58.4371, "Niceto Bar (Palermo)"),
    "la tangente": (-34.5852, -58.4351, "La Tangente (Palermo)"),
    "makena": (-34.5844, -58.4335, "Makena Cantina Club (Palermo)"),
    "lucille": (-34.5841, -58.4342, "Club Lucille (Palermo)"),
    "thelonious": (-34.5819, -58.4235, "Thelonious Club (Palermo)"),
    "bebop club": (-34.5885, -58.4264, "Bebop Club (Palermo)"),
    "strummer bar": (-34.5892, -58.4321, "Strummer Bar (Palermo)"),
    "crobar": (-34.5712, -58.4198, "Crobar (Palermo)"),
    "mandarine park": (-34.5618, -58.4045, "Mandarine Park (Costanera)"),
    "punta carrasco": (-34.5605, -58.4022, "Punta Carrasco (Costanera)"),
    "moscu": (-34.5612, -58.4038, "Moscú (Costanera)"),
    "moscú": (-34.5612, -58.4038, "Moscú (Costanera)"),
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
    "teatro vorterix": (-34.5772, -58.4449, "Teatro Vorterix (Colegiales)"),
    "vorterix": (-34.5772, -58.4449, "Teatro Vorterix (Colegiales)"),
    "groove": (-34.5808, -58.4216, "Groove (Palermo)"),
    "el teatro flores": (-34.6295, -58.4678, "El Teatro Flores"),
    "teatro flores": (-34.6295, -58.4678, "El Teatro Flores"),
    "uniclub": (-34.6032, -58.4136, "Uniclub (Abasto)"),
    "ciudad cultural konex": (-34.6054, -58.4109, "Ciudad Cultural Konex (Abasto)"),
    "konex": (-34.6054, -58.4109, "Ciudad Cultural Konex (Abasto)"),
    "el emergente": (-34.6024, -58.4148, "El Emergente (Abasto)"),
    "cafe vinilo": (-34.5962, -58.4281, "Café Vinilo (Villa Crespo)"),
    "café vinilo": (-34.5962, -58.4281, "Café Vinilo (Villa Crespo)"),
    "timbre 4": (-34.6224, -58.4158, "Timbre 4 (Boedo)"),
    "galpon de guevara": (-34.5882, -58.4495, "El Galpón de Guevara (Chacarita)"),
    "galpón de guevara": (-34.5882, -58.4495, "El Galpón de Guevara (Chacarita)"),
    "art media": (-34.5878, -58.4521, "C Complejo Art Media (Chacarita)"),
    "complejo art media": (-34.5878, -58.4521, "C Complejo Art Media (Chacarita)"),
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
    "deseo": (-34.5871, -58.4512, "Deseo (Chacarita)"),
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

# Mapeo de códigos de sala usados en slugs de limones.ar
LIMONES_SLUGS: dict[str, str] = {
    "MOVISTAR": "Movistar Arena",
    "OBRAS": "Estadio Obras Sanitarias",
    "NICETO": "Niceto Club",
    "VORTERIX": "Teatro Vorterix",
    "GROOVE": "Groove",
    "LUNA": "Estadio Luna Park",
    "GRANREX": "Teatro Gran Rex",
    "OPERA": "Teatro Ópera",
    "FLORES": "El Teatro Flores",
    "UNICLUB": "Uniclub",
    "KONEX": "Ciudad Cultural Konex",
    "VELEZ": "Estadio Vélez Sarsfield",
    "RIVER": "Estadio Monumental",
    "FERRO": "Estadio Ferro",
    "COLON": "Teatro Colón",
    "CCK": "Palacio Libertad",
    "USINA": "Usina del Arte",
    "MUSEUM": "Museum Live",
    "MANDARINE": "Mandarine Park",
    "TANGENTE": "La Tangente",
    "MAKENA": "Makena Cantina Club",
    "LUCILLE": "Club Lucille",
    "BEBOP": "Bebop Club",
    "STRUMMER": "Strummer Bar",
    "TRASTIENDA": "La Trastienda",
    "ND": "ND Teatro",
    "COLISEO": "Teatro Coliseo",
    "PICADERO": "Teatro Picadero",
    "METROPOLITAN": "Teatro Metropolitan",
    "ARTMEDIA": "C Complejo Art Media",
    "DESEO": "Deseo",
    "MATIENZO": "Club Cultural Matienzo",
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


def normalizar_categoria(raw_cat: str = "", titulo: str = "", fuente: str = "") -> str:
    """Unifica categorías heterogéneas en etiquetas claras para el filtro."""
    texto = f"{raw_cat} {titulo} {fuente}".lower()

    if "bombo" in fuente or any(k in texto for k in (
        "rave", "electrónica", "electronica", "techno", "house", "dj ", "fiesta", "club", "garage", "cachengue", "bresh"
    )):
        return "Fiestas y Electrónica"
    if any(k in texto for k in (
        "recital", "concierto", "música", "musica", "banda", "show en vivo", "jazz",
        "rock", "folklore", "tango", "sinfónica", "orquesta", "acústico", "acustico"
    )) or fuente in ("pogo.ar", "limones.ar"):
        return "Música y Recitales"
    if any(k in texto for k in (
        "teatro", "obra", "danza", "escénic", "escenic", "comedia", "stand up",
        "dramaturgia", "ballet", "musical", "unipersonal", "impro"
    )) or fuente in ("complejoteatral.gob.ar", "alternativateatral.com"):
        return "Teatro y Artes Escénicas"
    if any(k in texto for k in (
        "cine", "película", "pelicula", "proyección", "proyeccion", "audiovisual",
        "documental", "festival de cine", "cortometraje", "ciclo de cine"
    )):
        return "Cine y Audiovisual"
    if any(k in texto for k in (
        "muestra", "exposición", "exposicion", "museo", "galería", "galeria",
        "arte", "fotografía", "fotografia", "pintura", "escultura", "instalación", "instalacion"
    )):
        return "Arte y Exposiciones"
    if any(k in texto for k in (
        "feria", "gastronom", "degustación", "degustacion", "mercado", "comida", "café", "vino", "cerveza"
    )):
        return "Ferias y Gastronomía"
    if any(k in texto for k in (
        "taller", "charla", "conferencia", "literatura", "libro", "lectura", "poesía", "poesia", "visita guiada", "recorrido"
    )):
        return "Charlas, Talleres y Literatura"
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
    lat: Optional[float] = None
    lng: Optional[float] = None
    ubicacion_aprox: bool = False

    def clave_dedupe(self) -> str:
        base = unicodedata.normalize("NFKD", self.titulo.lower())
        base = "".join(c for c in base if not unicodedata.combining(c))
        base = re.sub(r"[^a-z0-9]+", "", base)
        return base[:42]


def _extraer_horario(texto: str) -> str:
    """Extrae horarios como '20:30', '20.30 h', '23:00 hs' o '20 h'."""
    if not texto:
        return ""
    m = re.search(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\s*(?:hs?|hrs?)?\b", texto, re.I)
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    m_hora_sola = re.search(r"\b([01]?\d|2[0-3])\s*(?:hs|hrs|h)\b", texto, re.I)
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


def _primer_dia_de_texto_fecha(texto: str, hoy: datetime) -> Optional[datetime]:
    """
    Parsea fechas y rangos en español:
      - 'HOY', 'MAÑANA'
      - 'Del 28 de noviembre al 5 de diciembre' (si hoy está dentro del rango, devuelve hoy)
      - 'Viernes 4, sábado 5 y domingo 6 de diciembre'
      - '4 y 5 de diciembre'
      - '8 de mayo'
      - 'Jueves a domingos' / 'Todos los viernes'
    """
    if not texto:
        return None
    texto_low = texto.lower()
    hoy_base = hoy.replace(hour=0, minute=0, second=0, microsecond=0)

    if "hoy" in texto_low:
        return hoy_base
    if "mañana" in texto_low:
        return hoy_base + timedelta(days=1)

    # 1) Rango entre dos meses distintos: "del 28 de noviembre al 6 de diciembre"
    m_rango2 = re.search(
        r"(\d{1,2})\s+de\s+([a-záéíóúñ]+)\s+(?:al|hasta(?:\s+el)?)\s+(\d{1,2})\s+de\s+([a-záéíóúñ]+)",
        texto_low,
    )
    if m_rango2:
        d1, mes1_s, d2, mes2_s = int(m_rango2.group(1)), m_rango2.group(2), int(m_rango2.group(3)), m_rango2.group(4)
        mes1, mes2 = MESES.get(mes1_s), MESES.get(mes2_s)
        if mes1 and mes2:
            try:
                f1 = datetime(hoy.year, mes1, d1)
                anio2 = hoy.year + 1 if mes2 < mes1 else hoy.year
                f2 = datetime(anio2, mes2, d2)
                if f1 <= hoy_base <= f2:
                    return hoy_base
                return f1
            except ValueError:
                pass

    # 2) Rango o lista dentro de un mismo mes: "4, 5 y 6 de diciembre" / "del 2 al 8 de diciembre"
    m_lista_mes = re.search(
        r"((?:\d{1,2}\s*(?:,|y|al|a)\s*)*\d{1,2})\s+de\s+([a-záéíóúñ]+)",
        texto_low,
    )
    if m_lista_mes:
        dias_nums = [int(x) for x in re.findall(r"\d{1,2}", m_lista_mes.group(1))]
        mes = MESES.get(m_lista_mes.group(2))
        if mes and dias_nums:
            fechas_validas = []
            for d in dias_nums:
                try:
                    f = datetime(hoy.year, mes, d)
                    if f < hoy_base - timedelta(days=60):
                        f = f.replace(year=hoy.year + 1)
                    fechas_validas.append(f)
                except ValueError:
                    continue
            if fechas_validas:
                # Si es rango "del X al Y" y hoy está en el medio
                if "al" in m_lista_mes.group(1) and len(fechas_validas) >= 2:
                    if fechas_validas[0] <= hoy_base <= fechas_validas[-1]:
                        return hoy_base
                proximas = [f for f in fechas_validas if f >= hoy_base]
                return proximas[0] if proximas else fechas_validas[0]

    # 3) Días de la semana recurrentes ej. "Jueves a domingos", "Viernes y sábados", "Todos los miércoles"
    dias_encontrados = []
    for nombre_dia, num_dia in DIAS_NOMBRE_A_NUM.items():
        if re.search(rf"\b{nombre_dia}\b", texto_low):
            dias_encontrados.append(num_dia)

    m_rango_dias = re.search(
        r"\b(lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bados?|domingos?)\s+a\s+(lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bados?|domingos?)\b",
        texto_low,
    )
    if m_rango_dias:
        d_ini = DIAS_NOMBRE_A_NUM.get(m_rango_dias.group(1).rstrip("s"))
        d_fin = DIAS_NOMBRE_A_NUM.get(m_rango_dias.group(2).rstrip("s"))
        if d_ini is not None and d_fin is not None:
            curr = d_ini
            dias_encontrados = [curr]
            while curr != d_fin:
                curr = (curr + 1) % 7
                dias_encontrados.append(curr)

    if dias_encontrados:
        for offset in range(7):
            cand = hoy_base + timedelta(days=offset)
            if cand.weekday() in dias_encontrados:
                return cand

    return None


def _enriquecer_detalle_pogo(ev: Evento) -> Evento:
    """
    Visita la página individual de pogo.ar para extraer con precisión quirúrgica:
    título real, lugar exacto (ej. 'Under Club'), hora exacta (ej. '23:00') y precio/Gratis.
    """
    try:
        soup = fetch_soup(ev.url, timeout=12)
        # 1. Título real desde h1 o meta og:title
        h1 = soup.find("h1")
        if h1:
            t_h1 = re.sub(r"\s+", " ", h1.get_text(" ", strip=True)).strip()
            if len(t_h1) > 2:
                ev.titulo = t_h1[:130]

        # 2. Extraer bloques estructurados de la ficha
        textos = [re.sub(r"\s+", " ", s).strip() for s in soup.stripped_strings if s.strip()]
        full_txt = " | ".join(textos)

        # Buscar horario: en pogo.ar suele aparecer "23:00" seguido de "Hora"
        for i, tok in enumerate(textos):
            if tok.lower() == "hora" and i > 0:
                hr = _extraer_horario(textos[i - 1])
                if hr:
                    ev.horario = hr
                    break
        if not ev.horario:
            ev.horario = _extraer_horario(full_txt)

        # Buscar precio/gratis: en pogo.ar aparece "Gratis" o "$ 8.000" seguido de "entrada"
        for i, tok in enumerate(textos):
            if tok.lower() in ("entrada", "entradas") and i > 0:
                p_str, es_gratis = _extraer_precio(textos[i - 1])
                if es_gratis:
                    ev.gratis = True
                    ev.precio = ""
                    break
                if p_str:
                    ev.precio = p_str
                    break
        if not ev.gratis and not ev.precio:
            p_str, es_gratis = _extraer_precio(full_txt)
            ev.gratis = es_gratis
            if p_str:
                ev.precio = p_str

        # Buscar lugar: suele aparecer como "Under Club, CABA"
        for tok in textos:
            if ", caba" in tok.lower() or ", capital federal" in tok.lower():
                lug = limpiar_lugar(tok)
                if lug and lug.lower() != ev.titulo.lower():
                    ev.lugar = lug
                    break

        # Categoría por tags visibles (Fiesta, Recital, Teatro, etc.)
        for tok in textos[:15]:
            low = tok.lower()
            if low in ("fiesta", "electrónica", "electronica", "techno", "house", "garage"):
                ev.categoria = "Fiestas y Electrónica"
                break
            if low in ("recital", "concierto", "música", "musica", "show"):
                ev.categoria = "Música y Recitales"
                break
            if low in ("teatro", "obra", "danza", "stand up"):
                ev.categoria = "Teatro y Artes Escénicas"
                break
    except Exception:
        pass
    return ev


def fetch_pogo_finde() -> list[Evento]:
    """
    Scrapea pogo.ar/ciudad/caba/este-finde/ y pogo.ar/ciudad/caba/,
    filtrando monogramas de 2 letras (como 'BA') y enriqueciendo cada evento
    con su ficha individual en paralelo.
    """
    urls = [
        "https://pogo.ar/ciudad/caba/este-finde/",
        "https://pogo.ar/ciudad/caba/",
    ]
    eventos_raw: dict[str, Evento] = {}

    for url in urls:
        try:
            soup = fetch_soup(url)
        except Exception:
            continue

        for link in soup.select("a[href*='/evento/']"):
            href = link.get("href", "")
            full_url = href if href.startswith("http") else f"https://pogo.ar{href}"
            if full_url in eventos_raw:
                continue

            m_fecha = re.search(r"(\d{4})-(\d{2})-(\d{2})/?$", href)
            fecha = (
                datetime(int(m_fecha.group(1)), int(m_fecha.group(2)), int(m_fecha.group(3)))
                if m_fecha else None
            )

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

                # Ignorar separadores, monogramas de avatar de 1-2 letras (ej. "BA") y etiquetas
                if frag_norm in ("·", "|", "-", "•", "."):
                    continue
                if re.match(r"^[A-Z0-9]{1,2}$", frag_norm):
                    continue
                if frag_low in ("caba", "capital federal", "buenos aires", "fiesta", "recital", "teatro"):
                    continue
                if re.match(r"^\d{1,2}\s+[a-záéíóú]{3,4}\.?$", frag_low):
                    continue
                if re.match(r"^(?:en\s+\d+\s+d[ií]as?|hoy|mañana)$", frag_low):
                    continue

                m_hr = re.match(r"^(\d{1,2}:\d{2})\s*(?:hs?|hrs?)?$", frag_low)
                if m_hr:
                    horario = _extraer_horario(m_hr.group(1))
                    continue

                p_str, es_g = _extraer_precio(frag_norm)
                if es_g:
                    gratis = True
                    continue
                if p_str:
                    precio = p_str
                    continue

                textos_utiles.append(frag_norm)

            titulo = textos_utiles[0] if textos_utiles else ""
            lugar = limpiar_lugar(textos_utiles[1]) if len(textos_utiles) >= 2 else ""

            if not titulo or len(titulo) <= 2:
                continue

            eventos_raw[full_url] = Evento(
                titulo=titulo[:130],
                fuente="pogo.ar",
                categoria=normalizar_categoria("", titulo, "pogo.ar"),
                fecha=fecha,
                horario=horario,
                lugar=lugar,
                precio=precio,
                gratis=gratis,
                url=full_url,
            )

    lista = list(eventos_raw.values())
    # Enriquecer en paralelo las fichas de pogo.ar (hasta 45 eventos)
    if lista:
        with ThreadPoolExecutor(max_workers=8) as pool:
            futuros = [pool.submit(_enriquecer_detalle_pogo, ev) for ev in lista[:45]]
            for _ in as_completed(futuros):
                pass
    return lista


def fetch_limones() -> list[Evento]:
    """Agenda independiente de recitales con extracción limpia de sala desde el slug o tarjeta."""
    url = "https://limones.ar/"
    soup = fetch_soup(url)
    eventos = []

    for link in soup.select("a[href*='/recital/']"):
        titulo = re.sub(r"\s+", " ", link.get_text(" ", strip=True)).strip()
        href = link.get("href", "")
        if not titulo or len(titulo) < 2:
            continue

        full_url = href if href.startswith("http") else f"https://limones.ar{href}"
        m_fecha = re.search(r"-(\d{4})-(\d{2})-(\d{2})(?:-([A-Za-z0-9_-]+))?/?$", href)
        fecha = (
            datetime(int(m_fecha.group(1)), int(m_fecha.group(2)), int(m_fecha.group(3)))
            if m_fecha else None
        )

        # Intentar sacar sala del código al final del slug (ej: -MOVISTAR, -OBRAS, -NICETO)
        lugar = ""
        if m_fecha and m_fecha.group(4):
            cod_sala = m_fecha.group(4).upper().replace("-", "")
            lugar = LIMONES_SLUGS.get(cod_sala, "")

        contenedor = link.find_parent(["li", "article", "tr", "div"]) or link.parent
        texto_ctx = contenedor.get_text(" | ", strip=True) if contenedor else ""
        horario = _extraer_horario(texto_ctx)
        precio, gratis = _extraer_precio(texto_ctx)

        if not lugar and contenedor:
            partes = [p.strip() for p in texto_ctx.split("|") if p.strip() and p.strip() != titulo]
            for p in partes:
                if re.match(r"^(?:lun|mar|mi[eé]|jue|vie|s[aá]b|dom|\d)", p, re.I):
                    continue
                cand = limpiar_lugar(p)
                if cand and cand.lower() != titulo.lower():
                    lugar = cand
                    break

        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="limones.ar",
            fecha=fecha,
            horario=horario,
            lugar=lugar,
            precio=precio,
            gratis=gratis,
            categoria="Música y Recitales",
            url=full_url,
        ))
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
                    categoria=normalizar_categoria(texto_bloque, titulo, "buenosaires.gob.ar"),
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


def fetch_bombo() -> list[Evento]:
    """Bombo: fiestas electrónicas en CABA."""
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
        precio, gratis = _extraer_precio(texto)

        # Intentar separar título y club si vienen en fragmentos distintos
        frags = [s.strip() for s in link.stripped_strings if s.strip()]
        frags_limpios = [
            f for f in frags
            if not re.match(r"^[A-ZÁÉÍÓÚ]{3}\s+\d{1,2}$", f, re.I)
            and "caba" not in f.lower()
            and not _extraer_horario(f)
        ]
        titulo_limpio = frags_limpios[0] if frags_limpios else re.sub(r"\b[A-ZÁÉÍÓÚ]{3}\s+\d{1,2}\b", "", texto).strip()
        lugar = limpiar_lugar(frags_limpios[1]) if len(frags_limpios) >= 2 else "CABA"

        eventos.append(Evento(
            titulo=titulo_limpio[:130],
            fuente="wearebombo.com",
            categoria="Fiestas y Electrónica",
            fecha=fecha,
            horario=horario,
            lugar=lugar or "CABA",
            precio=precio,
            gratis=gratis,
            url=href if href.startswith("http") else f"https://wearebombo.com{href}",
        ))
    return eventos


def fetch_complejo_teatral() -> list[Evento]:
    """Agenda oficial del Complejo Teatral de Buenos Aires."""
    url = "https://complejoteatral.gob.ar/agenda/"
    soup = fetch_soup(url)
    hoy = ahora_ba()
    eventos = []

    for h2 in soup.select("h2, h3"):
        titulo = re.sub(r"\s+", " ", h2.get_text(" ", strip=True)).strip()
        if not titulo or len(titulo) < 3 or titulo.lower() in ("agenda ctba", "agenda", "menú"):
            continue

        contenedor = h2.find_parent(["article", "div", "li"]) or h2.parent
        texto_bloque = contenedor.get_text(" | ", strip=True) if contenedor else ""

        fecha = _primer_dia_de_texto_fecha(texto_bloque, hoy)
        horario = _extraer_horario(texto_bloque)
        precio, gratis = _extraer_precio(texto_bloque)

        sala = ""
        for cand_sala in ("Teatro San Martín", "Teatro Regio", "Teatro Alvear", "Teatro de la Ribera", "Cine Teatro El Plata", "Sala Martín Coronado", "Sala Casacuberta", "Sala Cunill Cabanellas"):
            if cand_sala.lower() in texto_bloque.lower():
                sala = cand_sala
                break

        link_info = h2.find("a", href=True) or (contenedor.find("a", href=True) if contenedor else None)
        href = link_info["href"] if link_info else url
        if href and not href.startswith("http"):
            href = f"https://complejoteatral.gob.ar{href}"

        eventos.append(Evento(
            titulo=titulo[:130],
            fuente="complejoteatral.gob.ar",
            categoria="Teatro y Artes Escénicas",
            fecha_texto=texto_bloque[:100],
            fecha=fecha,
            horario=horario,
            lugar=sala or "Complejo Teatral de Buenos Aires",
            precio=precio,
            gratis=gratis,
            url=href or url,
        ))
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

def _jitter_coords(lat: float, lng: float, seed_str: str, radio: float = 0.0022) -> tuple[float, float]:
    """Aplica un desplazamiento determinístico mínimo para evitar superposición exacta de pines."""
    h = hashlib.md5(seed_str.encode("utf-8")).hexdigest()
    dx = ((int(h[:4], 16) / 65535.0) - 0.5) * 2 * radio
    dy = ((int(h[4:8], 16) / 65535.0) - 0.5) * 2 * radio
    return round(lat + dx, 6), round(lng + dy, 6)


def geocodificar_eventos(eventos: list[Evento], cache_path: str = "geocode_cache.json") -> None:
    """Asigna lat/lng en CABA usando diccionario de salas, barrios y Nominatim con caché."""
    cache: dict[str, list[float]] = {}
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                cache = json.load(f)
        except Exception:
            cache = {}

    consultas_nominatim = 0
    cache_modificado = False

    for ev in eventos:
        blob = f"{ev.lugar} {ev.titulo}".lower()

        # 1. Buscar en diccionario de espacios culturales de CABA
        encontrado = False
        for clave, (lat, lng, nombre_std) in LUGARES_CABA.items():
            if clave in blob:
                ev.lat, ev.lng = _jitter_coords(lat, lng, ev.titulo, radio=0.0004)
                if not ev.lugar:
                    ev.lugar = nombre_std
                ev.ubicacion_aprox = False
                encontrado = True
                break
        if encontrado:
            continue

        # 2. Buscar en diccionario de los 48 barrios de CABA
        for barrio, (lat, lng) in BARRIOS_CABA.items():
            if re.search(rf"\b{re.escape(barrio)}\b", blob):
                ev.lat, ev.lng = _jitter_coords(lat, lng, ev.titulo, radio=0.0035)
                ev.ubicacion_aprox = True
                encontrado = True
                break
        if encontrado:
            continue

        # 3. Buscar en caché o Nominatim (OpenStreetMap) si hay nombre de sala concreto
        lugar_limpio = limpiar_lugar(ev.lugar)
        if lugar_limpio:
            clave_cache = lugar_limpio.lower()
            if clave_cache in cache:
                coords = cache[clave_cache]
                if coords:
                    ev.lat, ev.lng = _jitter_coords(coords[0], coords[1], ev.titulo, radio=0.0004)
                    ev.ubicacion_aprox = False
                    continue
            elif consultas_nominatim < 12:
                consultas_nominatim += 1
                try:
                    q = f"{lugar_limpio}, Ciudad Autónoma de Buenos Aires, Argentina"
                    r = requests.get(
                        "https://nominatim.openstreetmap.org/search",
                        params={
                            "q": q,
                            "format": "json",
                            "limit": 1,
                            "viewbox": "-58.5315,-34.7052,-58.3351,-34.5265",
                            "bounded": 1,
                        },
                        headers={"User-Agent": "AgendaCulturalBA/2.0"},
                        timeout=6,
                    )
                    data = r.json()
                    if data:
                        lat_n, lng_n = float(data[0]["lat"]), float(data[0]["lon"])
                        cache[clave_cache] = [lat_n, lng_n]
                        ev.lat, ev.lng = _jitter_coords(lat_n, lng_n, ev.titulo, radio=0.0004)
                        ev.ubicacion_aprox = False
                        cache_modificado = True
                        time.sleep(1.0)
                        continue
                    else:
                        cache[clave_cache] = []
                        cache_modificado = True
                except Exception:
                    pass

        # 4. Respaldo: zona céntrica/cultural de CABA con dispersión suave
        ev.lat, ev.lng = _jitter_coords(-34.6037, -58.3816, ev.titulo, radio=0.018)
        ev.ubicacion_aprox = True

    if cache_modificado:
        try:
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False, indent=2)
        except Exception:
            pass


def dedupe(eventos: list[Evento]) -> list[Evento]:
    vistos: dict[str, Evento] = {}
    for e in eventos:
        clave = e.clave_dedupe()
        if not clave:
            continue
        if clave not in vistos:
            vistos[clave] = e
        else:
            existente = vistos[clave]
            if not existente.horario and e.horario:
                existente.horario = e.horario
            if not existente.lugar and e.lugar:
                existente.lugar = e.lugar
            if not existente.precio and e.precio:
                existente.precio = e.precio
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
            <button type="button" onclick="verEnMapa({idx}); event.stopPropagation();"
              class="relative z-10 inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium bg-sky-500/10 text-sky-700 dark:text-sky-300 hover:bg-sky-500/20 transition">
              <span>Mapa</span>
            </button>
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
    mapa_json_str = json.dumps(eventos_mapa_json, ensure_ascii=False).replace("</", "<\/")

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
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" crossorigin=""/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" crossorigin=""></script>
<style>
  .no-scrollbar::-webkit-scrollbar {{ display: none; }}
  .no-scrollbar {{ -ms-overflow-style: none; scrollbar-width: none; }}
  .leaflet-popup-content-wrapper {{ border-radius: 14px; padding: 2px; }}
  .leaflet-popup-content {{ margin: 10px 12px; font-family: 'Inter', system-ui, sans-serif; }}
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
        <span id="contador-mapa" class="text-slate-500 dark:text-slate-400">{total_inicial} ubicaciones</span>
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

  // Inicializar Mapa Leaflet
  const map = L.map('mapa-caba', {{ scrollWheelZoom: false }}).setView([-34.6037, -58.3816], 12);
  let tileLayer = null;

  function actualizarTilesMapa() {{
    const isDark = document.documentElement.classList.contains('dark');
    const url = isDark
      ? 'https://{{s}}.basemaps.cartocdn.com/dark_all/{{z}}/{{x}}/{{y}}{{r}}.png'
      : 'https://{{s}}.basemaps.cartocdn.com/rastertiles/voyager/{{z}}/{{x}}/{{y}}{{r}}.png';
    if (tileLayer) map.removeLayer(tileLayer);
    tileLayer = L.tileLayer(url, {{
      attribution: '&copy; OpenStreetMap &copy; CARTO',
      subdomains: 'abcd',
      maxZoom: 19
    }}).addTo(map);
  }}
  actualizarTilesMapa();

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
    actualizarTilesMapa();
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
        ("pogo", fetch_pogo_finde),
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
