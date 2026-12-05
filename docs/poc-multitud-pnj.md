# PoC: multitud de PNJ (variabilidad visual)

Rama `poc/npc-crowd`. Sigue el encargo de `prompts/poc-multitud-pnj.md` (proyecto) y las secciones 3 a 6 de `docs/humanario.md`. Tarea nueva del backlog: **falta que el PM le asigne el ID**.

## Resumen

Se validó de punta a punta: **perfil del catálogo → receta determinista → composición en el cliente (visor three.js y Godot) con assets compartidos**, en las dos direcciones de arte y con las mismas recetas.

- **Cinco perfiles** (`free_peasant`, `blacksmith`, `monk`, `town_guard`, `count`) en `catalog/npc_profiles/`, validados con Pydantic.
- **Generador de recetas** en `brain/src/turingard/simulation/appearance.py`:
  - determinista con `turingard.core.rng`;
  - aplica las reglas de coherencia de la sección 5.3;
  - genera parientes adultos con rasgos heredados;
  - arma la descripción para el LLM con plantillas en `locales/es_419/appearance.po`.
- **Heráldica procedural** en `simulation/heraldry.py`: partición, esmaltes y metales, una figura y la regla de los colores. Los blasones se dibujan a PNG para la sobreveste del conde y el tabardo del guardia.
- **Biblioteca compartida** en las dos versiones, con los mismos ids: 11 prendas y tocados, 11 peinados (incluidos calvo y tonsura), 5 barbas y 5 accesorios en puntos de enganche.
  - Estilizada: 1,8 MB en git (`assets/npc/stylized/`).
  - Realista: 33 MB en el almacén por contenido.
- **No se exporta ningún `.glb` por PNJ.** El cliente ata cada pieza al esqueleto del cuerpo y aplica a todas las mallas los mismos pesos de forma de mezcla.
- **Visor** (artifact "Multitud de PNJ"):
  - selector de perfil y de versión;
  - "Regenerar";
  - receta en JSON y descripción para el LLM;
  - vistas de PNJ, familia y hoja de 50.
- **Godot**:
  - `TuringardNPC.compose` (en `tools/assets/godot/turingard_npc.gd`);
  - shader con parámetros por instancia (`npc.gdshader`);
  - escena de medición con 30 PNJ (`npc_crowd.gd`).

![Perfiles estilizados](img/npc-perfiles-estilizados.jpg)

![Perfiles realistas](img/npc-perfiles-realistas.jpg)

## Cómo funciona

### Receta

`generate_recipe(data, perfil, semilla_del_mundo, id_del_pnj, contexto)` devuelve una `AppearanceRecipe` (sección 5.6 del humanario). Tamaño de la receta en JSON: unos 1,2 KB (570 bytes comprimida).

- **Rango y riqueza** salen del perfil con su variación.
- **Material de cada prenda:**
  - cada material tiene un rango mínimo (`catalog/wardrobe.yaml`): seda y terciopelo desde rango 7, lana fina desde rango 4 y riqueza 5;
  - entre los permitidos, se elige con preferencia por el que corresponde a la riqueza.
- **Colores:** por niveles (crudo, tintes vegetales, vivos, suntuosos), habilitados por rango o riqueza según `config/appearance.yaml`.
- **Estado de la ropa:**
  - el desgaste depende de la riqueza;
  - los rangos 0 y 1 llevan ropa remendada;
  - la suciedad sale de las marcas del oficio: hollín del herrero, barro del campesino.
- **El distintivo del perfil siempre aparece:** delantal y martillo, hábito y tonsura, tabardo y alabarda, sobreveste heráldica, sombrero de paja.
- **Heráldica:** los guardias de una ciudad comparten la librea de la ciudad y el conde muestra las armas de su casa. Los parientes heredan las armas.
- **Familias:** `generate_relative` hereda rostro, tono de piel y color de pelo con una mutación chica. El resto se tira como para cualquier PNJ.
- **Parámetros:** probabilidades y proporciones en `config/appearance.yaml` y `config/heraldry.yaml`.
- **Descripción para el LLM:** sale de la receta y de las plantillas `.po`, con concordancia de género. Ejemplo: *"Hombre de unos 45 años, con el pelo castaño rizado, de complexión mediana. Viste un delantal de cuero marrón gastado tiznado, una túnica de lana basta parda tiznada y una cofia de lino beige gastada. Lleva un martillo de herrero y una bolsa al cinto. Tiene hollín en la cara."*

### Assets compartidos (`tools/assets/npc_assets.py`)

