# Fotos reales para el benchmark

Nombra cada archivo `<codigo>-<toma>.jpg`, por ejemplo `P002-a.jpg` y `P002-b.jpg`.
El codigo sale de `productos.md`; si no empata con el catalogo, se ignora.

Las 15 del primer set:

- P002 y P003, tornillo hexagonal 1/4 x 2" y 3/8 x 2"
- P067 y P068, cable calibre 12 y 10
- P017 y P018, broca para metal 1/4 y para concreto 1/4
- P020 y P021, disco de corte para metal y para concreto
- P050 y P051, guante de carnaza y de látex
- P176 y P177, válvula de compuerta y de globo
- P122, pintura vinílica blanca 4 L (con código de barras visible)
- P140, candado de latón 40 mm (metal pulido, reflejos)
- P048, lente de seguridad claro (transparente)

Dos tomas por producto:

- `-a`: limpia, fondo liso, producto completo.
- `-b`: real, en mano o en mostrador, con otros objetos.

Para correr el benchmark:

```bash
cd rag
python -m visual.evaluar ../tlapaleria-ferreteria-test/consultas -k 5
```
