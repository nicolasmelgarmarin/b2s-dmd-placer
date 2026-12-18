# B2S DMD Placer

*[Read in English](README.md)*

Añade la **ventana DMD de la 3ª pantalla** del plugin B2S de Visual Pinball
10.9 a tus ficheros `.directb2s`, para todas las mesas de una vez.

En VPX 10.9 el DMD de la tercera pantalla (full DMD / "score view") lo dibuja
el plugin B2S, y su posición se guarda **dentro del `.directb2s`**, no en un
`.ini`. A mano hay que hacer esto en cada mesa: abrir el editor del plugin,
añadir una ventana DMD a la score view, pulsar *Detect position* y guardar.
Esta aplicación hace lo mismo en todas las mesas seleccionadas a la vez.

![Captura](docs/screenshot.png)

## Qué escribe

La misma sección que guarda el plugin, añadida al `.directb2s`:

```xml
<Displays>
    <DMD Target="ScoreView" X="160" Y="572" W="1600" H="400" GlassRoughness="0.1"/>
</Displays>
```

* `X`, `Y`, `W`, `H`: la zona del DMD, en píxeles de la imagen de la 3ª
  pantalla (`Images/DMDImage` del `.directb2s`), con origen arriba a la
  izquierda.
* `GlassRoughness="0.1"`: el valor que el plugin pone a una ventana nueva.

