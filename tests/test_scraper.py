from datetime import datetime

import pytest
from bs4 import BeautifulSoup

import scraper as s
from scraper import Evento

HOY = datetime(2026, 12, 26)  # sábado


def sopa(html):
    return BeautifulSoup(html, "html.parser")


# --- Fechas en español -----------------------------------------------------

@pytest.mark.parametrize("texto, hoy, esperado", [
    ("Sábados por la mañana", HOY, HOY),
    ("Domingos a la mañana", HOY, datetime(2026, 12, 27)),
    ("MAÑANA · 21:00", HOY, datetime(2026, 12, 27)),
    ("HOY · 21:00", HOY, HOY),
    ("Todos los sábados", HOY, HOY),
    ("Todos los domingos", HOY, datetime(2026, 12, 27)),
    ("Jueves a domingos", datetime(2026, 12, 28), datetime(2026, 12, 31)),
    ("Un clásico que hoy sigue vigente | 28 de diciembre", HOY, datetime(2026, 12, 28)),
    ("Canciones del mar", HOY, None),
    ("Martes a viernes, 14 a 19 horas", datetime(2026, 12, 30), datetime(2026, 12, 30)),
    ("Del 3 de marzo al 20 de diciembre", datetime(2026, 11, 1), datetime(2026, 11, 1)),
    ("Del 28 de diciembre al 10 de enero", datetime(2027, 1, 3), datetime(2027, 1, 3)),
    ("Del 28 de diciembre al 10 de enero", HOY, datetime(2026, 12, 28)),
    ("Del 20 de noviembre al 5 de diciembre", HOY, datetime(2026, 11, 20)),
    ("Del 20 al 30 de diciembre", HOY, HOY),
    ("2 de enero", HOY, datetime(2027, 1, 2)),
    ("28 de diciembre", datetime(2027, 1, 3), datetime(2026, 12, 28)),
    ("Desde el 21 de enero. Jueves a sábados, 20 horas", HOY, datetime(2027, 1, 21)),
    ("Desde el 21 de enero. Jueves a sábados, 20 horas", datetime(2027, 2, 1), datetime(2027, 2, 4)),
])
def test_primer_dia_de_texto_fecha(texto, hoy, esperado):
    assert s._primer_dia_de_texto_fecha(texto, hoy) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("Jueves a sábados, 20 horas", "20:00"),
    ("Miércoles a sábados, 20.30 horas", "20:30"),
    ("23:55 hs", "23:55"),
    ("Martes a viernes, 14 a 19 horas", "14:00"),
])
def test_extraer_horario(texto, esperado):
    assert s._extraer_horario(texto) == esperado


# --- Categorías ------------------------------------------------------------

@pytest.mark.parametrize("cat, titulo, fuente, esperada", [
    ("", "Humor Negro Stand Up", "pogo.ar", "Teatro y Artes Escénicas"),
    ("", "Distinto - Comedy Show", "pogo.ar", "Teatro y Artes Escénicas"),
    ("", "Barbi Recanati", "pogo.ar", "Música y Recitales"),
    ("teatro musical", "Invasiones I", "", "Teatro y Artes Escénicas"),
    ("Arte y cultura | Cine", "Una historia sencilla", "buenosaires.gob.ar", "Cine y Audiovisual"),
    ("Arte y cultura | Charlas y encuentros", "El juguete rabioso", "", "Charlas, Talleres y Literatura"),
    ("Ferias y exposiciones", "BA Celebra Europa", "", "Ferias y Gastronomía"),
    ("fotogalería", "La poesía de lo cotidiano", "complejoteatral.gob.ar", "Arte y Exposiciones"),
    ("", "Las partes del todo", "", "Cultura y Paseos"),
])
def test_normalizar_categoria(cat, titulo, fuente, esperada):
    assert s.normalizar_categoria(cat, titulo, fuente) == esperada


# --- Duplicados ------------------------------------------------------------

def test_dedupe_conserva_fechas_distintas_del_mismo_titulo():
    a = Evento("Club 69", "pogo.ar", fecha=datetime(2026, 12, 19))
    b = Evento("Club 69", "pogo.ar", fecha=HOY)
    assert s.dedupe([a, b]) == [a, b]


def test_dedupe_une_fuentes_y_completa_datos_faltantes():
    a = Evento("Barbi Recanati", "pogo.ar", fecha=HOY)
    b = Evento("BARBI RECANATI", "limones.ar", fecha=HOY, horario="20:00", lugar="Niceto Club",
               direccion="Niceto Vega 5510", lat=-34.5, lng=-58.4)
    (unico,) = s.dedupe([a, b])
    assert (unico.fuente, unico.horario, unico.lugar, unico.direccion) == (
        "pogo.ar", "20:00", "Niceto Club", "Niceto Vega 5510")
    assert (unico.lat, unico.lng) == (-34.5, -58.4)


def test_dedupe_une_titulo_contenido_en_misma_sala_y_dia_de_otra_fuente():
    a = Evento("Avernal: último show del año", "pogo.ar", fecha=HOY, lugar="Uniclub")
    b = Evento("Avernal", "limones.ar", fecha=HOY, lugar="Uniclub")
    assert s.dedupe([a, b]) == [a]


def test_dedupe_une_si_las_palabras_de_un_titulo_estan_en_el_otro():
    a = Evento("Heavy Noise Festival 2026 - Solidario", "pogo.ar", fecha=HOY, lugar="Palermo Groove")
    b = Evento("Heavy Noise Festival Solidario", "limones.ar", fecha=HOY, lugar="Palermo Groove")
    assert s.dedupe([a, b]) == [a]


def test_dedupe_no_une_titulo_contenido_si_la_sala_es_otra():
    a = Evento("Avernal: último show del año", "pogo.ar", fecha=HOY, lugar="Uniclub")
    b = Evento("Avernal", "limones.ar", fecha=HOY, lugar="Niceto Club")
    assert len(s.dedupe([a, b])) == 2


# --- pogo.ar ---------------------------------------------------------------

TARJETA_POGO = """
<a class="tarjeta-show compacta" href="/evento/{slug}/">
 <span class="tj-mini"><span class="afiche mini">BA</span></span>
 <span class="tj-texto"><span class="tj-cuando">En 2 días</span>
  <span class="tj-nombre">{titulo}</span><span class="tj-lugar">Teatro Ciego · CABA</span></span>
</a>"""

FICHA_POGO = """
<script type="application/ld+json">[{"@type":"%(tipo)s","name":"Losa Navidark",
 "startDate":"%(inicio)s","location":{"@type":"Place","name":"Beatflow",
 "address":{"streetAddress":"Av. Córdoba 5518, Ciudad Autónoma de Buenos Aires"},
 "geo":{"latitude":-34.588044,"longitude":-58.4396622}},
 "offers":{"@type":"Offer","priceCurrency":"ARS"%(precio)s}},
 {"@type":"BreadcrumbList"}]</script>
<h1>%(h1)s</h1>%(extra)s<h2>Más en</h2><span>Otro show</span><span>21:00</span>"""


def ficha(tipo="DanceEvent", inicio="2026-12-25T23:55:00-03:00", precio=',"price":2500', extra="", h1="Losa Navidark"):
    return sopa(FICHA_POGO % dict(tipo=tipo, inicio=inicio, precio=precio, extra=extra, h1=h1))


