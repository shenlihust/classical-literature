export type Source = {
  title: string;
  url: string | null;
  locator: string;
  license_note?: string;
  attribution?: string | null;
  license_url?: string | null;
  version?: string | null;
};
export type AuthorRef = { id: string; display_name: string; dynasty: string };
export type WorkSummary = {
  id: string;
  display_title: string;
  kind: string;
  kind_label: string;
  form: string | null;
  excerpt: string;
  authors: AuthorRef[];
  dynasty_group: string;
  attribution_label: string;
};
export type Author = AuthorRef & {
  media: PersonMedia[];
  biography: string;
  birth_min: number | null;
  death_max: number | null;
  work_count: number;
};
export type PersonMedia = {
  id: string;
  role: string;
  caption: string;
  alt_text: string;
  origin_kind: string;
  url: string | null;
};
export type Unit = {
  char: string;
  reading?: string;
  index: number;
  notes: string[];
};
export type Segment = { id: string; text: string; units: Unit[] };
export type Teaching = {
  id: string;
  term: string | null;
  content: string;
  method: string;
  sources: Source[];
  anchors: { segment_id: string; start_offset: number; end_offset: number }[];
};
export type WorkQuote = {
  id: string;
  text: string;
  selection_note: string;
  anchors: { segment_id: string; start_offset: number; end_offset: number }[];
};
export type Textbook = {
  id: string;
  stage: "primary" | "junior" | "senior";
  grade: number | null;
  volume: string;
  publisher: string;
  edition_note: string;
  source_url: string;
  section_name: string;
  printed_page: string;
  selection_note: string;
};
export type Work = WorkSummary & {
  textbooks: Textbook[];
  related_people?: (Source & {
    id: string;
    display_name: string;
    relation: string;
    note: string;
  })[];
  quotes: WorkQuote[];
  life_context: LifeContext | null;
  version_id: string;
  status: string;
  display_text: string;
  transform_note: string;
  title_segment: Segment;
  paragraphs: (Segment & { sentences: Segment[]; translations: Teaching[] })[];
  annotations: Teaching[];
  guides: Teaching[];
  backgrounds: Teaching[];
  appreciations: Teaching[];
  full_translations: Teaching[];
  pronunciation_methods: string[];
  reading_sources: Source[];
  sources: Source[];
};
export type Results = {
  items: WorkSummary[];
  total: number;
  pages: number;
  page: number;
};
export type HistoricalDate = {
  year_min: number | null;
  year_max: number | null;
  certainty: string;
  precision: string;
};
export type RelatedWork = {
  id: string;
  display_title: string;
  relation: "composition" | "context";
  note: string;
};
export type LifeContext = {
  work_id: string;
  person_id: string;
  author_name: string;
  display_title: string;
  stage_label: string;
  date_label: string;
  year_min: number | null;
  year_max: number | null;
  certainty: "dated" | "approximate" | "disputed" | "unknown";
  summary: string;
  sources: Source[];
  events: {
    id: string;
    title: string;
    year_min: number;
    year_max: number;
    relation: "composition" | "context";
    note: string;
  }[];
};
export type Event = {
  id: string;
  title: string;
  description?: string | null;
  places?: {
    id: string;
    historical_name: string;
    modern_label: string | null;
  }[];
  year_min: number;
  year_max: number;
  sources: Source[];
  works: RelatedWork[];
};
export type Person = AuthorRef & {
  media: PersonMedia[];
  is_author?: boolean;
  related_works?: (Source & {
    id: string;
    display_title: string;
    relation: string;
    note: string;
  })[];
  journey?: Journey;
  creations: LifeContext[];
  biography: string | null;
  birth: HistoricalDate | null;
  death: HistoricalDate | null;
  names: { kind: string; name: string }[];
  style_summary: string | null;
  facts: (Source & {
    field_key: string;
    display_value: string;
    stance: string;
    editor_note: string;
  })[];
  works: WorkSummary[];
  catalog_entries: {
    id: string;
    ordinal: number;
    title: string;
    section: string;
    text_state: string;
    editorial_note: string;
    work_id: string | null;
    source_title: string;
    url: string | null;
  }[];
  events: Event[];
  sources: Source[];
  relations: {
    id: string;
    directed: number;
    from_person_id: string;
    to_person_id: string;
    from_name: string;
    to_name: string;
    name: string;
    sources: Source[];
  }[];
};
export type Comparison = {
  mode: "year" | "age";
  year: number;
  age: number;
  age_policy: string;
  items: {
    id: string;
    name: string;
    birth: HistoricalDate | null;
    death: HistoricalDate | null;
    year: number | null;
    year_label: string;
    label: string;
    state: string;
    date_uncertain: boolean;
    events: Event[];
    creations: LifeContext[];
  }[];
};
export const yearLabel = (year: number | null | undefined) =>
  year == null ? "年代未知" : year > 0 ? `${year}年` : `公元前${1 - year}年`;

export type JourneyStop = {
  id: string;
  name: string;
  modern_label: string;
  longitude: number;
  latitude: number;
  location_note: string;
  source_url: string;
  sequence: number;
  year: number;
  event_id: string | null;
  work_id: string | null;
  event: Event | null;
  creation: LifeContext | null;
};
export type Journey = { stops: JourneyStop[]; unmapped_events: Event[] };
