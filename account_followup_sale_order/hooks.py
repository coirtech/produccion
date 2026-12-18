import logging
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def _get_env(args):
    if len(args) == 1 and hasattr(args[0], "cr"):
        return args[0]
    return api.Environment(args[0], SUPERUSER_ID, {})


def _setup_dynamic_followup_views(env):
    IrUiView = env["ir.ui.view"].sudo()

    # 1. Si existe una vista de account_followup con unreconciled_aml_ids, insertar bloque agrupado arriba
    target_form_view = False
    views = IrUiView.search([
        ("model", "=", "res.partner"),
        ("type", "=", "form"),
        ("arch_db", "ilike", "unreconciled_aml_ids"),
    ], order="priority asc, id asc")

    for v in views:
        if "account_followup" in (v.xml_id or ""):
            target_form_view = v
            break
    if not target_form_view and views:
        target_form_view = views[0]

    existing_form_inh = IrUiView.search([
        ("name", "=", "res.partner.followup.form.dynamic.inherit.so"),
        ("model", "=", "res.partner"),
    ], limit=1)

    if target_form_view:
        wizard_action = env.ref(
            "account_followup_sale_order.action_open_followup_so_filter_wizard",
            raise_if_not_found=False,
        )
        button_wizard_xml = ""
        if wizard_action:
            button_wizard_xml = (
                f'<button name="{wizard_action.id}" type="action" '
                f'string="Ver solo OV con saldo abierto" icon="fa-filter" '
                f'class="btn-secondary btn-sm"/>'
            )

        arch = f"""<?xml version="1.0"?>
<data>
    <xpath expr="//field[@name='unreconciled_aml_ids']" position="before">
        <div class="o_followup_so_filters_box mb-3 p-3 border rounded bg-light">
            <div class="fw-bold mb-2">Estado de Cuenta agrupado por Moneda y Orden de Venta</div>
            <group>
                <group>
                    <field name="followup_filter_so_id"
                           options="{{'no_create': True}}"
                           placeholder="Todas las Órdenes de Venta"/>
                </group>
                <group>
                    <field name="followup_filter_po_ref"
                           placeholder="Buscar por OC del cliente..."/>
                </group>
            </group>
            <div class="d-flex flex-wrap gap-2 mb-3">
                {button_wizard_xml}
                <button name="action_print_so_grouped_statement_pdf"
                        type="object"
                        string="Imprimir PDF por OV"
                        icon="fa-print"
                        class="btn-primary btn-sm"/>
                <button name="action_clear_followup_so_filters"
                        type="object"
                        string="Limpiar filtros"
                        icon="fa-times"
                        class="btn-link btn-sm"
                        invisible="not followup_filter_so_id and not followup_filter_po_ref"/>
            </div>
            <field name="followup_grouped_html" readonly="1"/>
        </div>
        <separator string="Detalle de apuntes contables"/>
    </xpath>
</data>"""
        vals = {
            "name": "res.partner.followup.form.dynamic.inherit.so",
            "model": "res.partner",
            "type": "form",
            "inherit_id": target_form_view.id,
            "priority": 99,
            "arch_base": arch,
            "active": True,
        }
        try:
            with env.cr.savepoint():
                if existing_form_inh:
                    existing_form_inh.write(vals)
                else:
                    IrUiView.create(vals)
                _logger.info(
                    "account_followup_sale_order: Vista de seguimiento enganchada a ID %s",
                    target_form_view.id,
                )
        except Exception as exc:
            _logger.warning(
                "account_followup_sale_order: Se omitió enganche dinámico de formulario (%s). "
                "La pestaña 'Estado de Cuenta por OV' sigue activa.",
                exc,
            )

    # 2. Enganchar dinámicamente plantilla QWeb de PDF de account_followup si tiene tabla
    qviews = IrUiView.search([
        ("type", "=", "qweb"),
        ("key", "ilike", "account_followup.%"),
        ("arch_db", "ilike", "<table"),
    ], order="id asc")

    target_qweb = False
    for qv in qviews:
        if "followup" in (qv.key or ""):
            target_qweb = qv
            break

    existing_qweb_inh = IrUiView.search([
        ("name", "=", "account_followup.qweb.dynamic.inherit.so"),
        ("type", "=", "qweb"),
    ], limit=1)

    if target_qweb:
        qweb_arch = """<?xml version="1.0"?>
<data>
    <xpath expr="(//table)[1]" position="replace">
        <t t-set="so_partner" t-value="partner or doc or o or (docs and docs[:1])"/>
        <t t-if="so_partner">
            <t t-set="partner" t-value="so_partner"/>
            <t t-set="currency_groups" t-value="so_partner._get_followup_grouped_by_currency_and_so()"/>
            <t t-call="account_followup_sale_order.followup_grouped_screen_table"/>
        </t>
    </xpath>
</data>"""
        qvals = {
            "name": "account_followup.qweb.dynamic.inherit.so",
            "type": "qweb",
            "inherit_id": target_qweb.id,
            "priority": 99,
            "arch_base": qweb_arch,
            "active": True,
        }
        try:
            with env.cr.savepoint():
                if existing_qweb_inh:
                    existing_qweb_inh.write(qvals)
                else:
                    IrUiView.create(qvals)
                _logger.info(
                    "account_followup_sale_order: Plantilla PDF enganchada a %s",
                    target_qweb.key,
                )
        except Exception as exc:
            _logger.warning(
                "account_followup_sale_order: Se omitió enganche QWeb dinámico (%s). "
                "El reporte PDF dedicado 'Estado de Cuenta por OV' sigue activo.",
                exc,
            )


def post_init_hook(*args):
    env = _get_env(args)
    _setup_dynamic_followup_views(env)


def uninstall_hook(*args):
    env = _get_env(args)
    IrUiView = env["ir.ui.view"].sudo()
    dyn_views = IrUiView.with_context(active_test=False).search([
        ("name", "in", [
            "res.partner.followup.form.dynamic.inherit.so",
            "account_followup.qweb.dynamic.inherit.so",
        ])
    ])
    if dyn_views:
        dyn_views.unlink()
