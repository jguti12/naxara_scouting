"""Panel de análisis de jugadores a partir del resumen generado por recogida_datos.py."""

from io import BytesIO
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

CARPETA_BASE = Path(__file__).resolve().parent
MODO_TOTAL = "Total"
MODO_90 = "Por 90 minutos"
CATEGORIAS = [
    "General",
    "Acciones defensivas",
    "Fase atacante",
    "Organización",
    "Acciones del arquero",
]
ROLES = {
    "POR": "Portero",
    "DEF": "Defensa",
    "MED": "Centrocampista",
    "DEL": "Delantero",
}


@st.cache_data(show_spinner="Leyendo datos...")
def leer_resumen(contenido):
    df = pd.read_excel(BytesIO(contenido))
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    for columna in df.columns:
        if " | " in columna:
            df[columna] = pd.to_numeric(df[columna], errors="coerce")
    return df.copy()


def resumen_por_defecto():
    archivos = sorted(CARPETA_BASE.glob("wyscout_*/resumen_jugadores.xlsx"))
    return archivos[-1] if archivos else None


def construir_metricas(df):
    """Devuelve {columna: etiqueta} sin columnas vacías ni repetidas."""
    candidatas = {}
    for columna in df.columns:
        if " | " not in columna or df[columna].notna().sum() == 0:
            continue

        categoria, nombre = columna.split(" | ", 1)
        if nombre.endswith(" (2)"):
            etiqueta = f"{categoria} · {nombre[:-4]} (2.ª cifra)"
        elif f"{columna} (2)" in df.columns:
            etiqueta = f"{categoria} · {nombre} (1.ª cifra)"
        else:
            etiqueta = f"{categoria} · {nombre}"
        candidatas[columna] = etiqueta

    vistos = set()
    metricas = {}
    for columna, etiqueta in candidatas.items():
        firma = tuple(df[columna].fillna(-1).round(3))
        if firma not in vistos:
            vistos.add(firma)
            metricas[columna] = etiqueta
    return metricas


def preparar(df):
    metricas = construir_metricas(df)
    columnas = list(metricas)

    datos = df.assign(_partido=df["Partido"].notna().astype(int))
    grupos = datos.groupby(["ID jugador", "Jugador", "Rol"], sort=False)
    info = grupos.agg(
        Partidos=("_partido", "sum"),
        Minutos=("Minutos jugados", "sum"),
    ).reset_index()

    totales = (
        grupos[columnas]
        .sum(min_count=1)
        .reset_index(drop=True)
        .rename(columns=metricas)
    )
    minutos = info["Minutos"].where(info["Minutos"] > 0)
    por_90 = totales.div(minutos, axis=0) * 90

    return info, totales, por_90, list(metricas.values())


def valores(modo, totales, por_90):
    return totales if modo == MODO_TOTAL else por_90


def etiqueta_jugador(info, indice):
    fila = info.loc[indice]
    rol = ROLES.get(fila["Rol"], fila["Rol"])
    return f"{fila['Jugador']} · {rol} · {int(fila['Partidos'])} partidos"


def valor_entero(serie, etiqueta):
    valor = serie.get(etiqueta)
    return 0 if pd.isna(valor) else int(valor)


