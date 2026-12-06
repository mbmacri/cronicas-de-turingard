# Contenido modular: paquetes y piezas

Documento de diseño de **Crónicas de Turingard** sobre cómo se agrega contenido al juego (criaturas, personajes, objetos, armas, estructuras, biomas) sin tocar su lógica. Complementa `docs/arquitectura-tecnica.md` (secciones 13, 16 y 17), `docs/bestiario.md` y `docs/humanario.md`. Estado: **propuesta** (6 de diciembre de 2026), con las decisiones de la sección 13 pendientes de aprobación, salvo los ids únicos (sección 1.1), ya decididos.

## Resumen

- **Requisito (6 de diciembre de 2026):** cada criatura, humano, objeto o arma tiene que poder encapsularse en **un directorio con un formato fijo** que contenga todo lo necesario. Agregar, por ejemplo, un dragón de tres cabezas debe consistir en escribir su directorio (características, modelo, animaciones, combate, comportamiento, narrativa) y sumarlo al juego. Con eso, el generador lo ubica en el lugar correcto y con la probabilidad adecuada, y la IA lo incluye en la historia cuando corresponde.
- **Propuesta:** cada cosa del juego es una **pieza** (un directorio). Las piezas se agrupan en **paquetes**. El juego base es un paquete más, `core`: no hay contenido con trato especial.
- Cada pieza se divide en **facetas**, un archivo por subsistema que la lee: reglas, aparición en el mundo, combate, comportamiento, narrativa, modelo, textos. Cada subsistema conoce el formato de su faceta y nada más.
- **El recién llegado se declara solo:** la pieza nueva dice en qué biomas vive, qué come, qué arcos narrativos puede sostener y con qué frecuencia aparece. No se edita ninguna pieza existente.
- **Datos primero, código solo si hace falta.** La gran mayoría del contenido se arma con datos y una biblioteca de comportamientos y ataques reutilizables. Lo que no entra en esa biblioteca se programa dentro de la pieza (Python para el cerebro, GDScript para Godot) contra una API de plugins chica y versionada.
- Al iniciar, el cerebro arma un **registro de contenido** validado. Una pieza que no cumple su contrato no se carga y el error dice qué falta.
- Se conservan todas las reglas del proyecto: el motor decide y el LLM narra, todo azar con semilla, textos en `locales/`, licencia por asset y el mismo contrato visual en estilizado y realista.

## 1. Conceptos

| Concepto | Qué es | Ejemplo |
|---|---|---|
| **Pieza** | Un directorio que describe una cosa del juego completa. | `creatures/three_headed_dragon/` |
| **Tipo** | Qué clase de pieza es. Fija el esquema y las facetas obligatorias. | `creature`, `npc_profile`, `item` |
| **Faceta** | Un archivo de la pieza con el aspecto que lee un subsistema. | `spawn.yaml` para el generador del mundo |
| **Paquete** | Un conjunto de piezas con nombre, versión, dependencias y licencia. | `core` (juego base), `dragones_de_oriente` |
| **Registro** | El catálogo validado que arma el cerebro al iniciar, con todas las piezas de los paquetes activos. | `registry.get("core:creature.warg")` |

### 1.1 Identificadores únicos y referencias (decidido el 6 de diciembre de 2026)

**Requisito:** cada elemento del juego tiene un **id único** para que otros elementos puedan referenciarlo. Por ejemplo, para indicar que al matar un `pollo` cae una `pata de pollo`.

