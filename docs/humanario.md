# Humanario — versión 1

Documento de referencia con los perfiles de personajes no jugadores (PNJ) de **Crónicas de Turingard** y el sistema para que cada uno se vea distinto. Complementa `docs/dinamica-del-juego.md` (secciones 7, 11, 13 y 14), `docs/arquitectura-tecnica.md` (secciones 16 y 17) y `docs/bestiario.md`. Estado: **v1** (5 de diciembre de 2026). Decisiones confirmadas el mismo día: época de referencia, proporciones de hombres y mujeres, niños, generador propio para la versión estilizada (sección 6.2) y los campos `heraldry` y distintivo de peinado del perfil (sección 4).

## Resumen

- **115 perfiles de PNJ en 12 grupos**, que recorren la sociedad medieval europea de punta a punta: desde el rey hasta el mendigo y el leproso. Incluye los oficios que nacen de convivir con criaturas (cazadores de monstruos, comerciantes de partes).
- Cada perfil es una **plantilla de rol**: rango social, dónde aparece, qué puede hacer en el juego, qué sabe y qué lo distingue a la vista. La IA crea cada PNJ concreto a partir de su plantilla, como fija la ficha del PNJ (sección 14 del diseño).
- **Variabilidad visual por capas:** cuerpo, rostro, piel, pelo, ropa, accesorios y heráldica. Las capas se combinan en el cliente a partir de una **receta de apariencia** que decide el motor con la semilla del PNJ. Así no hace falta un modelo por personaje y las combinaciones son prácticamente infinitas.
- **Coherencia antes que azar:** la ropa depende del rango, la riqueza, la región, el oficio, la estación y la historia del personaje. Cada rol conserva una silueta reconocible.
- **El motor decide, el LLM narra:** la apariencia se genera primero y se le pasa al LLM como descripción, para que el PNJ hable de sí mismo de acuerdo con lo que se ve en pantalla.
- La receta es **independiente de la dirección de arte**: durante el desarrollo se dibuja en estilizado y al final en realista, con los mismos datos (contrato visual, secciones 2 y 17 de la arquitectura).

## 1. Principios

1. **Solo los humanos hablan.** Las criaturas son bestias (bestiario). Todo interlocutor del héroe sale de este catálogo.
2. **Perfil no es nivel de PNJ.** El nivel (de fondo, funcional, narrativo) depende de su papel en la historia, no de su rango. El perfil sugiere un nivel por defecto y el director puede subir a cualquier PNJ a narrativo si recibe un fragmento oculto o un papel en el arco. Un mendigo puede saber cómo matar al dragón.
3. **El rol delimita la conversación.** Las acciones permitidas y los temas de conocimiento de cada perfil son el punto de partida de la ficha y de la validación del motor.
4. **La magia es rara.** El maestro hechicero es el único perfil con magia activa, con la cantidad por región que fija la configuración. Curanderas, alquimistas, astrólogos y adivinas no tienen poderes: algunos aciertan y otros son charlatanes.
5. **Época de referencia: siglos XIII y XIV** (plena y baja Edad Media; decidido el 5 de diciembre de 2026), coherente con el gambesón y la cota de malla del héroe. Fija la vestimenta, las armas y los oficios. Es una fantasía inspirada en la historia, no una reconstrucción exacta.
6. **Hombres y mujeres en casi todos los perfiles** (decidido el 5 de diciembre de 2026), con proporciones configurables por perfil. Los valores por defecto siguen lo históricamente plausible (había abadesas, reinas, cerveceras, parteras, viudas de mercaderes a cargo del negocio) sin excluir. Un preset de configuración puede igualarlas.
7. **Niños solo como PNJ de fondo o funcionales** (decidido el 5 de diciembre de 2026): dan vida a aldeas y ciudades, pero ningún sistema puede atacarlos, dañarlos ni involucrarlos en combate. El motor lo valida y un test lo verifica.

## 2. Rango social

Escala de 0 a 10, usada por el motor para la ropa, la actitud hacia el héroe, el trato entre PNJ y el acceso a lugares. Cada PNJ concreto puede variar un punto respecto de su perfil.

| Rango | Quiénes |
|---|---|
| 10 | Monarca |
| 9 | Familia real |
| 8 | Alta nobleza (duques, condes), alto clero (obispos) |
| 7 | Señores de castillo y barones, abades, maestres de órdenes |
| 6 | Caballeros, damas, grandes mercaderes |
| 5 | Oficiales de la corte, jueces, médicos, maestros de gremio |
| 4 | Maestros artesanos, sacerdotes, mercaderes, capitanes |
| 3 | Oficiales artesanos, soldados, posaderos, campesinos libres acomodados |
| 2 | Campesinos, aprendices, sirvientes, juglares |
| 1 | Siervos, jornaleros, pastores |
| 0 | Marginados: mendigos, leprosos, proscritos |

## 3. Los perfiles

Columnas: **Id** (clave del catálogo), **Rango** social, **Dónde** aparece, **Función en el juego** (acciones que puede ofrecer) y **Distintivo** (lo que permite reconocer el rol de un vistazo).

