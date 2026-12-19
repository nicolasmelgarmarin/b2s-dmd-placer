# B2S DMD Placer

*[Read in English](README.md)*

Añade la **ventana DMD de la 3ª pantalla** del plugin B2S de Visual Pinball
10.9 a tus ficheros `.directb2s`, para todas las mesas de una vez.

> **Es para la 3ª pantalla, la del full DMD ("score view")**: el DMD se coloca
> sobre la imagen de la score view que el `.directb2s` muestra en esa
> pantalla, **no en la pantalla del backglass**. Está pensada para cabinets con
> una pantalla dedicada al DMD (normalmente un LCD pequeño bajo el backglass)
> que muestra una imagen con el DMD dentro. La imagen del backglass no se
> toca.

## Uso rápido

1. **Descarga** `B2S-DMD-Placer.exe` de la
   [página de releases](https://github.com/nicolasmelgarmarin/b2s-dmd-placer/releases)
   y ejecútalo (no necesita instalación).
2. **Tables folder**: elige la carpeta donde están las mesas (`.vpx`) con sus
   backglass (`.directb2s`). También se escanean las subcarpetas, así que
   sirve la organización de VPX 10.9 (una carpeta por mesa).
3. **DmdDevice.ini file** (opcional): si vienes de VPX 10.8, seguramente ya
   tenías la ventana del DMD ajustada en la 3ª pantalla, y eso se guardaba en
   `DmdDevice.ini` (normalmente en `VisualPinball\VPinMAME\`). Si lo indicas,
   la aplicación marca las mesas que ya tenían ajustada la score view.
4. Pulsa **Scan tables**: se listan todas las mesas, y las que están en
   `DmdDevice.ini` aparecen ya marcadas.
5. **Revisa** qué mesas quieres modificar (márcalas o desmárcalas) y, donde
   haga falta, ajusta a mano la posición y el tamaño del DMD con
   **View / edit position…**.
6. Pulsa **Apply changes** para modificar las mesas marcadas (por defecto se
   guarda una copia de seguridad de cada fichero).

Después, en VPX 10.9, asegúrate de que el plugin B2S tiene
[prioridad en la 3ª pantalla](#ajuste-de-vpx-109-dar-prioridad-al-plugin-b2s-en-la-3ª-pantalla).

![Captura](docs/screenshot.png)

## El problema

Hasta VPX 10.8, el DMD de la tercera pantalla (full DMD / "score view") era
una ventana aparte (dmdext, `DmdDevice.ini`) colocada encima de la imagen de
la 3ª pantalla que mostraba el programa del backglass.

En VPX 10.9 el backglass lo dibuja el **plugin B2S**, dentro de VPX, y el DMD
hay que añadirlo a la imagen de la 3ª pantalla del `.directb2s` como un *DMD
display*. Su posición se guarda **dentro del `.directb2s`**, no en un `.ini`.
Si no se hace, la 3ª pantalla muestra la imagen con el hueco del DMD vacío,
en negro.

Hacerlo a mano supone, **tabla por tabla**:

1. lanzar la mesa y abrir el editor del plugin B2S;
2. añadir un *DMD Display*;
3. ponerlo en la ventana *ScoreView*;
4. ajustar su posición sobre el hueco del DMD de la imagen (o pulsar *Detect
   position*);
5. guardar, lo que lo escribe en el `.directb2s`.

…y repetirlo en la siguiente mesa, y en la siguiente. **Esta aplicación lo
hace en todas las mesas seleccionadas a la vez**, con la misma detección que
el botón del plugin, y permite ajustar a mano las mesas en las que no acierta.

## Ajuste de VPX 10.9: dar prioridad al plugin B2S en la 3ª pantalla

Varios plugins pueden dibujar en la ventana de la 3ª pantalla (por ejemplo B2S
y Nixie, que pinta un DMD sobre fondo negro). VPX usa, de entre los que tienen
algo que dibujar, el de **mayor prioridad**; todos empiezan en 0, así que no
está garantizado que se use el plugin B2S.

Sube la prioridad del renderizador B2S para la 3ª pantalla en la
configuración de VPX 10.9: en los ajustes dentro del juego de la pantalla
*Score View*, el renderizador *B2S Backglass & FullDMD*, o directamente en
`VPinballX.ini`:

```ini
[ScoreView]
Priority.B2S = 100
```

(de 0 a 100, gana el mayor). La misma línea en el `.ini` propio de una mesa
(junto al `.vpx`) lo cambia solo para esa mesa.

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
queda idéntico byte a byte. Si el fichero ya tiene sección `<Displays>`, solo
se sustituyen sus `<DMD>` de la **3ª pantalla** (`Target="ScoreView"`): un DMD
colocado en la pantalla del backglass, y cualquier otro elemento, se conserva
tal cual.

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
| Rojo | Ya tiene un DMD en la 3ª pantalla, sin marcar (si se marca, se sustituye) |
| Gris | Sin `.directb2s`, o sin imagen de 3ª pantalla: no se puede modificar |

Haz clic en la columna ✓ (o pulsa espacio, o doble clic) para marcar o
desmarcar una mesa.

* **Filtro** (encima de la lista, `Ctrl+F`): muestra solo las mesas cuyo
  nombre o ROM contiene el texto escrito. *Check all*, *Uncheck all* y *Check
  DmdDevice.ini ones* solo cambian las mesas visibles; *Apply changes* aplica
  todas las mesas marcadas, se vean o no (la confirmación indica cuántas están
  ocultas).
* **Saltar a una mesa**: con la lista seleccionada, escribe una letra para ir
  a la primera mesa que empieza por ella; la misma letra otra vez va a la
  siguiente. Varias letras seguidas y rápidas buscan una mesa que empiece por
  ellas.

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
  marcada), y cierra la ventana. Las posiciones manuales se guardan en la
  configuración hasta que se restablecen;
* **Reset to automatic** olvida la posición manual y vuelve a la detección
  automática;
* **Esc** (o *Close*) cierra la ventana; si hay cambios sin guardar, pregunta
  antes.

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

**También se guarda la lista** (`session.json`, en la misma carpeta): las
mesas encontradas, sus marcas y estados, el filtro y el orden se guardan con
cada cambio, así que la aplicación se abre tal como se dejó, incluso tras un
fallo, sin volver a escanear. *Scan tables* recarga la lista desde los
ficheros (antes pregunta: se pierden las marcas y estados aún no aplicados; las
posiciones manuales se conservan). Vuelve a escanear después de añadir,
quitar o sustituir mesas o backglasses.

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