- **Formato:** `paquete:tipo.id`, por ejemplo `core:creature.chicken` y `core:item.chicken_leg`. Dentro de un paquete se puede omitir el prefijo del paquete, y dentro de `core` también fuera de él: `creature.warg` equivale a `core:creature.warg`. Así siguen valiendo las claves actuales del bestiario y el humanario.
- **Único en todo el registro:** dos piezas no pueden tener el mismo id completo. El tipo forma parte del id, así que `creature.chicken` e `item.chicken` son ids distintos, aunque conviene evitar esos parecidos.
- **Estable para siempre:** los guardados, el canon y otras piezas referencian el id. Una vez publicado, no se cambia ni se reutiliza. Si hace falta renombrar, la pieza declara el id viejo como alias (`aliases: [creature.old_name]`).
- **Referencias con tipo:** en los esquemas, un campo que apunta a otra pieza declara qué tipo acepta (por ejemplo, `prey` acepta `creature` o `domestic`; `drops` acepta `item`). Al armar el registro se valida que cada referencia exista y sea del tipo correcto. Una referencia rota impide cargar la pieza, con un mensaje que dice cuál falta.
- **Referencias inversas:** el registro arma también el índice al revés (qué criaturas dejan caer `item.chicken_leg`, qué depredadores cazan `creature.red_deer`), para las herramientas, la validación y el director.
- **Detalle pendiente:** cómo funcionan las caídas de objetos (`drops`), su probabilidad, cantidad y condiciones, se define en la próxima sesión sobre las dinámicas del juego. Este documento solo fija que se expresan con referencias por id.

## 2. Principios

1. **El juego base es un paquete.** Todo el contenido de `core` usa el mismo formato y la misma carga que un paquete externo. Si algo de `core` necesita un caso especial, el formato está incompleto y se corrige el formato.
2. **El recién llegado se declara solo.** Las relaciones se declaran desde la pieza nueva: el dragón dice que vive en `biome.mountains`, no se edita el bioma; el huargo dice que caza `creature.red_deer`, no se edita el ciervo. Los parches a piezas ajenas existen (sección 3.3), pero son la excepción.
3. **Cada subsistema lee su faceta.** El generador del mundo no sabe de mallas, el cliente no sabe de narrativa y el director no sabe de cajas de impacto. Agregar un subsistema es agregar un tipo de faceta.
4. **Datos primero.** Una pieza solo con datos es segura, portable y fácil de validar. El código es la salida de emergencia, no el camino normal.
5. **Las reglas del juego valen también para el contenido externo:** azar con semilla, el motor decide y el LLM narra, magia rara, rasgos sobrenaturales en lista cerrada, textos en `locales/`, licencias permitidas.
6. **Paridad headless:** todo lo que una pieza agrega al tiempo real (un ataque, un comportamiento) tiene su equivalente abstracto en el cerebro, para que el combate y el jugador simulado funcionen sin Godot.
7. **Validación automática:** cada tipo trae sus tests de contrato, que se aplican solos a todas sus piezas en la CI y al cargar un paquete.

## 3. Estructura en disco

### 3.1 Árbol general

```
content/
  core/                              juego base
    pack.yaml
    body_plans/   humanoid/ quadruped/ ...
    biomes/       pine_forest/ ...
    creatures/    warg/ dragon/ ...
    npc_profiles/ blacksmith/ ...
    items/        sword/ shield/ ...
    structures/   village/ ruin/ ...
    traits/       fire_breath/ ...      (rasgos sobrenaturales)
    shared/       vocabularios comunes (vestuario, heráldica, texturas)
  dragones_de_oriente/               paquete externo de ejemplo
    pack.yaml
    creatures/three_headed_dragon/
```

Los paquetes de jugadores o de terceros van en una carpeta de usuario (por ejemplo `~/Turingard/packs/`), fuera del repositorio. La configuración del mundo dice qué paquetes están activos.

### 3.2 Manifiesto del paquete

```yaml
# content/dragones_de_oriente/pack.yaml
id: dragones_de_oriente
version: 1.2.0
api: 1                       # versión del formato de piezas que usa
requires:
  - { pack: core, version: ">=0.3" }
license: CC-BY-4.0           # por defecto; cada pieza puede declarar la suya
authors: ["Nombre del autor"]
code: false                  # true si alguna pieza trae código (sección 8)
```

### 3.3 Directorio de una pieza

