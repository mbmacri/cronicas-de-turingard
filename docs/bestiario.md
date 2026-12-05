# Bestiario — versión 1

Documento de referencia con el bestiario inicial de **Crónicas de Turingard**. Complementa `docs/dinamica-del-juego.md` (sección 13) y `docs/arquitectura-tecnica.md` (secciones 13.6 y 16). Estado: **propuesta v1** (5 de diciembre de 2026), pendiente de revisión y del barrido de modelos realistas. Política de licencias y criterio de selección actualizados el mismo día.

## Resumen

- **21 criaturas** en la v1: 5 animales reales y 16 fantásticas, más un catálogo aparte de animales domésticos y monturas.
- Equilibrio por rareza: 7 comunes, 10 poco comunes, 4 legendarias. Por temperamento: 5 depredadoras, 10 territoriales, 6 pacíficas.
- Todas son **bestias sin inteligencia**, como fija el diseño. Se descartan goblins, orcos, centauros, mantícoras (con cara humana) y cualquier criatura que hable o tenga sociedad.
- Muchas vienen de los **bestiarios medievales** (yale, bonnacon, basilisco, grifo, lindworm). Su folclore es de dominio público y le da a la IA material de leyendas y supersticiones.
- **Licencias por asset** (decisión del 5 de diciembre de 2026): además de CC0 y CC-BY se aceptan CC-BY-SA, CC-BY-NC y CC-BY-NC-SA. El juego es abierto y no comercial; quien quiera venderlo tendrá que reemplazar los assets NC.
- **Fuente de la forma (decidido el 5 de diciembre de 2026):** durante el desarrollo todas las criaturas usan **modelos estilizados** del generador paramétrico. La versión final es **realista**, a partir de **modelos externos** adaptados al pipeline (ver `docs/arquitectura-tecnica.md`, secciones 2 y 17).
- **Criterio de selección:** una criatura entra al bestiario solo si tiene un **camino viable hacia su versión realista**, en general un modelo externo con licencia aceptada. La lista de esta v1 queda **sujeta al barrido de candidatos** (ver sección 1).
- Se ordenan en **cuatro fases** según el esqueleto que necesitan, empezando por las que funcionan con los rigs que ya existen (humanoide y cuadrúpedo).

## 1. Política de licencias para assets

**Decisión (5 de diciembre de 2026):** el código es MIT y cada asset conserva su propia licencia. El juego se distribuye abierto y sin fines comerciales. Quien quiera venderlo tendrá que resolver las licencias de los modelos y texturas que lo impidan.

| Licencia | ¿Se acepta? | Condiciones |
|---|---|---|
| **CC0** | Sí (preferida) | Ninguna. |
| **CC-BY 3.0 / 4.0**, OGA-BY | Sí | Atribución. |
| **CC-BY-SA** | Sí | Atribución. Toda versión modificada del asset (otro esqueleto, otra textura, variantes) se publica bajo CC-BY-SA. |
| **CC-BY-NC** | Sí | Atribución. Sin uso comercial: impide vender el juego mientras el asset esté incluido. |
| **CC-BY-NC-SA** | Sí | Las dos condiciones anteriores. |
| CC-BY-ND (y NC-ND) | No | Prohíbe modificar, y todo asset se adapta al esqueleto y al sistema de variantes. |
| Licencias de tienda ("Standard", "Royalty Free", "Editorial") | No | Prohíben redistribuir el archivo suelto, y el almacén de assets (git o S3) lo redistribuye. |

**Reglas:**

