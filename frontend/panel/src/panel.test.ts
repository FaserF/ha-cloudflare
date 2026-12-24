import { describe, expect, it } from "vitest";
import { resolveInitialPanelRoute, type HaRepoMeta } from "@faserf/ha-ui";
import { renderCustomView } from "./views/custom-view";

const mockMeta = {
  name: "Cloudflare",
  domain: "cloudflare",
  version: "10.0.0",
  readmeSections: [],
  panelConfig: { customSubpage: { label: "Cloudflare Edge" } },
} as unknown as HaRepoMeta;

describe("ha-cloudflare", () => {
  it("resolves initial panel route", () => {
    expect(resolveInitialPanelRoute({ startTab: "overview" }, "")).toEqual({
      tab: "overview",
      sysTab: "config",
    });
  });

  it("renders empty state via renderAsyncView when no entities loaded", () => {
    const tpl = renderCustomView(mockMeta, undefined, {
      entities: [],
      devices: {},
      query: "",
      platformFilter: "all",
      expandedEntityIds: {},
    });
    expect(tpl.values.length).toBeGreaterThan(0);
  });

  it("renders ready flagship edge panel when entities exist", () => {
    const hass = {
      states: {
        "sensor.cf_requests": { entity_id: "sensor.cf_requests", state: "12500", attributes: { friendly_name: "Requests" } },
        "sensor.cf_bandwidth_bytes": { entity_id: "sensor.cf_bandwidth_bytes", state: "52428800", attributes: { friendly_name: "Bandwidth" } },
        "switch.cf_dev_mode": { entity_id: "switch.cf_dev_mode", state: "off", attributes: { friendly_name: "Dev Mode" } },
      },
    };
    const tpl = renderCustomView(mockMeta, hass as never, {
      entities: [
        { entity_id: "sensor.cf_requests", name: "Requests" },
        { entity_id: "sensor.cf_bandwidth_bytes", name: "Bandwidth" },
        { entity_id: "switch.cf_dev_mode", name: "Dev Mode" },
      ] as never,
      devices: {},
      query: "",
      platformFilter: "all",
      expandedEntityIds: {},
    });
    expect(tpl.values.length).toBeGreaterThan(0);
  });
});