```
creatures/three_headed_dragon/
  entry.yaml           manifiesto: id, tipo, versión, etiquetas, fuentes y licencia
  creature.yaml        reglas: plan corporal, tamaño, rareza, temperamento, dieta, debilidades, partes aprovechables
  spawn.yaml           dónde y con qué frecuencia aparece
  combat.yaml          estadísticas, partes del cuerpo, ataques y perfil de combate abstracto
  behavior.yaml        comportamiento en tiempo real, armado con la biblioteca de nodos
  narrative.yaml       lo que la IA sabe de la criatura y qué papeles puede tener en la historia
  model/
    stylized.yaml      definición paramétrica para el generador de assets
    realistic.yaml     adaptación del modelo externo (fuente, licencia, mapeo de huesos)
  animations/          clips propios, además de los de su plan corporal (opcional)
  rig_extension.yaml   cadenas de huesos extra sobre el plan corporal (opcional)
  locales/
    es_419.po          nombre, descripción y textos visibles
  code/                solo piezas de nivel 2 (sección 8)
    brain/plugin.py
    client/*.gd
  tests/               tests propios de la pieza (opcional)
  README.md            qué es, decisiones y créditos
```

- Los binarios (`.glb`, texturas) **no** van en la pieza: el generador los produce desde `model/` y van al almacén por contenido de la sección 16 de la arquitectura. La pieza guarda definiciones y fuentes, todo en texto.
- **Parches:** un paquete puede agregar valores a una pieza ajena con un archivo en `patches/<id>.yaml` (por ejemplo, sumar una presa a un depredador de `core`). Solo agrega elementos a listas; nunca borra ni cambia valores. El registro informa todos los parches aplicados.

## 4. Tipos de pieza y sus facetas

O = obligatoria, o = optativa, — = no aplica.

| Tipo | entry | reglas | spawn | combat | behavior | narrative | model | locales | code |
|---|---|---|---|---|---|---|---|---|---|
| `creature` | O | O (`creature.yaml`) | O | O | O | O | O | O | o |
| `npc_profile` | O | O (`profile.yaml`, humanario §4) | O | o | o | O | — (receta de apariencia) | O | o |
| `item` (arma, armadura, herramienta, parte, reliquia) | O | O (`item.yaml`) | o (botín, comercio) | o (armas) | — | O | O | O | o |
| `body_plan` | O | O (esqueleto y animaciones base) | — | o (cajas de impacto por hueso) | o | — | — | o | o |
| `biome` | O | O (parámetros climáticos, superficie) | — | — | — | O | o (vegetación) | O | — |
| `structure` | O | O | O (grilla, espaciado, sal) | — | — | O | O | O | o |
| `trait` (rasgo sobrenatural) | O | O | — | o | o | O | — | O | o |
| `garment`, `hair` y demás vocabulario | O | O | — | — | — | o | O | O | — |

Los tipos son a su vez extensibles por código del juego, no por paquetes: un tipo nuevo implica un subsistema que lo lea.

## 5. Ejemplo: un dragón de tres cabezas

Resumido; los valores son ilustrativos.

```yaml
# entry.yaml
id: creature.three_headed_dragon
kind: creature
version: 1.0.0
tags: [dragon, legendary, fire]
sources: []                 # modelos externos con su licencia (bestiario, sección 1)
```

```yaml
# creature.yaml
body_plan: winged_quadruped
rig_extension: three_necks          # suma dos cuellos y cabezas al plan corporal
size: legendary
rarity: legendary
temperament: territorial
diet: carnivore
prey: [creature.aurochs, domestic.cattle]
supernatural: [trait.fire_breath]   # solo rasgos registrados
weaknesses:
  - { id: weakness.heads_regrow_unless_burned, knowledge: veteran }
  - { id: weakness.central_head_controls, knowledge: veteran }
harvest:
  - { item: part.dragon_heart, uses: [cure.permanent] }
```

```yaml
# spawn.yaml
mode: anchor                        # legendaria: la ubica el director, no el azar normal
anchor:
  biomes: [biome.mountains, biome.snowy_peaks]
  lair: structure.cave_lair
  distance_band: [4, 9]             # en km desde el héroe al empezar el arco
  max_per_world: 1
region_effects:                     # cómo "tiñe el mundo" alrededor de su guarida
  - { effect: livestock_scarcity, radius_km: 6 }
  - { effect: burned_settlements, radius_km: 3, chance: 0.4 }
```

