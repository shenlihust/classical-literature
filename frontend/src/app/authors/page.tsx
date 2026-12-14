import Link from "next/link";
import { api } from "@/lib/api";
import { ArrowRight, ChevronLeft, ChevronRight, Search } from "lucide-react";
import type { Author } from "@/lib/types";
import Image from "next/image";
import styles from "./authors.module.css";
import PageJump from "@/components/page-jump";
export const metadata = { title: "作者" };
const PAGE_SIZE = 24;
export default async function Authors({
  searchParams,
}: {
  searchParams: Promise<{
    q?: string | string[];
    dynasty?: string | string[];
    page?: string | string[];
  }>;
}) {
  const raw = await searchParams;
  const q = typeof raw.q === "string" ? raw.q.trim().slice(0, 80) : "";
  const dynasty =
    typeof raw.dynasty === "string" ? raw.dynasty.slice(0, 30) : "";
  const [{ items }, filters] = await Promise.all([
    api<{ items: Author[] }>(`authors?${new URLSearchParams({ q, dynasty })}`),
    api<{ author_dynasty_groups: string[] }>("filters"),
  ]);
  const pages = Math.max(1, Math.ceil(items.length / PAGE_SIZE));
  const requestedPage =
    typeof raw.page === "string" && /^\d+$/.test(raw.page)
      ? Number(raw.page)
      : 1;
  const page = Math.min(pages, Math.max(1, requestedPage));
  const start = (page - 1) * PAGE_SIZE;
  const visible = items.slice(start, start + PAGE_SIZE);
  const href = (era: string, number = 1) => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (era) params.set("dynasty", era);
    if (number > 1) params.set("page", String(number));
    return `/authors${params.size ? `?${params}` : ""}`;
  };
  const eraLinks = ["", ...(filters.author_dynasty_groups || [])].map((era) => (
    <Link
      key={era}
      href={href(era)}
      aria-current={dynasty === era ? "page" : undefined}
    >
      <span>{era || "全部朝代"}</span>
    </Link>
  ));

  return (
    <div className={styles.directory}>
      <header className={styles.heading}>
        <div>
          <h1>作者</h1>
          <p>从一篇诗文，读到一个人的世界。</p>
        </div>
        <form
          key={`${dynasty}:${q}`}
          action="/authors"
          className={styles.search}
          role="search"
        >
          <label className="sr-only" htmlFor="author-q">
            搜索作者姓名、字或号
          </label>
          <Search size={18} aria-hidden="true" />
          <input
            id="author-q"
            name="q"
            type="search"
            defaultValue={q}
            placeholder="姓名、字或号"
            maxLength={80}
          />
          {dynasty && <input type="hidden" name="dynasty" value={dynasty} />}
          <button type="submit">查找</button>
        </form>
      </header>
      <div className={styles.layout}>
        <aside className={styles.eras} aria-label="按朝代浏览作者">
          <nav aria-label="作者朝代">{eraLinks}</nav>
        </aside>
        <div className={styles.results}>
          <div className={styles.resultHeading}>
            <div>
              <h2>
                {q
                  ? `“${q}”的查找结果`
                  : dynasty
                    ? `${dynasty} · 作者`
                    : "历代作者"}
              </h2>
              <span>共 {items.length} 位</span>
            </div>
            {q || dynasty ? (
              <Link href="/authors">重置筛选</Link>
            ) : (
              <span>按生年先后</span>
            )}
          </div>
          {visible.length ? (
            <div className={styles.grid}>
              {visible.map((author) => (
                <Link
                  className={styles.author}
                  key={author.id}
                  href={`/authors/${encodeURIComponent(author.id)}`}
                  aria-label={`${author.display_name} · ${author.dynasty || "年代待考"}，收录 ${author.work_count} 篇，查看生平与作品`}
                >
                  <article>
                    {author.media
                      ?.filter(
                        (media) =>
                          media.role === "portrait_primary" && media.url,
                      )
                      .slice(0, 1)
                      .map((media) => (
                        <Image
                          unoptimized
                          key={media.id}
                          className={styles.portrait}
                          src={media.url!}
                          width={84}
                          height={84}
                          alt=""
                        />
                      ))}
                    <div className={styles.identity}>
                      <h3>{author.display_name}</h3>
                      <span>{author.dynasty || "年代待考"}</span>
                    </div>
                    <p className={styles.biography}>
                      {author.biography.split("\n\n")[0] ||
                        "生平资料待补，先从作品读起。"}
                    </p>
                    <div className={styles.cardFooter}>
                      <span>收录 {author.work_count} 篇</span>
                      <ArrowRight size={18} aria-hidden="true" />
                    </div>
                  </article>
                </Link>
              ))}
            </div>
          ) : (
            <div className={styles.empty}>
              <h3>暂未找到这位作者</h3>
              <p>试试其他姓名、字或号，或放宽朝代范围。</p>
              <Link href={dynasty ? href("") : "/authors"}>
                {dynasty ? "在全部朝代中查找" : "浏览全部作者"}
                <ArrowRight size={16} aria-hidden="true" />
              </Link>
            </div>
          )}
          {!!items.length && (
            <footer className={styles.listFooter}>
              <p>
                第 {start + 1}—{Math.min(start + PAGE_SIZE, items.length)}{" "}
                位，共 {items.length} 位
              </p>
              {pages > 1 && (
                <div className={styles.pageControls}>
                  <nav className={styles.pagination} aria-label="作者分页">
                    {page > 1 ? (
                      <Link href={href(dynasty, page - 1)} aria-label="上一页">
                        <ChevronLeft size={18} />
                      </Link>
                    ) : (
                      <span aria-disabled="true" aria-label="上一页">
                        <ChevronLeft size={18} />
                      </span>
                    )}
                    {Array.from({ length: pages }, (_, i) => i + 1)
                      .filter(
                        (n) =>
                          n === 1 || n === pages || Math.abs(n - page) <= 1,
                      )
                      .map((n, i, numbers) => (
                        <span className={styles.pageGroup} key={n}>
                          {i > 0 && n - numbers[i - 1] > 1 && (
                            <span className={styles.ellipsis}>…</span>
                          )}
                          <Link
                            href={href(dynasty, n)}
                            aria-label={`第 ${n} 页`}
                            aria-current={page === n ? "page" : undefined}
                          >
                            {n}
                          </Link>
                        </span>
                      ))}
                    {page < pages ? (
                      <Link href={href(dynasty, page + 1)} aria-label="下一页">
                        <ChevronRight size={18} />
                      </Link>
                    ) : (
                      <span aria-disabled="true" aria-label="下一页">
                        <ChevronRight size={18} />
                      </span>
                    )}
                  </nav>
                  <PageJump
                    action="/authors"
                    page={page}
                    pages={pages}
                    filters={{ q, dynasty }}
                  />
                </div>
              )}
            </footer>
          )}
        </div>
      </div>
    </div>
  );
}
