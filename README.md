# Análisis de jugadores

Panel interactivo de Streamlit para explorar resúmenes de jugadores exportados de Wyscout.

## Ejecutar en local

Instala las dependencias y arranca el panel:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run dashboard_jugadores.py
```

El panel busca un resumen local en una carpeta `wyscout_*`. También puedes cargar `resumen_jugadores.xlsx` desde la barra lateral.

## Publicar en Streamlit Community Cloud

1. Sube este código a un repositorio de GitHub.
2. En Streamlit Community Cloud, crea una app desde ese repositorio y selecciona `dashboard_jugadores.py` como archivo principal.
3. Al abrir la app publicada, carga el archivo `resumen_jugadores.xlsx` desde la barra lateral.

Los Excel y carpetas `wyscout_*` se excluyen de Git deliberadamente. No subas datos que no tengas permiso para compartir. La URL de la app permite interactuar con el panel; revisa las opciones de acceso y privacidad de Streamlit antes de cargar datos sensibles.

## Recogida de datos

`recogida_datos.py` usa Playwright y necesita las variables de entorno `WYSCOUT_USER` y `WYSCOUT_PASSWORD`. No guardes credenciales en el código ni en GitHub. Para ejecutarlo en Windows, configúralas en PowerShell y después inicia el script:

```powershell
$env:WYSCOUT_USER = "tu correo"
$env:WYSCOUT_PASSWORD = "tu contraseña"
python -m playwright install chromium
python recogida_datos.py
```