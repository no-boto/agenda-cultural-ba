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


def test_html_sin_coordenadas_no_ofrece_boton_mapa(tmp_path, sin_nominatim):
    ev = Evento("Show", "x", fecha=HOY, lugar="Sala Desconocida")
    assert "verEnMapa(" not in s._render_tarjeta_evento(ev, "2026-12-26", 0)
