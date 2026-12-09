// Data layer for the Mesa ABM (abm/), served by backend/app/abm_runs.py. SIMULATED.
import { createContext, useContext } from "react";

export type AbmMode = "local" | "sharing";
export const MODE_LABEL: Record<AbmMode, string> = { local: "Alleen lokaal", sharing: "Met delen" };
export const MODE_COLOR: Record<AbmMode, string> = { local: "#6b7590", sharing: "#9887ef" };

export type Totals = {
  created_items: number;
  created_requests: number;
  completed_items: number;
  completed_requests: number;
  rejected_items: number;
  rejected_requests: number;
  demand_ref_gpu_hours: number;
  processed_ref_gpu_hours: number;
  completed_late_items: number;
  completed_late_requests: number;
  open_items: number;
  open_ref_gpu_hours: number;
  open_requests: number;
  overdue_open_items: number;
  federation_eur: number;
  resource_cost_eur: number;
};

export type OrgSummary = {
  created_items?: number;
  created_requests?: number;
  demand_ref_gpu_hours?: number;
  processed_ref_gpu_hours?: number;
  local_ref_gpu_hours?: number;
  remote_ref_gpu_hours?: number;
  completed_items?: number;
  completed_requests?: number;
  completed_late_items?: number;
  completed_late_requests?: number;
  rejected_items?: number;
  rejected_requests?: number;
  rejected_ref_gpu_hours?: number;
  open_items: number;
  open_requests: number;
  open_ref_gpu_hours: number;
  overdue_open_items: number;
  mean_wait_h_completed_requests: number | null;
  mean_turnaround_h_completed_requests: number | null;
  queue_mean_items: number | null;
  queue_peak_items: number;
  queue_mean_ref_gpu_hours: number | null;
  queue_peak_ref_gpu_hours: number;
  own_demand_local_work_share: number | null;
  own_demand_remote_work_share: number | null;
  executed_for_own_share: number | null;
  executed_for_others_share: number | null;
  utilisation: number | null;
  unused_ref_gpu_hours: number;
  fixed_cost_eur: number;
  operating_cost_eur: number;
  paid_eur: number;
  received_eur: number;
  net_credit_eur: number;
  total_cost_after_settlement_eur: number;
};

export type Group = {
  owner: string;
  urgency: string;
  classification: string;
  created_items?: number;
  created_requests?: number;
  demand_ref_gpu_hours?: number;
  completed_items?: number;
  completed_requests?: number;
  completed_late_items?: number;
  completed_late_requests?: number;
  rejected_items?: number;
  rejected_requests?: number;
  local_ref_gpu_hours?: number;
  remote_ref_gpu_hours?: number;
};

export type FlowRow = { from: string; to: string; ref_gpu_hours: number; request_equivalents?: number; completed_items?: number; completed_requests?: number };
export type SettlementRow = { debtor: string; creditor: string; ref_gpu_hours: number; actual_gpu_hours: number; eur: number };

export type Summary = {
  simulated: boolean;
  mode: AbmMode;
  hours: number;
  year: number;
  organisations: Record<string, OrgSummary>;
  totals: Totals;
  groups: Group[];
  flows: FlowRow[];
  settlement: SettlementRow[];
  runtime?: { mesa: string; python: string; seed: number };
  limitations?: string[];
};

export type OrgSeries = {
  capacity_ref_gpu_hours: number[];
  offered_ref_gpu_hours: number[];
  shared_ref_gpu_hours: number[];
  own_ref_gpu_hours: number[];
  other_ref_gpu_hours: number[];
  queue_work_before: number[];
  queue_items_before: number[];
};

export type ModeResult = {
  summary: Summary;
  series: {
    resolution: "hour" | "day";
    labels: string[];
    orgs: Record<string, OrgSeries>;
    paid_eur_cumulative: Record<string, number[]>;
    received_eur_cumulative: Record<string, number[]>;
    open_items: number[];
    open_ref_gpu_hours: number[];
  };
  routes: { from: string; to: string; urgency: string; classification: string; items: number }[];
  refusals: { owner: string; urgency: string; classification: string; model_class: string; reason: string; items: number; requests: number }[];
  waits: { owner: string; urgency: string; items_waited: number; max_wait_h: number; late_items: number }[];
};

export type Agent = {
  name: string;
  role: string;
  site: string;
  site_name: string;
  gpus: number;
  speed_factor: number;
  capacity_ref_per_hour: number;
  tariff_eur_per_gpu_hour: number;
  model_classes: string[];
  accepts_from_others: { data_classes: string[]; tiers: string[] };
  max_share: number;
  settings: {
    bargaining_discount: number;
    scarcity_markup: number;
    fixed_eur_per_gpu_hour: number;
    operating_eur_per_gpu_hour: number;
    max_buy_eur_per_gpu_hour: number;
    own_protection: number;
    min_price_fraction: number;
    max_share?: number;
  };
};