- **Licencia por asset:** cada asset externo declara su procedencia en su YAML y en `assets/manifest.json`: `source.url`, `source.author`, `source.license`, `source.retrieved` (fecha). Las versiones derivadas heredan la licencia más restrictiva de sus partes.
- **No mezclar SA con NC en un mismo asset.** CC-BY-SA solo admite derivadas bajo CC-BY-SA, y una parte NC no puede quedar bajo esa licencia. Un modelo puede combinar partes CC0 o CC-BY con partes SA, o con partes NC, pero nunca SA y NC juntas. Nuestras texturas CC0 y piezas paramétricas se pueden sumar a cualquiera.
- **Propiedad intelectual de terceros, siempre fuera** aunque diga CC. Una parte importante de lo que se publica como CC en Sketchfab es fan art o modelos extraídos de juegos (Warcraft, El Señor de los Anillos, Elder Scrolls, Monster Hunter, Minecraft…). Quien los sube no tiene derecho a licenciarlos. También se descartan las resubidas de packs comerciales.
- **Perfil comercial:** el generador y el empaquetado aceptan `--license-profile commercial`, que lista o excluye todo asset NC. Así, quien quiera vender el juego sabe exactamente qué reemplazar.
- **Créditos generados:** `assets/CREDITS.md` y la pantalla de créditos del juego se generan desde el manifiesto. Un test valida que toda licencia esté en la lista permitida y que todo asset con atribución figure en los créditos.
- **Usar solo como referencia** (mirar proporciones o siluetas para modelar desde cero) no copia el asset y no requiere licencia; igual se anota la referencia en el YAML.

### Fuentes evaluadas

| Fuente | Licencia | Qué aporta al bestiario | Uso propuesto |
|---|---|---|---|
| **Quaternius** | CC0 | Animales animados (granja: vaca, caballo, llama, cerdo, perro, oveja; salvajes: lobo, perro, gato, águila). Monstruos animados (50 en *Ultimate Monsters*), en estilo caricaturesco. Biblioteca de animaciones humanoides (*Universal Animation Library* 1 y 2). | Marcadores provisorios de fauna y domésticos. Las animaciones humanoides, como referencia o retarget para el troll y el gólem. Los monstruos no encajan con el tono medieval. |
| **KayKit** (Kay Lousberg) | CC0 | Personajes humanoides (aventureros, esqueletos) con más de 90 animaciones compartidas. | Fuera del bestiario (no hay bestias). Útil para NPC y como referencia de animación. |
| **isaiah658 — 50+ Monsters Pack** | CC0 | 56 monstruos estáticos, sin rig ni animación. | Solo inspiración de siluetas. |
| **Poly Haven** | CC0 | Texturas PBR, HDRI y algunos modelos. | Terreno, rocas, corteza, metal, cuero. |
| **ambientCG** | CC0 | Más de 2.000 materiales PBR, HDRI y modelos. | Igual que Poly Haven. |
| **Smithsonian 3D (Open Access)** | CC0 (casi todo) | Miles de escaneos, en su mayoría esqueletos y cráneos de mamíferos. | Referencia anatómica para proporciones (osos, ciervos, bóvidos). Posibles cráneos como utilería ("cráneo de dragón" a partir de un fósil). |
| **Poly Pizza** | Mezcla de CC0 y CC-BY | Miles de modelos low-poly de autores distintos. | Revisar modelo por modelo. |
| **Sketchfab** | CC0, BY, BY-SA, BY-NC, BY-NC-SA (y ND, excluida) | **La fuente más grande:** más de 700.000 modelos descargables, con API de búsqueda y descarga en glTF. Hay criaturas originales con rig y varias animaciones. | **Fuente principal de modelos externos.** Epic la vendió a KitBash en agosto de 2026 y la descarga gratuita y la API siguen funcionando; el plan anterior de quitar las licencias gratuitas no se concretó. Riesgo: mucho fan art mal licenciado (ver reglas). |
| **OpenGameArt** | Mezcla | Comunidad de juegos libres, con varios modelos CC-BY-SA y CC0 animados (por ejemplo, dragones y un wyvern con rig y animaciones). | Filtrar por licencia aceptada. |
| **Blend Swap** | CC0, CC-BY, CC-BY-SA | Archivos de Blender, algunos con rig (por ejemplo, un dragón oriental con rig, CC-BY). | Abre directo en el `bpy` del generador. |
| **Fab** (Epic) | CC-BY y Standard | Contenido gratuito, en parte migrado desde Sketchfab. | Solo lo que esté bajo CC-BY; la licencia Standard queda excluida. |

### Generador propio o modelos externos

La prueba del personaje final llevó al héroe a ~34.000 triángulos con texturas PBR. Con la dirección de arte decidida (estilizado durante el desarrollo, realista al final), cada criatura tiene **dos versiones** con el mismo contrato visual (esqueleto, animaciones, variantes y puntos de enganche; arquitectura, sección 17):

