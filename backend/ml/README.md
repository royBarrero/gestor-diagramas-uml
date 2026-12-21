# IA local propia: dos modelos entrenados por nosotros

Dos modelos de machine learning **entrenados por nosotros, desde cero**, con datasets propios. No son modelos preentrenados ni APIs externas: se entrenan en segundos en una laptop sin GPU, corren dentro del backend y responden en milisegundos sin internet. Los dos se usan en CU06 (Gestionar Diagrama de Clases), como parte de la IA local de CU14.

| | Modelo 1: tipo de dato | Modelo 2: sugerencia de atributos |
|---|---|---|
| Qué hace | `fechaNacimiento` → `Date` | `Automovil` → `marca`, `modelo`, `placa`, `anio`… |
| Dónde se usa | Al escribir un atributo con "+ atributo" | Botón "Sugerir atributos (IA propia)" del inspector |
| Técnica | Clasificación supervisada (regresión logística) | Recomendador por vecinos más cercanos (k-NN) |
| Carpeta | `ml/tipos_dato/` | `ml/atributos_clase/` |

Las demás funciones de IA del sistema (voz, foto, agente del chat y sugerencias automáticas de CU16) usan la API de OpenAI.

## Modelo 1: predicción del tipo de dato de un atributo

### Qué problema resuelve y dónde se usa

**CU06, Gestionar Diagrama de Clases** (dentro de la IA local de CU14).

Cuando un integrante escribe un atributo directo en la caja de la clase ("+ atributo"), ese atributo se crea **sin tipo**. En la base de datos del proyecto había 37 atributos sin tipo contra 12 con tipo. Al generar el backend (CU11), todo atributo sin tipo termina como `String`, así que, por ejemplo, `fechaNacimiento` quedaba `String` en la entidad JPA.

Ahora, al crear el atributo, el modelo predice su tipo a partir del nombre y la pizarra lo completa sola:

| Atributo | Tipo predicho |
|---|---|
| `fechaRegistro` | `Date` |
| `esActivo` | `boolean` |
| `precioTotal` | `double` |
| `cantidadProductos` | `int` |
| `direccion` | `String` |

Si el modelo no está seguro, el atributo queda sin tipo, como antes. Siempre se puede cambiar en el inspector o deshacer con Ctrl+Z, y el cambio llega a los demás integrantes en tiempo real como cualquier edición.

### Archivos

| Archivo | Qué es |
|---|---|
| `tipos_dato/dataset.csv` | El dataset: `nombre`, `tipo`, `dominio`, `fuente` |
| `tipos_dato/preprocesado.py` | Cómo se transforma el nombre antes de entrar al modelo (lo usan el entrenamiento y la app) |
| `tipos_dato/entrenar.py` | Entrenamiento, comparación de modelos y evaluación |
| `tipos_dato/modelo.joblib` | El modelo entrenado (unos 400 KB) |
| `tipos_dato/metricas.json` | Resultados del último entrenamiento |
| `app/services/predictor_tipos.py` | Carga el modelo y predice |
| `app/routers/ia_local.py` | Endpoint `POST /ia/predecir-tipos` |
| `frontend/src/hooks/usePredecirTipo.js` y `ClaseNode.jsx` | Uso en la pizarra |

### Dataset

**935 filas de 28 dominios:** biblioteca, tienda de ropa, concesionaria, clínica, colegio, universidad, hotel, restaurante, banco, farmacia, gimnasio, inmobiliaria, aerolínea, buses, veterinaria, cine, recursos humanos, eventos, taller mecánico, supermercado, delivery, seguros, agricultura, red social, parqueo, torneo deportivo, logística y una librería real.

**Fuentes** (columna `fuente`):
- `base_de_datos`: los 12 atributos con tipo que había en los diagramas reales del sistema, extraídos en modo solo lectura.
- `armado`: filas escritas por nosotros por dominio, siguiendo las convenciones de abajo.

**Distribución:** String 319, int 171, boolean 156, double 153, Date 136.

**Convenciones de etiquetado:**
- fechas y horas → `Date`;
- dinero, medidas y porcentajes → `double`;
- cantidades, edades, años y contadores → `int`;
- `es…`, `tiene…`, `esta…` y adjetivos de estado (`activo`, `pagado`, `vencido`) → `boolean`;
- textos, códigos, documentos, teléfonos y estados con varios valores → `String`.

`long`, `float`, `char`, `Decimal` y `List` no tienen ejemplos, así que **el modelo no los predice**: esos se eligen a mano.

### Cómo se entrena

Desde `backend/`:

```
venv\Scripts\python -m ml.tipos_dato.entrenar
```

Tarda unos 13 segundos en CPU. El proceso:

1. **Preprocesado:** separa el camelCase y normaliza (`fechaNacimiento` → `fecha nacimiento`).
2. **Features:** TF-IDF de n-gramas de caracteres de 2 a 5 letras. Así el modelo aprende pistas como `fecha`, `es `, `precio`, `cant` o `total`, aunque el nombre completo sea nuevo.
3. **Test separado por dominio** (`GroupShuffleSplit`, 25%): 7 dominios completos quedan fuera del entrenamiento (aerolínea, delivery, eventos, hotel, recursos humanos, supermercado y buses). Mide si el modelo sirve para sistemas que nunca vio, no si memorizó.
4. **Selección del modelo** con validación cruzada por dominio (`GroupKFold`, 5 particiones), solo sobre el entrenamiento:

   | Modelo | accuracy | F1 macro |
   |---|---|---|
   | Naive Bayes multinomial | 0.741 | 0.740 |
   | **Regresión logística** | **0.818** | **0.821** |
   | SVM lineal (calibrada) | 0.815 | 0.820 |

5. **Umbral de confianza:** el más bajo con el que las predicciones aceptadas aciertan al menos el 95%, calculado también con validación cruzada. Dio **0.75**.
6. **Evaluación final**, una sola vez, en el test.
7. **Modelo final:** se reentrena con todos los datos y se guarda.

### Resultados (test: 222 atributos de 7 dominios no vistos)

| | accuracy | F1 macro |
|---|---|---|
| Línea base: todo `String` | 0.329 | 0.099 |
| Línea base: reglas a mano por prefijo (`fecha…` → Date, `es…` → boolean…) | 0.671 | 0.660 |
| **Modelo (regresión logística)** | **0.824** | **0.828** |

**Con el umbral de 0.75**, el modelo responde en el **55%** de los atributos y acierta el **95.1%** de esas respuestas. En el resto no pone tipo.

**Matriz de confusión** (filas = tipo real, columnas = tipo predicho):

| | Date | String | boolean | double | int |
|---|---|---|---|---|---|
| **Date** | 34 | 0 | 0 | 0 | 0 |
| **String** | 0 | 60 | 3 | 5 | 5 |
| **boolean** | 0 | 1 | 31 | 5 | 0 |
| **double** | 0 | 8 | 5 | 25 | 0 |
| **int** | 0 | 4 | 2 | 1 | 33 |

**Lectura de los resultados:**
- `Date` es perfecto.
- La mayor confusión es **double ↔ String**: nombres de dinero sin pista en el nombre, como `salario`, `bono` o `adelanto`.
- La otra confusión fuerte son los `numero…`, que a veces son códigos (`numeroPasaporte` → String) y a veces contadores (`numeroPedido` → int). Es una ambigüedad real del idioma.

La lista completa de errores está en `metricas.json`.

### Limitaciones

- Solo mira el nombre del atributo, no la clase ni el dominio.
- Una parte del dataset la armamos nosotros, así que hereda nuestras convenciones. Para mejorarlo, se agregan filas a `dataset.csv` (por ejemplo, de diagramas reales nuevos) y se vuelve a entrenar.
- El `.joblib` se carga con la misma versión de scikit-learn con que se entrenó, fijada en `requirements.txt` (1.10.0). Si se cambia la versión, hay que volver a entrenar.
- La primera predicción tras arrancar el backend tarda unos 3 segundos (carga de scikit-learn). Las siguientes tardan milisegundos.

## Modelo 2: sugerencia de atributos para una clase

### Qué problema resuelve y dónde se usa

Al crear una clase, el integrante pulsa "Sugerir atributos (IA propia)" en el inspector. El modelo propone hasta 6 atributos típicos con su tipo, que se agregan con un clic o todos juntos. No modifica el diagrama por su cuenta, y lo que se agrega viaja en tiempo real y se puede deshacer como cualquier edición.

Antes esta función usaba un modelo de lenguaje local (qwen3 en Ollama), que tardaba de 20 a 50 segundos. El modelo propio responde en unos 0.2 segundos contando la red.

### Archivos

| Archivo | Qué es |
|---|---|
| `atributos_clase/dataset.json` | El dataset: clases con sus atributos típicos, por dominio |
| `atributos_clase/modelo.py` | El recomendador (`RecomendadorAtributos`) |
| `atributos_clase/entrenar.py` | Selección de parámetros, evaluación y guardado |
| `atributos_clase/modelo.joblib` / `metricas.json` | Modelo entrenado y resultados |
| `app/services/sugerencia_atributos.py` | Carga el modelo, sugiere y limpia los resultados |
| `app/routers/diagramas.py` | Endpoint `POST /diagramas/{id}/sugerir-atributos` |

### Dataset

**155 clases de 28 dominios, con 842 atributos en total** (los mismos dominios que el modelo 1).

**Fuentes** (campo `fuente`):
- `base_de_datos`: 10 clases reales de los diagramas del sistema (`Miembro`, `Bibliotecario`, `producto`, `proveedor`…), extraídas en modo solo lectura. Se descartaron los atributos de prueba (`lols`, `gato`), los que tenían errores de tipeo (`fechadevoluvion`) y los identificadores.
- `armado`: el resto, escrito por nosotros con los atributos típicos de cada clase en su dominio.

Algunas clases se repiten en varios dominios con atributos propios de cada negocio: `Cliente` en banco, tienda o taller. También hay sinónimos, como `Vehiculo` y `Automovil`. **No se incluyen identificadores** (`id`, `idCliente`), porque en el diagrama son la clave o una relación.