```yaml
# combat.yaml
stats: { health: 900, armor: 0.6, speed: 0.7 }
parts:                              # partes con vida propia
  - { id: head_left,   bone: head_l, health: 150, on_destroyed: disable_move.breath_left }
  - { id: head_center, bone: head_c, health: 200, on_destroyed: stun.10s }
  - { id: head_right,  bone: head_r, health: 150, on_destroyed: disable_move.breath_right }
moves:
  - { id: breath_left,  base: move.cone_breath, source_part: head_left,  damage: 40, element: fire }
  - { id: breath_right, base: move.cone_breath, source_part: head_right, damage: 40, element: fire }
  - { id: bite,         base: move.melee_bite,  source_part: head_center, damage: 60 }
  - { id: tail_sweep,   base: move.sweep,       damage: 35, windup: 0.9 }
abstract:                           # para el combate sin Godot (sección 6.3)
  threat: 9.5
  counters: [weapon.spear, tactic.fire]
```

```yaml
# behavior.yaml
tree:
  selector:
    - { node: guard_lair, radius: 60 }
    - { node: flee_when, health_below: 0.15, to: lair }
    - sequence:
        - { node: pick_target, prefer: [mount, hero] }
        - { node: use_moves, policy: heads_independent }   # cada cabeza elige su ataque
```

```yaml
# narrative.yaml
facts:                              # en inglés, para los prompts; el LLM narra en el idioma del mundo
  - "A dragon with three heads; the central one is the oldest and rules the others."
  - "Cut heads grow back within days unless the stump is burned."
arc_roles: [external_threat, quest_target]   # papeles que puede tener en un hilo conductor
narrative_weight: high
folklore:                           # semillas de rumores: el motor decide cuáles son falsos
  - { topic: dragon.weakness, truth: "Burning the neck stump stops the regrowth." }
  - { topic: dragon.origin,   truth: null }   # sin verdad fija: el LLM la inventa y queda en el canon
companions_reactions: [fear, awe]
```

Si las cabezas que atacan por separado no se pudieran expresar con la política `heads_independent` de la biblioteca, la pieza traería `code/client/three_heads_controller.gd` y su equivalente abstracto en `code/brain/plugin.py` (sección 8).

## 6. Cómo usa cada subsistema las piezas

### 6.1 Carga y registro

1. El cerebro busca los paquetes activos (`core` siempre primero) y lee sus manifiestos.
2. Resuelve dependencias y versiones. Un paquete con `api` incompatible o una dependencia faltante no se carga.
3. Valida cada pieza contra el esquema Pydantic de su tipo y corre sus **tests de contrato**: facetas obligatorias, referencias que existen (biomas, presas, rasgos, partes), claves de texto presentes en `es_419`, licencias permitidas, contrato visual (esqueleto, enganches, variantes).
4. Aplica los parches y arma el **registro**, inmutable durante la partida.
5. Calcula la **huella del contenido** (hash de los paquetes activos y sus versiones), que se guarda con el mundo (sección 9).

Dos piezas con el mismo id son un error, salvo que una declare explícitamente que reemplaza a la otra (`replaces: core:creature.dragon`), para mods que cambian una pieza del juego base.

### 6.2 Generación del mundo: lugar y probabilidad

- **Frecuencias en la configuración, no en la pieza.** La pieza declara su rareza (`common`, `uncommon`, `legendary`), los biomas con un peso relativo, el tamaño de grupo y sus condiciones (actividad, estación, altitud, cercanía a agua o a asentamientos). La densidad global por rareza vive en `config/` (bestiario, sección 8):
  `densidad = densidad_de_rareza(config) × peso_del_bioma(pieza) × modificadores(condiciones, ecosistema)`.