- **Versión estilizada (desarrollo): generador paramétrico.** Es la que se usa para construir y probar el juego. Sigue el flujo de la PoC y el presupuesto de triángulos de la sección 2.
- **Versión realista (final): modelos externos.** No hay una base equivalente a MPFB para cuadrúpedos ni criaturas fantásticas, y una criatura realista hecha con lofts y elipsoides no alcanzaría el nivel del héroe. El generador se usa para adaptar esos modelos al pipeline: mapear huesos al rig estándar, reducir triángulos (LOD), recolorear y agregar variantes (cicatrices, tamaños, el ejemplar legendario).
- **Criterio de selección:** como el destino es realista, **no entra al bestiario una criatura sin un modelo externo realista aceptable** (o un plan concreto para obtenerlo). El barrido de candidatos de los pendientes es el que confirma la lista. La oferta parece escasa para algunas, como el grifo (ver la muestra de abajo); si no hay modelo, se reemplaza la criatura por otra del imaginario medieval o se deja para más adelante.
- **Lo difícil siguen siendo las animaciones.** La mayoría de los modelos gratuitos traen una sola animación o ninguna. Conviene priorizar los que traen varias y, una vez mapeados al rig estándar, reutilizar las animaciones entre criaturas del mismo plan corporal.
- **Peso:** los modelos escaneados o esculpidos pueden superar los 100.000 triángulos. Se reducen con Blender sin pantalla (decimado y horneado de normales) y van al almacén por contenido, no a git.

### Muestra de candidatos en Sketchfab

Búsqueda de modelos descargables y animados (5 de diciembre de 2026), sin el fan art detectado. Es una muestra para medir la oferta, no una selección: cada candidato hay que revisarlo a mano.

| Criatura | Candidatos | Licencias | Observaciones |
|---|---|---|---|
| Troll | 6 o más originales | Casi todos CC-BY, uno BY-NC | Varios con 8 a 22 animaciones; 3.000 a 64.000 caras. |
| Wyvern | 6 o más originales | BY, BY-SA, BY-NC-SA | Uno BY-NC-SA con 11 animaciones; el de Clint Bellanger (BY-SA, 6 animaciones) viene de la comunidad de juegos libres. Un BY con 34 animaciones parece una resubida de un pack comercial: descartado. |
| Araña gigante | 5 o más | BY, BY-SA, BY-NC-SA | Hay una tarántula basada en una especie real (BY-NC-SA); casi todas con 1 a 4 animaciones. |
| Grifo | 2 o 3 | BY, BY-NC | Oferta escasa: los resultados están dominados por personajes de *Family Guy*. Candidato a generador o a un modelo sin animar con rig propio. |
| Oso pardo | 1 o 2 | BY, BY-NC | Uno con 147.000 caras y una animación. El resto es fan art. |

**Lectura:** la apertura a SA y NC suma opciones de calidad (en especial wyverns y arañas), pero buena parte de la oferta ya era CC-BY. El cambio de fondo es volver a contar con Sketchfab, que había descartado por error.

### Texturas

- **Criaturas (versión estilizada):** colores por vértice y sombreado plano, con estampados (rayas, manchas, escamas) generados por código, como recomienda el informe de la PoC. No hace falta UV ni imágenes.
- **Terreno, estructuras y utilería:** materiales CC0 de Poly Haven y ambientCG, reducidos a baja resolución.
- **Versión realista:** las texturas vienen con el modelo externo. Para completarlas o unificarlas se evalúan mapas de detalle CC0 (cuero, piedra, escamas) aplicados con proyección triplanar, para no depender de UV en mallas generadas. Antes hay que verificar qué materiales de pieles y escamas hay realmente disponibles.

## 2. Planes corporales (esqueletos)

| Plan | Estado | Criaturas v1 | Notas |
|---|---|---|---|
| `humanoid` | Existe | troll, gólem | Proporciones bestiales (encorvado, brazos largos). Animaciones propias además de las del héroe (andar apoyado en los nudillos). |
| `quadruped` | Existe | lobo, oso, jabalí, ciervo, uro, huargo, yale, ciervo blanco, bonnacon, unicornio, basilisco | El basilisco usa postura baja y andar reptil: mismo rig, animaciones propias. |
| `winged` | Planificado | murciélago gigante, wyvern | Bípedo con alas en lugar de brazos. |
| `winged_quadruped` | **Nuevo** | grifo, hipogrifo, dragón | Cuadrúpedo más dos cadenas de ala. Reutiliza las animaciones de suelo del cuadrúpedo y suma las de vuelo. |
| `serpentine` | Planificado | lindworm, gran sierpe | Cadena larga de huesos. El lindworm suma dos patas delanteras como extensión. |
| `arachnid` | **Nuevo** | araña gigante | Ocho patas. Sirve después para escorpiones u otros artrópodos. |
| `avian` | Futuro | (fauna menor: cuervos) | Fuera de la v1. |

