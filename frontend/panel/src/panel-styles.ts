import { css } from "lit";

export const cloudflarePanelStyles = css`
  .cf-stack { display: flex; flex-direction: column; gap: var(--space-4, 16px); }
  .cf-kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    grid-auto-rows: 1fr;
    gap: var(--space-3, 12px);
    align-items: stretch;
  }
  .cf-kpi-grid > *, .cf-kpi-grid .ha-bento-card {
    height: 100%;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  .cf-split-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
    gap: var(--space-3, 12px);
  }
  .cf-section-title {
    margin: 0 0 var(--space-2, 8px);
    font-size: 0.78rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--muted);
  }
  .cf-card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--radius-lg, 14px);
    padding: var(--space-4, 16px);
  }
  .cf-actions-row { display: flex; flex-wrap: wrap; gap: var(--space-2, 8px); }
  .cf-btn {
    border: 1px solid var(--ha-ui-glass-border, var(--faserf-border, var(--line)));
    background: var(--ha-ui-glass-bg, var(--faserf-surface-2, var(--surface)));
    color: var(--faserf-text, var(--ink));
    border-radius: var(--radius-full, 999px);
    padding: 7px 14px;
    font-size: 0.8rem;
    font-weight: 600;
    cursor: pointer;
    transition: transform 140ms ease, border-color 140ms ease;
  }
  .cf-btn:hover:not(:disabled) { transform: translateY(-1px); border-color: var(--accent); }
  .cf-btn:focus-visible {
    outline: 2px solid var(--faserf-focus-ring, var(--accent));
    outline-offset: 2px;
  }
  .cf-btn:disabled { opacity: 0.45; cursor: not-allowed; }
  .cf-btn-primary {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--accent-ink, var(--surface));
  }
  .cf-btn-primary:hover:not(:disabled) { filter: brightness(1.06); }
  @media (prefers-reduced-motion: reduce) {
    .cf-btn,
    .ha-tab-enter {
      transition: none !important;
      animation: none !important;
    }
    .cf-btn:hover:not(:disabled) { transform: none; }
  }
  .cf-entity-list { display: flex; flex-direction: column; gap: var(--space-2, 8px); }
  .cf-entity-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: var(--space-3, 12px);
    padding: 9px 12px;
    border-radius: var(--radius-md, 10px);
    background: var(--surface-2, var(--surface));
    border: 1px solid var(--line);
  }
  .cf-entity-meta { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .cf-entity-name {
    font-size: 0.84rem;
    font-weight: 600;
    color: var(--ink);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .cf-entity-id {
    font-size: 0.72rem;
    font-family: var(--font-mono, monospace);
    color: var(--muted);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .cf-entity-val {
    display: flex;
    align-items: center;
    gap: var(--space-2, 8px);
    font-size: 0.84rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .cf-muted { font-size: 0.82rem; color: var(--muted); margin: 0; }
  .cf-feedback { font-size: 0.78rem; color: var(--ok); margin: var(--space-2, 8px) 0 0; }
  .cf-feedback-err { color: var(--err); }
  svg text { fill: currentColor !important; }
  :host {
    --faserf-text: currentColor;
    --faserf-text-muted: currentColor;
  }
`;