- **Tiradas independientes por especie.** Cada especie tira su presencia con su propia sal, derivada de un hash estable de su id. Agregar una especie nueva no cambia dónde aparecen las demás. Un **tope por zona** en la configuración evita la sobrepoblación.
- **Ecosistema:** las relaciones depredador → presa salen de las declaraciones `prey` de cada pieza. Un depredador nuevo se suma solo a la red.
- **Legendarias:** no aparecen por azar. Declaran `mode: anchor` y sus condiciones, y el director las ubica como anclas narrativas en la franja de distancia (arquitectura, sección 13.4).
- **Estructuras:** cada pieza `structure` trae su grilla, espaciado, separación y sal, igual que los conjuntos de estructuras de Minecraft.
- **Botín y comercio:** los objetos declaran en `spawn.yaml` dónde pueden encontrarse (botín de criaturas, tiendas por oficio, tesoros por rareza).
- **Revisión visual:** el mapa PNG (arquitectura, sección 13.9) admite una capa por pieza que muestra dónde y con qué densidad aparece para una semilla. Sirve para ajustar la probabilidad desde el celular.

### 6.3 Simulación y combate abstracto

- El combate abstracto se calcula de forma genérica a partir de la faceta `combat` (estadísticas, partes, ataques y el bloque `abstract`), con tiradas con semilla.
- Las heridas, el botín y el conocimiento de criaturas usan `creature.yaml` (debilidades con su nivel de conocimiento, partes aprovechables).
- Si la fórmula genérica no alcanza, la pieza puede ajustar la resolución con un hook de Python (sección 8).

### 6.4 Cliente Godot

- **Modelo:** el cliente carga el `.glb` de la pieza según la versión elegida (`stylized` o `realistic`), con el contrato visual de la sección 17 de la arquitectura.
- **Extensiones de esqueleto:** `rig_extension.yaml` suma cadenas de huesos (cuellos, colas, alas extra) colgadas de un hueso del plan corporal. Las animaciones del plan siguen valiendo; las cadenas nuevas se animan con clips propios o de forma procedural (seguir al objetivo, ondular).
- **Comportamiento:** `behavior.yaml` arma un árbol con la **biblioteca de nodos** del cliente (patrullar, cazar en manada, huir, custodiar la guarida, elegir objetivo, usar ataques). Cada nodo acepta parámetros.
- **Ataques:** cada ataque parte de una plantilla de la biblioteca (`move.melee_bite`, `move.cone_breath`, `move.charge`, `move.sweep`) con su animación, cajas de impacto sobre huesos y ventanas de preparación, golpe y recuperación. La pieza ajusta los valores.
- **Partes con vida propia** (cortar una cabeza, romper un ala) son una capacidad genérica del combate, no un caso del dragón.
- El cerebro le envía al cliente las facetas que necesita (modelo, combate, comportamiento) en el mensaje que hace aparecer a la criatura. El cliente no lee el disco del contenido por su cuenta, salvo los scripts de nivel 2.

### 6.5 IA narrativa

- **Índice para el director.** El registro arma un índice compacto de todas las piezas: id, tipo, etiquetas, rareza, biomas, `arc_roles` y `narrative_weight`. El director no recibe el catálogo entero.
- **El motor preselecciona, el LLM elige y narra.** Para un arco nuevo, el motor filtra candidatos por papel (por ejemplo, `external_threat`), por presencia en la región, por el control de variedad de arcos y por la etapa de vida del héroe, y le pasa al LLM una lista corta. El LLM elige entre esos y narra.
- **"Si corresponde":** una pieza sin `arc_roles` solo aparece como ambiente (rumores locales, cazadores que la mencionan), nunca como eje de un arco. `narrative_weight` regula cuánto aparece en rumores y leyendas.
- **Hechos y folclore:** `narrative.yaml` le da al LLM los hechos de la criatura y las semillas de rumores. Las debilidades con nivel `veteran` se reparten como fragmentos ocultos del arco. El motor decide qué rumores son falsos, como siempre.
- **Validación:** el LLM solo puede referirse a piezas del registro, y una criatura solo puede tener los rasgos sobrenaturales que declara su pieza. Si el LLM inventa una criatura o un poder, la salida se rechaza.
- **Nombres:** el LLM recibe el nombre visible en el idioma del mundo, desde los `locales/` de la pieza.