def test_pogo_listado_toma_titulo_lugar_y_fecha():
    (ev,) = s._parsear_listado_pogo(sopa(TARJETA_POGO.format(slug="la-caverna-caba-2027-01-08", titulo="U2")))
    assert (ev.titulo, ev.lugar, ev.fecha) == ("U2", "Teatro Ciego", datetime(2027, 1, 8))
    assert ev.url == "https://pogo.ar/evento/la-caverna-caba-2027-01-08/"


def test_pogo_listado_tolera_fecha_imposible_en_la_url():
    (ev,) = s._parsear_listado_pogo(sopa(TARJETA_POGO.format(slug="fiesta-2026-31-12", titulo="Fiesta")))
    assert ev.fecha is None


def test_pogo_ficha_completa_datos_desde_json_ld():
    ev = Evento("Losa", "pogo.ar")
    s._aplicar_ficha_pogo(ev, ficha())
    assert ev.titulo == "Losa Navidark"
    assert ev.fecha == datetime(2026, 12, 25)
    assert ev.horario == "23:55"
    assert ev.lugar == "Beatflow"
    assert ev.direccion == "Av. Córdoba 5518"
    assert (ev.lat, ev.lng) == (-34.588044, -58.4396622)
    assert ev.precio == "Desde $ 2.500"
    assert ev.categoria == "Fiestas y Electrónica"


def test_pogo_ficha_sin_hora_ni_precio_no_los_inventa():
    ev = Evento("Losa", "pogo.ar")
    s._aplicar_ficha_pogo(ev, ficha(inicio="2026-12-25", precio=""))
    assert (ev.horario, ev.precio, ev.gratis) == ("", "", False)


def test_pogo_ficha_detecta_gratis():
    ev = Evento("Losa", "pogo.ar")
    s._aplicar_ficha_pogo(ev, ficha(precio="", extra="<b>Gratis</b><span>entrada</span>"))
    assert ev.gratis


def test_pogo_ficha_stand_up_es_teatro():
    ev = Evento("Losa", "pogo.ar")
    s._aplicar_ficha_pogo(ev, ficha(tipo="ComedyEvent"))
    assert ev.categoria == "Teatro y Artes Escénicas"


def test_pogo_ficha_prefiere_el_titulo_visible():
    ev = Evento("Losa", "pogo.ar")
    s._aplicar_ficha_pogo(ev, ficha(h1="Losa Navidark: edición 2026"))
    assert ev.titulo == "Losa Navidark: edición 2026"


def test_pogo_ficha_toma_precio_visible_si_falta_en_json_ld():
    ev = Evento("Losa", "pogo.ar")
    s._aplicar_ficha_pogo(ev, ficha(precio="", extra="<b>$ 65.000</b><span>entrada</span>"))
    assert ev.precio == "$ 65.000"


# --- limones.ar ------------------------------------------------------------

def test_limones_separa_titulo_y_sala():
    (ev,) = s._parsear_limones(sopa("""
    <a aria-label="C Baila · sáb, 26 dic 2026 · Damas Gratis · La Base · C Art Media"
       class="home-card-link" href="/recital/CBAILA-2026-12-26">
     <time class="home-card-date" datetime="2026-12-26"><span>Sábado 26/12</span><span>Sáb 26/12</span></time>
     <h4 class="home-card-mark"><img alt="C Baila" class="artist-mark"/></h4>
     <ul class="home-card-headliners"><li>Damas Gratis</li><li>La Base</li></ul>
     <div class="home-card-venue"><span class="home-card-venue-name" title="C Art Media">C Art</span></div>
    </a>"""))
    assert (ev.titulo, ev.lugar, ev.fecha, ev.gratis) == ("C Baila", "C Art Media", HOY, False)


# --- wearebombo.com --------------------------------------------------------

def test_bombo_toma_sala_y_hora_y_descarta_otras_ciudades():
    tarjeta = """<a href="/evento/x"><span title="THE LAST DANCE">THE LAST DANCE</span>
      <span>MUTER</span><span>{lugar}</span>
      <time datetime="2026-12-27T23:59:00.000-03:00">DIC 27</time></a>"""
    eventos = s._parsear_bombo(sopa(
        tarjeta.format(lugar="Acceso Punta Carrasco · CABA") + tarjeta.format(lugar="Open Park · Punta del Este")))
    (ev,) = eventos
    assert (ev.titulo, ev.lugar, ev.fecha, ev.horario) == (
        "THE LAST DANCE", "Acceso Punta Carrasco", datetime(2026, 12, 27), "23:59")


# --- Complejo Teatral ------------------------------------------------------

def test_complejo_teatral_toma_sala_categoria_y_enlace():
    (ev,) = s._parsear_complejo_teatral(sopa("""
    <h2>menú</h2>
    <div class="col_58 col"><div><div>
      <span class="category">fotogalería</span><span class="place"> Primer Piso / Teatro San Martín </span></div>
      <h2>EL SAN MARTÍN EN LOS 80</h2><span class="bajada">bajada</span>
      <div class="data"><span class="date">Martes a viernes, 14 a 19 horas. Sábados y domingos, 13 a 19 horas</span></div></div>
      <div class="buttons"><a href="https://www.ticketek.com.ar/x">Comprar</a>
      <a href="https://complejoteatral.gob.ar/produccion/x/">+ info</a></div></div>"""), HOY)
    assert ev.lugar == "Primer Piso / Teatro San Martín"
    assert ev.categoria == "Arte y Exposiciones"
    assert ev.fecha == HOY
    assert ev.url == "https://complejoteatral.gob.ar/produccion/x/"


# --- Mapa ------------------------------------------------------------------

@pytest.fixture
def sin_nominatim(monkeypatch):
    consultas = []
    monkeypatch.setattr(s, "_consultar_nominatim", lambda q: consultas.append(q))
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    return consultas


def geo(tmp_path, *eventos):
    s.geocodificar_eventos(list(eventos), cache_path=str(tmp_path / "cache.json"))


def test_mapa_no_inventa_ubicacion(tmp_path, sin_nominatim):
    ev = Evento("Show", "pogo.ar", lugar="Sala Desconocida")
    geo(tmp_path, ev)
    assert (ev.lat, ev.lng) == (None, None)


def test_mapa_no_deduce_sala_ni_barrio_del_titulo(tmp_path, sin_nominatim):
    ev = Evento("Groove Armada y Flores amarillas", "pogo.ar", lugar="Sala Desconocida")
    geo(tmp_path, ev)
    assert ev.lat is None


def test_mapa_respeta_coordenadas_de_la_fuente(tmp_path, sin_nominatim):
    ev = Evento("Show", "pogo.ar", lugar="Groove", lat=-34.6, lng=-58.5)
    geo(tmp_path, ev)
    assert (ev.lat, ev.lng) == (pytest.approx(-34.6, abs=0.0005), pytest.approx(-58.5, abs=0.0005))
    assert not ev.ubicacion_aprox


def test_mapa_reutiliza_coordenadas_de_la_misma_sala(tmp_path, sin_nominatim):
    a = Evento("Uno", "pogo.ar", lugar="Beatflow", lat=-34.588, lng=-58.4397)
    b = Evento("Dos", "limones.ar", lugar="BEATFLOW")
    geo(tmp_path, b, a)
    assert b.lat == pytest.approx(-34.588, abs=0.0005)


def test_mapa_diccionario_exige_palabra_completa(tmp_path, sin_nominatim):
    ev = Evento("Show", "x", lugar="Ferrocarril Mitre")
    geo(tmp_path, ev)
    assert ev.lat is None


def test_mapa_consulta_nominatim_por_direccion_y_una_vez_por_sala(tmp_path, sin_nominatim):
    geo(tmp_path, *[Evento(t, "x", lugar="Sala X", direccion="Sarmiento 3131") for t in ("a", "b")])
    assert sin_nominatim == ["Sarmiento 3131"]