def vista_ficha(df, info, totales, por_90, metricas):
    indice = st.selectbox(
        "Jugador",
        info.index,
        format_func=lambda i: etiqueta_jugador(info, i),
        key="ficha_jugador",
    )
    nombre = info.at[indice, "Jugador"]
    fila_total = totales.loc[indice]

    st.subheader(nombre)
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Partidos", int(info.at[indice, "Partidos"]))
    k2.metric("Minutos", int(info.at[indice, "Minutos"]))
    k3.metric("Goles", valor_entero(fila_total, "General · Goles"))
    k4.metric("Asistencias", valor_entero(fila_total, "General · Asistencias"))
    k5.metric(
        "Amarillas",
        valor_entero(fila_total, "General · Tarjeta amarilla"),
    )

    partidos = (
        df[df["Jugador"] == nombre]
        .dropna(subset=["Partido"])
        .sort_values("Date")
    )
    if partidos.empty:
        st.info("Este jugador no tiene partidos en el resumen.")
        return

    st.markdown("#### Minutos por partido")
    grafico = (
        alt.Chart(partidos)
        .mark_bar(color="#1f77b4")
        .encode(
            x=alt.X("Date:T", title="Fecha"),
            y=alt.Y("Minutos jugados:Q", title="Minutos"),
            tooltip=[
                alt.Tooltip("Partido:N"),
                alt.Tooltip("Date:T", title="Fecha", format="%d/%m/%Y"),
                alt.Tooltip("Minutos jugados:Q", title="Minutos"),
            ],
        )
        .properties(height=240)
    )
    st.altair_chart(grafico)

    categoria = st.selectbox("Categoría", CATEGORIAS, key="ficha_categoria")
    etiquetas = [m for m in metricas if m.startswith(f"{categoria} · ")]
    modo = st.radio(
        "Valores",
        [MODO_TOTAL, MODO_90],
        horizontal=True,
        key="ficha_modo",
    )

    st.markdown("#### Métricas")
    tabla = pd.DataFrame(
        {
            "Total": fila_total[etiquetas],
            "Por 90 minutos": por_90.loc[indice, etiquetas],
        }
    ).dropna(how="all")
    if modo == MODO_TOTAL:
        tabla = tabla[["Total"]]
    else:
        tabla = tabla[["Por 90 minutos"]]
    st.dataframe(tabla.round(2), height=min(420, 40 + 35 * len(tabla)))

    st.markdown("#### Partido a partido")
    columnas_categoria = [
        c
        for c in df.columns
        if c.startswith(f"{categoria} | ") and partidos[c].notna().any()
    ]
    partido_a_partido = partidos[
        ["Date", "Partido", "Competition", "Minutos jugados"]
        + columnas_categoria
    ].rename(columns=lambda c: c.split(" | ", 1)[-1])
    partido_a_partido = partido_a_partido.rename(
        columns={"Date": "Fecha", "Competition": "Competición"}
    )
    partido_a_partido["Fecha"] = partido_a_partido["Fecha"].dt.strftime(
        "%d/%m/%Y"
    )
    st.dataframe(partido_a_partido.round(2), hide_index=True)


def vista_comparar(info, totales, por_90, metricas):
    modo = st.radio(
        "Valores",
        [MODO_TOTAL, MODO_90],
        horizontal=True,
        key="comparar_modo",
    )
    tabla = valores(modo, totales, por_90)

    principales = info.sort_values("Minutos", ascending=False).index[:2]
    jugadores = st.multiselect(
        "Jugadores a comparar (2 a 6)",
        info.index,
        default=list(principales),
        format_func=lambda i: etiqueta_jugador(info, i),
        max_selections=6,
        key="comparar_jugadores",
    )
    if len(jugadores) < 2:
        st.info("Selecciona al menos dos jugadores para comparar.")
        return

    por_defecto = [m for m in metricas if m.startswith("General · ")][:6]
    seleccion = st.multiselect(
        "Métricas",
        metricas,
        default=por_defecto,
        key="comparar_metricas",
    )
    if not seleccion:
        st.info("Selecciona al menos una métrica.")
        return

    datos = tabla.loc[jugadores, seleccion].copy()
    datos.index = [info.at[i, "Jugador"] for i in jugadores]
    largo = datos.reset_index(names="Jugador").melt(
        id_vars="Jugador",
        var_name="Métrica",
        value_name="Valor",
    )

    st.markdown("#### Gráficos")
    columnas = st.columns(2)
    for posicion, metrica in enumerate(seleccion):
        datos_metrica = largo[largo["Métrica"] == metrica]
        grafico = (
            alt.Chart(datos_metrica)
            .mark_bar()
            .encode(
                x=alt.X("Jugador:N", title=None, sort=None),
                y=alt.Y("Valor:Q", title=None),
                color=alt.Color("Jugador:N", legend=None),
                tooltip=[
                    alt.Tooltip("Jugador:N"),
                    alt.Tooltip("Valor:Q", format=".2f"),
                ],
            )
            .properties(title=metrica, height=220)
        )
        with columnas[posicion % 2]:
            st.altair_chart(grafico)

    st.markdown("#### Tabla comparativa")
    tabla_comparativa = datos.T.round(2)
    st.dataframe(
        tabla_comparativa.style.highlight_max(
            axis=1,
            color="#d4edda",
        ),
    )
    st.download_button(
        "Descargar comparativa (CSV)",
        tabla_comparativa.to_csv().encode("utf-8-sig"),
        file_name="comparativa_jugadores.csv",
        mime="text/csv",
    )


