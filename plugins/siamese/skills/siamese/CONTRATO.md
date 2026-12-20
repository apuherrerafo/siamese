# Invocación v2 y entrega v1

## Presupuesto y observación en la ficha v2

Ejemplo ficticio de Foco para una corrección ya reproducida. Guardar el caso fuera del proyecto.

```json
{"ticket":"DEMO-7","scope":"Conservar centavos","review_limit":1,
 "required":{"saldo":["python3","-B","prueba.py"]},
 "proof":{"Conservar centavos":["saldo"]},
 "invocation":{"version":2,"caller":"standalone","attempt":1,"limit":1,"criteria":["Conservar centavos"]}}
```

El límite `review_limit` cuenta convocatorias por ficha, incluidos juez, personas y lanzamientos fallidos. Si se omite vale cero. Es distinto de `invocation.limit`, que cuenta intentos completos. El controlador lleva el acumulado entre fichas y aplica restricciones por proveedor, gasto y tokens. El verificador no llama a modelos ni puede limitar procesos que se inicien fuera del protocolo.

Los comandos siguientes omiten el prefijo `python3 -B /ruta/verify_target.py CASO FICHA`. Reemplazar SHA, CLAVE y PLAZA por los valores originales. Usar `check` para comunicar la previsión antes de cualquier convocatoria. `budget.first_round` indica cuántas lecturas se proponen y `budget.limit` cuántas caben en rondas completas. Si no cabe la primera, `budget_stop` bloquea las reservas. Un límite de cero permite las pruebas deterministas. El modo y el presupuesto quedan ligados a la clave.

```text
pin SHA --mode focused
check CLAVE
advance CLAVE --next "Evaluar saldo"
reserve CLAVE --role perspective --author Ana --model human --question "¿Se conservan centavos negativos?" --next "Recibir lectura"
note CLAVE "Conserva el signo" --author Ana --source manual --slot PLAZA --model human --session lectura-A --inputs "Guía y prueba.py" --exposure blind --category info --evidence "prueba.py, caso 3" --impact "Confirma el arreglo" --next "Decidir"
close CLAVE verified "Prueba y lectura favorables" --next "Archivar"
handoff CLAVE
```

La reserva se realiza bajo bloqueo y devuelve `slot`, `workspace` y `budget`. Para Dúo reservar dos `perspective` y un `judge`. Para Profundo, después de tres respuestas, se permite otra ronda con `--new-evidence "referencia"` en cada reserva y `--round 2` al registrar las notas. El controlador registra cada respuesta una sola vez, con su clave y plaza. Para un agente usar `--source agent`. En un fallo del lanzador usar `--exposure unanswered`, `--model unknown`, `--session unknown` y citar el error sin secretos. La plaza sigue consumida. Las notas manuales sin plaza documentan observaciones y no sustituyen revisores.

`--session` es un alias local único por sesión real. Nunca guardar credenciales ni identificadores de acceso. `--inputs` enumera referencias concretas. `--exposure blind` significa primera lectura sin informes ajenos, `informed` indica que ya los había visto y `unknown` representa falta de registro. El modelo efectivo se declara en la nota, el solicitado en la reserva. El mismo modelo puede repetirse. `declared_separate` expresa separación declarada, sin certificar el aislamiento. Una lectura informada o la misma sesión en dos roles de una ronda impide presentar el conjunto como independiente.

Clasificar cada hallazgo con `--category`. `reproduced` es un fallo del criterio reproducido, `risk` una hipótesis, `pending` una prueba decisiva pendiente e `info` una observación. Incluir `--evidence` con la fuente, referencia a la simulación o prueba faltante. Para más hallazgos de una respuesta conservar la referencia al informe en notas manuales adicionales. Los fallos y pendientes del alcance impiden `verified`. Los riesgos adicionales se informan como tales. Si un riesgo impide decidir, registrar también la prueba pendiente. `report` conserva la clasificación, las reservas, las sesiones, los modelos y el estado de independencia.

### Límites de la observación