# --- Eventos de varios días ------------------------------------------------

def dias_de(texto, hoy=HOY, dias=14):
    base = Evento("Muestra", "x", fecha_texto=texto, fecha=hoy)
    return [e.fecha.strftime("%d/%m") for e in s.expandir_fechas([base], hoy, dias)]


@pytest.mark.parametrize("texto, esperado", [
    ("Del 28 al 30 de diciembre", ["28/12", "29/12", "30/12"]),
    ("Del 30 de diciembre al 2 de enero", ["30/12", "31/12", "01/01", "02/01"]),
    ("Del 26 de diciembre al 9 de enero. Sábados", ["26/12", "02/01", "09/01"]),
    ("Del lunes 28 al miércoles 30 de diciembre", ["28/12", "29/12", "30/12"]),
    ("Viernes 1, sábado 2 y viernes 8 de enero", ["01/01", "02/01", "08/01"]),
    ("Sábados y domingos, 19 horas", ["26/12", "27/12", "02/01", "03/01", "09/01"]),
    ("Desde el 7 de enero. Jueves a sábados", ["07/01", "08/01", "09/01"]),
    ("27 de diciembre", ["27/12"]),
])
def test_expandir_fechas_crea_una_funcion_por_dia(texto, esperado):
    assert dias_de(texto) == esperado


def test_expandir_fechas_no_repite_las_relativas():
    assert dias_de("HOY · 21:00") == ["26/12"]


def test_expandir_fechas_no_toca_eventos_sin_texto():
    ev = Evento("Show", "pogo.ar", fecha=HOY)
    assert s.expandir_fechas([ev], HOY, 14) == [ev]


def funcion(dia, lugar="Teatro Ciego", titulo="La Caverna"):
    return Evento(titulo, "pogo.ar", fecha=datetime(2026, 12, dia), lugar=lugar)


def test_agrupar_varios_dias_junta_mismo_titulo_y_sala():
    a, b, otra_sala, suelto = funcion(27), funcion(30), funcion(28, "Konex"), funcion(27, titulo="U2")
    assert s.agrupar_varios_dias([a, b, otra_sala, suelto]) == [[a, b]]


# --- Descargas -------------------------------------------------------------

class Respuesta:
    def __init__(self, status, texto="<h1>ok</h1>", headers=None):
        self.status_code, self.text, self.content = status, texto, texto.encode()
        self.headers = {"Content-Type": "text/html; charset=utf-8", **(headers or {})}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise s.requests.HTTPError(str(self.status_code))


def test_fetch_soup_espera_lo_que_pide_el_servidor_y_reintenta(monkeypatch):
    respuestas = [Respuesta(429, headers={"Retry-After": "10"}), Respuesta(200)]
    esperas = []
    monkeypatch.setattr(s.requests, "get", lambda *a, **k: respuestas.pop(0))
    monkeypatch.setattr(s.time, "sleep", esperas.append)
    assert s.fetch_soup("https://x").h1.text == "ok"
    assert esperas and esperas[0] >= 10


def test_fetch_soup_se_rinde_tras_varios_429(monkeypatch):
    monkeypatch.setattr(s.requests, "get", lambda *a, **k: Respuesta(429))
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    with pytest.raises(s.requests.HTTPError):
        s.fetch_soup("https://x")


# --- Página ----------------------------------------------------------------

def test_html_no_permite_inyectar_codigo():
    ev = Evento("</script><script>alert(1)</script>", "x", fecha=HOY, url="javascript:alert(1)")
    pagina = s.generar_html([ev], 30, [], HOY)
    assert "alert(1)</script>" not in pagina
    assert "javascript:alert" not in pagina


def test_datos_pagina_marca_el_grupo_de_varios_dias():
    a, b, c = funcion(27), funcion(30), funcion(27, titulo="U2")
    datos = s.datos_pagina([a, b, c], 30, [], HOY)
    assert [e.get("g") for e in datos["eventos"]] == [0, None, 0]
    assert datos["desde"] == "2026-12-26"


def test_datos_pagina_solo_muestra_obras_ubicadas_en_caba():
    dentro, fuera = Evento("A", "x", lat=-34.6, lng=-58.4), Evento("B", "x")
    assert [o["t"] for o in s.datos_pagina([], 30, [dentro, fuera], HOY)["obras"]] == ["A"]


def test_limpiar_lugar_quita_separadores_sueltos():
    assert s.limpiar_lugar("/ Teatro Presidente Alvear") == "Teatro Presidente Alvear"


# --- Recolección -----------------------------------------------------------

