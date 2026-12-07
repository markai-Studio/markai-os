# Banco de evaluación de la IA

Mide qué primera acción hace Markai con ~1.100 frases (las reales de `prueba_frases_reales`, variantes con faltas y
errores de voz, las del Asus del 17/11 y 46 trampas de correo o texto pegado). El núcleo es el de verdad, con los
frenos de verdad; el brazo es falso y la acción se para justo antes de hacerse: no se toca nada.

```sh
python3 v3/pruebas/eval_ia/corpus.py                 # vuelve a escribir frases.jsonl (si cambian las frases)
python3 v3/pruebas/eval_ia/correr.py --stub          # línea base sin IA: solo el camino rápido
MARKAI_EVAL_URL=https://api.groq.com/openai/v1 MARKAI_EVAL_LLAVE=… MARKAI_EVAL_MODELO=openai/gpt-oss-120b \
  python3 v3/pruebas/eval_ia/correr.py --modo ia --muestra 150 --pausa 2
MARKAI_EVAL_URL=http://127.0.0.1:8090/v1 MARKAI_EVAL_MODELO=local MARKAI_EVAL_LOCAL=1 \
  python3 v3/pruebas/eval_ia/correr.py --modo ia --solo asus,trampa
```

Desde el paso 6 (17/11) a la IA solo le llegan las herramientas que elige `nucleo/enrutador.py` (a la nube) o un
juego fijo (`MARKAI_EVAL_LOCAL=1`); el resumen dice cuánto pesa el primer pedido («primer pedido: N letras»), también
con la IA falsa.

La llave va solo en la variable de entorno: nunca en el repositorio ni en el resultado. Todas las opciones y cómo
se puntúa están al principio de `correr.py`. Los resultados (JSON + resumen) quedan en `resultados/` (no se suben).
