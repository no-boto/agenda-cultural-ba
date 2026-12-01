"""
Efemérides — dato histórico para cada día de la semana.
Usa la API pública "On this day" de Wikipedia (Wikimedia Foundation).
Licencia: CC BY-SA — atribuido a Wikipedia en el reporte.
"""

from datetime import datetime, timedelta, timezone
import requests

try:
    from zoneinfo import ZoneInfo
    TZ_BA = ZoneInfo("America/Argentina/Buenos_Aires")
except Exception:
    TZ_BA = timezone(timedelta(hours=-3))

HEADERS = {
    "User-Agent": "AgendaCulturalBA/1.0 (https://github.com/no-boto/agenda-cultural-ba)",
    "Accept": "application/json",
}

_CACHE: dict[tuple[int, int], list[str]] = {}


def efemeride_del_dia(fecha: datetime, cantidad: int = 1) -> list[str]:
    """
    Devuelve `cantidad` líneas de efemérides para el día (mes/día) dado.
    Usa caché en memoria para evitar consultas duplicadas en la misma ejecución.
    """
    clave = (fecha.month, fecha.day)
    if clave not in _CACHE:
        url = f"https://api.wikimedia.org/feed/v1/wikipedia/es/onthisday/selected/{fecha.month:02d}/{fecha.day:02d}"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            datos = resp.json()
            eventos = datos.get("selected", [])
            _CACHE[clave] = [
                f"{e['year']} — {e['text']}"
                for e in eventos
                if "text" in e and "year" in e
            ]
        except Exception as exc:
            print(f"[aviso] No se pudieron obtener efemérides para {fecha.day:02d}/{fecha.month:02d}: {exc}")
            _CACHE[clave] = []

    return _CACHE[clave][:cantidad]


if __name__ == "__main__":
    ahora = datetime.now(TZ_BA)
    for linea in efemeride_del_dia(ahora, cantidad=3):
        print(linea)
        