### 6.6 Assets, licencias y créditos

- El generador de assets lee `model/stylized.yaml` y `model/realistic.yaml` desde el registro y produce los `.glb` en el almacén por contenido.
- Las fuentes y licencias se declaran en `entry.yaml` y en `model/realistic.yaml`. `CREDITS.md`, la pantalla de créditos y el perfil comercial (bestiario, sección 1) se generan recorriendo el registro.

## 7. Herramientas

- `turingard content new <tipo> <id> [--from core:creature.dragon]`: crea el directorio de una pieza nueva con todas sus facetas, a partir de una plantilla o copiando otra pieza.
- `turingard content validate <ruta>`: corre el esquema y los tests de contrato de una pieza o de un paquete entero.
- `turingard content preview <id>`: arma una **ficha en un artifact** para revisar desde el celular, con el modelo en el visor, los ataques, el mapa de aparición para una semilla y un rumor de ejemplo generado con el proveedor configurado.
- `turingard content list`: muestra los paquetes activos, sus piezas, los parches aplicados y la huella del contenido.

## 8. Piezas con código (nivel 2)

**Nivel 1 — solo datos:** la gran mayoría. Seguras, se validan por completo y se pueden compartir sin riesgo.

**Nivel 2 — datos más código,** cuando la biblioteca no alcanza:

- **Cerebro (Python):** `code/brain/plugin.py` registra funciones en una **API de plugins** chica y versionada (`turingard.plugin_api`). Lista inicial de puntos de enganche:
  - `resolve_abstract_combat`: ajustar el combate abstracto de la criatura.
  - `modify_spawn`: condiciones de aparición que no entran en `spawn.yaml`.
  - `on_harvest`, `on_defeat`, `on_hero_defeated`: consecuencias especiales.
  - `describe_for_narrative`: hechos dinámicos para el LLM (por ejemplo, cuántas cabezas le quedan al dragón).
  Cada función recibe un generador con semilla y el estado que necesita; no puede usar azar propio, red ni archivos. Las reglas se verifican con tests y revisión: Python no permite aislar el código del todo.
- **Cliente (GDScript):** `code/client/*.gd` con clases que extienden las bases del cliente (`TuringardBehaviorNode`, `TuringardMove`, `TuringardCreatureController`).
- **Paridad headless obligatoria:** un comportamiento o ataque propio de Godot necesita su equivalente abstracto en el plugin de Python. Un test lo verifica.
- **Confianza:** el código de un paquete corre con los mismos permisos que el juego. Los paquetes con `code: true` se activan solo con confirmación explícita del jugador, que ve una advertencia. El contenido de `core` y de los paquetes oficiales se revisa en un PR como el resto del código.
- **Distribución del código del cliente:** mientras el juego se ejecuta desde el código fuente, `client/content/` enlaza a `content/`. Si más adelante se distribuyen binarios, los paquetes se exportarían como paquetes de recursos de Godot. Queda para validar en la PoC.

## 9. Mundos, versiones y paquetes que cambian

- **Cada mundo guarda su contenido:** la lista de paquetes activos, sus versiones y la huella del contenido, junto con la semilla y la versión del generador (arquitectura, sección 8).
- **Agregar un paquete a un mundo en curso:** sus piezas entran **a partir de la próxima era**. El salto de tiempo lo justifica en la historia ("dicen que llegó del este una bestia nunca vista") y evita que lugares ya visitados cambien de repente. Las tablas de aparición dependen de la era.
- **Quitar un paquete:** el mundo no se abre sin él, salvo que el jugador confirme retirarlo. En ese caso, las criaturas de ese paquete dejan de aparecer, los objetos del inventario pasan a ser restos sin efecto y lo que ya está en el canon queda como leyenda.
- **Actualizar un paquete:** si cambia la versión menor, se aplica al cargar. Si cambia la mayor, rige lo mismo que para agregar uno: entra con la próxima era.
- **Formato versionado:** `api` en el manifiesto. Un cambio incompatible en el formato de las piezas sube la versión y trae una herramienta de migración.

