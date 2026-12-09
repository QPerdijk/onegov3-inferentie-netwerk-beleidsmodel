// Thin client for the backend API (backend/app/main.py). In development Vite forwards /api to :8000.

export type Organisation = { id: string; name: string; role: string; gateway_port: number };
export type Site = {
  id: string;
  name: string;
  kind: "overheid" | "onderzoek" | "commercieel";
  owner: string | null;
  gpus: number;
  speed_factor: number;
  models: string[];
  tariff_eur_per_gpu_hour: number;
  kwh_per_gpu_hour: number;
  accepts_from_others: { data_classes: string[]; tiers: string[] };
  max_external_share: number;
  properties: string[];
  availability: { start: number; end: number; share: number; reason?: string }[];
};
export type DataClass = {
  id: string;
  label: string;
  description: string;
  allowed_relations: string[];
  commercial_requires: string[];
};
export type Tier = {
  id: string;
  label: string;
  description: string;
  priority: number;
  objective: string;
  max_delay_s: number;
  price_multiplier: number;
  receiving_reserve_share: number;
};
export type Network = {
  organisations: Organisation[];
  models: { id: string; model_class: string; gpu_s_per_1k_in: number; gpu_s_per_1k_out: number }[];
  sites: Site[];
  transfer_overhead_s: Record<string, number>;
};
export type Policy = {
  slot_seconds: number;
  data_classes: DataClass[];
  tiers: Tier[];
  task_models: { task: string; model_class: string; max_tokens_in_per_request?: number }[];
  coordination: Record<string, unknown> & { mode: string };
  settlement: Record<string, unknown>;
};
export type Catalog = {
  variant: string;
  network: Network;
  policy: Policy;
  tasks: string[];
  model_classes: string[];
  scenarios: { id: string; name: string; description: string }[];
  simulated: string;
};
export type Variant = { id: string; name: string; description: string; changes: Record<string, unknown> };

export type Candidate = {
  site: string;
  relation: string;
  model: string;
  work_s: number;
  est_delay_s: number;
  toll_s: number;
  cost_eur: number;
  utilisation_after: number;
  external_share_after: number;
  excluded: string[];
  protected: string;
  note: string;
};
export type Decision = {
  request_id: string;
  org: string;
  tier: string;
  data_class: string;
  task: string;
  model_class: string;
  mode: string;
  outcome: string;
  site: string | null;
  model: string | null;
  relation: string | null;
  work_s: number;
  est_delay_s: number;
  cost_eur: number;
  within_norm: boolean;
  steps: string[];
  candidates: Candidate[];
};
export type RouteBody = {
  variant: string;
  org: string;
  tier: string;
  data_class: string;
  task: string;
  tokens_in: number;
  tokens_out: number;
  requests: number;
  hour: number;
  mode: "naive" | "coordinated" | null;
  loads: Record<string, number>;
};
export type RouteResult = { decision: Decision; explain: string; capacity_s: Record<string, number> };

export type Position = {
  supplied_gpu_hours: number;
  used_gpu_hours: number;
  external_gpu_hours: number;
  receivable_eur: number;
  payable_eur: number;
  external_eur: number;
  net_gpu_hours: number;
  net_eur: number;
};
export type Summary = {
  scenario: string;
  mode: string;
  totals: {
    chunks: number;
    gpu_hours_ref: number;
    migrated_chunks: number;
    migrated_work_share: number;
    mean_delay_s: number | null;
    within_norm_share: number | null;
    deferred_chunks: number;
    refused_chunks: number;
    unfinished_chunks: number;
    federation_eur: number;
    external_eur: number;
  };
  org_tier: Record<
    string,
    { chunks: number; gpu_hours_ref: number; mean_delay_s: number | null; p95_delay_s: number | null; within_norm_share: number | null }
  >;
  sites: Record<
    string,
    {
      utilisation: number | null;
      external_share: number | null;
      own_users_mean_delay_s: number | null;
      own_users_within_norm_share: number | null;
      peak_backlog_s: number;
    }
  >;
  settlement: Record<string, Position>;
};
export type Flow = {
  consumer: string;
  provider: string;
  relation: string;
  gpu_hours: number;
  amount_eur: number;
  energy_kwh: number;
};
export type Run = {
  summary: Summary;
  timeseries: { slots: string[]; sites: Record<string, { utilisation: (number | null)[]; backlog_s: number[]; external_s: number[] }> };
  flows: Flow[];
  outcomes: Record<string, number>;
};
export type SimResponse = { scenario: string; variant: string; runs: Partial<Record<"naive" | "coordinated", Run>> };

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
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

export const api = {
  variants: () => call<{ variants: Variant[] }>("/api/variants"),
  catalog: (variant: string) => call<Catalog>(`/api/catalog?variant=${encodeURIComponent(variant)}`),
  route: (body: RouteBody) => call<RouteResult>("/api/route", { method: "POST", body: JSON.stringify(body) }),
  simulate: (scenario: string, variant: string, mode: "compare" | "naive" | "coordinated" = "compare") =>
    call<SimResponse>(
      `/api/simulate?scenario=${encodeURIComponent(scenario)}&variant=${encodeURIComponent(variant)}&mode=${mode}`,
    ),
  reload: () => call<{ ok: boolean }>("/api/reload", { method: "POST" }),
};