**Presupuesto de triángulos de la versión estilizada** (para mantenerse bajo el límite de 512 KiB por `.glb`; la versión realista va al almacén por contenido con su propio presupuesto): pequeña 600–1.000, mediana 1.000–2.000, grande 2.000–4.000, legendaria 4.000–8.000. Como referencia, el héroe tiene 1.804 y el huargo 1.122.

## 3. Biomas provisionales

El catálogo de biomas todavía no está definido. Se usan estas claves provisorias, a reemplazar cuando exista:

`temperate_forest` (bosque templado), `pine_forest` (taiga), `old_forest` (bosque antiguo, variante rara), `plains` (llanura), `hills` (colinas), `mountains` (montaña), `snowy_peaks` (cumbres nevadas), `moor` (páramo), `swamp` (pantano), `lake_river` (lagos y ríos), `badlands` (pedregal), `caves` (cuevas, minas y ruinas subterráneas; las aporta el generador de estructuras).

## 4. Las criaturas

### 4.1 Animales reales

| Id | Nombre | Plan | Rareza | Temperamento | Biomas | Dieta / hábitos | Debilidades | Partes aprovechables |
|---|---|---|---|---|---|---|---|---|
| `wolf` | Lobo | quadruped | Común | Depredador (manada) | temperate_forest, pine_forest, hills | Carnívoro; crepuscular | Temen al fuego; la manada se dispersa si cae el líder | Piel, colmillos |
| `brown_bear` | Oso pardo | quadruped | Común | Territorial (hembra con crías) | temperate_forest, mountains | Omnívoro; diurno, hiberna | Lento al girar; sin crías cerca, se lo puede ahuyentar con ruido | Piel, grasa (ungüento para heridas leves) |
| `wild_boar` | Jabalí | quadruped | Común | Territorial | temperate_forest, hills | Omnívoro; crepuscular | Embiste en línea recta: esquivar de costado y golpear el flanco | Carne, colmillos |
| `red_deer` | Ciervo | quadruped | Común | Pacífico | temperate_forest, plains | Herbívoro; diurno, migra con las estaciones | — (presa base del ecosistema) | Astas, cuero, carne |
| `aurochs` | Uro | quadruped | Poco común | Territorial (manada) | plains, moor | Herbívoro; migratorio | Pierde fuerza si se lo separa de la manada | Cuernos (cuernos de beber, trofeo), cuero |

*Fauna menor sin combate* (zorro, liebre, cuervo, peces): decoración y ambiente, fuera de la v1. Los cuervos que siguen a los depredadores pueden servir como pista visual.

### 4.2 Criaturas fantásticas comunes

| Id | Nombre | Plan | Temperamento | Biomas | Dieta / hábitos | Debilidades | Partes aprovechables |
|---|---|---|---|---|---|---|---|
| `warg` | Huargo | quadruped | Depredador (manada) | pine_forest, hills, moor | Carnívoro; nocturno | Vientre blando; fuego; aúlla antes de atacar (un héroe sordo no lo oye) | Piel gruesa, colmillos |
| `yale` | Yale | quadruped | Pacífico | hills, mountains | Herbívoro; diurno, en rebaños | Huye. Defiende con cuernos que gira hacia adelante o hacia atrás | Cuernos (trofeo, comercio) |
| `cave_bat` | Murciélago gigante | winged | Depredador oportunista | caves, swamp | Bebe sangre de ganado; nocturno, en colonias | La luz intensa lo espanta; el ruido fuerte (campanas) lo desorienta | Membranas, colmillos |

### 4.3 Criaturas fantásticas poco comunes

