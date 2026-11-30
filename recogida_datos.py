import os
import random
import re
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


USUARIO = os.getenv("WYSCOUT_USER", "")
CONTRASENA = os.getenv("WYSCOUT_PASSWORD", "")

CATEGORIAS = (
    "General",
    "Acciones defensivas",
    "Fase atacante",
    "Organización",
)

CATEGORIA_PORTERO = "Acciones del arquero"
ROL_PORTERO = "POR"

CLAVES_PARTIDO = ("Partido", "Competition", "Date")
COLUMNAS_FIJAS = (
    "Partido",
    "Competition",
    "Date",
    "Posición específica",
    "Minutos jugados",
)

SELECTOR_JUGADORES = (
    '.gears-list-item.player:has([command="player_detail"])'
)
SELECTOR_AVISO = '[class*="ErrorDialog__wrapper"]'
SELECTOR_BOTON_AVISO = '[class*="ErrorDialog__wrapper"] button'


def informar(mensaje):
    hora = datetime.now().strftime("%H:%M:%S")
    print(f"[{hora}] {mensaje}", flush=True)


def pausa_humana(pagina, minimo=0.8, maximo=2.5):
    tiempo = random.uniform(minimo, maximo)
    if random.random() < 0.15:
        tiempo += random.uniform(2, 6)
    pagina.wait_for_timeout(int(tiempo * 1000))


def cerrar_aviso(pagina):
    aviso = pagina.locator(SELECTOR_AVISO)
    if aviso.count() == 0 or not aviso.first.is_visible():
        return False

    informar("Aviso detectado en la web: pulsando OK.")
    pagina.locator(SELECTOR_BOTON_AVISO).first.click()
    aviso.first.wait_for(state="hidden")
    return True


def nombres_columnas(encabezados):
    nombres = []
    anterior = ""
    for valor in encabezados:
        if valor in (None, ""):
            nombres.append(f"{anterior} (2)")
        else:
            anterior = str(valor).strip()
            nombres.append(anterior)
    return nombres


def leer_categoria(ruta):
    libro = load_workbook(ruta, read_only=True)
    try:
        filas = libro.worksheets[0].iter_rows(values_only=True)
        encabezados = nombres_columnas(next(filas))
        registros = {}

        for fila in filas:
            if all(valor in (None, "") for valor in fila):
                continue

            datos = dict(zip(encabezados, fila))
            clave = tuple(str(datos[columna]) for columna in CLAVES_PARTIDO)
            registros[clave] = datos
    finally:
        libro.close()

    return registros


def combinar_categorias(identificador, nombre, rol, rutas):
    por_categoria = {
        categoria: leer_categoria(ruta) for categoria, ruta in rutas.items()
    }

    claves = dict.fromkeys(
        clave for registros in por_categoria.values() for clave in registros
    )

    filas = []
    for clave in claves:
        base = next(
            registros[clave]
            for registros in por_categoria.values()
            if clave in registros
        )

        fila = {
            "Jugador": nombre,
            "ID jugador": identificador,
            "Rol": rol,
        }
        for columna in COLUMNAS_FIJAS:
            fila[columna] = base.get(columna)

        for categoria, registros in por_categoria.items():
            for columna, valor in registros.get(clave, {}).items():
                if columna not in COLUMNAS_FIJAS:
                    fila[f"{categoria} | {columna}"] = valor

        filas.append(fila)

    if not filas:
        filas.append({"Jugador": nombre, "ID jugador": identificador, "Rol": rol})

    return filas


def guardar_resumen(carpeta, filas):
    columnas = list(dict.fromkeys(columna for fila in filas for columna in fila))

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Resumen"
    hoja.append(columnas)

    for fila in filas:
        hoja.append([fila.get(columna) for columna in columnas])

    libro.save(carpeta / "resumen_jugadores.xlsx")


def volver_a_lista(pagina):
    for _ in range(3):
        if pagina.locator(SELECTOR_JUGADORES).first.is_visible():
            break

        pagina.go_back(wait_until="domcontentloaded")
        pagina.wait_for_timeout(random.randint(400, 1200))

    pagina.locator(SELECTOR_JUGADORES).first.wait_for(state="visible")