### 3.1 Realeza y alta nobleza

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `monarch` | Rey / reina | 10 | Corte | Otorga títulos, tierras y misiones mayores; juzga; declara guerras | Corona, manto forrado de armiño |
| `royal_heir` | Príncipe / princesa heredera | 9 | Corte, campamento | Misiones de alianza o intriga; puede ser compañero de un arco | Diadema, colores de la casa real |
| `royal_kin` | Infante, hermano del rey | 9 | Corte | Intriga, favores, conspiraciones | Ropa rica sin corona |
| `duke` | Duque / duquesa | 8 | Castillo mayor | Señor de una región: misiones, recompensas, permisos | Corona ducal, sobreveste heráldica |
| `count` | Conde / condesa | 8 | Castillo | Igual que el duque, a menor escala | Diadema sencilla, heráldica |
| `baron` | Barón / baronesa | 7 | Castillo, casa fuerte | Señor local: impuestos, justicia, misiones de defensa | Heráldica, joyas modestas |
| `castellan` | Castellano | 7 | Castillo | Gobierna el castillo en nombre del señor; acceso y guarnición | Llaves, ropa de calidad con armadura ligera |

### 3.2 Caballería y armas

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `knight` | Caballero / dama de armas | 6 | Castillo, torneo, camino | Desafía, entrena, acompaña; misiones de honor | Armadura, sobreveste heráldica, espuelas |
| `order_master` | Maestre de orden militar | 7 | Encomienda, fortaleza | Misiones de la orden; reclutamiento | Hábito con la cruz de la orden sobre la armadura |
| `squire` | Escudero | 3 | Junto a un caballero | **Compañero**; cuida monturas y equipo | Ropa acolchada, colores del señor |
| `page` | Paje | 2 | Corte, castillo | Recados, rumores de la corte | Librea con los colores de la casa |
| `guard_captain` | Capitán de la guardia | 4 | Castillo, ciudad | Contrata, arresta, informa sobre amenazas | Armadura mejor que la tropa, capa |
| `sergeant` | Sargento | 3 | Guarnición | Instrucción, rumores militares | Gambesón, casco abierto, bastón de mando |
| `man_at_arms` | Hombre de armas | 3 | Guarnición, ejército | Combate, escolta | Cota, casco, lanza o espada |
| `archer` | Arquero / ballestero | 3 | Murallas, ejército | Entrena puntería; vende flechas | Arco largo o ballesta, carcaj |
| `town_guard` | Guardia de la ciudad | 3 | Puertas y calles | Controla el acceso, cobra peajes, detiene | Alabarda, tabardo con el escudo de la ciudad |
| `palisade_watch` | Vigía de empalizada | 2 | Aldea fortificada | Alerta de criaturas; rumores de la zona | Cuerno, lanza, ropa de abrigo |
| `mercenary` | Mercenario | 3 | Taberna, campamento | **Compañero** pagado; misiones de escolta | Equipo dispar y gastado, cicatrices |

### 3.3 Corte y gobierno

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `seneschal` | Senescal | 5 | Corte, castillo | Administra el señorío; audiencias con el señor | Bastón de oficio, cadena |
| `chamberlain` | Chambelán | 5 | Corte | Acceso a los aposentos y secretos del señor | Llave grande al cinto |
| `steward` | Mayordomo | 4 | Castillo, casa noble | Provisiones, servidumbre, compras | Llavero, ropa sobria de calidad |
| `sheriff` | Alguacil mayor | 5 | Ciudad, condado | Justicia y orden: recompensas, órdenes de captura | Insignia, espada corta |
| `judge` | Juez / magistrado | 5 | Ciudad, corte | Juicios, multas, sentencias | Toga, birrete |
| `tax_collector` | Recaudador | 4 | Aldeas, caminos | Cobra impuestos; fuente de conflictos | Libro de cuentas, bolsa, escolta |
| `herald` | Heraldo | 4 | Corte, torneo | Anuncios; identifica blasones; noticias de otros reinos | Tabardo con las armas del señor |
| `scribe` | Escribano / notario | 4 | Ciudad, corte | Contratos, cartas, mapas; lee documentos | Plumas, tintero, dedos manchados |
| `counselor` | Consejero | 6 | Corte | Intriga política, información de alto nivel | Ropa rica y oscura, anillo de sello |
| `lady_in_waiting` | Dama de compañía | 6 | Corte | Rumores de la corte, mensajes discretos | Tocado elegante, colores de su señora |
| `jester` | Bufón | 2 | Corte | Dice verdades en broma; rumores | Ropa de colores partidos, cascabeles |

