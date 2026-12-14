# Catálogo tlapalería: 204 productos

Prueba de concepto del pipeline de imágenes para el asistente de inventario.
Giro: tlapalería y ferretería mexicana. Todo lo que se genere aquí es sintético y
se marca como tal; el catálogo real se arma con fotos del cliente.

## Workflow

1. Generar la lámina del lote con su prompt, en 21:9 a 2K.
2. Recibir el PNG y revisar que traiga el número de celdas pedido.
3. Recortar las celdas por proyección de perfiles sobre fondo blanco, con rejilla
   fija como respaldo (7×3 o 6×2).
4. Normalizar cada celda: recorte al producto, 8% de margen, lienzo cuadrado de
   1024 px, fondo blanco.
5. Validar: producto completo, sin texto agregado, sin otro objeto, fondo limpio.
6. Etiquetar en `productos.jsonl` y marcar el checkbox en este archivo.
7. Si el modelo reordenó los productos, no se corrige a mano: se identifica cada
   celda por OCR y similitud contra la galería, y se registra el cambio.

## Reglas de asignación

- **Lote de 12**: productos que comparten silueta y solo cambian en medida, punta
  o etiqueta. Tornillería, brocas, discos, remaches, lijas.
- **Lote de 21**: productos con silueta distinta. Plomería grande, EPP,
  herramienta manual.
- La marca y la medida que trae la imagen se usan solo para filtrar candidatos.
  El precio, la existencia y el tamaño final los pone la base, no el modelo.

## Archivos

- `productos.md`: esta lista y los prompts.
- `lotes/`: láminas generadas, `lote-12A.png`, `lote-21C.png`, etc.
- `celdas/<codigo>.png`: un archivo por producto.
- `productos.jsonl`: una línea por producto.

Campos de `productos.jsonl`:

```json
{"codigo": "TOR-001", "nombre": "tornillo hexagonal 1/4 x 1 pulgada",
 "marca": "Truper", "categoria": "tornilleria", "lote": "12A",
 "fila": 1, "columna": 1, "archivo": "celdas/TOR-001.png",
 "origen": "sintetica", "estado": "pendiente"}
```

## Benchmark

- `recall@5`: el SKU correcto dentro de los cinco candidatos. Meta 95%.
- `segura equivocada`: respuesta única y equivocada. Meta cero.
- `aclaracion`: el sistema pide elegir. No es falla, es diseño.
- Se mide aparte con 30 a 50 fotos reales de celular. Las láminas sintéticas no
  cuentan como prueba de identidad.

## Cascada de resolución

1. Código de barras o QR: SKU exacto.
2. OCR del empaque: marca y medida impresas.
3. Embedding del recorte contra la galería: candidatos.
4. VLM solo cuando los tres pasos anteriores empatan o fallan.

## Lotes de esta primera entrega

| Lote | Productos | Cuadrícula | Motivo |
|---|---|---|---|
| 12-A | 001 a 012 | 6×2 | tornillería fina, misma silueta |
| 12-B | 013 a 024 | 6×2 | corte y remate, medidas distintas |
| 21-C | 025 a 045 | 7×3 | plomería, formas distintas |
| 21-D | 046 a 066 | 7×3 | EPP y herramienta, formas distintas |

## Lotes 067 a 204

| Lote | Productos | Cuadrícula | Motivo |
|---|---|---|---|
| 21-E | 067 a 087 | 7×3 | eléctrico, formas distintas |
| 21-F | 088 a 108 | 7×3 | accesorios eléctricos y herramienta |
| 21-G | 109 a 129 | 7×3 | herramienta eléctrica, lijas y pintura |
| 21-H | 130 a 150 | 7×3 | jardín, cerrajería y tornillería gruesa |
| 12-C | 151 a 162 | 6×2 | tornillería fina, misma silueta |
| 21-I | 163 a 183 | 7×3 | fijación y plomería |
| 21-J | 184 a 204 | 7×3 | equipo, seguridad y herramienta manual |

Del 146 al 150 va en 21-H por acomodo. Si en la lámina los tornillos y las
tuercas salen iguales entre sí, se reasignan al lote 12-C en una segunda vuelta.

## Lista

### Tornillería y fijación fina