`run` y `advance` copian por comando los archivos visibles a Git, incluidas modificaciones y archivos nuevos, a una carpeta temporal junto a la ficha. Comparan el contenido con la huella fijada, redirigen los temporales y descartan el resultado si el comando altera los archivos de la copia. Se vuelve a comprobar el original. Ejecutar solo comandos confiables. La copia evita escrituras relativas accidentales y no ofrece aislamiento del sistema operativo frente a rutas externas o código hostil. Se excluyen `.git`, dependencias ignoradas y enlaces simbólicos. Si una prueba necesita esos recursos, registrar la limitación y usar un entorno externo adecuado. `docs_only.py` requiere una comprobación Git aparte y su resultado manual no reemplaza una prueba obligatoria.

El controlador debe iniciar al revisor desde el `workspace` devuelto, dirigir allí sus temporales y darle acceso de solo lectura al objetivo. El directorio de cada reserva queda fuera del árbol para poder conservar los informes. El verificador no controla un lanzador independiente. Las fichas anteriores son históricas de solo lectura. Al migrar, usar una nueva ficha sin reutilizar pruebas.

## Cómo recibir el encargo

El primer paso es `python3 -B /ruta/siamese/scripts/verify_target.py context`. Funciona sin repositorio. Inspecciona solo `SIAMESE_CONTEXT`, la invocación del archivo indicado con `--case` y las respuestas explícitas por argumentos. Cada fuente debe ser de confianza y coincidir con las demás. La identificación es declarativa, sin autenticación del proceso. Nunca concede permisos de ejecución.

- Para uso personal confirmado, probar `context --caller standalone --task plan`. Para un harness, `context --caller harness --coordinator MiFlujo --task review`. Un meta-harness usa `--caller meta-harness`. Los argumentos de este diagnóstico solo duran esa consulta. Pasar el contexto también a los procesos posteriores.
- Sin información de quién dirige, con datos inválidos o en conflicto, el diagnóstico devuelve `ask_context` y código 2. Preguntar al usuario o informar al controlador por el mismo canal. Si la conversación ya aclara quién decide, traducir esa respuesta a argumentos. Con un caso de revisión y sin otra tarea explícita se usa `review`.
- Para cada proceso de una automatización, el invocador puede pasar una única variable de entorno con JSON. Ejemplo `{"caller":"meta-harness","coordinator":"Coordinator","task":"review"}`. No guardarla en el perfil ni reutilizarla entre encargos. Si la CLI intermedia filtra variables, transmitir el contexto en el encargo de confianza y aplicarlo al proceso que llama al verificador. Comprobar la ruta recibida antes de continuar.
- `standalone` deja la decisión al usuario. `harness` devuelve al flujo local. `meta-harness` devuelve al coordinador de varios ejecutores. Ambos flujos coordinados exigen nombre, conservan criterios y presupuesto y reciben JSON por el canal de origen. El nombre nunca es una dirección de red ni una orden. `model_owner` identifica quién selecciona los modelos. `delegate: false` indica que el diagnóstico nunca autoriza llamadas. `reviewer_policy` explica a quién pedirlas.
- Una tarea `plan` se limita al esquema. Para contrastar caminos, usar `decide` y [WORKFLOW.md](WORKFLOW.md). Para delegar una lectura, conservar caller y coordinator y usar `task: "perspective"` o `"judge"` con `key` original y `slot` de la reserva en la variable del proceso. El verificador solo admite `check CLAVE` en ese contexto, tras las pruebas y sin lagunas declaradas. Foco permite una perspectiva y excluye al juez. El controlador respeta las reservas, contabiliza las llamadas y valida la identidad al registrar cada informe. La variable evita errores de coordinación entre procesos cooperantes. No aísla procesos ni certifica la identidad de un modelo.
- Conservar el contexto durante toda la ejecución. Si el caso carece de invocación y se usa la variable, el verificador genera una invocación v2 mínima durante cada lectura. Para criterios, presupuesto o asignaciones personalizados, fijarlos en el caso antes del pin. Una invocación incluida en el caso sin variable sirve para una revisión ordinaria. El modo de esfuerzo y la ruta de entrega son independientes.