def nombre_seguro(valor):
    valor = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", valor).strip(" .")
    return valor[:100].rstrip(" .") or "sin_nombre"


def obtener_jugadores(filas):
    identificadores = set()
    jugadores = []

    for fila in filas:
        identificador = fila["key"]
        nombre = fila["name"].strip()
        rol = fila.get("role", "").strip()

        if not identificador or not nombre or identificador in identificadores:
            raise ValueError(
                "La lista contiene identificadores o nombres inválidos."
            )

        identificadores.add(identificador)
        jugadores.append((identificador, nombre, rol))

    if not jugadores:
        raise ValueError("No se encontraron jugadores.")

    return jugadores


def main():
    if (
        not USUARIO
        or not CONTRASENA
    ):
        raise ValueError(
            "Configura las variables de entorno WYSCOUT_USER y "
            "WYSCOUT_PASSWORD."
        )

    carpeta = Path(__file__).resolve().parent / (
        "wyscout_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    )
    carpeta.mkdir(exist_ok=False)

    informar("Inicio del programa.")
    informar(f"Los archivos se guardarán en: {carpeta}")

    with sync_playwright() as playwright:
        informar("Abriendo el navegador.")
        navegador = playwright.chromium.launch(headless=False)
        contexto = navegador.new_context(accept_downloads=True)
        pagina = contexto.new_page()
        pagina.set_default_timeout(30000)
        pagina.add_locator_handler(
            pagina.locator(SELECTOR_AVISO),
            lambda _: cerrar_aviso(pagina),
        )

        informar("Abriendo Wyscout.")
        pagina.goto(
            "https://platform.wyscout.com/",
            wait_until="domcontentloaded",
        )

        informar("Esperando el campo de correo.")
        email = pagina.locator('[data-qa-id="email-input-input"]')
        email.wait_for(state="visible", timeout=60000)
        email.click()
        email.press_sequentially(USUARIO, delay=random.randint(60, 180))
        pausa_humana(pagina)
        email.press("Enter")

        informar("Esperando el campo de contraseña.")
        password = pagina.locator('[data-qa-id="password-input-input"]')
        password.wait_for(state="visible", timeout=60000)
        password.click()
        password.press_sequentially(CONTRASENA, delay=random.randint(60, 180))
        pausa_humana(pagina)
        password.press("Enter")

        informar("Inicio de sesión enviado. Esperando la opción España.")
        pais = pagina.locator('[command="area_detail"]').filter(
            has=pagina.locator('img[src*="/Spain.png"]')
        )
        pais.first.wait_for(state="visible", timeout=300000)

        informar("Abriendo España.")
        pausa_humana(pagina)
        pais.first.click()

        informar("Abriendo la competición.")
        pausa_humana(pagina)
        pagina.locator('img[src*="/g-613_140x140.png"]').first.click()

        informar("Abriendo Group 2.")
        grupo = pagina.locator('[command="team_list"]').filter(
            has=pagina.locator(".item-text.title").filter(
                has_text=re.compile(r"^\s*Group 2\s*$")
            )
        )
        pausa_humana(pagina)
        grupo.click()

        informar("Abriendo el equipo Náxara.")
        pausa_humana(pagina)
        pagina.locator('img[src*="/g9846_120x120.png"]').first.click()

        informar("Esperando la lista de jugadores.")
        pagina.locator(SELECTOR_JUGADORES).first.wait_for(state="visible")

        filas = pagina.locator(SELECTOR_JUGADORES).evaluate_all(
            """elements => elements.map(el => ({
                key: el.getAttribute('itemkey') || '',
                name: el.querySelector('.item-text.title')
                    ?.textContent?.trim() || '',
                role: el.querySelector('.roleAShort')
                    ?.textContent?.trim() || ''
            }))"""
        )

        jugadores = obtener_jugadores(filas)
        total = len(jugadores)
        resumen = []

        informar(f"Jugadores encontrados: {total}.")
        informar(
            "Comprueba que esta cantidad coincide con la plantilla; "
            "la web podría no haber cargado todos."
        )

        for numero, (identificador, nombre, rol) in enumerate(
            jugadores, start=1
        ):
            informar(f"Jugador {numero}/{total}: {nombre}.")

            jugador = pagina.locator(SELECTOR_JUGADORES).filter(
                has=pagina.locator(
                    f'[command="player_detail"]'
                    f'[commandsource="list@player_list@{identificador}"]'
                )
            )

            contador = jugador.count()
            nombre_web = (
                jugador.locator(".item-text.title").first.text_content() or ""
            ).strip()

            if contador != 1 or nombre_web != nombre:
                raise RuntimeError(
                    f"No se puede identificar al jugador "
                    f"{identificador}: {nombre} "
                    f"(coincidencias: {contador}, nombre en web: "
                    f"{nombre_web!r})"
                )

            informar(f"Abriendo la ficha de {nombre}.")
            jugador.locator('[command="player_detail"]').click()
            pausa_humana(pagina, 0.5, 1.0)
            cerrar_aviso(pagina)

            informar(f"Abriendo las estadísticas de {nombre}.")
            estadisticas = pagina.locator(
                'a.gears-button-inner[data*="stats"]:visible'
            ).first
            selector = pagina.locator(
                '[class*="ColumnsSettings__selectPair"] .Select'
            )

            try:
                estadisticas.wait_for(state="visible")
                pausa_humana(pagina, 0.5, 1.5)
                estadisticas.click()
                selector.wait_for(state="visible")
            except PlaywrightTimeoutError:
                informar(
                    f"AVISO: no se pudieron abrir las estadísticas de "
                    f"{nombre}. Se omite y se pasa al siguiente."
                )
                volver_a_lista(pagina)
                continue

            categorias = CATEGORIAS
            if rol == ROL_PORTERO:
                categorias = CATEGORIAS + (CATEGORIA_PORTERO,)

            rutas = {}

            for categoria in categorias:
                informar(f"{nombre}: comprobando categoría «{categoria}».")

                actual = (
                    selector.locator(".Select-value-label")
                    .inner_text()
                    .strip()
                )

                pausa_humana(pagina, 0.3, 0.8)

                if actual != categoria:
                    selector.locator(".Select-control").click()

                    menu = selector.locator(".Select-menu-outer")
                    menu.wait_for(state="visible")

                    opcion = menu.get_by_text(categoria, exact=True)

                    if opcion.count() == 0:
                        informar(
                            f"{nombre}: «{categoria}» no está disponible."
                        )
                        pagina.keyboard.press("Escape")
                        continue

                    pausa_humana(pagina, 0.4, 1.2)
                    opcion.first.click()

                    selector.locator(".Select-value-label").get_by_text(
                        categoria,
                        exact=True,
                    ).wait_for()

                informar(f"{nombre}: descargando «{categoria}».")

                pausa_humana(pagina, 0.5, 1.5)

                with pagina.expect_download(timeout=60000) as descarga_info:
                    pagina.get_by_text(
                        "Exportar en Excel",
                        exact=True,
                    ).click()

                descarga = descarga_info.value
                extension = Path(descarga.suggested_filename).suffix

                if extension.lower() not in (".xlsx", ".xls", ".csv"):
                    raise RuntimeError(
                        f"Formato de descarga inesperado: {extension!r}"
                    )

                archivo = (
                    f"{nombre_seguro(identificador)}_"
                    f"{nombre_seguro(nombre)}_"
                    f"{nombre_seguro(categoria)}"
                    f"{extension}"
                )

                descarga.save_as(carpeta / archivo)
                rutas[categoria] = carpeta / archivo
                informar(f"Archivo guardado: {archivo}")

            resumen.extend(
                combinar_categorias(identificador, nombre, rol, rutas)
            )
            guardar_resumen(carpeta, resumen)
            informar(f"Resumen actualizado con {nombre}.")

            pausa_humana(pagina, 2, 5)
            informar(f"Volviendo a la lista después de {nombre}.")

            volver_a_lista(pagina)

        navegador.close()
        informar(f"Proceso finalizado. Archivos guardados en: {carpeta}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        informar(f"ERROR: {error}")
        sys.exit(1)