### 3.4 Clero

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `bishop` | Obispo | 8 | Catedral, ciudad | Poder político y religioso; misiones de la Iglesia | Mitra, báculo, anillo |
| `abbot` | Abad / abadesa | 7 | Monasterio | Refugio, saber, archivos; curación de heridas graves | Báculo sencillo, hábito de calidad |
| `prior` | Prior / priora | 5 | Monasterio | Administra el monasterio; acceso a la biblioteca | Hábito, llaves |
| `monk` | Monje | 2 | Monasterio | Hospedaje, cuidados, rescates tras una derrota | Hábito, tonsura |
| `nun` | Monja | 2 | Convento | Hospedaje, cuidados, saber de hierbas | Hábito, toca y velo |
| `village_priest` | Sacerdote de aldea | 4 | Iglesia de aldea | Conoce a todos; rumores, misas, registros | Sotana gastada, cruz de madera |
| `friar` | Fraile mendicante | 2 | Caminos, ciudades | Viaja y sabe noticias lejanas; predica | Hábito con capucha y cordón, pies descalzos o sandalias |
| `hermit` | Ermitaño | 1 | Bosque, montaña | Sabiduría antigua; fragmentos de leyendas | Harapos, barba larga, bastón |
| `copyist` | Copista / bibliotecario | 3 | Monasterio | Libros, crónicas antiguas, mapas viejos | Hábito, lentes, manos con tinta |
| `witch_hunter` | Cazador de brujas | 4 | Caminos, aldeas | Persigue hechiceros; conflicto con la magia | Ropa oscura, sombrero de ala, símbolo de su orden |
| `pilgrim` | Peregrino | 2 | Caminos, santuarios | Noticias de tierras lejanas; acompaña un tramo | Venera, bordón, sombrero de ala ancha |

### 3.5 Saber y curación

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `archmage` | Maestro hechicero | 7 | Torre, bosque antiguo, monasterio remoto | **Único con magia activa.** Curas permanentes, encantamientos, siempre con un precio | Distinto en cada uno; rasgo único y memorable |
| `alchemist` | Alquimista | 4 | Ciudad, torre | Pociones, venenos, antídotos; compra partes de criaturas | Delantal manchado, frascos, lentes |
| `astrologer` | Astrólogo | 5 | Corte | Predicciones (verdaderas o no); consejero del señor | Ropa con estrellas, astrolabio |
| `physician` | Médico | 5 | Ciudad, corte | Cura heridas graves; cobra caro | Ropa larga, bolsa de instrumentos |
| `barber_surgeon` | Barbero cirujano | 3 | Ciudad, ejército | Cura heridas leves y graves, amputa, pone prótesis simples | Delantal, navajas, jofaina |
| `apothecary` | Boticario | 4 | Ciudad | Vende remedios e ingredientes | Mostrador con frascos, morteros |
| `herbalist` | Curandera / herbolaria | 2 | Aldea, bosque | Remedios para heridas leves; saber de plantas; sospechas de brujería | Canasta de hierbas, chal |
| `midwife` | Partera | 2 | Aldea | Conoce los secretos de las familias | Delantal, paños |
| `schoolmaster` | Maestro / erudito | 4 | Ciudad, universidad | Enseña a leer, sabe historia y leyendas | Ropa académica, libros |

### 3.6 Comercio y hospedaje

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `great_merchant` | Gran mercader | 6 | Ciudad, puerto | Contratos, préstamos, escoltas de caravanas | Ropa rica, anillos, sello de su casa |
| `merchant` | Mercader | 4 | Mercado | Compra y vende de todo según la región | Bolsa, balanza |
| `peddler` | Buhonero | 2 | Caminos, aldeas | Baratijas, noticias de las aldeas que recorre | Mochila con mercancías colgando |
| `moneylender` | Prestamista / cambista | 4 | Ciudad | Préstamos con interés, cambio de monedas; deudas como gancho | Ábaco o tablero de cuentas, cofre |
| `innkeeper` | Posadero / posadera | 3 | Posada | Alojamiento, comida, rumores; deriva a otros PNJ | Delantal, jarras |
| `tavern_keeper` | Tabernero / tabernera | 2 | Taberna | Bebida y rumores; contratación de mercenarios | Delantal, barril |
| `parts_dealer` | Comerciante de partes de criaturas | 3 | Ciudad, aldeas fronterizas | Compra y vende pieles, colmillos, venenos, plumas | Pieles y frascos colgados, olor a curtiembre |

### 3.7 Artesanos

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `blacksmith` | Herrero / herrera | 3 | Aldea, ciudad | Herramientas, armas simples, reparaciones, prótesis de hierro | Delantal de cuero tiznado, martillo |
| `armorer` | Armero | 4 | Ciudad, castillo | Armaduras, espadas de calidad | Delantal, piezas de armadura |
| `carpenter` | Carpintero | 3 | Aldea, ciudad | Reparaciones, construcciones, patas de palo | Hacha de carpintero, virutas |
| `master_mason` | Maestro cantero | 4 | Obras, catedral | Conoce pasajes y estructuras; ruinas | Compás, escuadra, polvo de piedra |
| `weaver` | Tejedor / tejedora | 3 | Ciudad, aldea | Telas, ropa | Hilos, ovillos |
| `tailor` | Sastre | 3 | Ciudad | Ropa a medida; disfraces | Tijeras, cinta, alfileres |
| `cobbler` | Zapatero | 3 | Ciudad, aldea | Calzado, arreglos | Horma, delantal |
| `tanner` | Curtidor | 2 | Afueras de la ciudad | Cueros; procesa pieles de criaturas | Brazos manchados, delantal mojado |
| `potter` | Alfarero | 2 | Aldea | Vasijas; rumores locales | Manos con barro |
| `baker` | Panadero / panadera | 3 | Aldea, ciudad | Comida; madruga y ve cosas | Harina en la ropa, gorro |
| `butcher` | Carnicero | 3 | Mercado | Carne; sabe de animales enfermos o muertos | Delantal con sangre, cuchilla |
| `brewer` | Cervecero / cervecera | 3 | Aldea, ciudad | Cerveza; rumores | Delantal, cubas |
| `cooper` | Tonelero | 3 | Ciudad, puerto | Barriles; contrabando | Aros de hierro, mazo |
| `goldsmith` | Orfebre | 4 | Ciudad | Joyas, tasación de tesoros y reliquias | Lupa, joyas |
| `glassblower` | Vidriero | 3 | Ciudad | Frascos, vitrales | Caña de soplar, quemaduras en las manos |
| `chandler` | Cerero | 2 | Ciudad, monasterio | Velas y antorchas | Velas colgadas |
| `guild_master` | Maestro de gremio | 5 | Ciudad | Control del oficio; misiones de comercio; política local | Ropa rica con insignia del gremio |
| `apprentice` | Aprendiz | 2 | Taller | **Compañero** posible; recados | Ropa sencilla del oficio |