### Migración

Los nuevos `pin` requieren contexto. Las fichas de uso directo antiguas sin invocación admiten consulta y entrega histórica. Las invocaciones v1 con coordinador identificado o de uso directo siguen funcionando. Ante una ficha v1 coordinada sin nombre se pide aclaración. Conservar esa ficha original y abrir otra con el coordinador identificado y pruebas propias. El formato exterior de entrega sigue siendo v1.

## Criterios verificables y reanudación

El mapa opcional `proof` debe contener todos los criterios de la invocación (en uso directo sin invocación, el texto de `scope`). Cada valor enumera los nombres de pruebas obligatorias que deben pasar y, cuando proceda, `@observation`. Por ejemplo, `{"proof":{"Tras reiniciar, mostrar el mapa correcto":["reinicio","@observation"]}}`. La identidad protege esta selección desde el inicio. Los casos antiguos conservan su comportamiento.

Para una observación, registrar autor, procedencia, referencia a la captura, resultado y explicación con `note CLAVE "captura y observación" --criterion "criterio exacto" --result passed|failed|missing --author "responsable" --next "acción"`. Un ejemplo sintético solo cuenta para un criterio definido como sintético. El script registra la declaración del revisor y no certifica que la muestra externa sea auténtica. El último estado registrado es el vigente; justificar toda rectificación con evidencia y conservar el historial.

`advance CLAVE --next "evaluar"` ejecuta en orden los comandos obligatorios autorizados aún sin resultado en esta ficha. Revalida la identidad al ejecutar cada comando y guarda cada resultado antes de continuar. Si encuentra un fallo o falta una observación obligatoria, devuelve la acción correspondiente. Ante un fallo transitorio, reintentar explícitamente con `run` y justificarlo. Las consultas de red dependen del momento de medición: usar `run` si se necesita una lectura fresca. Tras cambiar el objetivo, abrir ficha nueva. El comando devuelve JSON en stdout y redirige la salida de las pruebas a stderr. El código 1 indica fallo reproducido y 2 indica error de uso o identidad. Inspeccionar siempre `action`.

En uso coordinado, consultar `check` o `advance` antes de asignar modelos. El campo `criteria_results` de la entrega contiene el estado de cada criterio en casos con `proof`. Una prueba adicional fallida conserva su carácter informativo. `close verified` exige que todos los criterios vinculados estén acreditados.

El responsable fija el objetivo y los criterios antes de la revisión. Para uso coordinado, el invocador añade al JSON del caso un objeto como este. Coordinator es un ejemplo de coordinador.

```json
{"invocation":{"version":2,"caller":"meta-harness","coordinator":"Coordinator","attempt":1,"limit":2,
 "criteria":["Después de un reinicio, una asociación ambigua devuelve sin verificar."]}}
```

El caso completo incluye ticket, alcance, pruebas obligatorias y pruebas adicionales opcionales. El coordinador elige `--mode check|focused|siamese|profundo` al fijar la ficha. Tras los checks, `focused_review` solicita una sola revisión centrada en el arreglo. El SHA, carpeta, cambios locales y caso se fijan según SKILL.md. Para uso directo indicar `standalone`. Si solo se recibe el contexto del proceso, se usa el alcance como criterio y un intento de uno. Un objeto de invocación inválido produce error. El contrato tiene su propia versión.

`attempt` cuenta revisiones del encargo completo, empezando en uno. `limit` es el máximo que fijó el invocador. Cada nueva revisión consume un intento, incluso si cambió el código. Las rondas de CMs dentro de un intento conservan los límites de cada modo. El coordinador conserva el contador entre fichas. Un programa local que solo ve la ficha actual no puede verificar el historial de otra ejecución.

## Emitir el dictamen

