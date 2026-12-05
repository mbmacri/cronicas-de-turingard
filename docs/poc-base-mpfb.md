# Prueba: personajes sobre un cuerpo base público (MakeHuman / MPFB)

Fecha: 5 de diciembre de 2026. Rama: `poc/mpfb-base` (sobre `poc/creature-viewer`).

**Conclusión:** funciona. Un cuerpo humano realista y de licencia libre se integra al mismo flujo (YAML → generador → `.glb` → visor → Godot) sin tocar el esqueleto estándar, las animaciones ni el sistema de variantes. El costo es 4,2 veces más triángulos y unas 4 veces más peso en git. Además, sin texturas el resultado es semirrealista (un cuerpo realista con colores planos). Queda pendiente la decisión de dirección de arte (sección 2 de la arquitectura).

## Por qué MakeHuman / MPFB

- **Licencia:** el código de MPFB es GPL, pero los *assets* (malla base, targets, proxies, pelo, ojos, pieles) son **CC0**. Se pueden versionar en un repositorio público MIT sin restricciones.
- **Edad incorporada:** MakeHuman tiene un control de edad (25 a 90 años) más contextura, musculatura y etnia. Lo convertimos directamente en nuestros morphs `age_mature` y `age_old`.
- **Corre dentro del mismo Blender** que ya usa el generador (`bpy` 5.3), en modo headless.
- Descartados: Mixamo (prohíbe redistribuir los modelos sueltos, que es lo que hace un repositorio público). Quaternius (CC0) queda como alternativa: trae bases y atuendos de fantasía, pero en estilo low-poly y con su propio rig.

## Cómo funciona

1. **Receta** en `catalog/bases/human_male.yaml`: controles de MakeHuman, edades (joven 25, maduro ~46, viejo ~83 años) y assets (proxy `male1591`, ojos, cejas y pelo `short02`).
2. **Extracción** (una vez; necesita MPFB): `extract-base human_male` crea el humano a las tres edades con la **misma topología liviana** y guarda posiciones, pesos y esqueleto en `assets/bases/human_male.npz` (150 KiB, versionado). El generador normal no necesita MPFB.
3. **Generación** (`turingard.tools.assets.base_mesh`, NumPy puro):
   - Mapea los 53 huesos del rig `game_engine` de MPFB a nuestros 20. Los dedos van a `hand`; `spine_02` se reparte entre `spine` y `chest`.
   - Toma las articulaciones del esqueleto de MPFB y lleva el cuerpo de su pose A a **nuestra pose T**, para que las animaciones compartidas funcionen sin cambios.
   - Cierra los dedos en puño (`finger_curl`).
   - **Pinta la ropa por regiones** (hueso dominante y posición a lo largo del hueso) y la separa del cuerpo con un desplazamiento según la normal.
   - **Parte la malla en nodos** (antebrazo, mano, pierna) para las amputaciones.
4. El modelo (`catalog/characters/hero_real.yaml`) suma piezas paramétricas como siempre: falda, cinturón, barba, heridas, prótesis y espada. Los morphs de edad de MakeHuman se combinan con nuestras operaciones (joroba, panza, barba larga) y con los tintes (canas).

## Resultados

| | Héroe actual | Héroe realista |
|---|---|---|
| Triángulos | 1.804 | 7.540 |
| `.glb` | 321 KiB | 468 KiB |
| Comprimido (git) | 58 KiB | 229 KiB |
| Morphs de edad | 40 KiB | 99 KiB (MakeHuman envejece todo el cuerpo) |
| Render por software en el visor | ~21 fps | ~15 fps |
| Godot 4.7.1 | OK | OK (esqueleto, 16 mallas con skin, variantes, edad) |

- Mismas animaciones, variantes y visor. Los tests cubren el mapeo de huesos, los pesos, la pose T y la topología compartida entre edades (50 en verde).
- Visualmente, cara y cuerpo se leen claramente humanos. La ropa pintada queda ceñida al cuerpo: la falda y el cinturón paramétricos ayudan, pero no es un atuendo real.

## Limitaciones

- **Sin texturas.** Las pieles de MakeHuman (también CC0, con versiones joven, mediana edad y vieja que traen arrugas) son lo que más realismo agregaría. Pide sumar UV e imágenes al backend y, reducidas a 512 px, sumarían ~100–200 KiB por personaje. Con varios personajes, eso reabre la discusión sobre Git LFS.
- **Ropa:** los atuendos de MakeHuman son modernos. Un atuendo medieval de verdad necesita mallas de ropa propias o de un kit CC0 compatible.
- **Barba:** MakeHuman no trae barbas; usamos la elipsoide paramétrica. Sirve para el viejo, pero en edad madura se ve como una placa.
- Los **bordes entre regiones** (cuello, codos) quedan dentados en la malla liviana. Los resolví con un cuello alto de túnica; en codos y rodillas convendría poner puños o costuras como piezas.
- **Regenerar la base** requiere instalar MPFB y el paquete de assets fuera del repositorio (ver abajo).

## Cómo regenerar la base

1. `uv sync --group assets` (en `brain/`).
2. Instalar MPFB como extensión de usuario: copiar `src/mpfb` de github.com/makehumancommunity/mpfb2 a `<config de Blender>/5.3/extensions/user_default/mpfb`. En Linux es `~/.config/blender/5.3/...`; en macOS, `~/Library/Application Support/Blender/5.3/...`.
3. Descargar el paquete *MakeHuman system assets* (CC0, 267 MB) y descomprimirlo en `<config de Blender>/5.3/extensions/.user/user_default/mpfb/data/`.
4. `uv run --group assets python -m turingard.tools.assets extract-base human_male`, y luego `build`.

## Recomendación

- **Si se busca más realismo:** adoptar MPFB como base de los humanos y priorizar:
  1. Texturas de piel por edad, en baja resolución.
  2. Atuendos medievales como mallas propias que sigan al cuerpo, en lugar de ropa pintada.
  3. Medir el peso total y decidir sobre Git LFS cuando haya texturas.
- **Si se mantiene la dirección estilizada:** quedarse con el generador low-poly actual y usar MPFB solo como referencia de proporciones.
- Las criaturas siguen siendo paramétricas en ambos casos: no hay una base equivalente para cuadrúpedos fantásticos.