### 3.8 Campo y oficios rurales

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `reeve` | Alcalde de aldea | 3 | Aldea | Representa a la aldea; pide ayuda; quests locales | Bastón, ropa de campesino acomodado |
| `free_peasant` | Campesino libre | 2 | Aldea, granja | Rumores, comida, pedidos de ayuda | Túnica, sombrero de paja, herramienta de labranza |
| `serf` | Siervo | 1 | Aldea, señorío | Conoce los abusos del señor | Ropa gastada y remendada, pies desnudos o abarcas |
| `day_laborer` | Jornalero | 1 | Campos, obras | Trabaja donde haya; rumores de muchos lugares | Ropa gastada, herramientas prestadas |
| `shepherd` | Pastor / pastora | 1 | Colinas, pastos | Sabe de lobos y criaturas; caminos de montaña | Cayado, capa de lana, perro |
| `swineherd` | Porquero | 1 | Bosque, aldea | Sabe del bosque cercano | Vara, cerdos |
| `woodcutter` | Leñador | 2 | Bosque | Senderos del bosque; criaturas | Hacha, ropa de abrigo |
| `charcoal_burner` | Carbonero | 1 | Bosque profundo | Vive aislado; ve cosas extrañas de noche | Hollín en la cara y la ropa |
| `miller` | Molinero | 3 | Molino | Rico para su aldea; desconfían de él | Harina, ropa algo mejor |
| `beekeeper` | Apicultor | 2 | Aldea, monasterio | Miel y cera | Velo, colmena de paja |
| `fisher` | Pescador / pescadora | 2 | Río, lago, costa | Sabe de lo que hay bajo el agua | Red, cesta, ropa mojada |
| `ferryman` | Barquero | 2 | Ríos | Transporte; peaje; ve quién cruza | Pértiga, gorro |
| `hunter` | Cazador | 2 | Bosque | Rastreo; conocimiento de criaturas nivel cazador | Arco, pieles, trofeos |
| `forester` | Guardabosque | 3 | Bosque del señor | Persigue furtivos; conoce el bosque | Ropa verde, arco, insignia del señor |
| `miner` | Minero | 2 | Mina | Galerías, derrumbes, lo que vive bajo tierra | Pico, lámpara, polvo |

### 3.9 Caminos y espectáculo

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `minstrel` | Juglar | 2 | Tabernas, plazas, caminos | Canciones con leyendas (pistas); difunde la fama del héroe | Laúd o flauta, ropa colorida y gastada |
| `troubadour` | Trovador | 4 | Cortes | Poesía cortesana; noticias de otras cortes | Ropa elegante, instrumento fino |
| `messenger` | Mensajero | 2 | Caminos | Lleva cartas; noticias frescas | Bolsa de cuero, caballo, insignia |
| `carter` | Arriero / carretero | 2 | Caminos | Transporte; peligros de las rutas | Látigo, carreta o mulas |
| `road_guide` | Guía de caminos peligrosos | 3 | Pasos de montaña, pantanos | Acompaña un tramo; conoce criaturas de la ruta | Bastón, cuerda, amuletos |

### 3.10 Oficios ligados a las criaturas

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `monster_hunter` | Cazador de monstruos | 3 | Tabernas, aldeas amenazadas | Contratos de caza; debilidades de nivel veterano; posible **compañero** o rival | Equipo variado, trofeos de criaturas, cicatrices |
| `trapper` | Trampero | 2 | Bosque, páramo | Trampas; vende pieles y partes | Trampas colgadas, pieles |
| `houndmaster` | Perrero | 2 | Castillo, aldea | Vende y entrena perros | Perros, guantes gruesos, látigo |
| `falconer` | Halconero | 4 | Castillo | Al servicio del señor; caza con aves | Guante de cetrería, halcón |
| `stablemaster` | Caballerizo | 3 | Castillo, posada | Vende y cuida monturas | Botas altas, olor a establo, riendas |

