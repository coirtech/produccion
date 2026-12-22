# Módulo: Múltiples Fechas de Caducidad por Lote y Trazabilidad en Fabricación (`lot_multi_expiry_mrp`)

Módulo adaptado para **Odoo 19 (`19.0`) en Odoo.sh** (`stock` + `product_expiry` + `mrp`) que implementa el control de inventario por la combinación única **`Producto + Lote + Fecha de caducidad`** para cualquier producto que tenga habilitada la fecha de caducidad.

## Qué resuelve
1. **Identificador único de stock (`Producto + Lote + Fecha de caducidad`):**
   - Si un producto tiene activada la casilla **Fecha de caducidad** (seguimiento por lotes), cada recepción separa o acumula existencias según coincidan exactamente el código de lote y la fecha de caducidad.
   - Si entran dos recepciones del mismo lote (por ejemplo, `x-1`) con fechas distintas (`10/12/2026` y `25/01/2027`), crea saldos separados sin sobrescribir la fecha anterior.
   - Si el producto **no** usa fecha de caducidad (o usa números de serie únicos), sigue operando con la lógica tradicional.

2. **Selección en la Orden de Fabricación (FEFO + Auto-selección):**
   - En la pestaña **Componentes** de la Orden de Fabricación (`<list>` en Odoo 19) se habilitan las columnas **Lote** y **Fecha de Caducidad**:
     - Primero seleccionas el **Lote** (solo muestra lotes con stock disponible).
     - Luego seleccionas la **Fecha de Caducidad** disponible de ese lote (muestra cada fecha con su cantidad disponible, ordenada automáticamente por **FEFO**: próxima a vencer primero).
     - Si el lote tiene una sola fecha con stock, se selecciona automáticamente.
   - Al reservar o cerrar la orden, el descuento se aplica estrictamente sobre el saldo de `Producto + Lote + Fecha de caducidad`.

3. **Trazabilidad completa en Orden de Fabricación, Kardex y Devoluciones:**
   - Se persiste la referencia exacta del registro de stock (`lot_id`), además del par inmutable **`lot_code_ref` + `consumed_expiration_date`** y el **`finished_lot_trace_id`** (lote de producto terminado donde se consumió) tanto en el detalle de la Orden de Fabricación como en el **Kardex / Historial de Movimientos**.
   - En cancelaciones, devoluciones o desconstrucciones (`mrp.unbuild`), el stock regresa exactamente al saldo de `Producto + Lote + Fecha de caducidad` original.

## Despliegue en Odoo.sh (Odoo 19)
1. Descomprime el archivo `.zip` para obtener la carpeta `lot_multi_expiry_mrp`.
2. Sube la carpeta `lot_multi_expiry_mrp` a la **raíz de tu repositorio de GitHub** conectado a Odoo.sh (recomendado primero en una rama de **Staging** o **Development**):
   - Desde la web de GitHub: **Add file -> Upload files**, arrastra la carpeta `lot_multi_expiry_mrp` completa y haz **Commit changes**.
   - O por Git local: copia `lot_multi_expiry_mrp` al repositorio, ejecuta `git add lot_multi_expiry_mrp && git commit -m "Add lot_multi_expiry_mrp for Odoo 19" && git push`.
3. Espera a que Odoo.sh termine el build automático en verde.
4. Entra a tu instancia desde Odoo.sh, activa el modo desarrollador y ve a **Aplicaciones -> Actualizar lista de aplicaciones**.
5. Busca `lot_multi_expiry_mrp` y haz clic en **Instalar**.
