# Módulo: Múltiples Fechas de Caducidad por Lote y Trazabilidad en Fabricación (`lot_multi_expiry_mrp`)

Módulo adaptado para **Odoo 19 (`19.0.1.0.1`) en Odoo.sh** (`stock` + `product_expiry` + `mrp`) que implementa el control de inventario por la combinación única **`Producto + Lote + Fecha de caducidad`** para cualquier producto que tenga habilitada la fecha de caducidad.

## Qué incluye esta versión (`19.0.1.0.1`)
- **Fix Odoo 19 `mrp.production`:** Se eliminó la dependencia `@api.depends` sobre `lot_producing_id` (campo reemplazado en Odoo 19 por `lot_producing_ids` / líneas de producto terminado en `move_finished_ids`), registrando automáticamente `finished_lot_trace_id` al cerrar los movimientos de fabricación (`_action_done`) y en el `post_init_hook`.
- **Sincronización limpia en Orden de Fabricación:** Permite preseleccionar Lote + Fecha de Caducidad desde estado Borrador o Confirmado, aplicando la reserva exacta sobre `stock.move.line` al confirmar/asignar y al producir.
- **Vistas `<list>` y caché OWL/ORM (`@api.depends_context`)** ajustadas a Odoo 19.