- [x] 001. Tornillo hexagonal 1/4 x 1 pulgada (Truper)
- [x] 002. Tornillo hexagonal 1/4 x 2 pulgadas (Truper)
- [x] 003. Tornillo hexagonal 3/8 x 2 pulgadas (Truper)
- [x] 004. Tuerca hexagonal 1/4 (Truper)
- [x] 005. Tuerca de seguridad 1/4 (Truper)
- [x] 006. Rondana plana 1/4 (Truper)
- [x] 007. Rondana de presión 1/4 (Truper)
- [x] 008. Pija para madera 1 pulgada (Truper)
- [x] 009. Pija para madera 2 pulgadas (Truper)
- [x] 010. Pija para concreto 1/4 x 2 pulgadas (Truper)
- [x] 011. Taquete de plástico 1/4 (Truper)
- [x] 012. Taquete expansor 1/4 (Truper)

### Corte y remate

- [x] 013. Remache pop 3/16 (Truper)
- [x] 014. Remache pop 1/8 (Truper)
- [x] 015. Clavo para concreto 2 pulgadas (Truper)
- [x] 016. Broca para metal 1/8 (Truper)
- [x] 017. Broca para metal 1/4 (Truper)
- [x] 018. Broca para concreto 1/4 (Truper)
- [x] 019. Broca para concreto 3/8 (Truper)
- [x] 020. Disco de corte para metal 4 1/2 pulgadas (Truper)
- [x] 021. Disco de corte para concreto 4 1/2 pulgadas (Truper)
- [x] 022. Disco de desbaste 4 1/2 pulgadas (Truper)
- [x] 023. Hoja de sierra para metal 12 pulgadas (Truper)
- [x] 024. Hoja de sierra para madera 7 pulgadas (Truper)

### Plomería

- [x] 025. Tubo PVC 1/2 pulgada, tramo 6 m (Wavin)
- [x] 026. Tubo PVC 3/4 pulgada, tramo 6 m (Wavin)
- [x] 027. Codo PVC 1/2 pulgada x 90 grados (Foset)
- [x] 028. Codo PVC 1/2 pulgada x 45 grados (Foset)
- [x] 029. Tee PVC 1/2 pulgada (Foset)
- [x] 030. Cople PVC 1/2 pulgada (Foset)
- [x] 031. Niple PVC 1/2 pulgada (Foset)
- [x] 032. Tapón macho PVC 1/2 pulgada (Foset)
- [x] 033. Tapón hembra PVC 1/2 pulgada (Foset)
- [x] 034. Pegamento PVC 250 ml (Foset)
- [x] 035. Pegamento PVC 125 ml (Foset)
- [x] 036. Cinta de teflón 1/2 pulgada (Foset)
- [x] 037. Válvula de paso 1/2 pulgada (Foset)
- [x] 038. Llave de nariz 1/2 pulgada (Foset)
- [x] 039. Llave angular 1/2 pulgada (Foset)
- [x] 040. Cespol de latón 1 1/4 pulgadas (Foset)
- [x] 041. Cespol de PVC 1 1/2 pulgadas (Foset)
- [x] 042. Contra de lavabo 1 1/4 pulgadas (Foset)
- [x] 043. Manguera de ducha 1.5 m (Foset)
- [x] 044. Regadera de mano (Foset)
- [x] 045. Flotador de tanque (Foset)

### Seguridad y herramienta

- [x] 046. Casco industrial (Truper)
- [x] 047. Casco de ala ancha (Truper)
- [x] 048. Lente de seguridad claro (Truper)
- [x] 049. Lente de seguridad oscuro (Truper)
- [x] 050. Guante de carnaza (Truper)
- [x] 051. Guante de látex (Truper)
- [x] 052. Tapones auditivos (3M)
- [x] 053. Chaleco reflejante (Truper)
- [x] 054. Arnés de seguridad (Truper)
- [x] 055. Martillo de uña 16 oz (Truper)
- [x] 056. Martillo de bola 16 oz (Truper)
- [x] 057. Desarmador de cruz 1/4 x 4 pulgadas (Truper)
- [x] 058. Desarmador plano 1/4 x 4 pulgadas (Truper)
- [x] 059. Juego de llaves allen 9 piezas (Truper)
- [x] 060. Juego de dados 1/2 pulgada, 40 piezas (Urrea)
- [x] 061. Flexómetro 5 m (Truper)
- [x] 062. Flexómetro 8 m (Truper)
- [x] 063. Nivel de burbuja 24 pulgadas (Truper)
- [x] 064. Pinza de presión 10 pulgadas (Truper)
- [x] 065. Alicate de corte 8 pulgadas (Truper)
- [x] 066. Llave perico 10 pulgadas (Truper)

