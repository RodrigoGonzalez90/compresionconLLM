# 1. Introducción (borrador, a pulir)

> Estado: borrador con la estructura y el texto base tomados del plan ampliado. Reescribir con voz propia, actualizar con la revisión bibliográfica del Mes 1 y no afirmar resultados que todavía no existen.

## 1.1 Contexto y problemática
La falta de infraestructura de conectividad en zonas rurales y geográficamente aisladas dificulta el intercambio de información entre personas e instituciones. Las tecnologías de área amplia y baja potencia, entre ellas LoRa, resuelven el alcance a costa de una tasa de datos muy baja: el tiempo que un paquete ocupa el canal crece con su tamaño y con el factor de dispersión elegido (Semtech, 2013; Augustin et al., 2016).

**[Insertar tabla de tiempo de aire (Tabla 1 del plan) con la fuente.]**

Reducir el tamaño del mensaje reduce de forma casi proporcional ese tiempo, pero solo es útil si no altera el contenido y si el costo de comprimir y descomprimir no anula el beneficio. Los compresores de propósito general están diseñados para archivos y rinden mal con mensajes de decenas de bytes. Los modelos de lenguaje, usados como predictores dentro de un codificador aritmético, pueden aproximar el límite que fija la entropía del texto (Shannon, 1951; Delétang et al., 2024).

Quedan abiertas cinco cuestiones: (i) el comportamiento con mensajes muy cortos y coloquiales; (ii) la ventaja frente a líneas base de información previa equivalente; (iii) el costo en dispositivos de borde; (iv) la exigencia de reproducir bit a bit las probabilidades entre emisor y receptor; (v) las condiciones de enlace en que el ahorro de aire supera el costo de cómputo.

## 1.2 Pregunta de investigación y subpreguntas
(Copiar del protocolo: pregunta general y SP1 a SP5.)

## 1.3 Hipótesis
(Tabla de H1 a H6 del protocolo, con los márgenes definitivos.)

## 1.4 Objetivos
(Objetivo general y OE1 a OE6 con sus criterios.)

## 1.5 Alcance y limitaciones
- Alcance: mensajes de texto en español de hasta 237 bytes; compresión sin pérdida; evaluación sobre partición sellada; modelo analítico de LoRa.
- No incluye: cifrado, cifrado de extremo a extremo, difusión a varios receptores, evaluación de red con colisiones, ni usuarios en campo (salvo que se haga la prueba física).
- Limitaciones conocidas (completar con lo que ocurra): ______

## Para completar al terminar
- ☐ Actualizar el aporte con lo que realmente se encontró
- ☐ Citar la revisión bibliográfica (brecha confirmada o ajustada)