def vista_ranking(info, totales, por_90, metricas):
    metrica = st.selectbox("Métrica", metricas, key="ranking_metrica")
    modo = st.radio(
        "Valores",
        [MODO_TOTAL, MODO_90],
        horizontal=True,
        key="ranking_modo",
    )
    maximo_minutos = max(1, int(info["Minutos"].max()))
    minimo_minutos = st.slider(
        "Minutos mínimos jugados",
        0,
        maximo_minutos,
        0,
        key="ranking_minutos",
    )
    top = st.slider("Jugadores a mostrar", 5, 30, 10, key="ranking_top")

    tabla = valores(modo, totales, por_90)
    ranking = pd.DataFrame(
        {
            "Jugador": info["Jugador"],
            "Posición": info["Rol"].map(ROLES).fillna(info["Rol"]),
            "Partidos": info["Partidos"],
            "Minutos": info["Minutos"],
            metrica: tabla[metrica],
        }
    )
    ranking = ranking[
        (ranking["Minutos"] >= minimo_minutos) & ranking[metrica].notna()
    ]
    ranking = ranking.sort_values(metrica, ascending=False).head(top)

    if ranking.empty:
        st.info("Ningún jugador cumple los filtros seleccionados.")
        return

    grafico = (
        alt.Chart(ranking)
        .mark_bar()
        .encode(
            y=alt.Y("Jugador:N", sort="-x", title=None),
            x=alt.X(f"{metrica}:Q", title=modo),
            tooltip=[
                alt.Tooltip("Jugador:N"),
                alt.Tooltip(f"{metrica}:Q", format=".2f"),
                alt.Tooltip("Minutos:Q"),
            ],
        )
        .properties(height=max(200, 32 * len(ranking)))
    )
    st.altair_chart(grafico)
    st.dataframe(
        ranking.round(2).reset_index(drop=True),
        hide_index=True,
    )


def main():
    st.set_page_config(
        page_title="Análisis de jugadores · Náxara",
        page_icon="⚽",
        layout="wide",
    )
    st.title("Análisis de jugadores")
    st.caption("Datos exportados de Wyscout con recogida_datos.py")

    with st.sidebar:
        st.header("Datos")
        archivo = st.file_uploader(
            "Cargar resumen_jugadores.xlsx",
            type=["xlsx"],
        )
        ruta = resumen_por_defecto()
        if archivo is not None:
            df = leer_resumen(archivo.getvalue())
            origen = archivo.name
        elif ruta is not None:
            df = leer_resumen(ruta.read_bytes())
            origen = ruta.parent.name
        else:
            st.warning(
                "No se encontró ningún resumen. Carga un archivo para empezar."
            )
            st.stop()
        st.caption(f"Origen: {origen}")

        roles = sorted(df["Rol"].dropna().unique())
        roles_seleccionados = st.multiselect(
            "Posición",
            roles,
            default=roles,
            format_func=lambda r: ROLES.get(r, r),
        )

    if not roles_seleccionados:
        st.info("Selecciona al menos una posición en la barra lateral.")
        st.stop()

    df = df[df["Rol"].isin(roles_seleccionados)]
    info, totales, por_90, metricas = preparar(df)

    tab_ficha, tab_comparar, tab_ranking = st.tabs(
        ["Ficha de jugador", "Comparar jugadores", "Ranking"]
    )
    with tab_ficha:
        vista_ficha(df, info, totales, por_90, metricas)
    with tab_comparar:
        vista_comparar(info, totales, por_90, metricas)
    with tab_ranking:
        vista_ranking(info, totales, por_90, metricas)


main()
