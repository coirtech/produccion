/** @odoo-module **/

import { AccountReportFilters } from "@account_reports/components/account_report/filters/filters";
import { patch } from "@web/core/utils/patch";

patch(AccountReportFilters.prototype, {
    getSaleOrderSelectorProps() {
        const resIds = this.controller.options.sale_order_ids || [];
        const domain = this.controller.options.sale_order_selector_domain || [];
        if (typeof this.getMultiRecordSelectorProps === "function") {
            const baseProps = this.getMultiRecordSelectorProps("sale.order", "sale_order_ids");
            return {
                ...baseProps,
                domain,
            };
        }
        return {
            resModel: "sale.order",
            resIds,
            domain,
            update: (ids) => this._applySaleOrderOption("sale_order_ids", ids),
        };
    },

    getPurchaseOrderSelectorProps() {
        const resIds = this.controller.options.purchase_order_ids || [];
        const domain = this.controller.options.purchase_order_selector_domain || [];
        if (typeof this.getMultiRecordSelectorProps === "function") {
            const baseProps = this.getMultiRecordSelectorProps("purchase.order", "purchase_order_ids");
            return {
                ...baseProps,
                domain,
            };
        }
        return {
            resModel: "purchase.order",
            resIds,
            domain,
            update: (ids) => this._applySaleOrderOption("purchase_order_ids", ids),
        };
    },

    hasActiveOrderFilters() {
        const soIds = this.controller.options.sale_order_ids || [];
        const poIds = this.controller.options.purchase_order_ids || [];
        const text = (this.controller.options.so_po_search || "").trim();
        return Boolean(soIds.length || poIds.length || text);
    },

    getSaleOrderFilterSummary() {
        const mode = this.controller.options.order_filter_mode || "both";
        const soNames = this.controller.options.selected_sale_order_names || [];
        const poNames = this.controller.options.selected_purchase_order_names || [];
        const text = (this.controller.options.so_po_search || "").trim();

        const allNames = [...soNames, ...poNames];
        const parts = [];
        if (allNames.length === 1) {
            parts.push(allNames[0]);
        } else if (allNames.length === 2) {
            parts.push(`${allNames[0]}, ${allNames[1]}`);
        } else if (allNames.length > 2) {
            parts.push(`${allNames[0]}, ${allNames[1]} (+${allNames.length - 2})`);
        }
        if (text) {
            parts.push(`"${text}"`);
        }

        if (parts.length) {
            return `Orden: ${parts.join(" | ")}`;
        }
        if (mode === "sale") {
            return "Órdenes de Venta";
        }
        if (mode === "purchase") {
            return "Órdenes de Compra";
        }
        return "Órdenes (OV / OC)";
    },

    async _applySaleOrderOption(optionKey, optionValue) {
        if (typeof this.filterClicked === "function") {
            await this.filterClicked({ optionKey, optionValue, reload: true });
        } else if (this.controller && typeof this.controller.updateOption === "function") {
            await this.controller.updateOption(optionKey, optionValue, true);
        }
    },

    async toggleOnlyOpenSaleOrders() {
        const nextVal = !this.controller.options.only_open_sale_orders;
        await this._applySaleOrderOption("only_open_sale_orders", nextVal);
    },

    async toggleShowOrdersInPdf() {
        const nextVal = !this.controller.options.show_orders_in_pdf;
        await this._applySaleOrderOption("show_orders_in_pdf", nextVal);
    },

    async onSoPoSearchKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            await this._applySaleOrderOption("so_po_search", ev.target.value.trim());
        }
    },

    async onSoPoSearchChange(ev) {
        await this._applySaleOrderOption("so_po_search", ev.target.value.trim());
    },

    async clearSaleOrderFilters() {
        if (this.controller && typeof this.controller.updateOption === "function") {
            await this.controller.updateOption("so_po_search", "", false);
            await this.controller.updateOption("purchase_order_ids", [], false);
            await this.controller.updateOption("sale_order_ids", [], true);
        } else {
            await this._applySaleOrderOption("so_po_search", "");
            await this._applySaleOrderOption("purchase_order_ids", []);
            await this._applySaleOrderOption("sale_order_ids", []);
        }
    },

    async openDividedPartnerStatement(mode) {
        const partnerIds = this.controller.options.partner_ids || [];
        if (partnerIds.length !== 1) {
            return;
        }
        const orm = this.env.services.orm;
        const actionService = this.env.services.action;
        if (!orm || !actionService) {
            return;
        }
        const action = await orm.call(
            "res.partner",
            "action_open_divided_from_report",
            [
                [partnerIds[0]],
                mode,
                this.controller.options.sale_order_ids || [],
                this.controller.options.purchase_order_ids || [],
                this.controller.options.so_po_search || "",
            ]
        );
        if (action) {
            await actionService.doAction(action);
        }
    },
});