| Id | Nombre | Plan | Temperamento | Biomas | Dieta / hábitos | Debilidades | Partes aprovechables |
|---|---|---|---|---|---|---|---|
| `giant_spider` | Araña gigante | arachnid | Depredador (emboscada) | old_forest, caves | Carnívora; nocturna | El fuego quema la tela; abdomen blando | Glándula de veneno (antídoto), seda (vendas, cuerda) |
| `troll` | Troll | humanoid | Territorial | mountains, caves, puentes | Omnívoro; nocturno | La luz del sol lo aletarga; con fuego sus heridas no cierran; rodillas | Sangre (acelera la curación de heridas graves, con fiebre como precio) |
| `basilisk` | Basilisco | quadruped (postura baja) | Territorial | badlands, ruinas | Carnívoro; diurno | Mirarlo a los ojos paraliza: se lo enfrenta con un escudo pulido; el olor de las comadrejas lo espanta (folclore) | Ojo (ingrediente para curar la ceguera), hiel |
| `griffin` | Grifo | winged_quadruped | Territorial; depredador en época de cría | mountains, snowy_peaks | Carnívoro, **caza caballos**; diurno | Torpe en el suelo; ataca con el sol a la espalda; se calma si uno se aleja del nido | Plumas (flechas de calidad), garras |
| `hippogriff` | Hipogrifo salvaje | winged_quadruped | Pacífico | mountains, plains | Omnívoro; diurno, migratorio | Huye; no se doma | Plumas |
| `wyvern` | Wyvern | winged | Depredador | hills, mountains | Carnívoro (ovejas, ciervos); diurno | Las flechas rompen las alas membranosas y lo bajan a tierra; aguijón en la cola, conviene atacarlo de frente | Aguijón y veneno, membranas |
| `lindworm` | Lindworm | serpentine (+2 patas) | Territorial | swamp, lake_river | Carnívoro (ganado); duerme mucho después de comer | Lento al enroscarse; vientre; el humo lo saca de su madriguera | Piel (cuero muy resistente) |
| `white_stag` | Ciervo blanco | quadruped | Pacífico | old_forest | Herbívoro; aparece al alba | — | Ninguna: cazarlo es sacrilegio para órdenes religiosas (castigo de reputación) |
| `bonnacon` | Bonnacon | quadruped | Pacífico con defensa | plains | Herbívoro; en manada | Inofensivo de frente; por detrás lanza un rocío cáustico (bestiario medieval) | Cuernos |

### 4.4 Criaturas legendarias

Cada legendaria es un **individuo único** con nombre, historia y debilidad propia generados para el canon. Son las candidatas naturales a anclas narrativas.

| Id | Nombre | Plan | Temperamento | Biomas | Rasgos | Debilidades (el motor elige una o dos por individuo) | Partes aprovechables |
|---|---|---|---|---|---|---|---|
| `unicorn` | Unicornio | quadruped | Pacífico | old_forest | Solo se deja ver en bosques antiguos; huye siempre | — | Cuerno (alicornio): neutraliza venenos y es ingrediente de curas permanentes. **Dilema moral:** cazarlo o protegerlo de los furtivos |
| `dragon` | Dragón | winged_quadruped | Territorial | mountains, ruinas | Aliento de fuego; duerme largos períodos después de comer; vacía de ganado la región que lo rodea | Escama faltante; ojos; vientre; dormido tras comer | Sangre o corazón (cura permanente, por ejemplo devolver un miembro), escamas (armadura con historia) |
| `great_wyrm` | Gran sierpe | serpentine | Territorial | lake_river, swamp (lagos profundos) | Vive bajo el agua; arrastra presas desde la orilla | Fuera del agua profunda pierde ventaja; atraerla a aguas bajas | Piel, dientes |
| `stone_golem` | Gólem antiguo | humanoid | Guardián (territorial) | ruinas | Constructo sin mente que custodia ruinas de los Cuatro Sabios | Una palabra grabada en su frente: borrar una letra lo detiene (folclore del gólem) | Tablilla con la palabra (reliquia) |

**Opcional:** el gólem no es una bestia en sentido estricto. Se propone porque conecta con el lore (los Cuatro Sabios "dieron voz a las piedras") y porque cada ruina con un guardián es un buen gancho. Si no encaja, se quita.

### 4.5 Ejemplares legendarios de especies comunes

