# PoC: personaje con aspecto final (texturas, cota de malla) y archivos grandes fuera de git

Fecha: 5 de diciembre de 2026. Rama: `poc/hero-final-look` (sobre `poc/mpfb-base`).

**Conclusión:** se puede producir por código, con assets CC0, un personaje cercano a lo que sería el final del juego, y se ve igual en el visor del celular y en Godot. El héroe tiene:

- cuerpo detallado;
- piel texturizada que envejece;
- gambesón acolchado, cota de malla, cuero y acero.

Pesa 3,5 MB y tiene ~34 mil triángulos. Los archivos grandes ya no van a git: quedan en un almacén por contenido con las mismas claves que usará S3.

![El héroe final renderizado en Godot 4.7.1](img/godot-hero-hd.jpg)

*Renderizado por Godot 4.7.1 (modo de compatibilidad, OpenGL): joven en reposo, maduro caminando, y viejo con parche, mano de hierro, pata de palo y cicatriz.*

![Cara en el visor: joven y viejo](img/visor-hero-hd-caras.jpg)

*Visor three.js: piel joven y piel vieja (arrugas reales de la textura), canas y barba con mechones.*

## Qué se construyó

### Almacén de archivos grandes (preparado para S3)

- En git solo va **`assets/manifest.json`**, que asocia cada nombre lógico a su sha256 y tamaño. Ejemplo: `models/hero_hd.glb`, `bases/human_male_hd.npz` o `textures/chainmail/base_color.png`.
- Los bytes van en un almacén con claves **`sha256/<2 primeros>/<hash>`**. Hoy es una carpeta local ignorada por git (`.asset-store/` o `$TURINGARD_ASSET_STORE`).
- **Para pasar a S3** alcanza con un segundo almacén que suba y baje esas mismas claves; el manifiesto no cambia. Como las claves son hashes, cada versión es inmutable y cacheable para siempre detrás de un CDN, y cada commit fija exactamente qué versión usa.
- Qué va a cada lugar:
  - modelos con `storage: store` y bases con `storage: store` → almacén;
  - el resto sigue en git como hasta ahora: modelos estilizados, la base liviana y los YAML.
- En la PoC, esos archivos se publican junto al artifact del visor. El artifact no sirve `.glb` como archivo, así que el modelo se embebe en la página y las texturas de edad van como JPEG.

### Texturas CC0 (`catalog/textures.yaml` + `fetch-textures`)

| Conjunto | Fuente | Uso |
|---|---|---|
| `chainmail` | ambientCG Chainmail004 (color, transparencia, relieve, rugosidad, metal) | cota de malla |
| `gambeson` | ambientCG Fabric031 + **acolchado procedural** (relieve y sombreado de costuras) | gambesón |
| `wool` | ambientCG Fabric031 | calzas |
| `leather` | ambientCG Leather030 | cinturón, guantes, botas (teñidos por material) |
| `steel` | ambientCG Metal049A | espada, mano de hierro |
| `skin_young`, `skin_mature`, `skin_old` | pieles de MakeHuman | piel que envejece |
| `hair`, `eyebrows` | MakeHuman, en **gris** para teñir por edad | pelo y cejas que encanecen |
| `eyes` | MakeHuman | iris y esclerótica |
| `beard` | **procedural** (mechones con nuestra semilla determinista) | disponible; la barba final se pinta en la piel |

La preparación es determinista:

- redimensiona a 512 px (1024 para piel y pelo);
- pone la transparencia en el alfa del color;
- empaqueta rugosidad y metal en un solo mapa con el formato de glTF;
- remapea la rugosidad de los metales escaneados, que vienen demasiado brillantes.

### Ropa como mallas reales

- Cada prenda (`garments` en el YAML) es una **capa generada a partir de las caras del cuerpo que cubre**: desplazada según la normal, con un **borde cerrado** para que no se vea hueca y **UV cilíndricas en metros**, así la textura repetida queda a escala real. Por ejemplo, un anillo de cota mide ~1 cm.
- Se parte en los mismos nodos que el cuerpo, así que **las amputaciones y prótesis siguen funcionando**: la manga, el guante y la bota se ocultan junto con el miembro.
- Las caras del cuerpo tapadas se eliminan. La cota de malla deja ver el gambesón por los huecos.
- Faldones del gambesón y de la cota, cinturón y **pie de bota** son piezas paramétricas. El pie de bota reemplaza los dedos de MakeHuman, que una capa no logra disimular.

