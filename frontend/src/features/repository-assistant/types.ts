export type IndexingTimings = {
  download_seconds: number;
  chunking_seconds: number;
  embedding_seconds: number;
  total_seconds: number;
};

export type IndexingInfo = {
  source: string;
  load_seconds: number;
  timings: IndexingTimings;
};

export type Usage = {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
};

export type Chunk = {
  label: string;
  path: string;
  start_line: number;
  end_line: number;
  symbol: string | null;
  score: number;
  truncated: boolean;
  text: string;
};

export type SideResult = {
  owner: string;
  repo: string;
  file_count: number;
  chunk_count: number;
  default_branch: string;
  indexing: IndexingInfo | null;
  commit: string | null;
  model: string | null;
  provider: string | null;
  answer: string;
  warnings: string[];
  usage: Usage | null;
  finish_reason: string | null;
  request_tokens_estimate: number | null;
  chunks: Chunk[];
};

export type ComparisonSide =
  | { ok: true; mode: string; result: SideResult }
  | { ok: false; error?: string; status?: number };

export type Comparison = {
  question: string;
  saved?: boolean;
  saved_at?: string;
  model?: string;
  warning?: string;
  note?: string;
  simple: ComparisonSide;
  code_aware: ComparisonSide;
};

export type SavedDemo = Comparison & {
  id?: string;
  repo_url?: string;
};

export type SavedDemosResponse = {
  demos: SavedDemo[];
};

export type QuotaInfo = {
  used: number;
  limit: number;
  remaining: number;
};

export type ActiveModelInfo = {
  model: string;
  provider: string;
};

export type StreamProgressEvent = {
  type: "progress";
  mode: string;
  message: string;
  current: number;
  total: number;
};

export type StreamResultEvent = {
  type: "result";
  data: Comparison;
};

export type StreamErrorEvent = {
  type: "error";
  detail: string | string[] | { msg: string }[];
  status: number;
};

export type StreamEvent = StreamProgressEvent | StreamResultEvent | StreamErrorEvent;

export type DemoRepository = {
  label: string;
  repoUrl: string;
};
