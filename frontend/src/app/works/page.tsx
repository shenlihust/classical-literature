import Link from "next/link";
import { ArrowRight, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { api } from "@/lib/api";
import type { Author, AuthorRef, Results } from "@/lib/types";
import styles from "./works.module.css";
import FilterSelect from "./filter-select";
import PageJump from "@/components/page-jump";

const PAGE_SIZE = 12;
const categories = [
  ["", "全部诗文"],
  ["poetry", "诗词"],
  ["poem", "诗与曲"],
  ["ci", "词"],
  ["prose", "古文"],
];
type Filters = {
  forms: string[];
  dynasty_groups: string[];
  authors: AuthorRef[];
  textbooks: {
    id: string;
    grade: number | null;
    volume: string;
    edition_note: string;
  }[];
};
const gradeLabels = [
  "",
  "一年级",
  "二年级",
  "三年级",
  "四年级",
  "五年级",
  "六年级",
  "七年级",
  "八年级",
  "九年级",
];
function textbookLabel(book: Filters["textbooks"][number]) {
  return `${book.grade ? gradeLabels[book.grade] : "高中"}${book.volume}`;
}
function textbookKey(book: Filters["textbooks"][number]) {
  return book.grade
    ? `grade:${book.grade}:${book.volume}`
    : `senior:${book.volume}`;
}

export async function generateMetadata({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const raw = await searchParams;
  return {
    title: categories.find(([kind]) => kind === raw.kind)?.[1] || "诗文",
  };
}

export default async function Works({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const raw = await searchParams;
  const selected: Record<string, string> = Object.fromEntries(
    ["q", "kind", "form", "author", "dynasty", "textbook"].map((key) => [
      key,
      typeof raw[key] === "string" ? raw[key].trim() : "",
    ]),
  );
  if (!categories.some(([kind]) => kind === selected.kind)) selected.kind = "";
  selected.q = selected.q.slice(0, 200);
  selected.form = selected.form.slice(0, 40);
  selected.author = selected.author.slice(0, 40);
  selected.dynasty = selected.dynasty.slice(0, 30);
  selected.textbook = selected.textbook.slice(0, 100);

  const options = await api<Filters>(
    `filters?${new URLSearchParams({ kind: selected.kind })}`,
  );
  if (!options.forms.includes(selected.form)) selected.form = "";
  if (!options.dynasty_groups.includes(selected.dynasty)) selected.dynasty = "";
  if (!options.authors.some((author) => author.id === selected.author))
    selected.author = "";
  const books = [
    ...new Map(
      (options.textbooks ?? []).map((book) => [textbookKey(book), book]),
    ).entries(),
  ];
  const legacyBook = options.textbooks?.find(
    (book) => book.id === selected.textbook,
  );
  if (legacyBook) selected.textbook = textbookKey(legacyBook);
  if (!books.some(([key]) => key === selected.textbook)) selected.textbook = "";

  const requested =
    typeof raw.page === "string" && /^\d+$/.test(raw.page)
      ? Number(raw.page)
      : 1;
  const page = Math.min(10000, Math.max(1, requested));
  const query = new URLSearchParams({
    ...selected,
    page: String(page),
    page_size: String(PAGE_SIZE),
  });
  const matchingBooks = (options.textbooks ?? []).filter(
    (book) => textbookKey(book) === selected.textbook,
  );
  if (matchingBooks.length === 1) query.set("textbook", matchingBooks[0].id);
  const [initialResults, authorResults] = await Promise.all([
    api<Results>(`works?${query}`),
    selected.q && selected.q.length <= 80
      ? api<{ items: Author[] }>(
          `authors?${new URLSearchParams({ q: selected.q })}`,
        )
      : Promise.resolve({ items: [] as Author[] }),
  ]);
  let results = initialResults;
  if (results.page > results.pages) {
    query.set("page", String(results.pages));
    results = await api<Results>(`works?${query}`);
  }
  const url = (changes: Record<string, string> = {}, targetPage = 1) => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries({ ...selected, ...changes })) {
      if (value) params.set(key, value);
    }
    if (targetPage > 1) params.set("page", String(targetPage));
    return `/works${params.size ? `?${params}` : ""}`;
  };
  const reset = selected.kind ? `/works?kind=${selected.kind}` : "/works";
  const title = selected.kind
    ? categories.find(([kind]) => kind === selected.kind)?.[1] || "诗文"
    : "诗文";
  const authorName = options.authors.find(
    (author) => author.id === selected.author,
  )?.display_name;
  const conditions = [
    ["q", selected.q],
    ["dynasty", selected.dynasty],
    ["author", authorName || ""],
    ["form", selected.form],
    ["textbook", selected.textbook],
  ].filter(([, value]) => value);
  const stateKey = JSON.stringify(selected);
  const visiblePages = [
    ...new Set([
      1,
      results.pages,
      results.page - 1,
      results.page,
      results.page + 1,
    ]),
  ]
    .filter((number) => number >= 1 && number <= results.pages)
    .sort((a, b) => a - b);
  const categoryLinks = categories
    .filter(([kind]) => !["poem", "ci"].includes(kind))
    .map(([kind, label]) => (
      <Link
        key={kind}
        href={url({ kind, form: "" })}
        aria-current={
          selected.kind === kind ||
          (kind === "poetry" && ["poem", "ci"].includes(selected.kind))
            ? "page"
            : undefined
        }
        className={
          kind === "poem" || kind === "ci" ? styles.subcategory : undefined
        }
      >
        {label}
        {selected.kind === kind && <ArrowRight size={15} aria-hidden="true" />}
      </Link>
    ));
  function filterForm() {
    return (
      <div key={stateKey} className={styles.filterForm}>
        {(
          [
            ["dynasty", "朝代", options.dynasty_groups],
            ["form", "体裁", options.forms],
          ] as const
        ).map(([key, label, values]) => (
          <div className={styles.filterRow} key={key}>
            <span className={styles.filterLabel}>{label}</span>
            <nav className={styles.filterChoices} aria-label={`按${label}筛选`}>
              {["", ...values].map((value) => (
                <Link
                  key={value}
                  href={url({ [key]: value })}
                  scroll={false}
                  prefetch={false}
                  aria-current={selected[key] === value ? "true" : undefined}
                >
                  {value || `全部${label}`}
                </Link>
              ))}
            </nav>
          </div>
        ))}
        {!!options.textbooks?.length && (
          <div className={styles.filterRow}>
            <span className={styles.filterLabel}>教材</span>
            <nav className={styles.filterChoices} aria-label="按教材筛选">
              <Link
                href={url({ textbook: "" })}
                scroll={false}
                prefetch={false}
                aria-current={!selected.textbook ? "true" : undefined}
              >
                全部教材
              </Link>
              {books.map(([key, book]) => (
                <Link
                  key={key}
                  href={url({ textbook: key })}
                  scroll={false}
                  prefetch={false}
                  aria-current={selected.textbook === key ? "true" : undefined}
                >
                  {textbookLabel(book)}
                </Link>
              ))}
            </nav>
          </div>
        )}
        <div className={styles.filterRow}>
          <span className={styles.filterLabel}>作者</span>
          <div className={styles.authorControl}>
            <FilterSelect
              label="作者"
              value={selected.author}
              searchable
              options={[
                { value: "", label: "全部作者", href: url({ author: "" }) },
                ...options.authors.map((author) => ({
                  value: author.id,
                  label: author.display_name,
                  href: url({ author: author.id }),
                })),
              ]}
            />
          </div>
          <div className={styles.filterActions}>
            <Link href={reset} scroll={false}>
              重置
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className={`${styles.catalog} ${styles.poetryCatalog}`}>
      <header className={styles.heading}>
        <div>
          <h1>{title}</h1>
          <p>
            {selected.kind === "prose"
              ? "读一篇文章，见古人的风骨与思量。"
              : "从熟悉的一句，读到完整的一篇。"}
          </p>
        </div>
        <form
          key={stateKey}
          action="/works"
          className={styles.search}
          role="search"
        >
          <label className="sr-only" htmlFor="work-q">
            搜索篇名、原文或作者字号
          </label>
          <Search size={18} aria-hidden="true" />
          <input
            id="work-q"
            name="q"
            type="search"
            defaultValue={selected.q}
            maxLength={200}
            placeholder="篇名、原文或作者字号"
          />
          {["kind", "dynasty", "author", "form", "textbook"].map(
            (key) =>
              selected[key] && (
                <input
                  key={key}
                  type="hidden"
                  name={key}
                  value={selected[key]}
                />
              ),
          )}
          <button type="submit">查找</button>
        </form>
      </header>
      <div className={styles.layout}>
        <aside className={styles.sidebar} aria-label="作品分类与筛选">
          <div className={styles.filterRow}>
            <span className={styles.filterLabel}>分类</span>
            <nav className={styles.filterChoices} aria-label="作品分类">
              {categoryLinks}
            </nav>
          </div>
          {filterForm()}
        </aside>
        <section className={styles.results} aria-label="作品检索结果">
          {!!authorResults.items.length && (
            <section
              className={styles.authorMatches}
              aria-labelledby="matched-authors"
            >
              <div className={styles.authorHeading}>
                <h2 id="matched-authors">相关作者</h2>
                {authorResults.items.length > 3 && (
                  <Link
                    href={`/authors?${new URLSearchParams({ q: selected.q })}`}
                  >
                    查看全部 {authorResults.items.length} 位作者{" "}
                    <ArrowRight size={15} aria-hidden="true" />
                  </Link>
                )}
              </div>
              <div className={styles.authorList}>
                {authorResults.items.slice(0, 3).map((author) => (
                  <Link
                    key={author.id}
                    className={styles.authorMatch}
                    href={`/authors/${encodeURIComponent(author.id)}`}
                  >
                    <span>
                      <strong>{author.display_name}</strong>
                      <small>
                        {author.dynasty || "年代待考"} · 收录{" "}
                        {author.work_count} 篇
                      </small>
                    </span>
                    <ArrowRight size={18} aria-hidden="true" />
                  </Link>
                ))}
              </div>
            </section>
          )}
          <div className={styles.resultHeading}>
            <div>
              <h2>{conditions.length ? "作品结果" : `全部${title}`}</h2>
              <span>共 {results.total} 篇</span>
            </div>
            <span>按收录顺序</span>
          </div>
          <div className={styles.list}>
            {results.items.map((work) => (
              <article key={work.id} className={styles.work}>
                <div className={styles.workHeading}>
                  <h3>
                    <Link
                      className={styles.workTitle}
                      href={`/works/${encodeURIComponent(work.id)}`}
                    >
                      {work.display_title}
                    </Link>
                  </h3>
                  <span>{work.form || work.kind_label}</span>
                </div>
                <p className={styles.meta}>
                  <span>{work.dynasty_group}</span>
                  {work.authors.length ? (
                    work.authors.map((author) => (
                      <Link
                        key={author.id}
                        href={`/authors/${encodeURIComponent(author.id)}`}
                      >
                        {author.display_name}
                      </Link>
                    ))
                  ) : (
                    <span>{work.attribution_label}</span>
                  )}
                </p>
                <p className={styles.excerpt}>
                  {work.excerpt || "打开原文，细读这一篇。"}
                </p>
                <ArrowRight
                  className={styles.readArrow}
                  size={18}
                  aria-hidden="true"
                />
              </article>
            ))}
          </div>
          {!results.items.length && (
            <div className={styles.empty}>
              <h3>暂未找到相应作品</h3>
              <p>试试其他关键词，或移除部分筛选条件。</p>
              <Link href={reset}>
                浏览全部{title}
                <ArrowRight size={16} aria-hidden="true" />
              </Link>
            </div>
          )}
          {!!results.total && (
            <footer className={styles.listFooter}>
              <p>
                第 {(results.page - 1) * PAGE_SIZE + 1}—
                {Math.min(results.page * PAGE_SIZE, results.total)} 篇，共{" "}
                {results.total} 篇
              </p>
              {results.pages > 1 && (
                <div className={styles.pageControls}>
                  <nav className={styles.pagination} aria-label="作品分页">
                    {results.page > 1 ? (
                      <Link
                        href={url({}, results.page - 1)}
                        aria-label="上一页"
                      >
                        <ChevronLeft size={18} />
                      </Link>
                    ) : (
                      <span aria-disabled="true" aria-label="上一页">
                        <ChevronLeft size={18} />
                      </span>
                    )}
                    {visiblePages.map((number, i) => (
                      <span className={styles.pageGroup} key={number}>
                        {i > 0 && number - visiblePages[i - 1] > 1 && (
                          <span className={styles.ellipsis}>…</span>
                        )}
                        <Link
                          href={url({}, number)}
                          aria-label={`第 ${number} 页`}
                          aria-current={
                            results.page === number ? "page" : undefined
                          }
                        >
                          {number}
                        </Link>
                      </span>
                    ))}
                    {results.page < results.pages ? (
                      <Link
                        href={url({}, results.page + 1)}
                        aria-label="下一页"
                      >
                        <ChevronRight size={18} />
                      </Link>
                    ) : (
                      <span aria-disabled="true" aria-label="下一页">
                        <ChevronRight size={18} />
                      </span>
                    )}
                  </nav>
                  <PageJump
                    action="/works"
                    page={results.page}
                    pages={results.pages}
                    filters={selected}
                  />
                </div>
              )}
            </footer>
          )}
        </section>
      </div>
    </div>
  );
}