### 3.11 Servicio doméstico

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `servant` | Sirviente / criada | 2 | Castillo, casa rica | Oye conversaciones ajenas: fuente de fragmentos | Ropa sencilla y limpia, cofia |
| `cook` | Cocinero / cocinera | 2 | Castillo, posada | Comida; rumores de la casa | Delantal, cucharón |
| `laundress` | Lavandera | 1 | Río, castillo | Rumores (manchas de sangre, ropa ajena) | Cesta de ropa, mangas arremangadas |
| `stable_hand` | Mozo de cuadra | 1 | Establos | Ve quién llega y quién se va | Paja en la ropa, horquilla |
| `wet_nurse` | Nodriza | 2 | Casa noble | Secretos de la familia y de los herederos | Toca, delantal |

### 3.12 Márgenes y oficios infames

| Id | Perfil | Rango | Dónde | Función en el juego | Distintivo |
|---|---|---|---|---|---|
| `beggar` | Mendigo | 0 | Plazas, puertas de iglesia | Ve todo y nadie lo ve; fragmentos inesperados | Harapos, cuenco, muletas o vendas |
| `leper` | Leproso | 0 | Afueras, leprosería | Aislado; leyendas y lugares olvidados | Capa con capucha, campanilla o tablillas |
| `pickpocket` | Ladrón / carterista | 0 | Ciudad | Roba al héroe; vende información; trabajos sucios | Ropa oscura y gastada, capucha |
| `smuggler` | Contrabandista | 1 | Puerto, caminos secundarios | Mercancías prohibidas, pasos ocultos | Ropa de viaje, bultos |
| `brigand` | Bandolero | 0 | Caminos, bosque | Emboscadas; puede rendirse o negociar | Equipo robado y dispar, máscara o capucha |
| `poacher` | Cazador furtivo | 1 | Bosque del señor | Caza ilegal (incluso unicornios): dilema moral | Arco, ropa de camuflaje, presas ocultas |
| `outlaw` | Proscrito | 0 | Bosque, ruinas | Fuera de la ley por un crimen (real o injusto); arcos personales | Barba descuidada, ropa de otra época de su vida |
| `deserter` | Desertor | 0 | Caminos, bosque | Sabe de batallas y ejércitos | Restos de equipo militar, insignia arrancada |
| `gravedigger` | Sepulturero | 1 | Cementerio | Sabe quién murió y cómo; tumbas | Pala, ropa con tierra |
| `executioner` | Verdugo | 1 | Ciudad | Temido y evitado; sabe de condenados | Capucha (solo en ejecuciones), hacha o soga |
| `ragpicker` | Trapero / ropavejero | 0 | Ciudad | Vende ropa usada (disfraces); encuentra objetos | Bolsa enorme, capas superpuestas |

### 3.13 Compañeros posibles

Pueden viajar con el héroe (sección 7 del diseño) el **escudero**, el **mercenario**, el **aprendiz** y el **cazador de monstruos**, además de cualquier PNJ que la historia convierta en **amigo** (por ejemplo, el heredero en un arco de alianza o un proscrito al que el héroe ayudó). El perfil lo marca con `companion_eligible`.

## 4. Esquema de un perfil en el catálogo

Propuesta para `catalog/npc_profiles/*.yaml`, validada con Pydantic. Los nombres visibles van en `locales/`. Las proporciones y probabilidades globales viven en `config/`.

```yaml
id: npc_profile.blacksmith
group: crafts                    # nobility | arms | court | clergy | learning | trade | crafts | rural | road | creatures | service | margins
social_rank: 3
rank_jitter: 1                   # el PNJ concreto puede variar ±1
locations: [structure.village, structure.town, structure.castle]
default_tier: functional         # background | functional | narrative
gender_weights: { male: 0.8, female: 0.2 }   # valor por defecto; un preset puede cambiarlo
age_range: [16, 65]
wealth: { min: 2, max: 5 }       # escala 0-10; decide materiales, colores y estado de la ropa
actions: [sell.tools, sell.weapons_basic, repair.equipment, craft.prosthesis_iron]
knowledge_topics: [topic.metals, topic.weapons, topic.local_rumors]
companion_eligible: false
outfit_sets: [outfit.craftsman_work, outfit.craftsman_feast]   # trabajo y fiesta
signature: [garment.leather_apron, accessory.smith_hammer]     # distintivo obligatorio (prendas, accesorios o un peinado, como hair.tonsure)
heraldry: null                                                 # settlement | house: de quién son las armas de sus prendas heráldicas
marks: { soot: 0.8, burns_hands: 0.3 }                         # probabilidad de marcas del oficio
narrative_tags: [prosthesis_maker, village_heart]
```

Implementado en la PoC de multitud (`docs/poc-multitud-pnj.md`), con cinco perfiles en `catalog/npc_profiles/`. La PoC conversacional (`docs/poc-conversacional.md`) sumó `beggar` y `baron`; el mendigo usa el conjunto `outfit.beggar` (descalzo) y un distintivo provisorio de capucha y cayado, porque el vestuario todavía no tiene cuenco, muletas ni harapos. Decidido el 6 de diciembre de 2026: el provisorio queda hasta que existan esas piezas (T83). El vocabulario de prendas, materiales, colores, peinados, barbas y accesorios está en `catalog/wardrobe.yaml`, y los conjuntos en `catalog/outfits.yaml`. **Decidido el 5 de diciembre de 2026:** se sumaron el campo `heraldry` y la posibilidad de que el distintivo sea un peinado.

