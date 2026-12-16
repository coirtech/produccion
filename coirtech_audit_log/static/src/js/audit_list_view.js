/** @odoo-module **/

import { registry } from "@web/core/registry";
import { listView } from "@web/views/list/list_view";
import { ListRenderer } from "@web/views/list/list_renderer";
import { useService } from "@web/core/utils/hooks";
import { onWillStart, onWillUpdateProps, useState } from "@odoo/owl";

export class CoirtechAuditListRenderer extends ListRenderer {
    static template = "coirtech_audit_log.AuditListRenderer";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.auditKpiState = useState({
            total_moves: 0,
            active_users: 0,
            deletions: 0,
            audit_enabled: true,
        });

        onWillStart(async () => {
            await this._loadAuditKpis(this.props);
        });

        onWillUpdateProps(async (nextProps) => {
            await this._loadAuditKpis(nextProps);
        });
    }

    async _loadAuditKpis(props) {
        try {
            const domain =
                props.list?.domain ||
                props.list?.model?.root?.domain ||
                [];
            const data = await this.orm.call("audit.log", "get_audit_kpis", [domain]);
            if (data) {
                this.auditKpiState.total_moves = data.total_moves || 0;
                this.auditKpiState.active_users = data.active_users || 0;
                this.auditKpiState.deletions = data.deletions || 0;
                this.auditKpiState.audit_enabled = data.audit_enabled !== false;
            }
        } catch {
            // Silencioso en caso de recarga de sesión
        }
    }
}

export const coirtechAuditListView = {
    ...listView,
    Renderer: CoirtechAuditListRenderer,
};

registry.category("views").add("coirtech_audit_list", coirtechAuditListView);