### Eléctrico

- [x] 067. Cable calibre 12, metro (Viakon)
- [x] 068. Cable calibre 10, metro (Viakon)
- [x] 069. Cable calibre 14, metro (Viakon)
- [x] 070. Cable calibre 8, metro (Condumex)
- [x] 071. Contacto doble polarizado (Volteck)
- [x] 072. Contacto triple (Volteck)
- [x] 073. Apagador sencillo (Volteck)
- [x] 074. Apagador de escalera (Volteck)
- [x] 075. Apagador de 3 vías (Volteck)
- [x] 076. Soquete E27 (Volteck)
- [x] 077. Soquete de porcelana (Volteck)
- [x] 078. Ficha de enchufe 3 patas (Volteck)
- [x] 079. Clavija de 2 patas (Volteck)
- [x] 080. Extensión 5 m, 3 contactos (Volteck)
- [x] 081. Multicontacto 6 entradas (Volteck)
- [x] 082. Cinta aislante negra (3M)
- [x] 083. Cinta aislante negra (Truper)
- [x] 084. Tubo conduit 1/2 pulgada, tramo 3 m (Condulac)
- [x] 085. Codo conduit 1/2 pulgada (Condulac)
- [x] 086. Unión conduit 1/2 pulgada (Condulac)
- [x] 087. Caja chalupa 1/2 pulgada (Condulac)
- [x] 088. Caja cuadrada 4 pulgadas (Condulac)
- [x] 089. Tapa ciega 4 pulgadas (Condulac)
- [x] 090. Abrazadera de conduit 1/2 pulgada (Condulac)
- [x] 091. Foco LED 9 W (Luma)
- [x] 092. Foco LED 12 W (Luma)
- [x] 093. Foco ahorrador 23 W (Luma)
- [x] 094. Reflector LED 50 W (Luma)
- [x] 095. Lámpara de plafón 18 W (Luma)
- [x] 096. Timbre 12 V (Volteck)
- [x] 097. Zumbador 120 V (Volteck)
- [x] 098. Grapa para cable 1/2 pulgada (Truper)
- [x] 099. Terminal de ojo 12-10 (3M)
- [x] 100. Terminal de horquilla 12-10 (3M)
- [x] 101. Conector de compresión 1/2 pulgada (Condulac)

### Herramienta eléctrica y consumibles

- [x] 102. Rotomartillo 1/2 pulgada (Bosch)
- [x] 103. Taladro 3/8 pulgada, 550 W (Truper)
- [x] 104. Esmeriladora angular 4 1/2 pulgadas (Bosch)
- [x] 105. Sierra circular 7 1/4 pulgadas (DeWalt)
- [x] 106. Caladora 650 W (DeWalt)
- [x] 107. Lijadora orbital 1/4 (DeWalt)
- [x] 108. Pistola de calor 1500 W (Truper)
- [x] 109. Soldador de estaño 40 W (Truper)
- [x] 110. Multímetro digital (Truper)
- [x] 111. Probador de voltaje (Truper)
- [x] 112. Cortadora de metal 14 pulgadas (DeWalt)
- [x] 113. Aspiradora de taller 12 L (Truper)
- [x] 114. Hidrolavadora 1600 PSI (Truper)
- [x] 115. Compresor 25 L (Truper)
- [x] 116. Lija para madera 100 (3M)
- [x] 117. Lija para madera 150 (3M)
- [x] 118. Lija para metal 220 (3M)
- [x] 119. Disco de lija 4 1/2 pulgadas (3M)
- [x] 120. Broca escalonada (Truper)
- [x] 121. Juego de brocas 13 piezas (Truper)

### Pintura y adhesivos

