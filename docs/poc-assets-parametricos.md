# PoC de assets paramétricos: informe

Fecha: 5 de diciembre de 2026. Rama: `poc/creature-viewer`.

**Conclusión:** el flujo funciona de punta a punta. Una definición YAML pasa por el generador en Python, sale un `.glb` con esqueleto, skinning, morphs y animaciones, se revisa en un artifact en el celular y se itera por chat. Recomiendo adoptarlo como vía principal para personajes y criaturas, con las mejoras de la última sección.

## Qué se construyó

| Pieza | Ubicación |
|---|---|
| Esqueletos estándar (humanoide, cuadrúpedo) | `catalog/rigs/` |
| Animaciones compartidas por plan corporal | `catalog/animations/` |
| Héroe y huargo | `catalog/characters/hero.yaml`, `catalog/creatures/warg.yaml` |
| Esquemas Pydantic, geometría, animación, backend Blender, CLI | `brain/src/turingard/tools/assets/` |
| Plantilla del visor (three.js) | `brain/src/turingard/tools/assets/viewer/viewer.html` |
| Chequeo de importación y referencia para Godot | `brain/src/turingard/tools/assets/godot/` |
| Modelos generados e índice | `assets/models/` |
| Tests | `brain/tests/test_assets.py` |

Comandos (desde `brain/`):

```
uv sync --group assets                                         # una vez: instala bpy (~1 GB)
uv run --group assets python -m turingard.tools.assets build   # regenera todos los .glb
uv run --group assets python -m turingard.tools.assets preview hero   # hoja de previews PNG
uv run python -m turingard.tools.assets viewer hero warg --out visor.html   # visor para artifact
```

## Generador elegido: opción A (Blender headless, `bpy`)

- `bpy` 5.3 se instala desde PyPI en segundos y **funciona con Python 3.13**, así que no hizo falta una herramienta aparte. Va como grupo de dependencias opcional (`assets`): `uv sync` y la CI no lo instalan.
- El exportador glTF de Blender resuelve bien skins, morph targets, varias animaciones (una pista NLA por animación) y normales.
- El export es **byte-idéntico** entre corridas con el mismo YAML y la misma semilla (lo verifica un test).
- Blender renderiza previews headless con Workbench: un agente puede revisar su propio trabajo como imagen sin abrir el visor. Esto fue clave para iterar las poses.
- Para que el resto sea testeable sin Blender, la geometría, el skinning, los morphs y el muestreo de animaciones están en NumPy puro. Blender solo arma la escena y exporta.
- `bpy` no tiene tipos: se importa dinámicamente como `Any` y el resto del módulo pasa pyright estricto.

## Respuestas a las seis preguntas

### 1. ¿Se pueden generar modelos estilizados que se vean bien desde YAML, sin editor 3D?

**Sí, para un low-poly estilizado.** Las piezas son tres primitivas: **lofts** (anillos barridos a lo largo de una cadena de huesos), **elipsoides** y **cajas** (con ahusado y pirámides). Con eso salen el héroe (1804 triángulos) y el huargo (1122). El ruido radial con semilla (`jitter`) le da al pelaje un aspecto desprolijo y orgánico. La opción `mirror` genera el lado derecho a partir del izquierdo.

Límites: caras simples, sin texturas ni detalle fino. Las proporciones requieren algunas iteraciones mirando el resultado (el primer huargo parecía una hiena).

### 2. ¿Esqueleto, skinning y animaciones por código, con calidad aceptable?

**Sí. Era el riesgo principal y quedó acotado.**

- **Skinning automático:** cada anillo de un loft se asigna al hueso que recorre y se mezcla con el vecino cerca de cada articulación. Las primitivas van rígidas a un hueso. Los pesos quedan deterministas y predecibles, sin mapas de calor.
- **Animaciones** como keyframes en YAML: grados Euler sobre los ejes del modelo, relativos al padre, suavizados con Catmull-Rom. Hay poses base reutilizables (`relaxed`, `stand`). Las animaciones de un plan corporal sirven para cualquier modelo que use ese esqueleto.
- **Dificultad real:** escribir a mano poses compuestas (el tajo con espada) es poco intuitivo. Lo resolví con un pequeño solver que busca las rotaciones a partir de direcciones objetivo de brazo, antebrazo y hoja, más las previews. Conviene llevarlo al generador (ver recomendación).
- Las articulaciones son de estilo "muñeco": hombros y rodillas quedan cubiertos por ropa o por esferas. Para low-poly es aceptable.

### 3. ¿Cómo representar las variantes?

**Se valida la propuesta: un solo `.glb` por personaje.**

- **Edad:** dos morph targets, `age_mature` y `age_old`, en todas las mallas. Un valor continuo `a` entre 0 y 1 se traduce en pesos por tramos: hasta 0.5, `age_mature = 2a`; desde 0.5, `age_mature = 2 − 2a` y `age_old = 2a − 1`. Los morphs se definen con operaciones en el YAML: joroba (`bend`), panza (`inflate`), miembros más finos (`radial`), barba larga, nariz y orejas más grandes (`scale`). El **color** (canas, piel) no puede ir en un morph: viaja como tintes por material en los metadatos y lo mezcla el cliente.
- **Heridas, prótesis y accesorios:** nodos con nombre que se muestran u ocultan. Cada variante declara `show`/`hide`. Las de un mismo `group` se excluyen entre sí (brazo amputado o mano de hierro).
- **Metadatos** (variantes, morphs, tintes, animaciones) en JSON dentro de los *extras* del glTF: en la escena para three.js y en el nodo del rig para Godot.
- La misma regla de visibilidad está implementada en el visor y en GDScript (`turingard_model.gd`).
- **Regla nueva:** ningún nodo de malla puede llamarse igual que un hueso. three.js renombra uno de los dos y el visor terminaba ocultando el hueso. El generador ahora lo valida.

