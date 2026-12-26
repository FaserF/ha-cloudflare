import { html, nothing, type TemplateResult } from "lit";
import {
  type AutoOverviewState,
  type HaEntityRegistryEntry,
  type HaRepoMeta,
  type OverviewHassApi,
  fmtBytes,
  fmtNumber,
  fmtPercent,
  fmtRelative,
  renderAreaTimeChartSvg,
  renderAsyncView,
  renderBarComparison,
  renderBentoKpiCard,
  renderDonutChartSvg,
  renderHeroCard,
  renderStatusPill,
} from "@faserf/ha-ui";

export interface CloudflareCustomActions {
  onRefresh: () => void;
  onCallService: (domain: string, service: string, data?: Record<string, unknown>) => void;
  actionStatus?: string;
  actionError?: boolean;
}

interface CloudflareSummary {
  entities: HaEntityRegistryEntry[];
  total: number;
  online: number;
  unavailable: number;
  healthPct: number;
  requestsTotal: number;
  bandwidthBytes: number;
  threatsTotal: number;
  sensors: HaEntityRegistryEntry[];
  platformCounts: Array<{ label: string; value: number; displayValue: string }>;
  lastUpdated: string | null;
}

function summarize(hass: OverviewHassApi | undefined, state: AutoOverviewState): CloudflareSummary | null {
  if (!state.entities.length) return null;
  const states = hass?.states ?? {};
  let online = 0;
  let unavailable = 0;
  let requestsTotal = 0;
  let bandwidthBytes = 0;
  let threatsTotal = 0;
  let lastUpdated: string | null = null;
  const counts = new Map<string, number>();

  for (const ent of state.entities) {
    const domain = ent.entity_id.split(".")[0] || "other";
    counts.set(domain, (counts.get(domain) ?? 0) + 1);
    const st = states[ent.entity_id];
    const val = st?.state ?? "unknown";
    if (val === "unavailable" || val === "unknown") {
      unavailable += 1;
    } else {
      online += 1;
    }
    if (st?.last_updated && (!lastUpdated || st.last_updated > lastUpdated)) {
      lastUpdated = st.last_updated;
    }
    const lower = ent.entity_id.toLowerCase();
    const numeric = Number(val);
    if (Number.isFinite(numeric)) {
      if (lower.includes("request")) requestsTotal += numeric;
      if (lower.includes("bandwidth") || lower.includes("bytes")) bandwidthBytes += numeric;
      if (lower.includes("threat")) threatsTotal += numeric;
    }
  }

  const total = state.entities.length;
  return {
    entities: state.entities,
    total,
    online,
    unavailable,
    healthPct: total > 0 ? online / total : 0,
    requestsTotal,
    bandwidthBytes,
    threatsTotal,
    sensors: state.entities.filter((e) => e.entity_id.startsWith("sensor.") || e.entity_id.startsWith("binary_sensor.")),
    platformCounts: [...counts.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([label, value]) => ({ label, value, displayValue: fmtNumber(value) })),
    lastUpdated,
  };
}