- [x] 122. Pintura vinílica blanca 4 L (Berel)
- [x] 123. Pintura vinílica blanca 19 L (Berel)
- [x] 124. Esmalte negro 1 L (Berel)
- [x] 125. Esmalte rojo 1 L (Berel)
- [x] 126. Sellador acrílico 4 L (Berel)
- [x] 127. Barniz transparente 1 L (Berel)
- [x] 128. Silicón transparente 300 ml (3M)
- [x] 129. Silicón blanco 300 ml (3M)
- [x] 130. Espuma expansiva 500 ml (3M)
- [x] 131. Resistol madera 500 g (Resistol)
- [x] 132. Brocha de cerda 3 pulgadas (Truper)
- [x] 133. Rodillo de felpa 9 pulgadas (Truper)

### Jardín y exterior

- [x] 134. Manguera de jardín 1/2 pulgada x 15 m (Truper)
- [x] 135. Aspersor de jardín (Truper)
- [x] 136. Pala de punta (Truper)
- [x] 137. Azadón (Truper)
- [x] 138. Rastrillo de jardín (Truper)
- [x] 139. Tijera para podar (Truper)

### Cerrajería

- [x] 140. Candado de latón 40 mm (Hermex)
- [x] 141. Candado de acero 50 mm (Hermex)
- [x] 142. Bisagra de 3 1/2 pulgadas (Hermex)
- [x] 143. Bisagra de 4 pulgadas (Hermex)
- [x] 144. Pasador de 3 pulgadas (Hermex)
- [x] 145. Cerradura de pomo (Hermex)

### Tornillería y fijación

- [x] 146. Tornillo hexagonal 5/16 x 2 pulgadas (Truper)
- [x] 147. Tornillo hexagonal 1/2 x 3 pulgadas (Truper)
- [x] 148. Tornillo milimétrico 8 x 40 (Truper)
- [x] 149. Tuerca hexagonal 3/8 (Truper)
- [x] 150. Tuerca hexagonal 5/16 (Truper)
- [x] 151. Tuerca de seguridad 3/8 (Truper)
- [x] 152. Rondana plana 3/8 (Truper)
- [x] 153. Rondana de presión 5/16 (Truper)
- [x] 154. Pija pinta 1 pulgada (Truper)
- [x] 155. Pija pinta 3 pulgadas (Truper)
- [x] 156. Pija para tablaroca 1 pulgada (Truper)
- [x] 157. Pija para tablaroca 1 5/8 pulgadas (Truper)
- [x] 158. Tornillo para madera 3 pulgadas (Truper)
- [x] 159. Tornillo para madera 4 pulgadas (Truper)
- [x] 160. Tirafondo 1/4 x 3 pulgadas (Truper)
- [x] 161. Espárrago 3/8 x 1 m (Truper)
- [x] 162. Birlo 3/8 x 4 pulgadas (Truper)
- [x] 163. Arpón para muro 1/4 (Truper)
- [x] 164. Clavo de acero 3 pulgadas (Truper)
- [x] 165. Clavo de acero 4 pulgadas (Truper)

### Plomería

- [x] 166. Tubo CPVC 1/2 pulgada, tramo 6 m (Nacobre)
- [x] 167. Codo CPVC 1/2 pulgada x 90 grados (Nacobre)
- [x] 168. Tee CPVC 1/2 pulgada (Nacobre)
- [x] 169. Cople CPVC 1/2 pulgada (Nacobre)
- [x] 170. Pegamento CPVC 125 ml (Nacobre)
- [x] 171. Tubo galvanizado 1/2 pulgada, tramo 6 m (Nacobre)
- [x] 172. Codo galvanizado 1/2 pulgada x 90 grados (Nacobre)
- [x] 173. Tee galvanizada 1/2 pulgada (Nacobre)
- [x] 174. Cople galvanizado 1/2 pulgada (Nacobre)
- [x] 175. Niple galvanizado 1/2 pulgada x 10 cm (Nacobre)
- [x] 176. Válvula de compuerta 1/2 pulgada (Foset)
- [x] 177. Válvula de globo 1/2 pulgada (Foset)
- [x] 178. Válvula check 1/2 pulgada (Foset)
- [x] 179. Reducción PVC 3/4 a 1/2 pulgada (Foset)
- [x] 180. Unión universal PVC 1/2 pulgada (Foset)
- [x] 181. Manguera de gas 1/2 pulgada x 1 m (Foset)
- [x] 182. Llave de paso para gas 1/2 pulgada (Foset)
- [x] 183. Tanque Rotoplas 1100 L (Rotoplas)
- [x] 184. Bomba centrífuga 1/2 HP (Truper)
- [x] 185. Presurizador 1/4 HP (Truper)