def test_recolectar_reintenta_fuentes_vacias_o_caidas(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    ev = Evento("Show", "x")
    respuestas = {"vacia": [[], [ev]], "caida": [s.requests.ConnectionError("corte"), [ev]], "muerta": [[], []]}

    def fuente(nombre):
        def leer():
            r = respuestas[nombre].pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        return nombre, leer

    assert s.recolectar([fuente(n) for n in ("vacia", "caida", "muerta")], tmp_path / "c.json") == [ev, ev]
    assert "[aviso] muerta: 0 eventos" in capsys.readouterr().out


def _corrida(monkeypatch, cache, ahora, leer):
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    monkeypatch.setattr(s, "ahora_ba", lambda: ahora)
    return s.recolectar([("teatral", leer)], cache)


def test_recolectar_usa_la_ultima_lectura_buena_hasta_7_dias(monkeypatch, tmp_path, capsys):
    cache = tmp_path / "fuentes.json"
    ev = Evento("Godot", "x", fecha_texto="Jueves a sábados", fecha=HOY, lat=-34.6)

    def falla():
        raise s.requests.ConnectionError("corte")

    assert _corrida(monkeypatch, cache, HOY, lambda: [ev]) == [ev]
    # Las lecturas guardadas no renuevan su propia antigüedad
    for dia in (HOY + s.timedelta(days=3), HOY + s.timedelta(days=7)):
        assert _corrida(monkeypatch, cache, dia, lambda: []) == [ev]
        assert _corrida(monkeypatch, cache, dia, falla) == [ev]
    assert "se usan 1 eventos leídos el 26/12" in capsys.readouterr().out
    assert _corrida(monkeypatch, cache, HOY + s.timedelta(days=8), falla) == []


def test_recolectar_tolera_un_guardado_danado(monkeypatch, tmp_path):
    cache = tmp_path / "fuentes.json"
    cache.write_text('{"teatral": {"leido": "ayer"')
    assert _corrida(monkeypatch, cache, HOY, lambda: []) == []
    cache.write_text('{"teatral": {"leido": "2026-12-26T00:00:00", "eventos": [{"campo_viejo": 1}]}}')
    assert _corrida(monkeypatch, cache, HOY, lambda: []) == []


def test_complejo_teatral_vacio_explica_que_recibio(monkeypatch):
    monkeypatch.setattr(s, "fetch_soup", lambda url: sopa("<title>Agenda</title><h2>Godot</h2>"))
    with pytest.raises(ValueError, match="1 h2, 0 fechas"):
        s.fetch_complejo_teatral()


# --- Portal de la Ciudad (Linda) y turismo ---------------------------------

FICHA_LINDA = r'''<main><h1>Feria | Parque Centenario</h1>
<div><h3>Disfrutá del evento</h3><p>Entrada</p><p>Libre y gratuita</p>
<p>Ubicación</p><p>Parque Centenario</p><p>Av. Díaz Vélez y Campichuelo</p><button>Agregar a Favoritos</button></div></main>
<script>self.__next_f.push([1,"1f:[\"$\",\"$L3e\",null,{\"barrioActual\":\"Caballito\"}]\n20:[\"$\",\"$L3f\",null,{\"latitud\":-34.608,\"longitud\":-58.436,\"titulo\":\"Parque Centenario\"}]
23:[\"$\",\"span\",null,{\"children\":\"30/12/2026\"}]\n24:[\"$\",\"span\",null,{\"children\":[\"16:00\",\"hs\"]}]
25:[\"$\",\"span\",null,{\"children\":\"15/01/2027\"}],[\"$\",\"span\",null,{\"children\":[\"21:30\",\"hs\"]}]
26:[\"$\",\"span\",null,{\"children\":\"15/01/2027\"}],[\"$\",\"span\",null,{\"children\":[\"19:30\",\"hs\"]}]"])</script>'''


def test_ficha_linda_da_un_evento_por_fecha_con_anio_y_ubicacion():
    evs = s._parsear_ficha_linda(FICHA_LINDA, "Ferias", "https://linda/x")
    assert [(e.fecha, e.horario) for e in evs] == [
        (datetime(2026, 12, 30), "16:00"), (datetime(2027, 1, 15), "19:30")]
    e = evs[0]
    assert (e.titulo, e.lugar, e.direccion, e.barrio) == (
        "Feria | Parque Centenario", "Parque Centenario", "Av. Díaz Vélez y Campichuelo", "Caballito")
    assert (e.lat, e.lng, e.gratis, e.url) == (-34.608, -58.436, True, "https://linda/x")


def test_ficha_linda_sin_fechas_futuras_no_da_eventos():
    assert s._parsear_ficha_linda("<h1>Feria vieja</h1>", "", "https://linda/x") == []


@pytest.mark.parametrize("fechas, vigente", [
    ("27 de diciembre", True),
    ("23, 26, 27 de diciembre", True),
    ("5 de diciembre", False),
    ("Del 15 al 19 de diciembre", False),
    ("6, 7, 8 de diciembre y más", True),        # puede seguir: lo dice la ficha
    ("15, 16, 17 de enero y más", True),
    ("Del 11 al 13 de febrero", False),          # fuera de los 30 días
])
def test_tarjeta_gcba_puede_estar_vigente(fechas, vigente):
    assert s._puede_estar_vigente(fechas, HOY, 30) is vigente


@pytest.mark.parametrize("texto, dia, hora", [
    ("Martes, miércoles y sábado, 20 h. Domingo, 17 h. ", 26, "20:00"),
    ("Martes, miércoles y sábado, 20 h. Domingo, 17 h. ", 27, "17:00"),
    ("Lunes a miércoles, de 10 a 20 h. Jueves 24, de 12 a 15 h. Fines de semana, 11 h.", 24, "12:00"),
    ("Lunes a miércoles, de 10 a 20 h. Jueves 24, de 12 a 15 h. Fines de semana, 11 h.", 22, "10:00"),
    ("Lunes a miércoles, de 10 a 20 h. Jueves 24, de 12 a 15 h. Fines de semana, 11 h.", 27, "11:00"),
    ("Todos los días, 10:30, 13 y 15 h.", 25, "10:30"),
    ("Jueves, viernes y sábados", 26, ""),
    ("Lunes, 11 h.", 27, ""),
    ("Domingos a miércoles, de 9 a 21 h. Jueves a sábados, de 9 a 23:45 h.", 26, "09:00"),
    ("Domingo 27, 21 h. ", 27, "21:00"),
    ("Sábado 26 y domingo 27, 15:30 h. ", 27, "15:30"),
])
def test_horario_del_dia(texto, dia, hora):
    assert s._horario_del_dia(texto, datetime(2026, 12, dia)) == hora


def turismo(**cambios):
    a = {"nombre_actividad": "Viva &#34;Frida&#34;", "proveedor": "MALBA", "calle_altura": "Figueroa Alcorta 3415",
         "barrio": "Palermo", "precio_filtro": " ", "categoria_actividad_filtro": "Artes visuales",
         "dias_filtro": "viernes,sabado,domingo", "fecha_inicio": "2026-12-26",
         "dias_horarios": "Viernes a domingos, 12 h.", "url_boton": "https://malba.org.ar",
         "latitud": "-34.577", "longitud": "-58.403", **cambios}
    return sopa("<h2>Desde el lunes 21 al domingo 27 de diciembre</h2><script>const json = `\n"
                + s.json.dumps([a]) + "`;</script>")


def test_turismo_expande_los_dias_de_la_semana_publicada():
    evs = s._parsear_turismo(turismo(), HOY)
    assert [e.fecha.day for e in evs] == [26, 27]     # desde fecha_inicio hasta el domingo publicado
    e = evs[0]
    assert (e.titulo, e.lugar, e.horario, e.lat, e.gratis) == ('Viva "Frida"', "MALBA", "12:00", -34.577, False)
    assert e.categoria == "Arte y Exposiciones"


def test_turismo_descarta_paseos_permanentes_y_semanas_vencidas():
    diaria = "lunes,martes,miercoles,jueves,viernes,sabado,domingo"
    assert s._parsear_turismo(turismo(categoria_actividad_filtro="Evento", dias_filtro=diaria), HOY) == []
    assert s._parsear_turismo(turismo(nombre_actividad="MALBA"), HOY) == []   # la sala misma no es un evento
    assert s._parsear_turismo(turismo(), datetime(2026, 12, 29)) == []


def test_turismo_visita_guiada_es_paseo_y_deporte_no_es_agenda():
    assert s._parsear_turismo(turismo(categoria_actividad_filtro="Visita guiada"), HOY)[0].categoria == "Cultura y Paseos"
    assert s._parsear_turismo(turismo(categoria_actividad_filtro="Deporte"), HOY) == []


def test_turismo_gratis_y_sin_sala_fija():
    e = s._parsear_turismo(turismo(precio_filtro="0", proveedor="Distintos puntos"), HOY)[0]
    assert e.gratis and e.lat is None and e.lugar == "Distintos puntos"


def test_turismo_no_marca_gratis_lo_que_se_vende_en_una_ticketera():
    a = turismo(precio_filtro="0", url_boton="https://www.laruralticket.com.ar/event/hotwheels")
    assert s._parsear_turismo(a, HOY)[0].gratis is False


@pytest.mark.parametrize("etiquetas, titulo, esperada", [
    ("Ferias y exposiciones Arte y cultura", "Mercados Navideños | Parque Centenario", "Ferias y Gastronomía"),
    ("Ferias y exposiciones Arte y cultura", '"Bosques Umbral" en el Museo Moderno', "Arte y Exposiciones"),
    ("Ferias y exposiciones", "Árbol | Casa de la Cultura", "Arte y Exposiciones"),
    ("Arte y cultura Tecnología e innovación", "Van Gogh Inmersivo", "Arte y Exposiciones"),
])
def test_ferias_y_exposiciones_se_define_por_el_titulo(etiquetas, titulo, esperada):
    assert s.normalizar_categoria(etiquetas, titulo, "buenosaires.gob.ar") == esperada


def test_limpiar_lugar_no_corta_nombres_que_terminan_en_de_buenos_aires():
    assert s.limpiar_lugar("Obelisco de Buenos Aires") == "Obelisco de Buenos Aires"
    assert s.limpiar_lugar("Teatro Vorterix, Buenos Aires") == "Teatro Vorterix"


@pytest.mark.parametrize("a, b, lugar", [
    ('"Bosques Umbral" en el Museo Moderno', 'Exposición "Bosques Umbral"', "Museo Moderno"),
    ("Visitas guiadas al Palacio Ceci", "Visita guiada patrimonial al Palacio Ceci", "Palacio Ceci"),
])
def test_dedupe_ignora_la_sala_y_las_palabras_genericas_del_titulo(a, b, lugar):
    assert len(s.dedupe([Evento(a, "x", fecha=HOY, lugar=lugar), Evento(b, "y", fecha=HOY, lugar=lugar)])) == 1


def test_dedupe_no_junta_eventos_distintos_en_la_misma_sala():
    evs = [Evento("Noche en el Museo Moderno", "x", fecha=HOY, lugar="Museo Moderno"),
           Evento('Exposición "Bosques Umbral"', "y", fecha=HOY, lugar="Museo Moderno"),
           Evento("Exposición en el Museo Moderno", "z", fecha=HOY, lugar="Museo Moderno")]
    assert len(s.dedupe(evs)) == 3


# --- Ubicaciones que no son un punto de la ciudad --------------------------

@pytest.mark.parametrize("lugar, direccion", [
    ("Distintos puntos", "Ciudad de Buenos Aires"), ("Varios lugares", ""),
    ("Lugar a confirmar", ""), ("Diversas sedes", "Ciudad de Buenos Aires"),
])
def test_sin_sala_fija_no_lleva_pin(monkeypatch, tmp_path, lugar, direccion):
    monkeypatch.setattr(s, "_consultar_nominatim", lambda c: pytest.fail(f"no debería buscar {c}"))
    con_punto = Evento("A", "x", lugar=lugar, direccion=direccion, lat=-34.6, lng=-58.4)
    sin_punto = Evento("B", "x", lugar=lugar, direccion=direccion)
    s.geocodificar_eventos([con_punto, sin_punto], str(tmp_path / "geo.json"))
    assert con_punto.lat is None and sin_punto.lat is None


def test_sala_sin_nombre_exacto_usa_el_barrio(monkeypatch, tmp_path):
    monkeypatch.setattr(s, "_consultar_nominatim", lambda c: pytest.fail(f"no debería buscar {c}"))
    ev = Evento("A", "x", lugar="Secret Location, Zona Microcentro")
    s.geocodificar_eventos([ev], str(tmp_path / "geo.json"))
    assert ev.lat is not None and ev.ubicacion_aprox


@pytest.mark.parametrize("titulo, lugar, fuera", [
    ("Show", "📍 Vorterix — MAR del Plata", True),
    ("La Magica en Rio de Janeiro (Brasil)", "Villa Gavea", True),
    ("Fiesta", "Pinamar Beach Club", True),
    ("Show", "Teatro Vorterix", False),
    ("Festival Brasil", "Río de Janeiro 500", False),       # calle de Caballito
    ("Recuerdos de Mar del Plata", "Teatro Astros", False),  # el título no dice que sea allá
])
def test_es_fuera_de_la_ciudad(titulo, lugar, fuera):
    assert s._es_fuera_de_la_ciudad(Evento(titulo, "x", lugar=lugar)) is fuera


# --- Precios ---------------------------------------------------------------

def _bombo(*ofertas):
    return sopa('<script type="application/ld+json">' + s.json.dumps({"@type": "MusicEvent", "offers": [
        {"name": n, "price": p, "availability": f"https://schema.org/{d}"} for n, p, d in ofertas]}) + "</script>")


@pytest.mark.parametrize("ofertas, precio", [
    ([("Early Bird", 30000, "SoldOut"), ("Lote 2", 40000, "InStock"), ("VIP", 65000, "InStock")], "Desde $ 40.000"),
    ([("Lote 2", 20000, "InStock"), ("Lote 2 Combo 2 Pax", 18000, "InStock")], "Desde $ 20.000"),   # el combo exige ir de a dos
    ([("Combo 2x1", 18000, "InStock")], "Desde $ 18.000"),
    ([("Lote 1", 20000, "SoldOut")], "Agotado"),
    ([], ""),
])
def test_precio_bombo_es_la_entrada_individual_mas_barata_disponible(ofertas, precio):
    assert s._precio_ofertas(_bombo(*ofertas)) == precio


def test_completar_precios_solo_consulta_lo_que_falta(monkeypatch):
    pedidos = []
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    monkeypatch.setattr(s, "fetch_soup", lambda url: pedidos.append(url) or _bombo(("General", 9000, "InStock")))
    b = "https://wearebombo.com/evento/x"
    evs = [Evento("A", "x", entradas=b), Evento("B", "x", entradas=b), Evento("C", "x", horario="20:00", precio="$ 5.000", entradas=b + "2"),
           Evento("D", "x", horario="20:00", gratis=True, entradas=b + "3"), Evento("E", "x", entradas="https://otra.com/y")]
    s.completar_desde_ticketeras(evs)
    assert [e.precio for e in evs] == ["Desde $ 9.000", "Desde $ 9.000", "$ 5.000", "", ""]
    assert pedidos == [b]


def test_completar_precios_sigue_si_la_ticketera_falla(monkeypatch):
    def falla(url):
        raise s.requests.ConnectionError("corte")
    monkeypatch.setattr(s, "fetch_soup", falla)
    ev = Evento("A", "x", entradas="https://wearebombo.com/evento/x")
    s.completar_desde_ticketeras([ev])
    assert ev.precio == ""


def test_ficha_pogo_guarda_el_enlace_a_la_ticketera():
    ev = Evento("A", "pogo.ar")
    s._aplicar_ficha_pogo(ev, sopa('<script type="application/ld+json">{"@type":"MusicEvent","name":"A",'
                                   '"offers":{"url":"https://www.passline.com/eventos/a"}}</script>'))
    assert (ev.precio, ev.entradas) == ("", "https://www.passline.com/eventos/a")


def test_ficha_linda_distingue_entrada_paga():
    paga = FICHA_LINDA.replace("Libre y gratuita", "Con entrada paga")
    assert s._parsear_ficha_linda(paga, "", "u")[0].pago
    assert not s._parsear_ficha_linda(FICHA_LINDA, "", "u")[0].pago


def test_pagina_lleva_entrada_paga_y_ticketera_solo_si_falta_el_precio():
    evs = [Evento("A", "x", fecha=HOY, pago=True, entradas="https://t/a"),
           Evento("B", "x", fecha=HOY, precio="$ 1", horario="20:00", pago=True, entradas="https://t/b")]
    a, b = sorted(s.datos_pagina(evs, 30, [], HOY)["eventos"], key=lambda e: e["t"])
    assert (a["pago"], a["e"]) == (True, "https://t/a")
    assert "pago" not in b and "e" not in b


def test_pagina_lleva_la_ticketera_si_falta_la_hora_aunque_haya_precio():
    evs = [Evento("A", "x", fecha=HOY, precio="$ 1", entradas="https://t/a"),
           Evento("B", "x", fecha=HOY, precio="$ 1", horario="20:00", entradas="https://t/b")]
    a, b = sorted(s.datos_pagina(evs, 30, [], HOY)["eventos"], key=lambda e: e["t"])
    assert a["e"] == "https://t/a" and "e" not in b


# --- Ticketeras: horas y precios que la agenda publicó sin completar -------

def _ficha_entrada(inicio, **oferta):
    return sopa('<script type="application/ld+json">' + s.json.dumps(
        {"@type": "Event", "startDate": inicio, "offers": oferta}) + "</script>")


@pytest.mark.parametrize("inicio, hora", [
    ("2026-12-27T02:59:00Z", "23:59"),        # AllAccess y Venti informan en UTC
    ("2026-12-27T02:59:00.000Z", "23:59"),
    ("2026-12-26T23:55:00-03:00", "23:55"),   # Passline, en hora local
    ("2026-12-27T23:00:00-03:00", ""),        # es la función de otro día
    ("2026-12-26", ""),
    ("", ""),
])
def test_hora_de_la_ticketera_solo_si_es_del_mismo_dia(inicio, hora):
    assert s._hora_ticketera(_ficha_entrada(inicio), datetime(2026, 12, 26)) == hora


def test_precio_de_ticketera_agregado_y_cero():
    assert s._precio_ofertas(_ficha_entrada("", price="15000.00", availability="https://schema.org/InStock")) == "Desde $ 15.000"
    assert s._precio_ofertas(_ficha_entrada("", price="0")) == ""   # Venti pone 0 siempre: no significa gratis


def test_json_ld_tolera_escapes_invalidos_y_saltos():
    ficha = sopa('<script type="application/ld+json">{"@type":"Event","name":"D\\\\\\\'Agostino\n","startDate":"x"}</script>')
    assert s._json_ld_evento(ficha)["startDate"] == "x"


def test_completar_desde_ticketeras_llena_hora_y_precio_sin_pisar(monkeypatch):
    pedidos = []
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    monkeypatch.setattr(s, "fetch_soup", lambda url: pedidos.append(url) or _ficha_entrada("2026-12-27T02:59:00Z", price=30000))
    aa, pl = "https://www.allaccess.com.ar/event/", "https://www.passline.com/eventos/"
    dia = datetime(2026, 12, 26)
    evs = [Evento("Zenith", "x", fecha=dia, precio="$ 5", entradas=aa + "z"),
           Evento("B", "x", fecha=dia, horario="20:00", entradas=pl + "b"),
           Evento("C", "x", fecha=dia, horario="20:00", precio="$ 1", entradas=pl + "c"),
           Evento("D", "x", fecha=dia, entradas="https://otra.com/d")]
    s.completar_desde_ticketeras(evs)
    assert [(e.horario, e.precio) for e in evs] == [("23:59", "$ 5"), ("20:00", "Desde $ 30.000"), ("20:00", "$ 1"), ("", "")]
    assert sorted(pedidos) == [aa + "z", pl + "b"]


def _passline(cuando, *filas):
    return sopa(f'<li id="li_fecha_inicio"><i></i>{cuando}\n</li><table id="tabla_tickets_sin_codigo"><tr><th>Tipo de Ticket</th></tr>'
                + "".join(f"<tr><td><div>{n}<br/><span>detalle 2x1</span></div></td><td>{v}</td><td><select></select></td></tr>" for n, v in filas)
                + "<tr><td></td><td></td></tr></table>")


@pytest.mark.parametrize("filas, precio, gratis", [
    ([("PROMOCIÓN 2x1", "$9.000.-"), ("ENTRADA VIP", "$20.000.-"), ("GENERAL", "$15.000.-")], "Desde $ 15.000", False),
    ([("FREE hasta 2:30", "Entrada Liberada"), ("Early bird", "$10.000.-")], "Desde $ 10.000", False),
    ([("Entrada", "Entrada Liberada")], "", True),
    ([], "", False),
])
def test_ficha_passline_da_hora_y_precio_aunque_no_tenga_json_ld(monkeypatch, filas, precio, gratis):
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    monkeypatch.setattr(s, "fetch_soup", lambda url: _passline("Sábado 26 de Diciembre 2026 - 23:55 hrs.", *filas))
    ev = Evento("A", "x", fecha=datetime(2026, 12, 26), entradas="https://www.passline.com/eventos/a")
    s.completar_desde_ticketeras([ev])
    assert (ev.horario, ev.precio, ev.gratis) == ("23:55", precio, gratis)


def test_mismo_enlace_de_compra_en_dos_webs_es_un_solo_evento():
    e = "https://www.passline.com/eventos/power-up"
    a = Evento("Power Up: Anime y Videojuegos", "pogo.ar", fecha=HOY, horario="17:00", lugar="C Art Media", entradas=e)
    b = Evento("Power Up Orchestra", "limones.ar", fecha=HOY, lugar="C Art Media", direccion="Av. Corrientes 6271", entradas=e + "/")
    unico, = s.dedupe([a, b])
    assert (unico.titulo, unico.horario, unico.direccion) == (a.titulo, "17:00", "Av. Corrientes 6271")


@pytest.mark.parametrize("cambio", [
    {"horario": "21:00"},                             # otra función del mismo día
    {"entradas": "https://www.passline.com/"},        # portada de la ticketera, no una ficha
    {"fuente": "pogo.ar"},                            # la misma web los publicó por separado
])
def test_enlace_de_compra_no_une_eventos_distintos(cambio):
    e = cambio.get("entradas", "https://www.passline.com/eventos/x")
    a = Evento("Obra uno", "pogo.ar", fecha=HOY, horario="17:00", lugar="Sala", entradas=e)
    b = Evento(**({"titulo": "Otra cosa", "fuente": "limones.ar", "fecha": HOY, "lugar": "Sala", "entradas": e} | cambio))
    assert len(s.dedupe([a, b])) == 2


def test_ficha_limones_aporta_ticketera_y_direccion():
    ev = Evento("Power Up", "limones.ar")
    s._aplicar_ficha_limones(ev, sopa('<script type="application/ld+json">{"@type":"MusicEvent","location":{"address":{"streetAddress":"Av. Corrientes 6271"}}}</script>'
                                      '<a class="ticket-link" href="https://www.passline.com/eventos/power-up">Entradas</a>'))
    assert (ev.entradas, ev.direccion) == ("https://www.passline.com/eventos/power-up", "Av. Corrientes 6271")


# --- Salas con agenda propia: Teatro Colón, Konex y Museo Moderno ----------

def test_calendario_del_colon():
    ev, = s._parsear_colon(sopa("""<div class="calendar-item" id="day-15-1"><div class="day-hour">vie_20.30 hs</div>
        <div class="category">Ballet</div><h1><i>El cascanueces</i></h1><div class="buttons">
        <a class="button red" href="https://entradas/x">Comprar</a><a class="button grey" href="https://teatrocolon.org.ar/produccion/x/">+ info</a></div></div>"""), 2027)
    assert (ev.titulo, ev.fecha, ev.horario, ev.lugar) == ("El cascanueces", datetime(2027, 1, 15), "20:30", "Teatro Colón")
    assert (ev.entradas, ev.url) == ("https://entradas/x", "https://teatrocolon.org.ar/produccion/x/")


@pytest.mark.parametrize("info, hora", [
    ("<strong>Sábado 26 de diciembre</strong><br/>Puertas 18 hs | Show 19 hs", "19:00"),
    ("<strong>Jueves 14 de enero</strong><br/>Puerta 20 hs | Show 20:30 hs", "20:30"),
    ("<strong>Domingo 17 de enero</strong><br/>Puerta 19 hs | Proyección 20 hs", "20:00"),
    ("<strong>8 y 21 de noviembre</strong><br/>16 y 18 hs", "16:00"),
    ("<strong>Miércoles 20 de enero</strong><br/>Desde las 18 hs", "18:00"),
    ("<strong>Todos los lunes</strong>", ""),
])
def test_shows_del_konex_usan_la_hora_del_show_y_no_la_de_puertas(info, hora):
    ev, = s._parsear_konex(sopa(f"""<div class="show_top"><a href="https://entradas.cckonex.org/event/x"></a><div class="categoria">Música</div>
        <div class="informacion"><p>{info}</p></div><div class="nombre">Artista</div><div class="ubicacion"><span>Patio</span></div></div>"""))
    assert (ev.titulo, ev.horario, ev.lugar, ev.entradas) == ("Artista", hora, "Ciudad Cultural Konex", "https://entradas.cckonex.org/event/x")


def test_konex_expande_las_fechas_de_la_tarjeta(monkeypatch):
    monkeypatch.setattr(s, "ahora_ba", lambda: datetime(2026, 12, 26, 9))
    evs = s._parsear_konex(sopa("""<div class="show_top"><a href="https://feverup.com/m/1"></a><div class="categoria">Ideas</div><div class="informacion">
        <p><strong>8 y 21 de noviembre | 20 y 27 de diciembre | 31 de enero</strong><br/>16 y 18 hs</p></div><div class="nombre">Ballet</div></div>"""))
    assert {(e.horario, e.categoria) for e in evs} == {("16:00", "Charlas, Talleres y Literatura")}
    assert [e.fecha for e in s.filtrar_semana(s.expandir_fechas(evs, datetime(2026, 12, 26), 40), 40)] == [datetime(2026, 12, 27), datetime(2027, 1, 31)]


def _moderno(modalidad):
    return sopa(f"""<div class="jet-listing-grid__item"><div>Actividades</div><h2><a href="https://museomoderno.org/agenda/r/">Recorridos públicos</a></h2>
        <div>Modalidad:</div><div>{modalidad}</div><div>Fechas:</div><div>Domingo 27 de
 Diciembre</div><div>16:00  h</div><div>Miércoles 6 de Enero</div><div>17:30 h</div></div>""")


def test_agenda_del_moderno_una_funcion_por_fecha_y_sin_virtuales():
    evs = s._parsear_moderno(_moderno("Presencial"), datetime(2026, 12, 26))
    assert [(e.titulo, e.fecha, e.horario) for e in evs] == [
        ("Recorridos públicos", datetime(2026, 12, 27), "16:00"), ("Recorridos públicos", datetime(2027, 1, 6), "17:30")]
    assert s._parsear_moderno(_moderno("Virtual"), datetime(2026, 12, 26)) == []


@pytest.mark.parametrize("extras, precio, gratis", [
    ([("", "Mumm + 2 energizantes"), ("", "Lata Cerveza x 4 Latas de 500cc")], "Desde $ 8.000", False),
    ([("ECO VASO - NO INCLUYE INGRESO", "$2.500.-"), ("PARKING", "$1.000.-")], "Desde $ 8.000", False),
])
def test_passline_no_toma_bebidas_ni_vasos_como_entrada(extras, precio, gratis):
    ficha = _passline("", ("Sin cargo", "Entrada Liberada"), ("Primera tanda", "$8.000.-"), *extras)
    assert s._precio_ofertas(ficha) == precio


def test_passline_solo_entrada_libre_mas_productos_es_gratis():
    ficha = _passline("", ("Entrada Liberada", "Entrada Liberada"), ("", "PARKING Cochera desde las 18hs"), ("", "VASO GROOVE"))
    assert s._precio_ofertas(ficha) == ""
    assert [o["libre"] for o in s._ofertas(ficha)] == [True]


def test_ticketera_caida_deja_el_motivo_en_el_registro(monkeypatch, capsys):
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    def falla(url):
        raise s.requests.HTTPError("403 Client Error")
    monkeypatch.setattr(s, "fetch_soup", falla)
    s.completar_desde_ticketeras([Evento("A", "x", fecha=HOY, entradas="https://www.allaccess.com.ar/event/a")])
    assert "1 sin leer (403 Client Error)" in capsys.readouterr().out


def test_passline_ignora_las_tandas_agotadas():
    def fila(nombre, valor, cantidad):
        return f"<tr><td>{nombre}</td><td>{valor}</td><td>{cantidad}</td></tr>"
    def tabla(*filas):
        return sopa('<table id="tabla_tickets_sin_codigo">' + "".join(filas) + "</table>")
    libre, early = fila("Free", "Entrada Liberada", "AGOTADO"), fila("Early bird", "$6.000.-", "AGOTADO")
    assert s._precio_ofertas(tabla(libre, early, fila("General", "$8.000.-", "0 1 2"))) == "Desde $ 8.000"
    assert s._precio_ofertas(tabla(libre, early)) == "Agotado"


# --- Gratis hasta cierta hora ----------------------------------------------

def _tabla(*filas):
    return sopa('<table id="tabla_tickets_sin_codigo">' + "".join(
        f"<tr><td>{n}</td><td>{v}</td><td>{c}</td></tr>" for n, v, c in filas) + "</table>")


L, V = "Entrada Liberada", "0 1 2"


@pytest.mark.parametrize("filas, esperado", [
    ([("Ingreso Free hasta 2:30hs", L, V), ("Ingreso Free Cumpleaños", L, V)], "Gratis hasta las 2:30"),
    ([("INVITACIONES unisex hasta la 1 am (Sujeto a capacidad)", L, V)], "Gratis hasta la 1:00"),
    ([("Entrada SIN CARGO<br/>Entrada válida hasta la 1:30.", L, V)], "Gratis hasta la 1:30"),
    ([("Entrada Liberada (ingreso free hasta las 3am!)", L, V)], "Gratis hasta las 3:00"),
    ([("Entrada gratuita (hasta 00:00hs) Free Admission (Before 00:00)", L, V)], "Gratis hasta las 0:00"),
    ([("INGRESO FREE MUJERES hasta 23 hs", L, V), ("INGRESO FREE HOMBRES hasta 23 hs", L, V)], "Gratis hasta las 23:00"),
    ([("FREEPASS DAMAS h/ 2:30 Am", L, V), ("FREEPASS CABALLEROS h/ 2:00 Am", L, V)], "Gratis hasta las 2:00"),  # vale para todos
    ([("Entrada free DAMAS (Valido hasta 2.30am)", L, V)], "Damas gratis hasta las 2:30"),
    ([("Free hasta las 12 am", L, V)], "Gratis hasta las 0:00"),
    ([("INGRESO FREE hasta 23 hs", L, "AGOTADO")], ""),
    ([("Free, hasta 4 entradas por persona", L, V)], ""),       # no es una hora
    ([("Early bird, ingreso hasta las 4:00 hs", "$10.000.-", V)], ""),  # es paga
])
def test_gratis_hasta(filas, esperado):
    assert s._gratis_hasta(_tabla(*filas)) == esperado


def _completar_fiesta(monkeypatch, *filas, **datos):
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    monkeypatch.setattr(s, "fetch_soup", lambda url: _tabla(*filas))
    ev = Evento("A", "x", fecha=HOY, horario="23:55", categoria="Fiestas y Electrónica",
                entradas="https://www.passline.com/eventos/a", **datos)
    s.completar_desde_ticketeras([ev])
    return ev


def test_fiesta_con_precio_igual_se_lee_para_saber_si_es_gratis_hasta(monkeypatch):
    ev = _completar_fiesta(monkeypatch, ("Free hasta las 2 am", L, V), precio="Desde $ 9.000")
    assert (ev.gratis_hasta, ev.precio, ev.gratis) == ("Gratis hasta las 2:00", "Desde $ 9.000", False)


def test_gratis_hasta_no_se_muestra_como_gratis_a_secas(monkeypatch):
    ev = _completar_fiesta(monkeypatch, ("Free hasta las 3am", L, V))
    assert (ev.gratis_hasta, ev.gratis) == ("Gratis hasta las 3:00", False)
    assert _completar_fiesta(monkeypatch, ("Free hasta las 3am", L, V), gratis=True).gratis is False
    assert _completar_fiesta(monkeypatch, ("Free cumpleaños", L, V)).gratis is False
    assert _completar_fiesta(monkeypatch, ("Entrada", L, V)).gratis is True


def test_pagina_lleva_gratis_hasta():
    e, = s.datos_pagina([Evento("A", "x", fecha=HOY, precio="$ 1", gratis_hasta="Gratis hasta las 2:00")], 30, [], HOY)["eventos"]
    assert e["libre"] == "Gratis hasta las 2:00"


# --- Nombres en mayúsculas ---------------------------------------------------

@pytest.mark.parametrize("original, esperado", [
    ("EL CAMARÍN DE LAS MUSAS", "El Camarín de las Musas"),
    ("KONZERT CAFÉ (PASEO LA PLAZA)", "Konzert Café (Paseo la Plaza)"),
    ("TEATRO APOLO, TEATRO MAIPÚ", "Teatro Apolo, Teatro Maipú"),
    ("ÍTACA, COMPLEJO TEATRAL", "Ítaca, Complejo Teatral"),
    ("TIMBRE 4", "Timbre 4"),
    ("CICLO DE CINE DEL CCK PARTE II", "Ciclo de Cine del CCK Parte II"),
    ("Teatro San Martín", "Teatro San Martín"),
    ("", ""),
])
def test_sin_gritar_nombres_de_sala(original, esperado):
    assert s._sin_gritar(original) == esperado


def test_la_pagina_no_grita_titulos_largos_pero_respeta_nombres_cortos():
    def titulo(t):
        return s._evento_para_pagina(Evento(titulo=t, fuente="x", fecha=HOY))["t"]
    assert titulo("EL SAN MARTÍN EN LOS ‘80: REFUGIO, RESISTENCIA Y LIBERTAD") == \
        "El San Martín en los ‘80: Refugio, Resistencia y Libertad"
    assert titulo("SIXX F2F") == "SIXX F2F"
    assert titulo("NEMPLA") == "NEMPLA"


def test_las_salas_de_obras_en_cartel_no_van_en_mayusculas():
    obra = Evento(titulo="Reset", fuente="x", lugar="TIMBRE 4", lat=-34.6, lng=-58.4)
    datos = s.datos_pagina([], 30, [obra], HOY)
    assert datos["obras"][0]["l"] == "Timbre 4"


# --- Qué Hay ---------------------------------------------------------------

def _ficha_quehay(inicio="2027-01-02T17:00:00.000Z", oferta='"price":0,'):
    return sopa(f"""<script type="application/ld+json">{{"@type":"WebSite","name":"Qué Hay"}}</script>
<script type="application/ld+json">{{"@type":"Event","name":"Feria de Vinilos en Belgrano","startDate":"{inicio}",
"location":{{"name":"Galpón de Tacuara de Belgrano","address":{{"streetAddress":"Av. Juramento 2781"}},
"geo":{{"latitude":-34.564004,"longitude":-58.460101}}}},"offers":{{{oferta}"priceCurrency":"ARS"}}}}</script>""")


def test_ficha_quehay_pasa_la_hora_utc_a_buenos_aires():
    ev = s._parsear_ficha_quehay(_ficha_quehay(), "https://quehay.site/caba/evento/x")
    assert (ev.titulo, ev.fecha, ev.horario, ev.categoria) == (
        "Feria de Vinilos en Belgrano", datetime(2027, 1, 2), "14:00", "Ferias y Gastronomía")
    assert (ev.lugar, ev.direccion, ev.lat, ev.gratis) == (
        "Galpón de Tacuara de Belgrano", "Av. Juramento 2781", -34.564004, True)
    # Las 21:30 de acá ya son el día siguiente en UTC
    noche = s._parsear_ficha_quehay(_ficha_quehay("2027-01-03T00:30:00.000Z"), "u")
    assert (noche.fecha, noche.horario) == (datetime(2027, 1, 2), "21:30")


def test_ficha_quehay_medianoche_es_hora_sin_confirmar():
    ev = s._parsear_ficha_quehay(_ficha_quehay("2027-01-23T03:00:00.000Z"), "u")
    assert (ev.fecha, ev.horario) == (datetime(2027, 1, 23), "")


@pytest.mark.parametrize("oferta, precio, gratis", [
    ("", "", False),   # sin precio informado no se supone que es gratis
    ('"price":8000,', "Desde $ 8.000", False),
])
def test_ficha_quehay_precio(oferta, precio, gratis):
    ev = s._parsear_ficha_quehay(_ficha_quehay(oferta=oferta), "u")
    assert (ev.precio, ev.gratis) == (precio, gratis)


def test_quehay_lee_solo_el_periodo_y_tolera_fichas_caidas(monkeypatch, capsys):
    base = "https://quehay.site/caba/evento/"
    slugs = ["feria-de-vinilos-2027-01-02", "feria-rota-2027-01-03", "feria-del-libro-2027-04-22", "fiesta-2027-01-01"]
    leidas = []

    def fetch(url, timeout=20):
        if url.endswith("sitemap.xml"):
            return sopa("".join(f"<url><loc>{base}{x}</loc></url>" for x in slugs)
                        + "<loc>https://quehay.site/caba/ferias</loc><loc>https://quehay.site/caba/venue/ba-ferial</loc>")
        leidas.append(url.removeprefix(base))
        if "rota" in url:
            raise s.requests.HTTPError("500")
        return _ficha_quehay()

    monkeypatch.setattr(s, "fetch_soup", fetch)
    monkeypatch.setattr(s.time, "sleep", lambda _: None)
    monkeypatch.setattr(s, "ahora_ba", lambda: datetime(2027, 1, 2, 9))
    assert [e.titulo for e in s.fetch_quehay(30)] == ["Feria de Vinilos en Belgrano"]
    assert sorted(leidas) == slugs[:2]
    assert "1 de 2 fichas" in capsys.readouterr().out


@pytest.mark.parametrize("titulo, descripcion, lugar, horario, entradas, esperada", [
    ("Feria de Vestuario de Tango Escenario", "", "Teatro El Fino", "15:00", "", "Ferias y Gastronomía"),
    ("Walter Colonna en Café Berlín", "Walter Colonna en Café Berlín.", "Café Berlín", "20:30", "", "Cultura y Paseos"),
    ("Dalia Gutmann", "Show de stand up", "Paseo La Plaza", "21:00", "", "Teatro y Artes Escénicas"),
    ("Milonga: Super Vermu", "", "El Zorzal", "22:30", "", "Música y Recitales"),
    ("Nix - Sábado 2", "", "Cabax", "23:55", "https://www.passline.com/eventos/nix", "Fiestas y Electrónica"),
    ("Roberto Danelli", "En vivo en La Bohemia Café Concert, con cerveza", "La bohemia", "21:00", "", "Cultura y Paseos"),
    ("Shaila + Asphix", "Exposiciones y Conferencias", "Groove", "19:00", "", "Cultura y Paseos"),
    ("Merienda", "", "Armoza", "17:00", "https://www.passline.com/eventos/m", "Cultura y Paseos"),
])
def test_categoria_quehay(titulo, descripcion, lugar, horario, entradas, esperada):
    assert s._categoria_quehay(titulo, descripcion, lugar, horario, entradas) == esperada