export type Inputs = {
  seed: number;
  service_deadline_h: Record<string, number>;
  agents: Record<string, Agent>;
  model_classes: { id: string; gpu_s_per_1k_in: number; gpu_s_per_1k_out: number }[];
  tiers: { id: string; label: string; priority: number; price_multiplier: number }[];
  data_classes: { id: string; label: string; allowed_relations: string[] }[];
};

export type RunInfo = {
  id: string;
  created?: string;
  hours: number | null;
  max_share: number | null;
  seed: number | null;
  label: string | null;
  source?: string;
  status: "running" | "done" | "failed";
  progress?: string[];
  log?: string[];
};

export type RunDetail = RunInfo & { modes?: Partial<Record<AbmMode, ModeResult>>; inputs?: Inputs | null };

async function get<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { ...init, headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) } });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep status text */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const abmApi = {
  runs: () => get<{ runs: RunInfo[] }>("/api/abm/runs"),
  run: (id: string) => get<RunDetail>(`/api/abm/runs/${encodeURIComponent(id)}`),
  start: (body: { hours: number | null; max_share: number | null; seed?: number | null; label?: string | null }) =>
    get<{ id: string; status: string }>("/api/abm/runs", { method: "POST", body: JSON.stringify(body) }),
};

// ---------------------------------------------------------------- shared state

export type AbmState = {
  run: RunDetail;
  inputs: Inputs;
  local: ModeResult;
  sharing: ModeResult;
  orgs: string[];
  orgName: (id: string) => string;
  orgColor: (id: string) => string;
};
export const AbmContext = createContext<AbmState | null>(null);
export function useAbm(): AbmState {
  const s = useContext(AbmContext);
  if (!s) throw new Error("Geen ABM-run geladen");
  return s;
}

// Each organisation keeps the colour of its own site, as everywhere else in the app (validated palette).
const ORG_COLOR: Record<string, string> = { ministerie: "#338ced", uitvoering: "#e76624", provincie: "#00a888", gemeenten: "#d28e05" };
export const orgColorOf = (id: string) => ORG_COLOR[id] ?? "#9887ef";

export const TIER_LABEL: Record<string, string> = { kritiek: "Kritiek", interactief: "Interactief", batch: "Batch" };
export const CLASS_LABEL: Record<string, string> = { openbaar: "Openbaar", intern: "Intern", vertrouwelijk: "Vertrouwelijk", bijzonder: "Bijzonder" };
export const MODEL_LABEL: Record<string, string> = { klein: "klein model", middel: "middelgroot model", groot: "groot model", embedding: "embeddingmodel" };

export function runLabel(r: RunInfo): string {
  const dur = r.hours === null || r.hours >= 8760 ? "heel jaar" : r.hours % 168 === 0 ? `${r.hours / 168} ${r.hours === 168 ? "week" : "weken"}` : r.hours % 24 === 0 ? `${r.hours / 24} dagen` : `${r.hours} uur`;
  const share = r.max_share === null ? "plafond per locatie" : `plafond ${Math.round(r.max_share * 100)}%`;
  return `${dur} · ${share}`;
}

const MONTHS = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];
const WEEKDAYS = ["zo", "ma", "di", "wo", "do", "vr", "za"];
// "2027-03-04" or "2027-03-04T13" -> "do 4 mrt" / "do 4 mrt 13:00"
export function timeLabel(label: string, withHour = true): string {
  const [date, hour] = label.split("T");
  const d = new Date(`${date}T12:00:00`);
  const base = `${WEEKDAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}`;
  return hour !== undefined && withHour ? `${base} ${hour}:00` : base;
}
export function shortTick(label: string, resolution: "hour" | "day"): string {
  const [date, hour] = label.split("T");
  const d = new Date(`${date}T12:00:00`);
  if (resolution === "day") return `${d.getDate() === 1 ? MONTHS[d.getMonth()] : `${d.getDate()} ${MONTHS[d.getMonth()]}`}`;
  return hour === "00" ? `${WEEKDAYS[d.getDay()]} ${d.getDate()}` : `${hour}:00`;
}
// Tick positions: month starts for a year, midnights for a week or month.
export function ticksFor(labels: string[], resolution: "hour" | "day"): string[] {
  if (resolution === "day") return labels.filter((l) => l.endsWith("-01"));
  const midnights = labels.filter((l) => l.endsWith("T00"));
  const every = Math.max(1, Math.ceil(midnights.length / 10));
  return midnights.filter((_, i) => i % every === 0);
}

export const share = (a: number | null | undefined, b: number | null | undefined) => (a && b ? a / b : 0);
export const n = (v: number | null | undefined) => v ?? 0;