### Seguridad

- [x] 186. Faja de seguridad (Truper)
- [x] 187. Rodillera (Truper)
- [x] 188. Botas de seguridad (Truper)
- [x] 189. Careta facial (Truper)
- [x] 190. Goggles de soldador (Truper)
- [x] 191. Respirador con filtro (3M)
- [x] 192. Mascarilla N95 (3M)
- [x] 193. Impermeable para lluvia (Truper)
- [x] 194. Mandil de carnaza (Truper)
- [x] 195. Conos de señalamiento (Truper)

### Herramienta manual

- [x] 196. Cincel plano 3/4 pulgada (Truper)
- [x] 197. Cincel de punta 3/4 pulgada (Truper)
- [x] 198. Barreta de 30 pulgadas (Truper)
- [x] 199. Maceta de goma (Truper)
- [x] 200. Serrucho de costilla 22 pulgadas (Truper)
- [x] 201. Escuadra de 12 pulgadas (Truper)
- [x] 202. Llave stilson 14 pulgadas (Urrea)
- [x] 203. Llave inglesa 12 pulgadas (Urrea)
- [x] 204. Cortapernos 14 pulgadas (Urrea)

---

# Prompts

Todos en 21:9, 2K, fondo blanco puro. Si el producto lleva medida impresa, debe
decir exactamente la medida de la lista.

## Lote 12-A (001 a 012)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 6 columnas por 2 filas, 12 celdas iguales, sin líneas visibles.
Exactamente 12 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. tornillo hexagonal 1/4 x 1 pulgada, Truper
2. tornillo hexagonal 1/4 x 2 pulgadas, Truper
3. tornillo hexagonal 3/8 x 2 pulgadas, Truper
4. tuerca hexagonal 1/4, Truper
5. tuerca de seguridad 1/4, Truper
6. rondana plana 1/4, Truper
7. rondana de presión 1/4, Truper
8. pija para madera 1 pulgada, Truper
9. pija para madera 2 pulgadas, Truper
10. pija para concreto 1/4 x 2 pulgadas, Truper
11. taquete de plástico 1/4, Truper
12. taquete expansor 1/4, Truper
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 1 y 2 solo en largo, 4 y 5 solo en el diseño de la tuerca, 6 y 7 solo en el corte, 8 y 9 solo en largo, 11 y 12 solo en material y mecanismo.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```

## Lote 12-B (013 a 024)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 6 columnas por 2 filas, 12 celdas iguales, sin líneas visibles.
Exactamente 12 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. remache pop 3/16, Truper
2. remache pop 1/8, Truper
3. clavo para concreto 2 pulgadas, Truper
4. broca para metal 1/8, Truper
5. broca para metal 1/4, Truper
6. broca para concreto 1/4, Truper
7. broca para concreto 3/8, Truper
8. disco de corte para metal 4 1/2 pulgadas, Truper
9. disco de corte para concreto 4 1/2 pulgadas, Truper
10. disco de desbaste 4 1/2 pulgadas, Truper
11. hoja de sierra para metal 12 pulgadas, Truper
12. hoja de sierra para madera 7 pulgadas, Truper
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 1 y 2 solo en diámetro, 4 y 5 solo en diámetro, 6 y 7 solo en diámetro con punta de muro, 8, 9 y 10 en el disco y su etiqueta.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista; los discos deben mostrar su diámetro y su uso.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```