Mecánica barata en assets: un individuo excepcional de una especie común, con el mismo modelo escalado, otro tinte y cicatrices. Por ejemplo, un huargo blanco patriarca de manada o un oso viejo con una lanza rota clavada en el lomo. Sostienen arcos locales sin modelar criaturas nuevas. La probabilidad la fija la configuración.

### 4.6 Animales domésticos y monturas (catálogo aparte)

Solo animales reales: caballo, mula, perro, oveja, vaca, cabra, cerdo, gallina. Durante el prototipo pueden usar los animales de granja animados de Quaternius (CC0) como marcadores provisorios, hasta tener versiones propias con el esqueleto cuadrúpedo.

## 5. Rasgos sobrenaturales

La magia activa es rara. Para respetarlo, las criaturas son animales con anatomía fantástica, y solo estos rasgos van más allá de lo natural:

1. Aliento de fuego del dragón.
2. Mirada paralizante del basilisco.
3. Regeneración del troll.
4. Poder curativo del cuerno de unicornio.
5. Animación del gólem por una palabra escrita.

La lista va en el contexto del LLM y se valida en el motor, igual que la rareza de los hechiceros: la IA no puede atribuirle poderes nuevos a una criatura en rumores ni leyendas, salvo como **rumor falso**.

## 6. Ecosistema

Relaciones depredador → presa que usa el motor para poblar zonas y propagar efectos (matar demasiadas presas altera la zona):

- Lobo, huargo → ciervo, jabalí, yale, ovejas.
- Grifo → caballos, ciervos, crías de uro. **Amenaza directa a la montura del héroe.**
- Wyvern → ovejas, ciervos, uros.
- Araña gigante → ciervos, viajeros.
- Murciélago gigante → ganado (aldeas con ganado desangrado como pista).
- Lindworm → ganado en pastos cerca del agua.
- Dragón → manadas de uros y ganado. Su presencia vacía la región: hambre en las aldeas cercanas, que "tiñe el mundo" alrededor del ancla.

## 7. Conocimiento de criaturas

Cada debilidad declara un **nivel de conocimiento**, que conecta con la experiencia del héroe (sección 8 del diseño) y con los fragmentos ocultos (sección 15):

- `common`: lo sabe cualquiera (los lobos temen al fuego). El héroe lo conoce desde el inicio.
- `hunter`: lo saben cazadores, tramperos y comerciantes de partes. Se aprende hablando con ellos o enfrentando a la criatura.
- `veteran`: solo con mucha experiencia o por un fragmento oculto. Las debilidades de las legendarias siempre son de este nivel y se reparten como fragmentos del arco.

## 8. Esquema de una entrada del catálogo

Propuesta para `catalog/bestiary/*.yaml`, validada con Pydantic. Los nombres visibles van en `locales/`; acá solo hay claves. Las frecuencias globales por rareza viven en `config/`, no en el bestiario.

```yaml
id: creature.griffin
body_plan: winged_quadruped
model: catalog/creatures/griffin.yaml   # definición paramétrica del .glb
size: large                             # small | medium | large | legendary
rarity: uncommon                        # common | uncommon | legendary
temperament: territorial
temperament_rules:
  - when: season.breeding
    becomes: predatory
biomes:
  - { biome: biome.mountains, weight: 1.0 }
  - { biome: biome.snowy_peaks, weight: 0.4 }
diet: carnivore
prey: [creature.red_deer, domestic.horse, creature.aurochs]
activity: diurnal                       # diurnal | nocturnal | crepuscular
migratory: false
group_size: { min: 1, max: 2 }
movement: [walk, run, fly]
weaknesses:
  - id: weakness.clumsy_on_ground
    knowledge: hunter
  - id: weakness.nest_guarding
    knowledge: common
harvest:
  - item: part.griffin_feather
    uses: [craft.fletching, cure.grave]
supernatural: []                        # solo valores de la lista de la sección 5
narrative_tags: [nest, mount_threat, mountain_pass]
references:                             # referencias anatómicas, no assets
  - { kind: anatomy, note: "Cuartos traseros de león, ver esqueletos de félidos" }
```

Si una criatura usa un asset externo (por ejemplo, un marcador provisorio), su definición de modelo suma el bloque `source` de la sección 1.

## 9. Plan de producción por fases

