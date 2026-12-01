"""
Efemérides — dato de color para cada día de la semana.
Usa la API pública "On this day" de Wikipedia (Wikimedia Foundation).
Licencia: CC BY-SA — si publicás el reporte, atribuí a Wikipedia.

Uso:
    from efemerides import efemeride_del_dia
    print(efemeride_del_dia(datetime(2026, 11, 30)))
"""

import requests
from datetime import datetime

HEADERS = {"User-Agent": "AgendaCulturalBA/0.1 (uso personal)"}


def efemeride_del_dia(fecha: datetime, cantidad: int = 1) -> list[str]:
    """
    Devuelve `cantidad` líneas de efemérides para el día (mes/día) dado.
    OJO con copyright: Wikipedia da el resumen ya corto, pero si lo vas a
    publicar igual conviene parafrasear en vez de copiar textual, y
    siempre atribuir a Wikipedia.
    """
    mes, dia = fecha.month, fecha.day
    url = f"https://api.wikimedia.org/feed/v1/wikipedia/es/onthisday/selected/{mes:02d}/{dia:02d}"
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    datos = resp.json()

    eventos = datos.get("selected", [])[:cantidad]
    return [f"{e['year']} — {e['text']}" for e in eventos if "text" in e and "year" in e]


if __name__ == "__main__":
    for linea in efemeride_del_dia(datetime.now(), cantidad=3):
        print(linea)
      
