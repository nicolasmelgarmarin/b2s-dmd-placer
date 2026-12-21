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
5. **Revisa** qué mesas quieres modificar (márcalas o desmárcalas).
6. Pulsa **Find DMD positions**: se busca automáticamente la zona del DMD de
   cada mesa marcada en su imagen de la 3ª pantalla. Todavía no se escribe
   nada.
7. **Comprueba** las posiciones donde haga falta con **View / edit
   position…**, y ajústalas a mano (también donde no se haya podido
   encontrar la posición). La ventana tiene **Previous / Next table** para
   revisarlas una tras otra.
8. Pulsa **Apply changes** para modificar las mesas marcadas (por defecto se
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

La zona se busca (con **Find DMD positions**) con una adaptación del propio algoritmo *Detect position*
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
| Verde | Marcada: se modificará al aplicar los cambios (una vez encontrada su posición) |
| Blanco | Sin marcar: ROM no encontrada en `DmdDevice.ini` (se puede marcar a mano) |
| Rojo | Sin marcar: ya tiene un DMD en la 3ª pantalla (si se marca, se sustituye), o el DMD encontrado es demasiado pequeño (pon su posición a mano) |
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

## Buscar las posiciones

**Find DMD positions** busca la zona del DMD de todas las mesas **marcadas**,
después de pedir confirmación. Solo lee los ficheros: no se escribe nada hasta
*Apply changes*.

* Una mesa cuyo `.directb2s` ya tiene un DMD en la 3ª pantalla se busca igual
  que las demás: su posición se vuelve a calcular a partir de la imagen (no se
  usa la que ya tiene).
* Una mesa marcada que ya tiene posición (buscada antes, o puesta a mano) se
  salta. Para volver a buscarla, haz clic derecho sobre ella y elige
  **Forget found position**.
* Una zona **más estrecha que la mitad de la imagen** no se acepta: suele ser
  un hueco oscuro del dibujo y no la ventana del DMD (un falso positivo). La
  mesa lo indica, **se desmarca y sale en rojo**, y su posición hay que
  ponerla a mano.
* El estado de cada mesa muestra la posición encontrada, *Position not found
  yet* (aún sin posición), o por qué no se ha podido encontrar (en ese caso,
  ajústala a mano con *View / edit position…*).
* Las posiciones encontradas se guardan con la lista (`session.json`) hasta
  que se vuelven a escanear las mesas.

**Apply changes** solo escribe posiciones ya conocidas: si alguna mesa marcada
no tiene posición, las enumera y se detiene sin cambiar nada, hasta que todas
las mesas marcadas tengan una (encontrada o manual) o se desmarquen.

## Ver y ajustar la posición

Selecciona una mesa y pulsa **View / edit position…** (o clic derecho sobre
ella). Se abre la imagen de la 3ª pantalla, centrada sobre la ventana
principal, con la zona del DMD en un rectángulo rojo. Muestra la posición que
la mesa ya tiene:

1. su posición manual;
2. si no, la posición encontrada con *Find DMD positions*;
3. si no, el DMD de la 3ª pantalla que ya tiene el `.directb2s`.

**Al mostrar una mesa no se calcula nada**: si no tiene ninguna de ellas, se
ve solo la imagen ("No position yet"), y su posición solo se calcula al pulsar
**Calculate automatic position**. La esquina inferior derecha de la ventana
indica qué posición se muestra.

La ventana sigue abierta para **revisar una mesa tras otra**: **◀ Previous
table** / **Next table ▶** (o Re Pág / Av Pág) recorren las mesas de la lista
que tienen imagen de 3ª pantalla, en el orden de la lista y con su filtro
(filtra u ordena la lista antes para revisar solo algunas). La esquina
superior derecha muestra "Table 12 of 134" y si la mesa está marcada, y la
lista principal sigue a la mesa mostrada. La siguiente mesa se lee por
adelantado, así que normalmente aparece al momento. Si hay cambios sin
guardar, al pasar a otra mesa pregunta antes: *Sí* los guarda y pasa, *No*
los descarta y pasa, *Cancelar* se queda.

![Editor de posición](docs/editor.png)

* arrastra el rectángulo para moverlo, arrastra sus tiradores para
  redimensionarlo, o escribe los valores; las flechas lo mueven 1 píxel
  (con Mayúsculas, 10);
* *Keep the DMD aspect ratio* ajusta el rectángulo a la proporción del DMD en
  cuanto se marca, y la mantiene al redimensionar o al escribir el ancho o el
  alto;
* el rectángulo azul discontinuo es la posición automática, como referencia;
* **Save** (Ctrl+S) **marca la mesa** y deja la ventana abierta:
  * si has movido o redimensionado el rectángulo, se guarda como **posición
    manual** de la mesa, que se usa en lugar de la automática al aplicar los
    cambios. Las posiciones manuales se guardan en la configuración hasta que
    se calcula una nueva posición automática o se vuelven a escanear las
    mesas;
  * si no lo has tocado, la posición automática se acepta tal cual y sigue
    siendo **automática** (se guarda como posición encontrada de la mesa), así
    que el contador *Manual* solo cuenta las mesas que has corregido a mano;
* **Calculate automatic position** ejecuta la detección sobre la imagen (si
  la mesa tiene posición manual, antes pregunta y la olvida). El resultado
  sale como "Calculated, not saved": **Save** lo acepta como posición
  automática de la mesa (o como manual si antes lo ajustas). Si no se
  encuentra nada válido, se pone un rectángulo en el centro para que lo
  ajustes;
* **Remove DMD** es para backglasses que no deben llevar DMD: el rectángulo
  desaparece y, al pulsar **Save**, la mesa olvida sus posiciones manual y
  encontrada y se desmarca, así que *Apply changes* no la toca (*Calculate
  automatic position* recupera un rectángulo). No modifica el
  `.directb2s`: si el fichero ya tiene un DMD en la ScoreView, se queda;
* **Esc** (o *Close*) cierra la ventana; si hay cambios sin guardar, pregunta
  antes.

La posición manual se fija sobre la imagen de la 3ª pantalla del backglass: si
esa imagen cambia de tamaño (una nueva versión del backglass), no se aplica y
la mesa da error hasta que se ajuste y se guarde de nuevo.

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
  192×64, 8:1 para 128×16 (algunas Data East). Se usa al buscar las
  posiciones: procesa por separado las mesas con otro tamaño de DMD (una
  posición buscada con otra proporción cuenta como no encontrada). Dentro de
  VPX el plugin usa el tamaño real del DMD de cada mesa.
* **Copia de seguridad**.
* **Tema** (arriba a la derecha): claro, oscuro, azul (azul marino con botones
  azul claro) o el de Windows (*system*).

La configuración (incluidas las posiciones manuales) se guarda en `%APPDATA%\B2S-DMD-Placer\config.json`
(Windows), `~/.config/B2S-DMD-Placer` (Linux) o
`~/Library/Application Support` (macOS).

**También se guarda la lista** (`session.json`, en la misma carpeta): las
mesas encontradas, sus marcas, estados y posiciones encontradas, el filtro y el orden se guardan con
cada cambio, así que la aplicación se abre tal como se dejó, incluso tras un
fallo, sin volver a escanear.

**Scan tables empieza desde cero**, como la primera vez: antes pregunta, y
luego borra todo lo guardado hasta entonces (la lista, las marcas, los
estados, las posiciones encontradas y las manuales) y vuelve a leer las
mesas. Las carpetas y opciones se conservan, y los cambios ya aplicados a los
`.directb2s` no se deshacen. Vuelve a escanear después de añadir, quitar o
sustituir mesas o backglasses, o para empezar de nuevo.

## Limitaciones

* `DmdDevice.ini` es una buena pista, no una verdad absoluta: una mesa que
  use la posición global del DMD virtual no tiene sección propia (márcala a
  mano), y puede haber sección de una mesa que no necesita la ventana
  (desmárcala).
* La detección busca la zona oscura de la imagen. En imágenes sin un hueco de
  DMD oscuro claro, revísala con *View / edit position…* y ajústala. Lo
  mismo con un hueco de DMD dibujado con una trama de puntos tenue por dentro
  (por ejemplo, *Fish Tales*): la detección, igual que la del plugin, puede
  quedarse solo con una pequeña parte limpia del hueco.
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
