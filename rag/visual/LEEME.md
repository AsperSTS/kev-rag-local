# Busqueda visual del catalogo

Foto del producto entra, lista corta de candidatos sale. El usuario confirma y el
flujo sigue por SQLite como cualquier otra pregunta.

## Piezas

| Archivo | Que hace |
|---|---|
| `encoder.py` | SigLIP2 detras de un contrato unico: `imagenes()`, `textos()` |
| `recorte.py` | Separa el producto de la foto: rembg, u2net.onnx o umbral de borde |
| `indice.py` | Vectoriza las 204 celdas y busca por coseno |
| `consulta.py` | Contrato `candidatos` con regla de duda |
| `evaluar.py` | recall@1, recall@k, seguras malas y aclaraciones |
| `cli.py` | Linea de comandos |

## Comandos

```bash
cd rag
python -m visual.cli validar                 # manifiesto: 204 filas
python -m visual.cli construir               # 204 vectores, ~15 s en M1
python -m visual.cli buscar foto.jpg -k 5    # una foto
python -m visual.cli prueba                  # ida y vuelta contra el indice
python -m visual.evaluar consultas/ -k 5     # fotos reales, recall
```

## Variables

- `VISUAL_ENCODER`: id de Hugging Face. Por defecto `google/siglip2-base-patch16-224`.
- `VISUAL_DEVICE`: `mps`, `cuda` o `cpu`. Se detecta solo.
- `REMBG_MODELO`: `u2netp` por defecto (4.7 MB). `u2net` corta mejor y pesa 176 MB.
- `CATALOGO_DIR`: donde viven `productos.jsonl` y `celdas/`.
- `U2NET`: ruta de `u2net.onnx` si se quiere el camino sin rembg.

Los pesos quedan en `tools/models`, nunca en `~/.cache`.

## Contrato

```json
{"tipo": "candidatos", "duda": true, "mejor": "P003",
 "candidatos": [{"codigo": "P003", "nombre": "tornillo hexagonal 3/8 x 2 pulgadas",
                 "marca": "Truper", "score": 0.983, "archivo": "...", "alt": "..."}],
 "ms": {"recorte": 1018, "encoder": 228, "busqueda": 8, "total": 1254}}
```

`duda` es `true` cuando el mejor no pasa el umbral o no saca ventaja al segundo.
En ese caso la UI muestra la lista y el usuario elige. Nunca se responde con una
medida sacada de la foto: la medida, el precio y la existencia salen de la base.

## Medicion de referencia

- Indice: 204 vectores de 768 dims, 570 KB, construccion en 11 s con MPS.
- Consulta tibia: 1.0 s de recorte con u2netp, 0.23 s de encoder, 8 ms de busqueda.
- Ida y vuelta con las mismas celdas: 204 de 204 en primer lugar. No es un
  benchmark: mide que el indice no este roto.

## Lo que falta

- Fotos reales de celular en `tlapaleria-ferreteria-test/consultas/<codigo>-a.jpg`.
- Comparar SigLIP2 contra Qwen3-VL-Embedding con el mismo set.
- Ajustar `SCORE_MINIMO` y `VENTAJA_MINIMA` con esa tabla, no a ojo.