### 4. ¿El `.glb` se importa bien en Godot 4?

**Sí.** Validado con **Godot 4.7.1** descargado de los releases de GitHub, en modo headless (`--headless --import` y luego `--headless --script res://check_import.gd`):

| Modelo | Esqueleto | Huesos | Animaciones | Mallas con skin | Blend shapes | Variantes |
|---|---|---|---|---|---|---|
| héroe | 1 | 20 | idle, walk, attack | 15 de 15 | `age_mature`, `age_old` | todas OK |
| huargo | 1 | 26 | idle, walk, attack | 2 de 2 | sin edad | OK |

Detalle: Godot ignora los *extras* de la escena pero importa los de los nodos como metadatos. Por eso el JSON también va en el nodo del rig.

### 5. ¿Cuánto pesa cada modelo?

| Modelo | `.glb` | Comprimido (como lo guarda git) | Geometría | Skin | Morphs | Animación | JSON |
|---|---|---|---|---|---|---|---|
| héroe | 321 KiB | 58 KiB | 97 KiB | 73 KiB | 40 KiB | 26 KiB | 83 KiB |
| huargo | 196 KiB | 50 KiB | 62 KiB | 48 KiB | — | 32 KiB | 53 KiB |

- **Entra sin Git LFS.** Hay un test que exige menos de 512 KiB por modelo.
- Desactivar las normales de los morphs ahorró un 16 % sin diferencia visible en low-poly.
- El sombreado plano duplica vértices; es el costo del look facetado.
- Si el peso crece, hay margen con cuantización o compresión meshopt (`gltfpack`). Tiene dos condiciones: el `bpy` de PyPI no trae las librerías de Draco ni de meshopt, y hay que confirmar el soporte en Godot.

### 6. ¿El visor funciona bien en un celular?

**Funciona; falta confirmarlo en tu teléfono.**

- Probado en Chromium headless con viewport de celular (390×844, densidad 2): carga sin errores, los controles responden y las variantes y la edad se aplican. Va a 12–21 fps, pero ese render es **por software** (sin GPU). Con ~1.800 triángulos, un teléfono real debería ir fluido.
- **Controles táctiles:** un dedo rota, pellizcar hace zoom, dos dedos mueven la cámara.
- Todos los botones tienen al menos 44 px. La densidad de píxeles se limita a 2 y el render se pausa con la pestaña oculta.
- El visor con los dos modelos embebidos pesa 710 KiB.

## Problemas encontrados

1. **Sin permiso de push:** la sesión pudo clonar el repositorio público pero no escribir. La rama y el commit quedaron locales; se entregaron como parche o bundle.
2. **Modo galería y CSP de los artifacts:** los artifacts de Claude bloquean `fetch` a otros hosts, así que la galería vía jsDelivr no funciona *dentro* de un artifact. Está implementada (comando `gallery`, fijada a un hash de commit) y funciona en un navegador normal o en GitHub Pages. Dentro de un artifact hay dos alternativas: el modo revisión con todos los modelos embebidos (lo que se usó) o publicar los `.glb` como archivos propios del artifact.
3. **Caras invertidas:** la cara inferior de las cajas tenía la normal hacia adentro. Lo detectó un test de normales.
4. **Choque de nombres** hueso/nodo en three.js (ver pregunta 3).
5. **Godot no lee los extras de la escena** (ver pregunta 4).
6. **Determinismo entre plataformas sin verificar:** es byte a byte en la misma máquina y versión de Blender. El test de "assets al día" solo corre donde está instalado `bpy` (no en la CI). Si macOS y Linux exportan bytes distintos, conviene comparar estructura en lugar de bytes.
7. **Signos de las rotaciones:** son fáciles de confundir al escribir animaciones. Quedaron documentados en el encabezado de cada archivo de animaciones.

## Recomendación para seguir

1. **Adoptar el flujo** para personajes y criaturas, con el visor como herramienta de revisión desde el celular.
2. **Poses por objetivos:** llevar el solver al generador, para que una pose se escriba como "brazo hacia adelante y abajo, hoja apuntando al frente" en lugar de ángulos. Es lo que más acelera las animaciones nuevas.
3. **Más animaciones** por plan corporal: correr, recibir golpe, caer o morir, esquivar. Velocidad de reproducción según la edad.
4. **Esqueletos `winged` y `serpentine`:** el diseño ya los admite (el esquema los acepta y los lofts sobre cadenas de huesos sirven para cuerpos de serpiente).
5. **Más detalle visual sin texturas:** colores por vértice para estampados y rasgos faciales.
6. **Galería** publicada en GitHub Pages, o como artifact con los `.glb` como archivos propios.
7. Revisar compresión y LOD solo cuando el peso total lo pida.
