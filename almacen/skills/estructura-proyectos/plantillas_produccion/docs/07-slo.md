# 07 · SLI, SLO y presupuesto de errores (solo proyectos L)

> Rellena `RELLENAR`. Un SLO sin número no es un SLO.

- **SLI** (indicador): lo que medimos, como proporción de peticiones buenas / total.
- **SLO** (objetivo): el valor que prometemos al SLI durante una ventana.
- **Presupuesto de errores** = 100 % − SLO. Es lo que se puede fallar sin incumplir. Si se gasta, **se para de sacar
  novedades y se arregla fiabilidad** hasta recuperarlo.

## Ejemplo para una API (sustituir por los valores del proyecto)
| SLI | Cómo se mide | SLO | Ventana |
|---|---|---|---|
| Disponibilidad | peticiones con estado < 500 / todas (de los logs: campo `status`) | 99,5 % | 30 días |
| Latencia | peticiones con `duration_ms` < 500 / todas, en rutas de lectura | 95 % | 30 días |

Presupuesto del ejemplo: 99,5 % en 30 días = 0,5 % de peticiones pueden fallar. Con 1 000 000 de peticiones al mes son
**5 000 fallos permitidos**; en tiempo, unos 3 h 36 min de caída total. Si a mitad de mes ya van 4 000, se congela
lo nuevo.

## Los SLO de este proyecto
| SLI | SLO | Ventana | Presupuesto de errores | Dónde se mira |
|---|---|---|---|---|
| Disponibilidad | RELLENAR | RELLENAR | RELLENAR | RELLENAR |
| Latencia | RELLENAR | RELLENAR | RELLENAR | RELLENAR |

## Qué hacemos al gastar el presupuesto
RELLENAR (p. ej.: al 50 % revisión en la reunión semanal; al 100 % congelar despliegues no urgentes hasta recuperar).