| Fase | Requisito técnico | Criaturas | Objetivo |
|---|---|---|---|
| **1** | Rigs existentes (humanoide y cuadrúpedo) + animaciones de correr, recibir golpe y morir | lobo, oso, jabalí, ciervo, uro, huargo (ya existe), yale, ciervo blanco, bonnacon, unicornio, troll | Poblar los primeros biomas y probar el ecosistema y el combate. |
| **2** | Rigs `winged` y `winged_quadruped` + animaciones de vuelo | murciélago gigante, wyvern, grifo, hipogrifo | Validar el vuelo, la amenaza a la montura y el combate contra objetivos aéreos. |
| **3** | Rigs `serpentine` y `arachnid`; postura baja del cuadrúpedo | araña gigante, lindworm, basilisco | Completar los poco comunes. |
| **4** | Presupuesto alto de triángulos; animaciones especiales (aliento, emerger del agua) | dragón, gran sierpe, gólem | Legendarias, como anclas de los primeros hilos conductores. |

Para cada criatura el flujo es el de la PoC: YAML → generador → `.glb` → visor en artifact → iteración desde el celular. Antes de modelar la versión estilizada de una criatura, tiene que estar identificado su candidato realista (criterio de selección, sección 1).

## Pendientes

- **Barrido completo de candidatos externos realistas para las 21 criaturas** (script con la API de Sketchfab que registre licencia, triángulos, animaciones y señales de fan art). Es el filtro que confirma o recorta la lista de la v1.
- PoC de adaptación de un modelo externo: mapeo al rig estándar, LOD, variantes y licencia en el manifiesto.
- Confirmar el gólem y los cinco rasgos sobrenaturales.
- Confirmar el tono de las criaturas más curiosas del bestiario medieval (bonnacon, yale).
- Definir el catálogo de biomas y reemplazar las claves provisorias.
- Diseñar los rigs `winged_quadruped` y `arachnid`.
- Lista de partes aprovechables y su relación con el catálogo de curas (sección 10 del diseño).
- Decidir si hay no-muertos. Con magia rara y criaturas sin inteligencia, la propuesta es que **no**.
- Criaturas marinas (kraken, serpientes de mar) para cuando el mundo incluya costas y océanos.

## Fuentes

- Quaternius: [Ultimate Monsters](https://quaternius.com/packs/ultimatemonsters.html), [LowPoly Animated Animals](https://quaternius.itch.io/lowpoly-animated-animals), [Animated Animals (OGA)](https://opengameart.org/content/animated-animales-low-poly), [Universal Animation Library](https://quaternius.itch.io/universal-animation-library), [Universal Animation Library 2](https://quaternius.com/packs/universalanimationlibrary2.html)
- KayKit: [Skeletons](https://kaylousberg.itch.io/kaykit-skeletons), [Adventurers](https://kaylousberg.itch.io/kaykit-adventurers)
- [isaiah658 — 50+ Monsters Pack 3D](https://opengameart.org/node/167827)
- [Poly Haven — licencia](https://www.polyhaven.com/license), [ambientCG — licencia](https://docs.ambientcg.com/license)
- [Smithsonian 3D — Open Access CC0](https://3d.si.edu/cc0)
- [Poly Pizza](https://poly.pizza/docs/press)
- Sketchfab: [API de descarga](https://sketchfab.com/developers/download-api), [estado en 2026 (compra por KitBash)](https://app.cinevva.com/guides/sketchfab-polyhaven-kenney), [búsqueda por API usada para la muestra](https://api.sketchfab.com/v3/search?type=models&downloadable=true&animated=true&q=wyvern)
- OpenGameArt: [Simple 3D Dragon Model (CC-BY-SA 4.0)](https://opengameart.org/content/simple-3d-dragon-model), [Dragon 3D (CC-BY-SA 4.0)](https://opengameart.org/content/dragon-3d), [Cethiel's Dragon 3D (CC0)](https://opengameart.org/content/cethiels-dragon-3d)
- [Blend Swap — Rigged Eastern Dragon (CC-BY)](https://blendswap.com/blend/15844)
- [Fab — migración desde Sketchfab y licencias admitidas](https://dev.epicgames.com/documentation/fab/migrating-assets-to-fab)
- [OpenGameArt — discusión sobre CC-BY-SA en juegos](https://opengameart.org/forumtopic/pondering-licening)
