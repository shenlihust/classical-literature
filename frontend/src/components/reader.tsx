"use client";
import {
  useLayoutEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  ChevronDown,
  Maximize2,
  Minimize2,
  X,
} from "lucide-react";
import type { Segment, Teaching, Work } from "@/lib/types";
import { Sources } from "./shared";
import { BookmarkButton } from "./bookmark";
import { FavoriteButton } from "./account";
import { WorkLifeContext } from "./life-context";
import styles from "./reader.module.css";

function cx(...classes: (string | false | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}
const gradeLabels = ["", "一年级", "二年级", "三年级", "四年级", "五年级", "六年级", "七年级", "八年级", "九年级"];
function ReadingSection({
  id,
  title,
  items,
}: {
  id: string;
  title: string;
  items: Teaching[];
}) {
  if (!items.length) return null;
  return (
    <section className={styles.extra} id={id}>
      <div className={styles.sectionHeading}>
        <h2>{title}</h2>
      </div>
      {items.map((item) => (
        <div key={item.id}>
          {item.content.split("\n\n").map((paragraph, index) => (
            <p key={index}>{paragraph}</p>
          ))}
        </div>
      ))}
    </section>
  );
}

export function Reader({ work }: { work: Work }) {
  const [pinyin, setPinyin] = useState(false);
  const [translation, setTranslation] = useState(false);
  const [notes, setNotes] = useState(work.annotations.length > 0);
  const [famous, setFamous] = useState(false);
  const [pure, setPure] = useState(false);
  const [large, setLarge] = useState(false);
  const [active, setActive] = useState<string[]>([]);
  const root = useRef<HTMLDivElement>(null);
  const notePanel = useRef<HTMLElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const noteOrigin = useRef<HTMLElement | null>(null);
  const notesButton = useRef<HTMLButtonElement>(null);
  const mobileToc = useRef<HTMLDetailsElement>(null);
  const readingAnchor = useRef<{
    sentenceId: string;
    index: string;
    top: number;
  } | null>(null);
  const hasPinyin = work.paragraphs.some((paragraph) =>
    paragraph.sentences.some((sentence) =>
      sentence.units.some((unit) => unit.reading),
    ),
  );
  const hasParallelTranslation = work.paragraphs.some(
    (paragraph) => paragraph.translations.length,
  );
  const hasTranslation =
    hasParallelTranslation || !!work.full_translations?.length;
  const longWork =
    work.paragraphs.length > 4 || Array.from(work.display_text).length > 800;
  const listUrl =
    work.kind === "prose" ? "/works?kind=prose" : "/works?kind=poetry";
  const listName = work.kind === "prose" ? "古文" : "诗词";
  const dialogNotes = active.length
    ? work.annotations.filter((note) => active.includes(note.id))
    : work.annotations;

  useLayoutEffect(() => {
    const anchor = readingAnchor.current;
    readingAnchor.current = null;
    if (!anchor) return;
    const next = document
      .getElementById(anchor.sentenceId)
      ?.querySelector<HTMLElement>(
        '[data-char-index="' + Number(anchor.index) + '"]',
      );
    if (next)
      window.scrollBy({
        top: next.getBoundingClientRect().top - anchor.top,
        behavior: "instant",
      });
  }, [pinyin, translation, large, pure, famous]);

  function behavior(): ScrollBehavior {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches
      ? "instant"
      : "smooth";
  }
  function changeReading(update: () => void) {
    const toolbar = root.current?.querySelector<HTMLElement>(
      "[data-reader-toolbar]",
    );
    const boundary = toolbar?.getBoundingClientRect();
    const anchor =
      boundary && boundary.top <= 1
        ? Array.from(
            root.current?.querySelectorAll<HTMLElement>(
              "[data-reader-text] [data-char-index]",
            ) || [],
          ).find((element) => {
            const rect = element.getBoundingClientRect();
            return rect.top >= boundary.bottom && rect.top < innerHeight;
          })
        : undefined;
    const sentenceId = anchor?.closest("[data-reader-sentence]")?.id;
    const index = anchor?.dataset.charIndex;
    const top = anchor?.getBoundingClientRect().top;
    if (sentenceId && index != null && top != null)
      readingAnchor.current = { sentenceId, index, top };
    update();
  }
  function openNotes(ids: string[], origin: HTMLElement) {
    noteOrigin.current = origin;
    setActive(ids);
    setNotes(true);
    setPure(false);
    if (window.matchMedia("(max-width: 1100px)").matches) {
      if (!dialog.current?.open) dialog.current?.showModal();
    } else if (ids.length) {
      requestAnimationFrame(() => {
        const card = document.getElementById("reader-note-" + ids[0]);
        const panel = notePanel.current;
        if (card && panel)
          panel.scrollTo({
            top:
              panel.scrollTop +
              card.getBoundingClientRect().top -
              panel.getBoundingClientRect().top -
              80,
            behavior: behavior(),
          });
      });
    }
  }
  function returnToOriginal(noteId: string) {
    const origin = Array.from(
      root.current?.querySelectorAll<HTMLElement>("[data-notes]") || [],
    ).find((element) =>
      (JSON.parse(element.dataset.notes || "[]") as string[]).includes(noteId),
    );
    if (!origin) return;
    noteOrigin.current = origin;
    dialog.current?.close();
    setActive([noteId]);
    origin.scrollIntoView({ block: "center", behavior: behavior() });
    origin.focus({ preventScroll: true });
  }
  function jumpToParagraph(id: string) {
    mobileToc.current?.removeAttribute("open");
    const paragraph = id ? document.getElementById(id) : null;
    paragraph?.scrollIntoView({ block: "start", behavior: behavior() });
    paragraph?.focus({ preventScroll: true });
  }
  function paragraphSelect(prefix: string) {
    if (!longWork) return null;
    return (
      <div className={styles.paragraphJump}>
        <label htmlFor={prefix + "-paragraph"}>跳转段落</label>
        <select
          id={prefix + "-paragraph"}
          defaultValue=""
          onChange={(event) => jumpToParagraph(event.target.value)}
        >
          <option value="" disabled>
            选择段落 · 共 {work.paragraphs.length} 段
          </option>
          {work.paragraphs.map((paragraph, index) => (
            <option key={paragraph.id} value={paragraph.id}>
              {"第 " +
                (index + 1) +
                " 段 · " +
                Array.from(paragraph.text).slice(0, 12).join("")}
            </option>
          ))}
        </select>
      </div>
    );
  }
  const contents = (
    <>
      <a href="#original">原文</a>
      {translation && !!work.full_translations?.length && (
        <a href="#translation">全文译文</a>
      )}
      {!!work.backgrounds.length && <a href="#background">创作背景</a>}
      {work.life_context && <a href="#life-context">写作时的他</a>}
      {!!work.appreciations.length && <a href="#appreciation">作品赏析</a>}
      {!!work.guides.length && <a href="#guide">阅读提示</a>}
      <a href="#sources">版本与出处</a>
    </>
  );

  function segmentContent(segment: Segment) {
    const ranges = work.quotes.flatMap((quote) =>
      quote.anchors.filter((anchor) => anchor.segment_id === segment.id),
    );
    const result: ReactNode[] = [];
    let start = 0;
    while (start < segment.units.length) {
      const first = segment.units[start];
      const ids = notes && !pure ? first.notes : [];
      let end = start + 1;
      // Group annotated words, keeping the API's Unicode code-point offsets unchanged.
      while (
        ids.length &&
        end < segment.units.length &&
        JSON.stringify(segment.units[end].notes) === JSON.stringify(ids)
      )
        end++;
      const group = segment.units.slice(start, end);
      const glyphs = group.map((unit) => (
        <span
          key={unit.index}
          data-char-index={unit.index}
          className={cx(
            styles.char,
            famous &&
              ranges.some(
                (anchor) =>
                  anchor.start_offset <= unit.index &&
                  unit.index < anchor.end_offset,
              ) &&
              styles.quote,
          )}
        >
          {pinyin && unit.reading ? (
            <ruby>
              {unit.char}
              <rt>{unit.reading}</rt>
            </ruby>
          ) : (
            unit.char
          )}
        </span>
      ));
      if (ids.length) {
        result.push(
          <span
            key={first.index}
            className={cx(
              styles.annotated,
              ids.some((id) => active.includes(id)) && styles.selected,
            )}
            data-notes={JSON.stringify(ids)}
            role="button"
            tabIndex={0}
            aria-label={group.map((unit) => unit.char).join("") + "，查看注释"}
            onClick={(event) => openNotes(ids, event.currentTarget)}
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                openNotes(ids, event.currentTarget);
              }
            }}
          >
            {glyphs}
          </span>,
        );
      } else result.push(...glyphs);
      start = end;
    }
    return result;
  }

  function noteContent(note: Teaching, inDialog = false) {
    return (
      <article
        key={note.id}
        id={inDialog ? undefined : "reader-note-" + note.id}
        className={cx(
          styles.note,
          active.includes(note.id) && styles.activeNote,
        )}
      >
        <div className={styles.noteHeading}>
          <h3>{note.term || "字词解释"}</h3>
          <button
            type="button"
            onClick={() => returnToOriginal(note.id)}
            aria-label={"回到原文：" + (note.term || "注释位置")}
          >
            回原文
            <ArrowRight size={14} aria-hidden="true" />
          </button>
        </div>
        {note.content.split("\n\n").map((paragraph, index) => (
          <p key={index}>{paragraph}</p>
        ))}
      </article>
    );
  }

  return (
    <div
      ref={root}
      className={cx(
        styles.reader,
        pure && styles.pure,
        pinyin && styles.withPinyin,
        (!notes || pure) && styles.withoutNotes,
      )}
      style={
        {
          "--reader-size": large ? "23px" : "20px",
          "--verse-size": large ? "28px" : "25px",
        } as CSSProperties
      }
    >
      <nav className={styles.breadcrumbs} aria-label="阅读位置">
        <Link href={listUrl}>
          <ArrowLeft size={15} aria-hidden="true" />
          {listName}
        </Link>
        <span>/</span>
        <span>{work.display_title}</span>
      </nav>
      <div className={styles.layout}>
        <aside className={styles.toc}>
          <h2>本篇目录</h2>
          <nav aria-label="本篇目录">{contents}</nav>
          {paragraphSelect("desktop")}
          <div className={styles.people}>
            {work.authors.map((author) => (
              <Link
                key={author.id}
                href={"/authors/" + encodeURIComponent(author.id)}
              >
                走近{author.display_name}
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            ))}
            <Link href={listUrl}>返回{listName}</Link>
          </div>
        </aside>
        <div className={styles.content}>
          <details
            className={styles.mobileToc}
            ref={mobileToc}
            onClick={(event) => {
              if (event.target instanceof Element && event.target.closest("a"))
                event.currentTarget.removeAttribute("open");
            }}
          >
            <summary>
              本篇目录
              <span>
                {longWork
                  ? work.paragraphs.length + " 段原文"
                  : work.kind_label}
                <ChevronDown size={16} aria-hidden="true" />
              </span>
            </summary>
            <nav aria-label="手机阅读目录">{contents}</nav>
            {paragraphSelect("mobile")}
          </details>
          <article className={styles.paper}>
            <header className={styles.heading}>
              <h1 data-long-title={Array.from(work.display_title).length > 14}>
                {segmentContent(work.title_segment)}
              </h1>
              <div className={styles.meta}>
                <span>
                  {work.kind_label}
                  {work.form && work.form !== work.kind_label
                    ? " · " + work.form
                    : ""}
                </span>
                {work.authors.length ? (
                  work.authors.map((author) => (
                    <span key={author.id}>
                      {author.dynasty} ·{" "}
                      <Link href={"/authors/" + encodeURIComponent(author.id)}>
                        {author.display_name}
                      </Link>
                    </span>
                  ))
                ) : (
                  <span>
                    {work.dynasty_group} · {work.attribution_label}
                  </span>
                )}
                {longWork && <span>{work.paragraphs.length} 段</span>}
              </div>
              {!!work.textbooks?.length && (
                <div className={styles.textbooks} aria-label="教材收录">
                  <span className={styles.textbookLabel}>教材收录</span>
                  {work.textbooks.map((textbook) => (
                    <div className={styles.textbookEntry} key={textbook.id}>
                      <span className={styles.textbookBadge}>
                        {textbook.grade ? gradeLabels[textbook.grade] : "高中"}
                        {textbook.volume}
                      </span>
                      <span className={styles.textbookDetail}>
                        {textbook.publisher} · 第 {textbook.printed_page} 页
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </header>
            <div
              className={styles.toolbar}
              role="group"
              aria-label="阅读设置"
              data-reader-toolbar
            >
              {hasPinyin && (
                <button
                  type="button"
                  aria-pressed={pinyin}
                  onClick={() => changeReading(() => setPinyin(!pinyin))}
                >
                  拼音
                </button>
              )}
              {hasTranslation && (
                <button
                  type="button"
                  aria-pressed={translation}
                  onClick={() =>
                    changeReading(() => setTranslation(!translation))
                  }
                >
                  译文
                </button>
              )}
              {!!work.annotations.length && (
                <button
                  ref={notesButton}
                  type="button"
                  onClick={(event) => openNotes([], event.currentTarget)}
                >
                  注释 {work.annotations.length}
                </button>
              )}
              {!!work.quotes.length && (
                <button
                  type="button"
                  aria-pressed={famous}
                  onClick={() => changeReading(() => setFamous(!famous))}
                >
                  名句
                </button>
              )}
              <label className="sr-only" htmlFor="reader-size">
                阅读字号
              </label>
              <select
                id="reader-size"
                value={large ? "large" : "normal"}
                onChange={(event) =>
                  changeReading(() => setLarge(event.target.value === "large"))
                }
              >
                <option value="normal">标准字号</option>
                <option value="large">大字阅读</option>
              </select>
              <button
                type="button"
                aria-pressed={pure}
                onClick={() => changeReading(() => setPure(!pure))}
              >
                {pure ? (
                  <Minimize2 size={14} aria-hidden="true" />
                ) : (
                  <Maximize2 size={14} aria-hidden="true" />
                )}
                {pure ? "退出纯阅读" : "纯阅读"}
              </button>
              <BookmarkButton id={work.id} title={work.display_title} />
              <FavoriteButton kind="works" id={work.id} />
            </div>
            {(!hasTranslation || !work.annotations.length) && (
              <p className={styles.availability}>
                {!hasTranslation && !work.annotations.length
                  ? "译文与注释待补"
                  : !hasTranslation
                    ? "译文待补"
                    : "字词注释待补"}
              </p>
            )}
            {pinyin &&
              work.pronunciation_methods?.includes(
                "dictionary_context_draft",
              ) && (
                <p className={styles.notice}>
                  注音依现代普通话整理，多音字与生僻字待校订。
                </p>
              )}
            {famous && (
              <p className={styles.notice}>
                高亮 {work.quotes.length} 处
              </p>
            )}
            <section
              id="original"
              aria-label="原文"
              className={cx(
                styles.original,
                work.kind === "prose" ? styles.prose : styles.verse,
              )}
            >
              {work.paragraphs.map((paragraph) => (
                <section
                  className={styles.paragraph}
                  key={paragraph.id}
                  id={paragraph.id}
                  tabIndex={-1}
                >
                  <div className={styles.text} data-reader-text>
                    {paragraph.sentences.map((sentence) => (
                      <span
                        className={styles.sentence}
                        key={sentence.id}
                        id={sentence.id}
                        data-reader-sentence
                      >
                        {segmentContent(sentence)}
                      </span>
                    ))}
                  </div>
                  {translation && !!paragraph.translations.length && (
                    <div className={styles.translation}>
                      <span className={styles.translationLabel}>
                        译文
                      </span>
                      {paragraph.translations.map((item) => (
                        <div key={item.id}>
                          {item.content.split("\n\n").map((text, index) => (
                            <p key={index}>{text}</p>
                          ))}
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              ))}
            </section>
            {translation && !!work.full_translations?.length && (
              <div className={styles.fullTranslation}>
                {hasParallelTranslation ? (
                  <details id="translation">
                    <summary>查看全文译文</summary>
                    <ReadingSection
                      id="translation-content"
                      title="全文译文"
                      items={work.full_translations}
                    />
                  </details>
                ) : (
                  <ReadingSection
                    id="translation"
                    title="全文译文"
                    items={work.full_translations}
                  />
                )}
              </div>
            )}
            <div className={styles.supplement}>
              {!!work.related_people?.length && (
                <section className={styles.extra}>
                  <h2>相关人物</h2>
                  {work.related_people.map((person) => (
                    <div key={person.id}>
                      <h3><Link href={`/people/${encodeURIComponent(person.id)}`}>{person.display_name}</Link></h3>
                      <p>{person.note}</p>
                      <Sources items={[person]} />
                    </div>
                  ))}
                </section>
              )}
              {work.life_context && (
                <WorkLifeContext context={work.life_context} />
              )}
              <ReadingSection
                id="background"
                title="创作背景"
                items={work.backgrounds}
              />
              <ReadingSection
                id="appreciation"
                title="作品赏析"
                items={work.appreciations}
              />
              <ReadingSection id="guide" title="阅读提示" items={work.guides} />
              <section className={styles.extra} id="sources">
                <h2>版本与出处</h2>
                <p className={styles.sourceNote}>
                  原文按所列底本整理为简体。
                </p>
                <details>
                  <summary>文本整理说明</summary>
                  <p>{work.transform_note}</p>
                </details>
                <Sources items={work.sources} />
              </section>
            </div>
          </article>
        </div>
        {notes && !pure && !!work.annotations.length && (
          <aside className={styles.notes} ref={notePanel} aria-label="字词注释">
            <header>
              <div>
                <h2>字词注释</h2>
                <span>
                  {work.annotations.length} 则
                </span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setNotes(false);
                  notesButton.current?.focus({ preventScroll: true });
                }}
                aria-label="收起注释"
              >
                <X size={16} aria-hidden="true" />
              </button>
            </header>
            {work.annotations.map((note) => noteContent(note))}
          </aside>
        )}
      </div>
      <dialog
        className={styles.dialog}
        ref={dialog}
        aria-labelledby="note-dialog-title"
        onClose={() => {
          setActive([]);
          noteOrigin.current?.focus({ preventScroll: true });
        }}
      >
        <header>
          <div>
            <h2 id="note-dialog-title">字词注释</h2>
            <p>
              {active.length
                ? "选中字词的解释"
                : "本篇 " + work.annotations.length + " 则注释"}
            </p>
          </div>
          <button
            type="button"
            onClick={() => dialog.current?.close()}
            aria-label="关闭注释"
          >
            <X size={20} aria-hidden="true" />
          </button>
        </header>
        <div className={styles.dialogBody}>
          {dialogNotes.map((note) => noteContent(note, true))}
        </div>
      </dialog>
    </div>
  );
}
