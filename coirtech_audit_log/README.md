# COIRTECH | Auditoría de Usuarios (`coirtech_audit_log` v19.0.1.2.0)

Módulo optimizado para **Odoo 19 (Odoo.sh)** con soporte multi-empresa, almacenamiento ligero `JSONB` e inmutabilidad estricta.

## Novedades en esta versión
- **Consolidación inteligente:** Agrupa en una sola línea las acciones consecutivas del mismo usuario sobre el mismo documento dentro de la ventana configurada (por defecto 60 segundos), desglosando cada proceso dentro del detalle.
- **Campos en Español:** Traducción automática mediante `fields_get()` usando el idioma Español activo en Odoo.
- **Descarga en PDF:** Botón **Descargar PDF** dentro de cada movimiento y opción **Imprimir -> Reporte de Auditoría (PDF)** al seleccionar múltiples registros en la lista.
- **Activar / Pausar a voluntad:** Menú **Auditoría -> Configuración -> Activar / Pausar Registro**, dejando constancia de seguridad al pausar o reactivar.

## Actualización en Odoo 19.sh
1. Descomprime el ZIP y reemplaza la carpeta `coirtech_audit_log` en tu rama de Staging en Git.
2. Haz `git add coirtech_audit_log && git commit -m "Update COIRTECH Audit Log v1.2" && git push`.
3. En Odoo, ve a **Aplicaciones**, busca **COIRTECH | Auditoría de Usuarios** y haz clic en **Actualizar (Upgrade)**.