La zona se calcula con una adaptación del propio algoritmo *Detect position*
del plugin (`SearchDmdSubFrame` en `plugins/b2s/DMDOverlay/DMDOverlay.cpp` de
[vpinball](https://github.com/vpinball/vpinball)), así que el resultado es el
mismo que da el botón dentro de VPX. Busca el rectángulo oscuro más grande de
la imagen, priorizando los anchos y centrados, y lo ajusta a la proporción del
DMD.

Solo se inserta esa sección, antes de `</DirectB2SData>`: el resto del fichero
queda idéntico byte a byte. Si el fichero ya tiene sección `<Displays>`, se
sustituyen sus elementos `<DMD>` (los demás se conservan, como hace el
plugin).

## Qué mesas se marcan

El escaneo busca todos los `.vpx` de la carpeta de tablas **y de todas sus
subcarpetas** (VPX 10.9 guarda cada mesa en su propia carpeta) y su backglass:
el `.directb2s` con el mismo nombre en la misma carpeta. La lista muestra la
carpeta de cada mesa, relativa a la elegida.

La aplicación está en inglés.

* La **ROM** de cada mesa se lee de su script (`Const cGameName = "…"`; las
  líneas comentadas, como las ROMs alternativas de color, se ignoran).
* Una mesa sale **marcada** cuando su ROM tiene en `DmdDevice.ini` una
  sección con posición de DMD virtual (`virtualdmd left/top/width/height`):
  mostraba su DMD en la 3ª pantalla con dmdext. También se reconocen las
  secciones con el nombre de la mesa (originales sin ROM, p. ej.
  `[JAWS (Original 2013)]`).
* `DmdDevice.ini` es **opcional**: sin él no se marca ninguna mesa
  automáticamente; márcalas a mano.
* Una mesa con **posición manual** guardada también sale marcada.

| Color | Significado |
|---|---|
| Verde | Marcada: se modificará al aplicar los cambios |
| Blanco | Sin marcar: ROM no encontrada en `DmdDevice.ini` (se puede marcar a mano) |
| Rojo | Ya tiene sección `<Displays>`, sin marcar (si se marca, se sustituye) |
| Gris | Sin `.directb2s`, o sin imagen de 3ª pantalla: no se puede modificar |

Haz clic en la columna ✓ (o pulsa espacio, o doble clic) para marcar o
desmarcar una mesa.

## Ver y ajustar la posición

Selecciona una mesa y pulsa **View / edit position…** (o clic derecho sobre
ella). Se abre la imagen de la 3ª pantalla con la zona del DMD en un
rectángulo rojo:

![Editor de posición](docs/editor.png)

* arrastra el rectángulo para moverlo, arrastra sus tiradores para
  redimensionarlo, o escribe los valores; las flechas lo mueven 1 píxel
  (con Mayúsculas, 10);
* *Keep the DMD aspect ratio* ajusta el rectángulo a la proporción del DMD en
  cuanto se marca, y la mantiene al redimensionar o al escribir el ancho o el
  alto;
* el rectángulo azul discontinuo es la detección automática, como referencia;
* **Save** lo guarda como **posición manual** de la mesa: al aplicar los
  cambios, esa mesa la usa en lugar de la detección automática (y sale
  marcada). Las posiciones manuales se guardan en la configuración hasta que
  se restablecen;
* **Reset to automatic** olvida la posición manual y vuelve a la detección
  automática.

La posición manual se fija sobre la imagen de la 3ª pantalla del backglass: si
esa imagen cambia de tamaño (una nueva versión del backglass), no se aplica y
la mesa da error hasta que se ajuste de nuevo o se restablezca.

## Seguridad

* Pide confirmación antes de cambiar nada.
* Guarda una copia de cada fichero original como `.directb2s.bak` (opcional,
  activado por defecto). Un `.bak` existente nunca se sobrescribe, así que
  siempre contiene el fichero original.
* Escribe en un fichero temporal y lo renombra sobre el original: un fallo no
  puede dejar un backglass a medias.
* Antes de guardar comprueba que el resultado es XML válido y contiene la
  nueva ventana.

## Instalación

**Windows, sin necesidad de Python**: descarga `B2S-DMD-Placer.exe` de la
página de *releases* y ejecútalo.

**Desde el código fuente** (Windows, Linux, macOS), con Python 3.10 o
posterior:

```
python -m pip install -r requirements.txt
python launcher.pyw
```

En Windows, `run.bat` hace las dos cosas (la primera vez crea un `.venv`).

## Opciones

* **Proporción del DMD**: 4:1 para DMD de 128×32 (la mayoría), 3:1 para
  192×64, 8:1 para 128×16 (algunas Data East). Se aplica a todas las mesas de
  una pasada: procesa por separado las mesas con otro tamaño de DMD. Dentro de
  VPX el plugin usa el tamaño real del DMD de cada mesa.
* **Copia de seguridad**.
* **Tema** (arriba a la derecha): claro, oscuro o el de Windows (*system*).

La configuración (incluidas las posiciones manuales) se guarda en `%APPDATA%\B2S-DMD-Placer\config.json`
(Windows), `~/.config/B2S-DMD-Placer` (Linux) o
`~/Library/Application Support` (macOS).

## Limitaciones

* `DmdDevice.ini` es una buena pista, no una verdad absoluta: una mesa que
  use la posición global del DMD virtual no tiene sección propia (márcala a
  mano), y puede haber sección de una mesa que no necesita la ventana
  (desmárcala).
* La detección busca la zona oscura de la imagen. En imágenes sin un hueco de
  DMD oscuro claro, revísala con *View / edit position…* y ajústala.
* La sección `<Displays>` la lee el plugin B2S de las versiones de VPX 10.9 a
  partir de diciembre de 2026; otras herramientas de B2S la ignoran.
* El escaneo lee cada `.directb2s` entero (contienen las imágenes), así que el
  primer escaneo de una colección grande tarda un rato.

## Desarrollo

```
python -m pip install -r requirements.txt
python -m unittest discover -s tests -t .
```

Entre otras cosas, los tests comprueban que la detección rápida (numpy)
selecciona exactamente lo mismo que una transcripción línea a línea del código
C++. Hay dos tests que se ejecutan sobre ficheros reales si se indican:

```
set B2S_SAMPLE=C:\ruta\Mesa.directb2s
set B2S_EXPECTED=160,572,1600,400      (la zona que guardó el plugin)
set VPX_SAMPLE=C:\ruta\Mesa.vpx
set VPX_ROM=afm_113b
```

El ejecutable de Windows se genera con `build_exe.bat` (o
`pip install -r requirements-build.txt` y `python build_exe.py`), que antes
pasa los tests. `B2S-DMD-Placer.exe --selftest` comprueba un ejecutable.

## Licencia

GPL-3.0 o posterior (ver [LICENSE](LICENSE)): la detección del DMD es una
adaptación de código de Visual Pinball, que es GPLv3+.

El aspecto viene del [tema Sun Valley para ttk](https://github.com/rdbende/Sun-Valley-ttk-theme)
(`sv-ttk`, licencia MIT).