### Edad con texturas

- Morphs de MakeHuman más nuestras operaciones (joroba, panza, barba larga).
- **Piel:** tres texturas que el cliente funde según la edad. En el visor lo hace un shader. En Godot, el script de render elige la etapa más cercana; un `ShaderMaterial` que las funda queda como siguiente paso.
- **Canas:** pelo y cejas en gris teñidos por el factor de color.
- **Barba pintada en la piel** (`skin_paint`), en lugar de una pieza 3D, que no se veía realista. Una zona 3D de la cara (con exclusiones para labios y nariz) se rasteriza en el espacio UV de la piel y se hornea en las tres texturas de edad. Resultado: sombra de barba de joven, barba corta con bigote de maduro, barba canosa de viejo. Como las texturas ya se funden por edad, la barba crece sola.

### Visor y Godot

- **Visor:** carga modelos embebidos o por URL, funde la piel por edad y suma sombras y un entorno para que los metales reflejen.
- **`godot/render_shots.gd`:** renderiza capturas en Godot 4.7.1 sin pantalla (Xvfb y el renderizador de compatibilidad) aplicando edad, variantes y animación.

## Números

| | Héroe estilizado | Héroe realista | **Héroe final** |
|---|---|---|---|
| Triángulos | 1.804 | 7.540 | **34.368** |
| `.glb` | 321 KiB | 468 KiB | **3.528 KiB** |
| Texturas dentro del `.glb` | — | — | 1.784 KiB (22 imágenes) |
| Dónde vive | git | git | almacén (manifiesto en git) |
| Godot 4.7.1 | OK | OK | OK (importa y renderiza) |

El almacén suma 6,7 MB en 33 archivos (base HD, texturas y modelo). En el visor con render por software va a 10 fps. **En el celular del desarrollador va a 28 fps** (medido el 5 de diciembre de 2026): alcanza para revisar el modelo, pero un solo personaje de ~34 mil triángulos ya queda por debajo de 30 fps en un teléfono, así que la versión realista va a necesitar LOD y compresión.

## Límites del motor y de la PoC

- **Piel:** glTF lleva PBR estándar. La **dispersión subsuperficial** que hace creíble la piel se configura en Godot y requiere el renderizador **Forward+ (Vulkan)**, que no está disponible en este entorno. Las capturas usan el modo de compatibilidad (OpenGL), que es más plano. En tu Mac, con Forward+, debería verse mejor.
- **Prótesis y espada** siguen siendo primitivas simples y desentonan con el resto. Habría que modelarlas con más detalle o generarlas con más geometría.
- **Pelo** con tarjetas de transparencia recortada: borde duro en la frente. El pelo final pediría transparencia con suavizado o un sombreado específico en Godot.
- **Peso:** el cuerpo HD (13.600 cuadriláteros) y las dos capas de ropa pesan. Antes de producción convendrían un LOD (versión simplificada para distancia) y compresión (meshopt o KTX2), verificando qué soporta Godot.
- La **marca de agua** de las pieles de MakeHuman cae en una zona del mapa sin caras visibles; igual conviene limpiarla en una pasada de texturas.

## Cómo reproducir

Los objetos del almacén de esta PoC se entregaron aparte (`asset-store-poc.zip`). Para usarlos, descomprimirlo dentro de `.asset-store/` en la raíz del repositorio. También se pueden regenerar desde cero:

```
uv sync --group assets
uv run --group assets python -m turingard.tools.assets extract-base human_male_hd   # MPFB
uv run --group assets python -m turingard.tools.assets fetch-textures                 # ambientCG + MakeHuman
uv run --group assets python -m turingard.tools.assets build hero_hd
uv run --group assets python -m turingard.tools.assets viewer hero hero_real warg --linked hero_hd --embed-linked --out visor/index.html
```

## Recomendación

1. **Adoptar el almacén por contenido ya.** El día que exista el bucket, sumar el almacén S3 (mismo esquema de claves) y servir por CDN.
2. **Si se confirma esta dirección de arte:**
   - fundir la piel por edad en Godot con un `ShaderMaterial` y configurar la piel y el pelo en Forward+;
   - modelar mejor prótesis y armas;
   - LOD y compresión antes de tener muchos personajes.
3. ~~Revisar en tu celular el rendimiento real (fps) del héroe final en el visor.~~ Hecho: 28 fps (5 de diciembre de 2026).