- **Un cuerpo por versión** con 19 formas de mezcla comunes (`NPC_MORPHS`): `female`, `age_mature`, `age_old`, `weight_plus/minus`, `muscle_plus/minus` y `face_00` a `face_11`.
  - Está partido en regiones (torso, brazos, piernas, cabeza…). El cliente elimina las que tapa la ropa, para que la piel no atraviese y para dibujar menos.
  - La estatura va por escala del esqueleto.
- **Prendas ceñidas, pelo corto estilizado y barbas estilizadas:** capas desplazadas desde las caras del cuerpo. Cada vértice sale de un vértice del cuerpo y hereda sus pesos de esqueleto y sus formas de mezcla.
- **Prendas sueltas:**
  - faldas de túnica, saya, sobreveste, hábito y delantal: tubos medidos sobre las secciones del cuerpo, atados a cadera y muslos;
  - piezas rígidas (sombrero de paja, colas y trenzas estilizadas): toman las formas de mezcla del vértice del cuerpo más cercano.
- **Pelo realista:** los peinados CC0 de MakeHuman, que MPFB reajusta para cada forma de mezcla, así que siguen la forma de la cabeza. La tonsura es el peinado corto con la coronilla recortada.
- **Barba realista:** pintada, sin malla. Una máscara RGB compartida en el espacio UV de la piel (bigote, mentón, mejillas); cada estilo es una combinación de canales.
- **Accesorios:** objetos de `catalog/items/` en puntos de enganche, como en `poc-enganches-equipo`. Se sumaron `chest`, `belt_r` y `pole_r`. El último se calculó desde la animación de reposo para que la alabarda y el cayado queden verticales.

### Materiales por instancia

El color, el desgaste, la suciedad (con altura según el tipo), los remiendos, la proyección del blasón y la barba pintada son parámetros del shader. No se crea ninguna textura por PNJ.

- **three.js:** uniforms en materiales clonados.
- **Godot:** `instance uniform` empaquetados en cuatro `vec4`. Tienen una limitación importante, que se detalla en la pregunta 4.

## Respuestas

### 1. ¿Las prendas generadas desde el cuerpo heredan bien las formas de mezcla? ¿Dónde se rompe?

**Sí, las ceñidas heredan perfecto.** Un test verifica que cada vértice de la capa tiene exactamente los pesos y las formas de mezcla de su vértice del cuerpo. Medí cuánto atraviesa el cuerpo a cada pieza con combinaciones extremas: mujer pesada y anciana, hombre fornido y pesado, muy delgado, rostro +1 en los 12 componentes.

- **Ropa ceñida:** atraviesa menos del 2 % de los vértices, con el percentil 99 en 1 mm o menos. Tanto el estilizado como el realista aguantan.
- **Dónde se rompe:**
  - **Faldas con cuerpos extremos (estilizado):** la panza de `weight_plus` se copia a la falda y la infla como un globo. Además, se marca un quiebre entre la capa ceñida y la falda. En el realista no pasa, porque los targets de MakeHuman son suaves. Arreglo propuesto: transferir a las faldas solo la componente radial promediada por anillo, no la del vértice suelto.
  - **Pelo y cofia con rostros extremos:** hasta un 5 % de vértices queda atravesado, a 4–5 mm. Se nota poco.
  - **Pelo rígido estilizado** (melena, cola, trenza): se mete hasta 12 mm en la espalda de la anciana encorvada.
  - **Bordes de las capas:** cortar caras del cuerpo deja un contorno dentado (cuello, puños, abertura de la capucha). Lo resolví con un suavizado del contorno (`edge_smooth`); queda prolijo en el realista.
  - **Esqueleto único:** las formas de mezcla mueven la malla pero no los huesos. La mujer de MakeHuman es 13 cm más baja: escalé cada forma de mezcla a la altura neutra, porque la estatura la decide la escala del esqueleto, y los hombros quedan a pocos milímetros de su articulación. Con cuerpos muy distintos, el codo se dobla unos milímetros fuera de lugar.
  - **Animación:** las faldas siguen a los muslos solo en parte (`leg_follow`). Al caminar se estiran sin cortarse. Para correr o sentarse harían falta huesos de falda o simulación de tela.

![Cabezas realistas](img/npc-cabezas-realistas.jpg)

### 2. ¿Cuántas formas de rostro hacen falta? ¿El PCA funciona? ¿Cuánto pesan?

- **El PCA funciona.** Sobre 240 combinaciones al azar de los 270 targets de rostro de MakeHuman (128 grupos simétricos), los primeros componentes explican:

  | Componentes | Variación explicada |
  |---|---|
  | 4 | 83,5 % |
  | 8 | 93,4 % |
  | 12 | **96,5 %** |
  | 16 | 97,7 % |

