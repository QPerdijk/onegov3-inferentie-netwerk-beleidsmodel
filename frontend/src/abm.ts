// Data layer for the Mesa ABM (abm/), served by backend/app/abm_runs.py. SIMULATED.
import { createContext, useContext } from "react";

export type AbmMode = "local" | "federation" | "sharing";
export const MODES: AbmMode[] = ["local", "federation", "sharing"];
export const MODE_LABEL: Record<AbmMode, string> = { local: "Ieder voor zich", federation: "Overheden delen", sharing: "Plus onderzoek & markt" };
export const MODE_HINT: Record<AbmMode, string> = {
  local: "Iedere organisatie draait alleen op haar eigen GPU's.",
  federation: "Overheden helpen elkaar, tegen kostprijs.",
  sharing: "Ook een onderzoeksfaciliteit en een commerciële EU-aanbieder mogen helpen, binnen de dataregels.",
};
// One violet ramp, darkest = least open (validated as an ordinal ramp on the dark surface).
export const MODE_COLOR: Record<AbmMode, string> = { local: "#6a4ce2", federation: "#9887ef", sharing: "#c4bbf8" };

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
  research_eur: number;
  commercial_eur: number;
  external_eur: number;
  government_resource_cost_eur: number;
  public_cost_eur: number;
  resource_cost_eur: number;
  energy_kwh: number;
};

export type OrgSummary = {
  created_items?: number;
  created_requests?: number;
  demand_ref_gpu_hours?: number;
  processed_ref_gpu_hours?: number;
  local_ref_gpu_hours?: number;
  remote_ref_gpu_hours?: number;
  federatie_ref_gpu_hours?: number;
  onderzoek_ref_gpu_hours?: number;
  commercieel_ref_gpu_hours?: number;
  kind: "overheid" | "onderzoek" | "commercieel";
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
  mean_extra_delay_h_completed_requests?: number | null;
  queue_mean_items: number | null;
  queue_peak_items: number;
  queue_mean_ref_gpu_hours: number | null;
  queue_peak_ref_gpu_hours: number;
  own_demand_local_work_share: number | null;
  own_demand_remote_work_share: number | null;
  executed_for_own_share: number | null;
  executed_for_others_share: number | null;
  utilisation: number | null;
  capacity_ref_gpu_hours: number;
  unused_ref_gpu_hours: number;
  energy_kwh: number;
  fixed_cost_eur: number | null;
  operating_cost_eur: number | null;
  paid_eur: number;
  received_eur: number;
  federation_paid_eur?: number;
  external_eur?: number;
  net_credit_eur: number;
  total_cost_after_settlement_eur: number | null;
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

export type Relation = "eigen" | "federatie" | "onderzoek" | "commercieel";
export type FlowRow = { from: string; to: string; relation: Relation; ref_gpu_hours: number; request_equivalents?: number; completed_items?: number; completed_requests?: number };
export type SettlementRow = { debtor: string; creditor: string; kind: string; basis: string; ref_gpu_hours: number; actual_gpu_hours: number; eur: number };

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
  runtime?: { mesa?: string; python?: string; seed?: number | null };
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
  routes: { from: string; to: string; relation: Relation; urgency: string; classification: string; items: number }[];
  refusals: { owner: string; urgency: string; classification: string; model_class: string; reason: string; items: number; requests: number }[];
  waits: { owner: string; urgency: string; items_waited: number; max_wait_h: number; late_items: number }[];
};

export type Agent = {
  name: string;
  role: string;
  kind: "overheid" | "onderzoek" | "commercieel";
  gpus: number;
  speed_factor: number;
  capacity_ref_per_hour: number;
  model_classes: string[];
  max_share: number;
  own_protection: number;
  fixed_eur_per_gpu_hour: number | null;
  operating_eur_per_gpu_hour: number | null;
  external_tariff_eur_per_gpu_hour: number | null;
  rate_eur_per_gpu_hour: number;
  kwh_per_gpu_hour: number | null;
  accepts_from_others: { data_classes: string[]; tiers: string[] };
  properties: string[];
  window: { start: number; end: number; share: number } | null;
  assumption: string;
};

export type Inputs = {
  agents: Record<string, Agent>;
  model_classes: { id: string; gpu_s_per_1k_in: number; gpu_s_per_1k_out: number }[];
  tiers: { id: string; label: string; priority: number }[];
  data_classes: { id: string; label: string; allowed_relations: string[]; commercial_requires: string[] }[];
  task_models: { task: string; model_class: string }[];
};

export type RunInfo = {
  id: string;
  created?: string;
  hours: number | null;
  max_share: number | null;
  seed: number | null;
  label: string | null;
  source?: string;
  status: "running" | "done" | "failed" | "outdated";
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
  federation: ModeResult;
  sharing: ModeResult;
  /** The four government organisations that have demand. */
  orgs: string[];
  /** Everyone with GPU's: the government organisations plus research and commercial providers. */
  providers: string[];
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
const ORG_COLOR: Record<string, string> = {
  ministerie: "#338ced",
  uitvoering: "#e76624",
  provincie: "#00a888",
  gemeenten: "#d28e05",
  "onderzoek-ai": "#e24d8b",
  "eu-cloud": "#0aac23",
};
export const orgColorOf = (id: string) => ORG_COLOR[id] ?? "#9887ef";

export const KIND_LABEL: Record<string, string> = { overheid: "Overheid", onderzoek: "Onderzoek", commercieel: "Commercieel" };
export const RELATION_LABEL: Record<string, string> = { eigen: "eigen GPU's", federatie: "andere overheid", onderzoek: "onderzoek", commercieel: "commercieel" };
export const PROPERTY_LABEL: Record<string, string> = { eu_jurisdiction: "EU-recht", no_training: "niet trainen", zdr: "geen opslag" };
export const TIER_LABEL: Record<string, string> = { kritiek: "Kritiek", interactief: "Interactief", batch: "Batch" };
export const CLASS_LABEL: Record<string, string> = { openbaar: "Openbaar", intern: "Intern", vertrouwelijk: "Vertrouwelijk", bijzonder: "Bijzonder" };
export const MODEL_LABEL: Record<string, string> = { klein: "klein model", middel: "middelgroot model", groot: "groot model", embedding: "embeddingmodel" };

export function runLabel(r: RunInfo): string {
  const dur = r.hours === null || r.hours >= 8760 ? "heel jaar" : r.hours % 168 === 0 ? `${r.hours / 168} ${r.hours === 168 ? "week" : "weken"}` : r.hours % 24 === 0 ? `${r.hours / 24} dagen` : `${r.hours} uur`;
  const share = r.max_share === null ? "plafond per aanbieder" : `plafond ${Math.round(r.max_share * 100)}%`;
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
