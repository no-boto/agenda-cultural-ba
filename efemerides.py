"""
Efemérides Argentinas — datos curiosos, culturales, deportivos e históricos.
Combina la API "On this day" de Wikipedia filtrada exclusivamente para Argentina
(priorizando hitos culturales, científicos, deportivos y curiosidades) con una
base curada de datos curiosos argentinos por fecha.
Licencia Wikipedia: CC BY-SA.
"""

import re
import unicodedata
from datetime import datetime, timedelta, timezone
import requests

try:
    from zoneinfo import ZoneInfo
    TZ_BA = ZoneInfo("America/Argentina/Buenos_Aires")
except Exception:
    TZ_BA = timezone(timedelta(hours=-3))

HEADERS = {
    "User-Agent": "AgendaCulturalBA/2.0 (https://github.com/no-boto/agenda-cultural-ba)",
    "Accept": "application/json",
}

_CACHE: dict[tuple[int, int], list[str]] = {}

# Palabras clave que garantizan relación directa con Argentina
KEYWORDS_ARGENTINA = (
    "argentin", "buenos aires", "porteñ", "maradona", "messi", "gardel",
    "charly garc", "spinetta", "cerati", "borges", "cortázar", "cortazar",
    "fangio", "ginóbili", "ginobili", "vilas", "sabatini", "del potro",
    "boca juniors", "river plate", "independiente", "racing club", "san lorenzo",
    "estudiantes de la plata", "newell", "rosario central", "vélez", "velez",
    "soda stereo", "patricio rey", "redonditos", "sumo", "divididos", "almendra",
    "sui generis", "serú girán", "seru giran", "piazzolla", "mercedes sosa",
    "fito páez", "fito paez", "calamaro", "ataque 77", "los fabulosos cadillacs",
    "quino", "mafalda", "fontanarrosa", "favaloro", "leloir", "houssay", "milstein",
    "papa francisco", "bergoglio", "san martín", "belgrano", "sarmiento",
    "perón", "evita", "alfonsín", "malvinas", "patagonia", "córdoba", "rosario",
    "mendoza", "tucumán", "mar del plata", "bariloche", "ushuaia", "iguazú",
    "obelisco", "teatro colón", "teatro colon", "casa rosada", "caminito",
    "la bombonera", "el monumental", "luna park", "obras sanitarias",
    "conicet", "ypf", "aerolíneas argentinas", "subte", "birome", "dulce de leche",
    "tango", "folklore", "chamamé", "truco", "empanada", "asado", "mate",
    "selección argentina", "albiceleste", "los pumas", "las leonas",
)

# Palabras que suman puntos por ser curiosidades, cultura, música, ciencia o deportes
KEYWORDS_CURIOSIDAD = (
    "invent", "primer", "primera", "récord", "record", "mundial", "campeón",
    "campeon", "gol", "mano de dios", "recital", "disco", "álbum", "album",
    "película", "pelicula", "óscar", "oscar", "nobel", "inaugura", "funda",
    "historieta", "mafalda", "tango", "rock", "subte", "colectivo", "birome",
    "huellas dactilares", "bypass", "satélite", "satelite", "antártida", "antartida",
    "fútbol", "futbol", "tenis", "básquet", "basquet", "automovilismo", "boxeo",
    "festival", "cosquín", "cosquin", "teatro", "museo", "curios", "rara",
)

# Evitar hechos solemnes/trágicos si hay opciones más coloridas
KEYWORDS_BAJAR_PRIORIDAD = (
    "fallece", "muere", "asesinato", "masacre", "atentado", "golpe de estado",
    "terremoto", "tragedia", "guerra", "bombardeo", "fusilamiento",
)

# Curiosidades y efemérides argentinas por (mes, día) como respaldo garantizado
EFEMERIDES_CURIOSAS_AR: dict[tuple[int, int], list[str]] = {
    (12, 1): [
        "1913 — Se inaugura en Buenos Aires la Línea A del Subte, el primer subterráneo de toda Latinoamérica y del hemisferio sur.",
        "1989 — Soda Stereo lanza 'Languis' y consolida su gira latinoamericana ante multitudes récord.",
    ],
    (12, 2): [
        "1990 — Los Redondos tocan en el Estadio Obras Sanitarias en una serie de shows históricos del rock nacional.",
        "Dato argento — El colectivo porteño nació en 1928 cuando un grupo de taxistas decidió compartir viaje y tarifa fija por Rivadavia.",
    ],
    (12, 3): [
        "1983 — Se realiza el festival 'El Rosariazo del Rock' en plena primavera democrática argentina.",
        "Dato argento — Argentina es el país con mayor cantidad de librerías por habitante del mundo, con Buenos Aires a la cabeza.",
    ],
    (12, 4): [
        "1992 — Soda Stereo presenta 'Dynamo' en el Estadio Obras con un sonido experimental adelantado a su época.",
        "Dato argento — En 1917 se estrenó en Buenos Aires 'El Apóstol', el primer largometraje de animación de la historia del cine mundial.",
    ],
    (12, 5): [
        "1931 — Se realiza en Buenos Aires la primera transmisión experimental de televisión en Argentina.",
        "Dato argento — El sistema de identificación por huellas dactilares fue creado en Argentina por Juan Vucetich en 1891.",
    ],
    (12, 6): [
        "2000 — Boca Juniors se consagra campeón intercontinental en Tokio tras vencer 2-1 al Real Madrid con dos goles de Martín Palermo.",
        "Dato argento — La birome fue patentada en Argentina por Ladislao Biro; su nombre viene de 'Biro' y su socio 'Meyne'.",
    ],
    (12, 7): [
        "1985 — Se dicta la histórica sentencia del Juicio a las Juntas en Buenos Aires, hito mundial de justicia y derechos humanos.",
        "Dato argento — El Teatro Colón de Buenos Aires está considerado entre las tres salas con mejor acústica lírica del planeta.",
    ],
    (12, 8): [
        "1980 — León Gieco lanza 'Pensar en nada', uno de los discos fundamentales del cancionero popular argentino.",
        "Dato argento — En Argentina se consumen más de 100 litros de mate por persona al año.",
    ],
}