- **Para que no se vean repetidos:** en 50 campesinos, las dos caras más parecidas difieren 6,1 mm (RMS sobre la cabeza) con 12 componentes y 5,7 mm con 8. La mediana entre pares es de unos 19 mm. Con 4 componentes, el par más parecido baja a 2,6 mm, casi gemelos. **8 alcanzan y 12 dan margen**: me quedaría con 12.
- **Peso:** las 12 formas de rostro ocupan 2,0 MB de los 4,3 MB del cuerpo realista (float32 por vértice; solo se mueven 4 427 de 13 652 vértices). También van en cada peinado. En el estilizado son unos pocos KB por componente.

### 3. Peso

| | Estilizado | Realista |
|---|---|---|
| Cuerpo (`body.glb`, con animaciones) | 501 KB | 4,3 MB |
| Prendas y tocados (11) | 0,9 MB | 22 MB |
| Peinados (10 con malla) | 0,4 MB | 7,6 MB |
| Barbas | 0,1 MB | máscara de 16 KB |
| **Total** | **1,8 MB** (0,33 MB con gzip) | **33 MB** (12,7 MB con gzip) |
| Texturas compartidas | ninguna | ~2,9 MB (piel ×6, pelo ×9, lana, cuero, ojos, cejas) |
| Accesorios (5) | 26 KB | 0,8 MB |
| **Receta de un PNJ** | **~1,2 KB** JSON (570 bytes con gzip) | igual |

Lo que más pesa en el realista son las formas de mezcla en float32 en cada malla. Cuantizarlas (`KHR_mesh_quantization`) o comprimirlas con meshopt las bajaría a la mitad o menos. El exportador de Blender no lo hace, así que haría falta un paso posterior.

### 4. Rendimiento

| | Estilizado | Realista |
|---|---|---|
| Triángulos por PNJ (three.js, sin sombras) | ~2 200–2 400 | ~37 000–39 000 |
| Draw calls por PNJ (three.js) | 17–19 | 13–17 |
| 50 PNJ en el visor | 112 000 triángulos, 828 draw calls | 1,86 millones de triángulos, 703 draw calls |
| 30 PNJ en Godot (con pasada de sombras) | 270 000 primitivas, 2 003 draw calls | 2,64 millones de primitivas, 1 697 draw calls |
| Memoria de video, 30 PNJ en Godot | 30 MB | 226 MB |
| Componer 30 PNJ en Godot (incluye cargar los assets) | 94 ms | 547 ms |

Los fps medidos (Godot por software: 4–5 estilizado, 1–2 realista; visor: 2–17) no son representativos sin GPU.

![30 PNJ en Godot](img/npc-godot-30.jpg)

- **Límite de los uniforms por instancia:** Godot reserva un bloque de 16 casilleros por cada malla que los usa, en un búfer común de 4 096 casilleros en el renderizador de compatibilidad. Eso da unas 256 mallas, unos 20 PNJ.
  - `TuringardNPC` detecta ese renderizador y usa una copia del material por malla.
  - En Forward+ o Mobile, el búfer se agranda en la configuración del proyecto.
  - Pelo, cejas y barbas usan materiales estándar compartidos por color, sin uniforms por instancia.
- **Draw calls:** son el cuello de botella en ambas versiones, unas 15 mallas por PNJ.
- **LOD para multitudes:**
  - a media distancia, unir el cuerpo visible y las prendas en una sola malla por PNJ (un draw call y un material con atlas);
  - en el realista, además, mallas reducidas: MakeHuman trae bases más livianas (`proxy741`), sin medir todavía;
  - de lejos, impostores o `MultiMesh` con la receta reducida a color de ropa y silueta.
  - Con eso, 100–200 PNJ visibles parecen razonables en el estilizado. En el realista habría que limitar los PNJ cercanos en pantalla a unas pocas decenas, como ya prevé la sección 6.1 del humanario.

### 5. Legibilidad y variedad

![Hoja estilizada](img/npc-hoja-estilizada.jpg)

![Hoja realista](img/npc-hoja-realista.jpg)

- **El rol se reconoce en las dos versiones** (una fila por perfil): sombrero de paja del campesino, delantal y martillo del herrero, hábito del monje, alabarda y tabardo con las armas de la ciudad del guardia, sobreveste heráldica y colores ricos del conde.
  - Lo más débil es el campesino sin sombrero cuando la cofia lo reemplaza. Lo resolví haciendo del sombrero el distintivo.
- **Duplicados:** comparé una "firma visible" (perfil, sexo, peinado, color de pelo, barba, prendas y colores visibles).
  - En la hoja de 50 no se repite ninguna.
  - Con 500 PNJ hay 81 repeticiones, sobre todo monjes (pocos colores de hábito y la tonsura). Aun así, la cara, el cuerpo y la edad, que son continuos, los distinguen.
  - Solo con pelo y barba, en 50 PNJ se repiten 5.