## 5. Variabilidad visual

### 5.1 Capas de la apariencia

Cada PNJ se arma combinando capas. Ninguna combinación se guarda como modelo: el cliente la compone al vuelo.

| Capa | Qué varía | Tipo |
|---|---|---|
| **Cuerpo** | Sexo, edad (continua, igual que el héroe), peso, musculatura, altura, proporciones | Formas de mezcla (morphs) continuas y escala del esqueleto |
| **Rostro** | Forma de cara, mandíbula, pómulos, nariz, ojos, boca, orejas, cejas | ~12 componentes de forma continuos (ver 5.4) |
| **Piel** | Tono, envejecimiento, pecas, lunares, marcas de viruela, quemaduras de sol, suciedad | Mezcla de texturas por edad (ya resuelta en el héroe) + tintes y calcomanías |
| **Heridas** | Cicatrices, ojo perdido, cojera, miembro amputado, prótesis | El mismo sistema de variantes del héroe |
| **Pelo** | Peinado, color, canas, calvicie, tonsura | Catálogo de mallas de pelo × color continuo |
| **Vello facial** | Afeitado, barba de días, barba, bigote, largo | Pintado en la piel, como la barba del héroe |
| **Ropa** | Prenda por **ranura** (ver 5.2), material, color, estado (nuevo, gastado, remendado, sucio), estampado | Mallas de prenda × parámetros de material |
| **Accesorios** | Herramientas del oficio, armas, joyas, insignias, bolsas, tocados | Mallas enganchadas a huesos del esqueleto estándar |
| **Heráldica** | Armas de la casa en sobreveste, escudo, estandarte | Blasón procedural (ver 5.5) proyectado como textura |
| **Postura y gestos** | Erguido, encorvado, cansado, altivo; animación de reposo por oficio | Variantes de animación del plan humanoide |

### 5.2 Ranuras de ropa

| Ranura | Ejemplos |
|---|---|
| Ropa interior | Camisa, camisola, bragas |
| Piernas | Calzas, bragas largas, enaguas |
| Cuerpo | Túnica, saya, cota (vestido), gambesón, jubón |
| Cuerpo exterior | Sobreveste, sobretodo, hábito, tabardo, delantal |
| Abrigo | Capa, manto, capuchón con esclavina |
| Cabeza | Cofia, toca, velo, griñón, capirote, sombrero de paja o de ala, gorro, casco, corona |
| Cintura | Cinturón, cordón, faja; bolsa, cuchillo, llaves |
| Pies | Descalzo, abarcas, zapatos de cuero, botas, escarpes |
| Manos | Guantes de trabajo, guanteletes, guante de cetrería |
| Armadura | Cota de malla, peto, yelmo (solo perfiles de armas y aventureros) |

Cada perfil declara uno o más **conjuntos** (`outfit_sets`): qué ranuras ocupa y qué prendas admite en cada una. Por ejemplo, el conjunto de trabajo del artesano lleva camisa, calzas, túnica corta, delantal de cuero y cofia o nada en la cabeza. Hay conjuntos de trabajo, de fiesta, de viaje y de luto.

### 5.3 Reglas de coherencia

El azar elige dentro de lo que corresponde, nunca fuera:

- **Rango y riqueza** deciden material, color y estado:
  - Seda, terciopelo, armiño, púrpura y escarlata intensos: solo rango 7 o más (como las leyes suntuarias de la época).
  - Lana fina y colores vivos (rojo de rubia, azul índigo): burguesía rica y baja nobleza.
  - Lino y lana cruda con tintes vegetales apagados (pardo, ocre, gris, verde oliva): campesinos y artesanos.
  - Remiendos, desgarros y ropa ajena: rango 0 y 1.
- **Región:** cada región del mundo tiene una paleta y variantes de prendas propias, derivadas de su semilla. Las aldeas vecinas se parecen entre sí y se distinguen de las de otra región.
- **Oficio:** marcas propias (hollín del herrero, harina del panadero, sangre del carnicero, tinta del escribano, tierra del sepulturero).
- **Estación y clima:** capas y capuchas en invierno o en regiones frías; mangas arremangadas y sombrero de paja en verano.
- **Edad:** canas y postura según la edad; ropa más conservadora en los mayores.
- **Historia del personaje:** luto (negro) tras una muerte; armadura en tiempos de guerra; ropa deteriorada si su aldea fue quemada. Los cambios se aplican como estado y se ven en la siguiente visita.
- **Silueta legible:** el distintivo del perfil (corona, mitra, tonsura, delantal de cuero, cayado, campanilla del leproso) siempre aparece. La variación no puede borrar el rol.

### 5.4 Rostros y familias

- **Componentes de forma:** MakeHuman trae cientos de deformaciones de rostro. Un análisis de componentes principales (PCA) sobre ellas las reduce a ~12 formas que cubren la mayor parte de la variación. Cada PNJ es un punto en ese espacio, con valores continuos.
- **Herencia:** los PNJ emparentados combinan los valores de sus padres más una pequeña mutación. Hermanos, padres e hijos se parecen, y las casas nobles tienen rasgos de familia (por ejemplo, "la nariz de los Rosenblat"). Funciona igual en el modo legado: los descendientes del héroe, siglos después, conservan sus rasgos.
- **Rasgo memorable:** a los PNJ narrativos el motor les asigna al menos un rasgo distintivo (pelo rojo, cicatriz en la ceja, ojo de otro color, nariz rota) y se lo pasa al LLM, para que el jugador pueda reconocerlos y describirlos.