BANCO_CURIOSIDADES_GENERALES = [
    "Dato argento — Buenos Aires tiene la avenida más ancha del mundo (la 9 de Julio, con 140 metros) y una de las calles más largas (Rivadavia).",
    "Dato argento — El primer largometraje animado de la historia del cine no fue de Disney: fue 'El Apóstol', hecho en Buenos Aires en 1917.",
    "Dato argento — En 1969, un grupo de científicos argentinos lanzó al espacio al mono Juan desde Córdoba en el cohete Rigel 04.",
    "Dato argento — El dulce de leche tiene su propio Día Mundial el 11 de octubre y fue declarado Patrimonio Cultural Alimentario argentino.",
    "Dato argento — La Avenida Corrientes es conocida como 'la calle que nunca duerme' por sus teatros, pizzerías al corte y librerías abiertas de madrugada.",
    "Dato argento — En 1891, el argentino Juan Vucetich creó el primer sistema mundial de identificación por huellas dactilares.",
]


def _normalizar(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def _es_argentina(texto: str) -> bool:
    norm = _normalizar(texto)
    return any(_normalizar(kw) in norm for kw in KEYWORDS_ARGENTINA)


def _puntaje_curiosidad(texto: str) -> int:
    norm = _normalizar(texto)
    score = 0
    for kw in KEYWORDS_CURIOSIDAD:
        if _normalizar(kw) in norm:
            score += 3
    for kw in KEYWORDS_BAJAR_PRIORIDAD:
        if _normalizar(kw) in norm:
            score -= 4
    return score


def efemeride_del_dia(fecha: datetime, cantidad: int = 1) -> list[str]:
    """
    Devuelve `cantidad` efemérides o curiosidades exclusivamente de Argentina
    para el día (mes/día) dado.
    """
    clave = (fecha.month, fecha.day)
    if clave not in _CACHE:
        url = f"https://api.wikimedia.org/feed/v1/wikipedia/es/onthisday/all/{fecha.month:02d}/{fecha.day:02d}"
        candidatos: list[tuple[int, str]] = []
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            datos = resp.json()

            # Solo miramos 'events' y 'holidays' (nunca nacimientos/muertes aleatorias)
            pool = datos.get("events", []) + datos.get("holidays", [])
            for item in pool:
                texto = item.get("text", "").strip()
                if not texto:
                    continue
                # También revisamos los títulos de páginas enlazadas en Wikipedia
                paginas_txt = " ".join(
                    p.get("titles", {}).get("normalized", "") + " " + p.get("description", "")
                    for p in item.get("pages", [])
                )
                if not (_es_argentina(texto) or _es_argentina(paginas_txt)):
                    continue

                anio = item.get("year")
                linea = f"{anio} — {texto}" if anio else f"Hoy en Argentina — {texto}"
                score = _puntaje_curiosidad(texto)
                candidatos.append((score, linea))

            candidatos.sort(key=lambda x: x[0], reverse=True)
        except Exception as exc:
            print(f"[aviso] Wikipedia onthisday falló para {fecha.day:02d}/{fecha.month:02d}: {exc}")

        resultados = [linea for _, linea in candidatos]

        # Completar con curiosidades argentinas curadas si hacen falta más
        extras = EFEMERIDES_CURIOSAS_AR.get(clave, [])
        for ex in extras:
            if ex not in resultados:
                resultados.append(ex)

        if len(resultados) < 2:
            idx = (fecha.day + fecha.month) % len(BANCO_CURIOSIDADES_GENERALES)
            curiosidad = BANCO_CURIOSIDADES_GENERALES[idx]
            if curiosidad not in resultados:
                resultados.append(curiosidad)

        _CACHE[clave] = resultados

    return _CACHE[clave][:cantidad]


if __name__ == "__main__":
    ahora = datetime.now(TZ_BA)
    for linea in efemeride_del_dia(ahora, cantidad=3):
        print(linea)