- **La variedad del realista es más sutil:** los targets de peso y musculatura de MakeHuman mueven el cuerpo pocos centímetros, incluso en el extremo. Las siluetas varían menos que en el estilizado, que exagera a propósito.

### 6. Estilizado: ¿generador propio o kits de Quaternius?

**Generador propio. Decidido el 5 de diciembre de 2026** (sección 6.2 del humanario, que antes planteaba los kits de Quaternius como base del estilizado). Evalué los dos caminos:

- **Quaternius** (*Universal Base Characters* y *Modular Character Outfits – Fantasy*), según sus páginas: CC0, 6 cuerpos fijos y unos 13 000 triángulos por base, 20 peinados y 12 atuendos de fantasía en 62 piezas.
  - Las prendas vienen modeladas para cada cuerpo, sin formas de mezcla documentadas. Habría que reajustarlas para cada combinación de peso, edad y rostro, que es justo lo que este sistema evita.
  - Tampoco hay hábito, saya ni sobreveste de época, y hay que mapear su esqueleto al estándar.
  - La descarga pasa por el flujo de itch.io (385 MB entre los dos), así que no la automaticé. La evaluación es por documentación, no con los modelos en la mano.
- **Generador propio:**
  - el mismo mecanismo que el realista (capas desde el cuerpo, faldas, piezas rígidas, las mismas 19 formas de mezcla);
  - unos 2 300 triángulos por PNJ y 1,8 MB para toda la biblioteca;
  - cualquier prenda de época es un bloque de YAML.
  - Es más tosco. Los 20 peinados de Quaternius podrían sumarse más adelante como piezas rígidas.

## Decisiones tomadas en la PoC

Dos cambian el diseño y quedaron aprobadas el 5 de diciembre de 2026: el generador propio (pregunta 6) y los campos nuevos del perfil.

- **Ubicación:** el generador va en `simulation/appearance.py`, como proponía el encargo; la heráldica, en `simulation/heraldry.py`. El renderizado del blasón (Pillow) va en `tools/assets/heraldry_render.py`, porque es del lado de los assets.
- **El sexo es una forma de mezcla (`female`)**, no un cuerpo aparte. MakeHuman usa la misma topología para los dos, así que una sola biblioteca de prendas y peinados sirve para hombres y mujeres. Lo mismo vale para el estilizado.
- **Esquema del perfil:** se sumaron el campo `heraldry` (`settlement` o `house`) y la posibilidad de que el distintivo sea un peinado (`hair.tonsure`). Aprobado el 5 de diciembre de 2026 y registrado en la sección 4 del humanario.
- **Accesorios de asta:** van en un punto de enganche propio (`pole_r`).
- **Texto para el LLM:** sale de plantillas `.po` con formas de género (`m|f|mp|fp`) y un lector mínimo de `.po` en `core/i18n.py` (sin dependencias nuevas).

## Problemas encontrados

- Las formas de mezcla de MakeHuman cambian la estatura (la mujer mide 13 cm menos). Se normalizan a la altura neutra.
- El exportador de Blender no aplica accesores dispersos a casi ninguna forma de mezcla de rostro, aunque solo mueven la cabeza. Eso explica parte del peso.
- En el renderizador de compatibilidad de Godot, los uniforms por instancia se agotan con unos 20 PNJ (ver pregunta 4).
- Los artifacts no sirven `.glb`: el visor carga los assets como scripts `.js` con base64, a demanda.

## Qué falta

- Faldas que transfieran solo la parte radial de las formas de mezcla, y huesos de falda para correr y sentarse.
- Cuantización o meshopt para el realista, y LOD (malla unida por PNJ, `proxy741`, impostores).
- Regiones y culturas (paletas por región), estaciones, luto y marcas de piel dibujadas: hoy las marcas solo van en la descripción.
- Más perfiles (hay 5 de 115) y textos de los nombres visibles en `locales/`.
- El mensaje del protocolo que hace aparecer un PNJ con su receta (lo define el Agente Protocolo-Godot).

## Cómo reproducir

Desde `brain/`:

```
uv run --group assets python -m turingard.tools.assets build smith_hammer halberd staff cross pouch   # y sus _hd
uv run --group assets python -m turingard.tools.assets build-npc stylized            # assets/npc/stylized/
uv run --group assets python -m turingard.tools.assets extract-base npc_human        # MPFB, ~4 min
uv run --group assets python -m turingard.tools.assets build-npc realistic           # al almacén
uv run --group assets python -m turingard.tools.assets npc-viewer --out visor/       # página del visor
uv run --group assets python -m turingard.tools.assets npc-godot-kit <proyecto-godot>
xvfb-run -a godot --rendering-driver opengl3 --script res://npc_crowd.gd -- stylized out.png 30
```