## Lote 21-C (025 a 045)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 7 columnas por 3 filas, 21 celdas iguales, sin líneas visibles.
Exactamente 21 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. tubo PVC 1/2 pulgada, tramo de 6 metros, Wavin
2. tubo PVC 3/4 pulgada, tramo de 6 metros, Wavin
3. codo PVC 1/2 pulgada x 90 grados, Foset
4. codo PVC 1/2 pulgada x 45 grados, Foset
5. tee PVC 1/2 pulgada, Foset
6. cople PVC 1/2 pulgada, Foset
7. niple PVC 1/2 pulgada, Foset
8. tapón macho PVC 1/2 pulgada, Foset
9. tapón hembra PVC 1/2 pulgada, Foset
10. pegamento PVC 250 ml, Foset
11. pegamento PVC 125 ml, Foset
12. cinta de teflón 1/2 pulgada, Foset
13. válvula de paso 1/2 pulgada, Foset
14. llave de nariz 1/2 pulgada, Foset
15. llave angular 1/2 pulgada, Foset
16. cespol de latón 1 1/4 pulgadas, Foset
17. cespol de PVC 1 1/2 pulgadas, Foset
18. contra de lavabo 1 1/4 pulgadas, Foset
19. manguera de ducha 1.5 m, Foset
20. regadera de mano, Foset
21. flotador de tanque, Foset
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 1 y 2 solo en diámetro, 3 y 4 en el ángulo, 6 y 7 en extremos, 8 y 9 en rosca externa contra interna, 10 y 11 solo en tamaño, 16 y 17 en material.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```

## Lote 21-D (046 a 066)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 7 columnas por 3 filas, 21 celdas iguales, sin líneas visibles.
Exactamente 21 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. casco industrial, Truper
2. casco de ala ancha, Truper
3. lente de seguridad claro, Truper
4. lente de seguridad oscuro, Truper
5. guante de carnaza, Truper
6. guante de látex, Truper
7. tapones auditivos, 3M
8. chaleco reflejante, Truper
9. arnés de seguridad, Truper
10. martillo de uña 16 oz, Truper
11. martillo de bola 16 oz, Truper
12. desarmador de cruz 1/4 x 4 pulgadas, Truper
13. desarmador plano 1/4 x 4 pulgadas, Truper
14. juego de llaves allen 9 piezas, Truper
15. juego de dados 1/2 pulgada de 40 piezas, Urrea
16. flexómetro 5 m, Truper
17. flexómetro 8 m, Truper
18. nivel de burbuja 24 pulgadas, Truper
19. pinza de presión 10 pulgadas, Truper
20. alicate de corte 8 pulgadas, Truper
21. llave perico 10 pulgadas, Truper
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 1 y 2 en el ala, 3 y 4 solo en el color del lente, 5 y 6 en material, 10 y 11 en la cabeza, 12 y 13 en la punta, 16 y 17 solo en la carcasa y la cinta, 19 y 20 en la mordaza.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```

# Prompts (continuación 067 a 204)

## Lote 21-E (067 a 087)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 7 columnas por 3 filas, 21 celdas iguales, sin líneas visibles.
Exactamente 21 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. cable calibre 12, Viakon
2. cable calibre 10, Viakon
3. cable calibre 14, Viakon
4. cable calibre 8, Condumex
5. contacto doble polarizado, Volteck
6. contacto triple, Volteck
7. apagador sencillo, Volteck
8. apagador de escalera, Volteck
9. apagador de 3 vías, Volteck
10. soquete E27, Volteck
11. soquete de porcelana, Volteck
12. ficha de enchufe de 3 patas, Volteck
13. clavija de 2 patas, Volteck
14. extensión de 5 m con 3 contactos, Volteck
15. multicontacto de 6 entradas, Volteck
16. cinta aislante negra, 3M
17. cinta aislante negra, Truper
18. tubo conduit 1/2 pulgada, tramo de 3 m, Condulac
19. codo conduit 1/2 pulgada, Condulac
20. unión conduit 1/2 pulgada, Condulac
21. caja chalupa 1/2 pulgada, Condulac
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 1 a 4 solo en calibre y en el texto impreso del cable, 5 y 6 en número de contactos, 7 a 9 en el mecanismo, 10 y 11 en material, 12 y 13 en patas, 16 y 17 solo en la marca impresa.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```

## Lote 21-F (088 a 108)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 7 columnas por 3 filas, 21 celdas iguales, sin líneas visibles.
Exactamente 21 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. caja cuadrada de 4 pulgadas, Condulac
2. tapa ciega de 4 pulgadas, Condulac
3. abrazadera de conduit 1/2 pulgada, Condulac
4. foco LED de 9 W, Luma
5. foco LED de 12 W, Luma
6. foco ahorrador de 23 W, Luma
7. reflector LED de 50 W, Luma
8. lámpara de plafón de 18 W, Luma
9. timbre de 12 V, Volteck
10. zumbador de 120 V, Volteck
11. grapa para cable 1/2 pulgada, Truper
12. terminal de ojo 12-10, 3M
13. terminal de horquilla 12-10, 3M
14. conector de compresión 1/2 pulgada, Condulac
15. rotomartillo 1/2 pulgada, Bosch
16. taladro 3/8 pulgada de 550 W, Truper
17. esmeriladora angular 4 1/2 pulgadas, Bosch
18. sierra circular 7 1/4 pulgadas, DeWalt
19. caladora 650 W, DeWalt
20. lijadora orbital 1/4, DeWalt
21. pistola de calor 1500 W, Truper
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 4 y 5 solo en potencia, 6 y 7 en forma, 12 y 13 en la punta, 15 y 16 en tamaño y marca.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```