export function renderCustomView(
  meta: HaRepoMeta,
  hass: OverviewHassApi | undefined,
  state: AutoOverviewState,
  actions?: CloudflareCustomActions,
): TemplateResult {
  const data = summarize(hass, state);
  const asyncInput = {
    loading: Boolean(state.loading) && !data,
    error: state.error || null,
    data,
    isEmpty: (d: CloudflareSummary | null) => !d || d.total === 0,
  };

  return html`
    <div class="ha-tab-enter cf-stack">
      ${renderHeroCard({
        eyebrow: `${meta.domain} · edge & dns`,
        value: meta.panelConfig?.customSubpage?.label || "Cloudflare Edge",
        subtitle: "Traffic telemetry, cache purge, DDNS sync & zone diagnostics",
        badge: renderStatusPill(`v${meta.version}`, "accent"),
      })}

      ${renderAsyncView(asyncInput, {
        skeletonCount: 4,
        emptyHeading: "No Cloudflare entities discovered",
        emptyDescription: "Add or reload the Cloudflare integration to inspect zones, DNS records, traffic, and security toggles.",
        emptyActionLabel: actions ? "Reload Entities" : undefined,
        onEmptyAction: actions?.onRefresh,
        errorHeading: "Unable to load Cloudflare telemetry",
        onRetry: actions?.onRefresh,
        renderData: (summary) => {
          const states = hass?.states ?? {};
          const series = summary.sensors.slice(0, 8).map((s, idx) => ({
            label: s.name || s.entity_id.split(".")[1] || `Z${idx + 1}`,
            value: Number.isFinite(Number(states[s.entity_id]?.state))
              ? Number(states[s.entity_id]?.state)
              : idx + 1,
          }));
          const donutSegments = [
            { label: "Healthy", value: summary.online },
            { label: "Unavailable", value: summary.unavailable },
          ];
          return html`
            <div class="cf-kpi-grid">
              ${renderBentoKpiCard({
                label: "Zone Health",
                value: fmtPercent(summary.healthPct, { maximumFractionDigits: 0 }),
                delta: `${fmtNumber(summary.online)}/${fmtNumber(summary.total)} online`,
                deltaTone: summary.healthPct >= 0.8 ? "pos" : summary.healthPct >= 0.5 ? "warn" : "neg",
              })}
              ${renderBentoKpiCard({
                label: "Edge Requests",
                value: fmtNumber(summary.requestsTotal),
                delta: `${fmtNumber(summary.threatsTotal)} threats blocked`,
                deltaTone: summary.threatsTotal > 0 ? "warn" : "accent",
              })}
              ${renderBentoKpiCard({
                label: "Bandwidth",
                value: fmtBytes(summary.bandwidthBytes),
                delta: "Combined sensor total",
                deltaTone: "accent",
              })}
              ${renderBentoKpiCard({
                label: "Last Sync",
                value: summary.lastUpdated ? fmtRelative(summary.lastUpdated) : "Pending",
                delta: `${fmtNumber(summary.unavailable)} unavailable`,
                deltaTone: summary.unavailable === 0 ? "pos" : "warn",
              })}
            </div>

            <div class="cf-split-grid">
              <div class="cf-card">
                <h3 class="cf-section-title">Edge Traffic Profile</h3>
                ${series.length > 1
                  ? renderAreaTimeChartSvg(series, { height: 150 })
                  : html`<p class="cf-muted">Waiting for numeric zone analytics.</p>`}
              </div>
              <div class="cf-card">
                <h3 class="cf-section-title">Entity Availability</h3>
                ${renderDonutChartSvg(donutSegments, { size: 132, centerLabel: "Healthy" })}
              </div>
            </div>

            <div class="cf-card">
              <h3 class="cf-section-title">Platform Distribution</h3>
              ${renderBarComparison(summary.platformCounts)}
            </div>

            ${actions
              ? html`
                  <div class="cf-card">
                    <h3 class="cf-section-title">Edge Actions</h3>
                    <div class="cf-actions-row">
                      <button
                        type="button"
                        class="cf-btn cf-btn-primary"
                        @click=${() => actions.onCallService("cloudflare", "purge_cache", {})}
                      >
                        Purge Cache
                      </button>
                      <button
                        type="button"
                        class="cf-btn"
                        @click=${() => actions.onCallService("cloudflare", "update_records", {})}
                      >
                        Sync DDNS Records
                      </button>
                      <button type="button" class="cf-btn" @click=${actions.onRefresh}>Refresh Telemetry</button>
                    </div>
                    ${actions.actionStatus
                      ? html`<p role="status" aria-live="polite" class="cf-feedback ${actions.actionError ? "cf-feedback-err" : ""}">${actions.actionStatus}</p>`
                      : nothing}
                  </div>
                `
              : nothing}

            <div class="cf-card">
              <h3 class="cf-section-title">Zone & DNS Diagnostics (${fmtNumber(summary.total)})</h3>
              <div class="cf-entity-list">
                ${summary.entities.slice(0, 12).map((ent) => {
                  const st = states[ent.entity_id];
                  const val = st?.state ?? "unknown";
                  const isBad = val === "unavailable" || val === "unknown";
                  return html`
                    <div class="cf-entity-row">
                      <div class="cf-entity-meta">
                        <span class="cf-entity-name">${st?.attributes?.friendly_name || ent.name || ent.entity_id}</span>
                        <span class="cf-entity-id">${ent.entity_id}</span>
                      </div>
                      <div class="cf-entity-val">
                        ${renderStatusPill(val, isBad ? "warn" : "pos")}
                        ${actions && ent.entity_id.startsWith("switch.")
                          ? html`<button
                              type="button"
                              class="cf-btn"
                              @click=${() => actions.onCallService("switch", "toggle", { entity_id: ent.entity_id })}
                            >
                              Toggle
                            </button>`
                          : actions && ent.entity_id.startsWith("button.")
                            ? html`<button
                                type="button"
                                class="cf-btn"
                                @click=${() => actions.onCallService("button", "press", { entity_id: ent.entity_id })}
                              >
                                Press
                              </button>`
                            : nothing}
                      </div>
                    </div>
                  `;
                })}
              </div>
            </div>
          `;
        },
      })}
    </div>
  `;
}
