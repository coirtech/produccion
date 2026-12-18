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

    getSaleOrderFilterSummary() {
        const names = this.controller.options.selected_sale_order_names || [];
        const text = (this.controller.options.so_po_search || "").trim();
        const parts = [];
        if (names.length === 1) {
            parts.push(names[0]);
        } else if (names.length === 2) {
            parts.push(`${names[0]}, ${names[1]}`);
        } else if (names.length > 2) {
            parts.push(`${names[0]}, ${names[1]} (+${names.length - 2})`);
        }
        if (text) {
            parts.push(`"${text}"`);
        }
        return parts.length ? `OV/OC: ${parts.join(" | ")}` : "Órdenes de Venta";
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
            await this.controller.updateOption("sale_order_ids", [], true);
        } else {
            await this._applySaleOrderOption("so_po_search", "");
            await this._applySaleOrderOption("sale_order_ids", []);
        }
    },
});