### 5.5 Heráldica

- Cada casa noble, orden, ciudad y gremio tiene armas generadas por el motor con reglas heráldicas (esmaltes y metales, regla de los colores, particiones y figuras) y guardadas en el canon.
- Se ven en sobrevestes, escudos, estandartes, libreas de sirvientes y guardias, sellos y tapices. Así el jugador puede deducir a quién sirve alguien sin preguntar, y el heraldo puede identificar blasones (y equivocarse).
- **Implementación:** un generador propio en Python que produce el blasón como datos y una imagen SVG o PNG. Armoria (licencia MIT, generador procedural de heráldica) sirve como referencia o base para portar; hay que evitar sus formas de escudo de la Tierra Media, que el propio autor desaconseja para uso comercial.

### 5.6 La receta de apariencia

El motor genera la receta con una semilla derivada de la semilla del mundo y del id del PNJ. Es determinista: el mismo PNJ se ve siempre igual, y solo cambia por su estado (edad, heridas, rango, luto). La receta viaja al cliente en el mensaje que hace aparecer al PNJ y se guarda en el canon si el PNJ es persistente.

```yaml
appearance:
  seed: 0x9f3a51c2
  body: { sex: female, age: 0.42, weight: 0.6, muscle: 0.7, height: 0.45 }
  face: [0.12, -0.80, 0.33, 0.05, -0.41, 0.90, 0.10, -0.22, 0.61, -0.07, 0.18, -0.55]
  skin: { tone: 0.35, marks: [freckles, scar.cheek_left] }
  hair: { style: hair.braid_long, color: auburn, grey: 0.1 }
  facial_hair: none
  outfit:
    - { slot: underwear, item: garment.chemise, material: linen, color: undyed, wear: 0.4 }
    - { slot: body, item: garment.kirtle, material: wool, color: madder_red, wear: 0.6 }
    - { slot: body_outer, item: garment.leather_apron, wear: 0.8, dirt: soot }
  accessories: [ { item: accessory.smith_hammer, socket: hand_r } ]
  heraldry: null
  posture: posture.sturdy
```

La PoC de multitud implementa la receta en `brain/src/turingard/simulation/appearance.py`. Además de lo anterior, guarda los años (`body.years`), el rango y la riqueza concretos, los remiendos y la cantidad de suciedad de cada prenda, y el blasón con su dueño (`heraldry`, `heraldry_owner`). El vello facial usa los ids `none`, `stubble`, `moustache`, `beard` y `full_beard`. Pesa unos 1,2 KB en JSON.

**Descripción para el LLM:** a partir de la receta, el motor arma una descripción breve en el idioma del mundo ("mujer de unos cuarenta años, pelirroja, con una trenza larga, brazos fuertes y un delantal de cuero tiznado") que entra en la ficha del PNJ. El LLM no inventa rasgos físicos: solo usa los de la descripción.

### 5.7 Cuántas combinaciones

Solo con opciones discretas modestas para un campesino: 2 sexos × 30 peinados × 8 colores de pelo × 5 túnicas × 10 colores × 3 estados × 6 tocados × 8 accesorios ≈ **1,4 millones** de combinaciones. A eso se suman el cuerpo, el rostro y la edad, que son continuos. En la práctica, dos PNJ iguales solo aparecen si se busca (parientes, uniformes).

## 6. Cómo se produce, según la dirección de arte

La receta y los ids de prendas, peinados y accesorios son los mismos en las dos versiones. Cambia cómo se dibujan (contrato visual, sección 17 de la arquitectura). Durante el desarrollo se usa la **versión estilizada**; la **realista** es el destino final, y las PoC cubren las dos desde el principio para conocer los límites del enfoque.

### 6.1 Versión realista (base MakeHuman)

- **Cuerpo:** una base por sexo, con formas de mezcla para edad, peso, musculatura y proporciones, y los ~12 componentes del rostro. La estatura va por escala del esqueleto.
- **Ropa ceñida generada desde el cuerpo:** la técnica de la PoC del héroe (prenda como capa desplazada desde las caras del cuerpo). Como cada vértice de la prenda sale de un vértice del cuerpo, **hereda sus formas de mezcla**: la prenda se adapta sola a cualquier cuerpo y rostro, sin generar un modelo por PNJ. Es el mismo principio con que MakeHuman ajusta su ropa a la malla base.
- **Prendas sueltas** (faldas largas, capas, mangas anchas, capuchas): piezas paramétricas atadas a huesos y al vértice del cuerpo más cercano.
- **Pelo:** los peinados CC0 de MakeHuman más los del repositorio comunitario (CC0 o CC-BY), también ajustados a la base. Color y canas como tinte, igual que en el héroe.
- **Materiales:** pocas texturas de tela, cuero y metal (ambientCG y Poly Haven, CC0) compartidas por todos. El color, el desgaste, la suciedad y el estampado son parámetros por instancia del shader, no texturas nuevas.
- **Rendimiento:** LOD por distancia, modelos simplificados para los PNJ de fondo lejanos y un máximo de PNJ visibles fijado en la configuración.