// --- federated mock gateways ---------------------------------------------------------------------------
export type SiteStatus = { capacity_s: number; load_s: number; external_load_s: number; utilisation: number | null };
export type GatewayInfo = {
  org: string;
  url: string;
  status_frozen: boolean;
  published: Record<string, SiteStatus>;
  own: Record<string, SiteStatus>;
  external: Record<string, SiteStatus>;
};
export type Call = { from: string; to: string; method: string; path: string; status: number; summary: string };
export type HistoryItem = {
  decision_id: string | null;
  org: string;
  data_class: string | null;
  tier: string;
  task: string;
  status: number;
  outcome: string | null;
  site: string | null;
  calls: number;
  clock_s: number;
};
export type FederationState = { clock_s: number; gateways: GatewayInfo[]; history: HistoryItem[] };
export type ChatResult = {
  org: string;
  request_headers: Record<string, string>;
  status: number;
  response_headers: Record<string, string>;
  response: Record<string, unknown>;
  decision: Decision | null;
  calls: Call[];
  state: FederationState;
};
export type ChatBody = {
  variant: string;
  org: string;
  data_class: string | null;
  tier: string;
  task: string;
  text: string;
  max_tokens: number;
  model: string;
};

const post = <T,>(path: string, body: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(body) });
export const gatewaysApi = {
  state: (variant: string) => call<FederationState>(`/api/gateways?variant=${encodeURIComponent(variant)}`),
  reset: (variant: string) => post<FederationState>(`/api/gateways/reset?variant=${encodeURIComponent(variant)}`, {}),
  load: (variant: string, org: string, loads: Record<string, number>) =>
    post<FederationState>("/api/gateways/load", { variant, org, loads }),
  advance: (variant: string, seconds: number) => post<FederationState>("/api/gateways/advance", { variant, seconds }),
  freeze: (variant: string, org: string, frozen: boolean) =>
    post<FederationState>("/api/gateways/freeze", { variant, org, frozen }),
  chat: (body: ChatBody) => post<ChatResult>("/api/gateways/chat", body),
};

// --- Jaarmodel (config/jaar.yaml, backend/app/year.py) -----------------------------------------------------
type FactorSpec = number | { factor_from: number; factor_to: number };
export type YearEvent = {
  id: string;
  name: string;
  org?: string;
  from: string;
  to: string;
  tiers: Record<string, FactorSpec>;
  feit: string;
  aanname: string;
};
export type YearAssumptions = {
  version: string;
  year: number;
  growth: { per_month: number; aanname: string };
  day_types: Record<string, Record<string, number | string>>;
  holidays: string[];
  seasons: YearEvent[];
  peaks: YearEvent[];
};
export type YearOrgTier = { gpu_hours: number; mean_delay_s: number | null; within_norm_share: number | null; unfinished_chunks?: number };
export type YearPlanning = {
  deadlines?: { org?: string; tier: string; task?: string; data_class?: string; max_delay_h?: number; max_delay_s?: number; werk?: string; feit?: string; aanname?: string }[];
  max_delay_cap?: { tier: string; max_delay_h?: number; max_delay_s?: number; aanname?: string }[];
  promotion?: { tier: string; within_h?: number; within_s?: number; to_tier: string; aanname?: string };
  carry_over_tiers?: string[];
};
export type YearDay = {
  date: string;
  weekday: string;
  day_type: string;
  holiday: string | null;
  events: string[];
  growth: number;
  demand_gpu_hours: Record<string, number>;
  gpu_hours: number;
  mean_delay_s: number | null;
  within_norm_share: number | null;
  migrated_work_share: number;
  federation_eur: number;
  external_eur: number;
  deferred_chunks: number;
  unfinished_chunks: number;
  carried_out_chunks?: number;
  org_tier: Record<string, YearOrgTier>;
  sites: Record<string, { utilisation: number | null; own_users_within_norm_share: number | null }>;
  net_eur: Record<string, number>;
};
export type YearAggregate = {
  days: number;
  gpu_hours: number;
  demand_gpu_hours: Record<string, number>;
  mean_delay_s: number | null;
  within_norm_share: number | null;
  migrated_work_share: number | null;
  federation_eur: number;
  external_eur: number;
  deferred_chunks: number;
  unfinished_chunks: number;
  days_with_unfinished: number;
  carried_out_chunks?: number;
  days_with_carry_out?: number;
  left_at_year_end_chunks?: number;
  net_eur: Record<string, number>;
  org_tier: Record<string, YearOrgTier>;
};
export type YearResult = {
  year: number;
  variant: string;
  mode: "naive" | "coordinated";
  assumptions: YearAssumptions;
  holidays: Record<string, string>;
  days: YearDay[];
  months: (YearAggregate & { month: number; label: string })[];
  total: YearAggregate;
  planning?: YearPlanning | null;
};

export const yearApi = {
  assumptions: () => call<{ assumptions: YearAssumptions; holidays: Record<string, string> }>("/api/year/assumptions"),
  run: (variant: string, mode: "naive" | "coordinated") =>
    call<YearResult>(`/api/year?variant=${encodeURIComponent(variant)}&mode=${mode}`),
};