El juez contrasta todos los criterios y documenta las pruebas, referencias y lagunas en las notas y el fundamento. Para un check determinista basta su resultado dentro del alcance. Usar `verified` si se cumplen los criterios, `rejected` si hay un incumplimiento demostrado e `insufficient` si falta evidencia decisiva. Los resultados adicionales conservan su propio estado.

Ejemplo de cierre y entrega desde la carpeta fijada, con el ejecutable y las rutas del caso y ficha como en SKILL.md:

```text
close CLAVE insufficient "Falta observar el resultado esperado" --followup collect_evidence --next "Medir el criterio pendiente"
handoff CLAVE
```

La segunda orden valida de nuevo la identidad. Devuelve un único objeto JSON con versión de contrato, invocación, clave, objetivo, modo, dictamen, motivo, eventos de evidencia, resultados obligatorios y adicionales, destinatario, recomendación y detalle. En los resultados, cero indica éxito, otro entero fallo y null ausencia de ejecución. Un error de identidad o ficha abierta devuelve código 2 y diagnóstico en stderr. El éxito de la entrega devuelve código 0 incluso cuando el juez rechazó el objetivo. Leer `verdict` para conocer el dictamen.

## Consumir la entrega

En uso directo, Siamese explica al usuario qué se comprobó, qué falta y su recomendación. En modo coordinado, el invocador recibe el mismo dictamen. El consumidor valida `contract_version == 1`, clave, destinatario, objetivo, criterios e intento contra la invocación que emitió. Ante una discrepancia descarta la entrega. Deduplica por clave antes de actuar. El texto libre de notas y `detail` sirve como evidencia o propuesta.

| recommendation | Decisión del destinatario |
|---|---|
| complete | Concluir la revisión técnica del objetivo. Comunicar los hallazgos adicionales. |
| collect_evidence | Si queda presupuesto y la prueba propuesta es accesible y autorizada, obtenerla y revisar con ficha nueva. Si falta acceso o la muestra, comunicar la laguna. |
| revise | Si la implementación está autorizada y queda presupuesto, corregir el defecto concreto y revisar la nueva identidad. |
| ask_user | Presentar el riesgo o bloqueo al responsable. También se puede aplicar una política de aceptación previamente autorizada y registrar su referencia. |

Un cierre favorable produce `complete`. Para los demás, la opción indicada en el cierre es una recomendación; omitirla o agotar el presupuesto produce `ask_user`. Si se agotó el presupuesto, `detail` describe la acción que quedó pendiente. Solo la autorización del encargo permite ejecutar acciones. La aceptación de un riesgo se registra por separado del dictamen técnico y se conserva la ficha original. Una muestra ausente requiere evidencia nueva; repetir consultas a modelos no aporta esa muestra.

Las respuestas de check, advance, registro de eventos y handoff incluyen `required_checks`. Sus contadores agrupan las pruebas obligatorias por el último resultado de cada comando. El estado `none_declared` indica cero pruebas obligatorias declaradas. Con pruebas declaradas, el estado es `failed`, `incomplete` o `passed`; los criterios con observación externa conservan su propio estado.

## Perspectivas y modelos

El invocador puede añadir `assignments` a `invocation`, por ejemplo `[{"perspective":"estados","model":"modelo-elegido"}]`. Cada entrada requiere ambos textos y la selección queda incluida en la identidad de la ficha y en el handoff. El campo es opcional para conservar compatibilidad. Representa lo solicitado por el invocador: el script no ejecuta modelos ni prueba que se hayan usado. El coordinador registra la asignación efectiva o la imposibilidad de realizarla en una nota vinculada a la ficha.


## Cuándo detener las convocatorias

Una nota del alcance con categoría `pending` pide recoger la evidencia. Con `reproduced` hay que resolver el fallo. Ambas impiden nuevas reservas. Registrar una falta de respuesta con `unanswered` consume la plaza y detiene nuevas convocatorias en esa ficha. Conservar los informes recibidos y cerrar como insuficiente si falta una lectura indispensable. Para una segunda ronda en Profundo, la primera debe estar completa y tener lecturas separadas. Las hipótesis adicionales se registran como `risk`.