## Lote 21-G (109 a 129)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 7 columnas por 3 filas, 21 celdas iguales, sin líneas visibles.
Exactamente 21 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. soldador de estaño de 40 W, Truper
2. multímetro digital, Truper
3. probador de voltaje, Truper
4. cortadora de metal de 14 pulgadas, DeWalt
5. aspiradora de taller de 12 L, Truper
6. hidrolavadora de 1600 PSI, Truper
7. compresor de 25 L, Truper
8. lija para madera 100, 3M
9. lija para madera 150, 3M
10. lija para metal 220, 3M
11. disco de lija 4 1/2 pulgadas, 3M
12. broca escalonada, Truper
13. juego de brocas de 13 piezas, Truper
14. pintura vinílica blanca de 4 L, Berel
15. pintura vinílica blanca de 19 L, Berel
16. esmalte negro de 1 L, Berel
17. esmalte rojo de 1 L, Berel
18. sellador acrílico de 4 L, Berel
19. barniz transparente de 1 L, Berel
20. silicón transparente de 300 ml, 3M
21. silicón blanco de 300 ml, 3M
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 8 a 10 solo en el grano impreso, 14 y 15 solo en tamaño de la cubeta, 16 y 17 solo en color, 20 y 21 solo en color, 2 y 3 en forma.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```

## Lote 21-H (130 a 150)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 7 columnas por 3 filas, 21 celdas iguales, sin líneas visibles.
Exactamente 21 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. espuma expansiva de 500 ml, 3M
2. resistol para madera de 500 g, Resistol
3. brocha de cerda de 3 pulgadas, Truper
4. rodillo de felpa de 9 pulgadas, Truper
5. manguera de jardín 1/2 pulgada x 15 m, Truper
6. aspersor de jardín, Truper
7. pala de punta, Truper
8. azadón, Truper
9. rastrillo de jardín, Truper
10. tijera para podar, Truper
11. candado de latón de 40 mm, Hermex
12. candado de acero de 50 mm, Hermex
13. bisagra de 3 1/2 pulgadas, Hermex
14. bisagra de 4 pulgadas, Hermex
15. pasador de 3 pulgadas, Hermex
16. cerradura de pomo, Hermex
17. tornillo hexagonal 5/16 x 2 pulgadas, Truper
18. tornillo hexagonal 1/2 x 3 pulgadas, Truper
19. tornillo milimétrico 8 x 40, Truper
20. tuerca hexagonal 3/8, Truper
21. tuerca hexagonal 5/16, Truper
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 11 y 12 en tamaño y material, 13 y 14 solo en tamaño, 17 y 18 en diámetro y largo, 20 y 21 en diámetro.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```