## 10. Migración desde `catalog/`

El catálogo actual está ordenado por tipo de archivo (`catalog/creatures/warg.yaml`, `catalog/items/sword.yaml`, `catalog/rigs/`, `catalog/animations/`). La migración:

1. **Antes de seguir con el cargador de catálogo (T13):** implementar el registro directamente con el formato de piezas, para no construir dos cargadores.
2. Pasar a piezas las criaturas, objetos y perfiles de PNJ existentes. Cada versión de un objeto (`sword.yaml`, `sword_hd.yaml`) pasa a ser `model/stylized.yaml` y `model/realistic.yaml` de una sola pieza `items/sword/`.
3. Esqueletos y animaciones pasan a piezas `body_plan`.
4. Los vocabularios comunes (`wardrobe.yaml`, `outfits.yaml`, `heraldry.yaml`, `textures.yaml`, `npc_assets/`) van a `content/core/shared/` mientras se decide si cada prenda y peinado será una pieza propia.
5. El generador de assets lee del registro en lugar de rutas fijas. Se borra `catalog/`.

## 11. PoC propuesta

Validar el diseño de punta a punta **sin tocar el código del juego después de la migración**:

1. Migrar el huargo a una pieza de `core` (nivel 1).
2. Crear un paquete de ejemplo, `examples/`, con una criatura de nivel 2: un **huargo de dos cabezas**. Usa el esqueleto cuadrúpedo existente más una extensión de esqueleto, partes con vida propia, un comportamiento propio en GDScript y su equivalente abstracto en Python. Es más chico que el dragón y prueba lo mismo.
3. **Criterios de aceptación:**
   - se agrega copiando el directorio y activando el paquete, sin cambios en `brain/` ni en `client/`;
   - `content validate` lo aprueba, y falla con un mensaje claro si se borra una faceta obligatoria;
   - aparece en el mapa de aparición en los biomas y con la densidad declarados, y el resto de las especies no cambia de lugar;
   - el combate abstracto lo resuelve en modo headless;
   - con el proveedor simulado, el director lo incluye en un rumor y valida que el LLM no le atribuya rasgos no declarados;
   - el visor lo muestra en un artifact con sus dos cabezas.

## 12. Riesgos

- **Que la biblioteca de comportamientos y ataques quede corta** y todo termine en código de nivel 2. Mitigación: hacer crecer la biblioteca con cada criatura del bestiario, que funciona como prueba de su alcance.
- **Contenido externo que rompe el tono** (criaturas que hablan, magia frecuente). Mitigación: los tests de contrato aplican las reglas del diseño (bestias sin inteligencia, rasgos sobrenaturales en lista cerrada) y el jugador ve qué cambia cada paquete.
- **Código de terceros** con todos los permisos del juego (sección 8).
- **Costo de la migración** del catálogo actual. Mitigación: hacerla antes de que crezca, junto con T13.

## 13. Decisiones pendientes

Ya decidido: ids únicos y referencias por id entre elementos (sección 1.1, 6 de diciembre de 2026).

1. Adoptar el modelo de paquetes y piezas, y migrar `catalog/` a `content/core/`.
2. Los dos niveles (solo datos y con código) y la política de confianza para paquetes con código.
3. Que los paquetes nuevos en un mundo en curso entren con la próxima era.
4. Que un paquete pueda agregar rasgos sobrenaturales solo como piezas `trait`, que el jugador ve listadas al activarlo.
5. La lista inicial de puntos de enganche de la API de plugins (sección 8).
6. Los nombres: carpeta `content/`, y los términos *paquete* y *pieza*.
7. Hacer la PoC de la sección 11 antes o junto con T13.
8. Dinámica de caídas de objetos (`drops`): probabilidad, cantidad y condiciones. Se trabaja en la sesión sobre las dinámicas del juego.