### 6.2 Versión estilizada

**Decidido el 5 de diciembre de 2026: generador low-poly propio** (PoC de multitud, `docs/poc-multitud-pnj.md`, pregunta 6).

- **Mismo mecanismo que el realista:** un cuerpo con las 19 formas de mezcla comunes (sexo, edad, peso, musculatura y 12 de rostro), prendas generadas desde el cuerpo que heredan sus formas de mezcla, faldas y piezas rígidas. Cada prenda o peinado nuevo es un bloque de YAML en `catalog/npc_assets/stylized.yaml`.
- **Liviano:** unos 2 300 triángulos por PNJ y 1,8 MB para toda la biblioteca.
- **Se descartaron como base los kits de Quaternius** (*Universal Base Characters* y *Modular Character Outfits – Fantasy*):
  - traen 6 cuerpos fijos sin formas de mezcla y prendas modeladas para cada cuerpo, así que no sirven para cuerpos y rostros continuos;
  - sus atuendos son de fantasía genérica, sin hábito, saya ni sobreveste de época;
  - usan su propio esqueleto.
- **Uso opcional de kits CC0** (Quaternius, System G6): solo como piezas sueltas, por ejemplo peinados u objetos, mapeadas al esqueleto estándar y con los mismos ids del vestuario.

### 6.3 Lo que hay que construir propio

- No encontré ropa medieval de calidad entre los assets de MakeHuman: el catálogo de prendas de época (túnicas, sayas, sobrevestes, hábitos, tocas, capirotes) se genera con el generador propio en cualquiera de las dos versiones.
- El generador de heráldica, el PCA de rostros y el armado de la receta en Godot.

## 7. Fuentes y licencias

Rige la política de licencias del bestiario (CC0, CC-BY, CC-BY-SA, CC-BY-NC y CC-BY-NC-SA, cada asset con su licencia; sin propiedad intelectual de terceros).

| Fuente | Licencia | Aporta |
|---|---|---|
| **MakeHuman / MPFB (assets del sistema)** | CC0 | Malla base, deformaciones de cuerpo y rostro, pieles, ojos, cejas, peinados. El código de MPFB es GPL, pero solo se usan los assets. |
| **Repositorio comunitario de MakeHuman** | CC0 o CC-BY, según el asset | Peinados, prendas y deformaciones extra. Revisar asset por asset. |
| **Quaternius** (*Universal Base Characters*, *Modular Character Outfits – Fantasy*, *Universal Animation Library*) | CC0 | Opcional: peinados, objetos o animaciones sueltas. Ya no es la base del estilizado (sección 6.2). |
| **System G6 — Modular RPG Characters** | CC0 | Opcional: piezas sueltas y animaciones de referencia. |
| **ambientCG, Poly Haven** | CC0 | Telas, cuero, metal, madera. |
| **Armoria** | MIT (código) | Referencia para el generador de heráldica. |
| **Láminas de vestuario de dominio público** (Albert Kretschmer, siglo XIX, y manuscritos medievales) | Dominio público | Referencia visual de época para diseñar las prendas. |

## 8. Pendientes

- **Culturas regionales:** definir cuántas culturas hay en el mundo (paletas, prendas, nombres) y cómo se reparten por región. Depende de decidir si Turingard es el mundo o un reino (T10).
- **PoC de multitud: hecha** (`docs/poc-multitud-pnj.md`). Quedan pendientes las faldas con cuerpos extremos, el LOD y la cuantización para multitudes realistas, las regiones y estaciones, y los 110 perfiles restantes.
- **Mensaje del protocolo** para hacer aparecer un PNJ con su receta (lo define el Agente Protocolo-Godot).
- **Locales:** nombres visibles de perfiles, prendas, colores y marcas en `es-419`.

## Fuentes

- MakeHuman: [licencia de los assets](https://static.makehumancommunity.org/about/license.html), [assets CC-BY del repositorio comunitario](https://static.makehumancommunity.org/oldsite/faq/what_do_i_need_to_do_when_i_use_a_ccby_asset.html), [paquetes de assets](https://static.makehumancommunity.org/assets/assetpacks.html), [cómo se ajusta la ropa (MHCLO)](https://static.makehumancommunity.org/mpfb/docs/assets/clothes_hair_bodyparts.html)
- Quaternius: [Modular Character Outfits – Fantasy](https://quaternius.itch.io/modular-character-outfits-fantasy), [Universal Base Characters](https://quaternius.itch.io/universal-base-characters), [Universal Animation Library](https://quaternius.itch.io/universal-animation-library)
- [System G6 — Modular RPG Characters (OpenGameArt)](https://opengameart.org/content/modular-rpg-characters)
- [Armoria — generador de heráldica](https://github.com/Azgaar/Armoria) y su [tutorial](https://github.com/Azgaar/Armoria/wiki/Armoria-Tutorial)
- [Clothes in Medieval England (World History Encyclopedia)](https://www.worldhistory.org/article/1248/clothes-in-medieval-england/), con láminas de Albert Kretschmer de dominio público