## Lote 12-C (151 a 162)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 6 columnas por 2 filas, 12 celdas iguales, sin líneas visibles.
Exactamente 12 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. tuerca de seguridad 3/8, Truper
2. rondana plana 3/8, Truper
3. rondana de presión 5/16, Truper
4. pija pinta 1 pulgada, Truper
5. pija pinta 3 pulgadas, Truper
6. pija para tablaroca 1 pulgada, Truper
7. pija para tablaroca 1 5/8 pulgadas, Truper
8. tornillo para madera 3 pulgadas, Truper
9. tornillo para madera 4 pulgadas, Truper
10. tirafondo 1/4 x 3 pulgadas, Truper
11. espárrago 3/8 x 1 m, Truper
12. birlo 3/8 x 4 pulgadas, Truper
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 1 y 2 en forma, 2 y 3 en el corte, 4 y 5 solo en largo, 6 y 7 solo en largo, 8 y 9 solo en largo, 11 y 12 en rosca completa contra parcial.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```

## Lote 21-I (163 a 183)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 7 columnas por 3 filas, 21 celdas iguales, sin líneas visibles.
Exactamente 21 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. arpón para muro 1/4, Truper
2. clavo de acero 3 pulgadas, Truper
3. clavo de acero 4 pulgadas, Truper
4. tubo CPVC 1/2 pulgada, tramo de 6 m, Nacobre
5. codo CPVC 1/2 pulgada x 90 grados, Nacobre
6. tee CPVC 1/2 pulgada, Nacobre
7. cople CPVC 1/2 pulgada, Nacobre
8. pegamento CPVC 125 ml, Nacobre
9. tubo galvanizado 1/2 pulgada, tramo de 6 m, Nacobre
10. codo galvanizado 1/2 pulgada x 90 grados, Nacobre
11. tee galvanizada 1/2 pulgada, Nacobre
12. cople galvanizado 1/2 pulgada, Nacobre
13. niple galvanizado 1/2 pulgada x 10 cm, Nacobre
14. válvula de compuerta 1/2 pulgada, Foset
15. válvula de globo 1/2 pulgada, Foset
16. válvula check 1/2 pulgada, Foset
17. reducción PVC de 3/4 a 1/2 pulgada, Foset
18. unión universal PVC 1/2 pulgada, Foset
19. manguera de gas 1/2 pulgada x 1 m, Foset
20. llave de paso para gas 1/2 pulgada, Foset
21. tanque Rotoplas de 1100 L, Rotoplas
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 2 y 3 solo en largo, 4 y 9 en material y color, 5 y 10 en material, 6 y 11 en material, 7 y 12 en material, 10 a 13 en la forma de cada pieza, 14, 15 y 16 en el cuerpo de la válvula.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```

## Lote 21-J (184 a 204)

```text
Lámina de catálogo de tlapalería mexicana, 21:9, fondo blanco puro #FFFFFF.
Cuadrícula de 7 columnas por 3 filas, 21 celdas iguales, sin líneas visibles.
Exactamente 21 productos, uno por celda, en orden de lectura (izquierda a derecha, arriba a abajo):
1. bomba centrífuga de 1/2 HP, Truper
2. presurizador de 1/4 HP, Truper
3. faja de seguridad, Truper
4. rodillera, Truper
5. botas de seguridad, Truper
6. careta facial, Truper
7. goggles de soldador, Truper
8. respirador con filtro, 3M
9. mascarilla N95, 3M
10. impermeable para lluvia, Truper
11. mandil de carnaza, Truper
12. conos de señalamiento, Truper
13. cincel plano 3/4 pulgada, Truper
14. cincel de punta 3/4 pulgada, Truper
15. barreta de 30 pulgadas, Truper
16. maceta de goma, Truper
17. serrucho de costilla 22 pulgadas, Truper
18. escuadra de 12 pulgadas, Truper
19. llave stilson 14 pulgadas, Urrea
20. llave inglesa 12 pulgadas, Urrea
21. cortapernos 14 pulgadas, Urrea
Cada producto va completo y centrado en su celda, vista frontal o tres cuartos, escala relativa real entre productos, luz de estudio uniforme, sin sombra dura.
Estos pares deben verse distintos: 1 y 2 en tamaño y carcasa, 7 y 6 en forma, 8 y 9 en cobertura, 13 y 14 solo en la punta, 19, 20 y 21 en la mordaza.
Si el producto lleva medida o marca impresa, debe decir exactamente la medida de la lista.
Conserva la etiqueta y la marca tal como se imprimen en el producto; no agregues ningún otro texto ni logotipo fuera de él.
No inventes productos, no repitas, no omitas ninguno, no pongas dos en una celda.
Sin marca de agua, sin bordes, sin números de celda.
```