### Cómo funciona

1. **Nombre:** el nombre de la clase se compara con los del dataset usando TF-IDF de n-gramas de 4 a 6 letras. Con n-gramas más cortos, nombres sin relación como `Cometa` y `Comentario` se parecían demasiado.
2. **Vecinos:** se toman las k clases más parecidas y cada atributo suma el parecido de las clases que lo tienen.
3. **Respaldo:** cada atributo suma además un poco según cuántas clases del dataset lo tienen (popularidad), para completar los huecos con atributos habituales.
4. **Umbral:** si el nombre no se parece lo suficiente a ninguna clase, no se sugiere nada. El umbral se calcula con 8 nombres de control sin relación con ningún dominio (`Dinosaurio`, `Planeta`, `Volcan`…): queda apenas por encima del parecido máximo que alcanzan.
5. **Limpieza en el backend:** se descartan los atributos que la clase ya tiene, los identificadores y los nombres de otras clases del diagrama, y se pasa todo a camelCase. Si un atributo no tiene tipo en el dataset, lo pone el modelo 1.

### Cómo se entrena

Desde `backend/`:

```
venv\Scripts\python -m ml.atributos_clase.entrenar
```

Tarda unos 15 segundos en CPU. El proceso:

- **Test separado por dominio:** 36 clases de 7 dominios que el modelo no ve (aerolínea, delivery, eventos, hotel, recursos humanos, supermercado y buses).
- **Parámetros:** `k`, el peso del contexto y el peso de popularidad se eligen con validación cruzada por dominio sobre el entrenamiento. Quedaron k=3, contexto 0 y popularidad 2.
- **Cómo se mide cada clase del test:** se piden 6 atributos y se cuentan cuántos están entre sus atributos reales. Es una medida exigente: un sinónimo (`correo` en vez de `email`) cuenta como error.

### Resultados (test: dominios no vistos)

| | Precisión@6 | Recall@6 | Acierta al menos 2 | Responde en |
|---|---|---|---|---|
| Línea base: los 6 atributos más comunes | 0.204 | 0.219 | 31% | 100% |
| Modelo, en todas las clases del test | 0.162 | 0.184 | 28% | 47% |
| **Modelo, en las clases que reconoce (17)** | **0.343** | **0.390** | **59%** | 100% |
| Línea base, en esas mismas 17 clases | 0.186 | 0.203 | 29% | 100% |

Además, **los 8 nombres de control quedan sin sugerencias.**

**Lectura de los resultados:**
- **Cuando reconoce la clase, el modelo duplica la precisión de la línea base.**
- **Contando todas las clases, pierde contra la línea base.** En los dominios del test, la mitad de las clases tienen nombres que no aparecen en el resto del dataset (`Vuelo`, `Huesped`, `Chofer`), y un recomendador por vecinos no inventa atributos para algo que no conoce: prefiere no responder antes que dar atributos genéricos.
- **En la app el modelo final se entrena con los 28 dominios**, así que esas clases sí las conoce. La prueba con dominios no vistos es el peor caso.
- **El contexto del proyecto** (nombre, descripción y otras clases) no mejoró los resultados en validación cruzada, así que quedó con peso 0. Por eso `Cliente` recibe los mismos atributos en un banco y en una tienda.

### Historial del modelo

1. **Primera versión** (n-gramas de 2 a 5, umbral fijo 0.3): precisión@6 de 0.176 en el test, por debajo de la línea base. Además, `Planeta` recibía atributos de `Planilla`.
2. **Mejoras:** se agregaron el respaldo por popularidad y el umbral calculado con nombres de control, y se pasó a n-gramas de 4 a 6. Todos estos cambios se eligieron con validación cruzada sobre el entrenamiento, sin mirar el test.
3. **Consenso (probado y descartado).** En una prueba real, `venta` en la librería recibió `comision`, que solo tiene la `Venta` de la concesionaria, y el agente de CU16 lo marcó como dudoso. Se probó exigir que cada atributo lo tengan al menos 2 vecinos (`soporte_minimo=2`):
   - la precisión@6 en validación cruzada bajó de 0.191 a 0.176;
   - aparecieron sugerencias peores: `libro` → `titulo, nombre, telefono, apellido…`, porque el consenso descarta casi todo y los huecos se llenan con atributos genéricos.

   Se dejó `soporte_minimo=1`. Lo que queda pendiente es que el modelo distinga el dominio del proyecto: con este dataset, el contexto no mejoró las métricas.

### Limitaciones y cómo mejorarlo

- **Solo sugiere para clases parecidas a las del dataset.** La forma de mejorarlo es agregar clases a `dataset.json` (por ejemplo, de diagramas reales nuevos) y volver a entrenar: cada clase nueva amplía lo que reconoce.
- **No reconoce sinónimos entre atributos:** puede sugerir `email` aunque la clase ya tenga `correoElectronico`.
- **Versión de scikit-learn:** igual que el modelo 1, el `.joblib` necesita la versión fijada en `requirements.txt`.
