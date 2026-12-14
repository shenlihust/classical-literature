"use client";
import { useRef, useState } from "react";
import Link from "next/link";
import { type Author, type Comparison, yearLabel } from "@/lib/types";
import { Sources } from "./shared";
import { Creation, RelatedWorks } from "./life-context";

export function Timeline({
  authors,
  initial,
  selected,
}: {
  authors: Author[];
  initial: Comparison;
  selected: string[];
}) {
  const [ids, setIds] = useState(selected),
    [mode, setMode] = useState(initial.mode),
    [year, setYear] = useState(initial.year),
    [age, setAge] = useState(initial.age);
  const [data, setData] = useState(initial),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const activeRequest = useRef<AbortController | null>(null);
  async function update(event: React.FormEvent) {
    event.preventDefault();
    activeRequest.current?.abort();
    const controller = new AbortController();
    activeRequest.current = controller;
    setBusy(true);
    setError("");
    const query = new URLSearchParams({
      authors: ids.join(","),
      mode,
      year: String(year),
      age: String(age),
    });
    try {
      const response = await fetch(`/api/timeline?${query}`, {
        signal: controller.signal,
      });
      if (!response.ok) throw new Error("查询失败，请检查年份或年龄后重试。");
      const next = (await response.json()) as Comparison;
      if (!controller.signal.aborted) {
        setData(next);
        window.history.replaceState(null, "", `/timeline?${query}`);
      }
    } catch (e) {
      if (!controller.signal.aborted)
        setError(e instanceof Error ? e.message : "查询失败，请重试。");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  const allYears = data.items
    .flatMap((p) => [p.birth?.year_min, p.death?.year_max, p.year])
    .filter((y): y is number => y != null);
  const min =
    Math.floor(
      (Math.min(...allYears, data.mode === "year" ? data.year : Infinity) -
        10) /
        10,
    ) * 10;
  const max =
    Math.ceil(
      (Math.max(...allYears, data.mode === "year" ? data.year : -Infinity) +
        10) /
        10,
    ) * 10;
  const x = (y: number) => 25 + ((y - min) / (max - min || 1)) * 550;
  const ticks = Array.from({ length: 5 }, (_, i) =>
    Math.round(min + ((max - min) * i) / 4),
  );
  return (
    <section className="timeline-tool">
      <form onSubmit={update}>
        <fieldset className="author-picker">
          <legend>
            选择作者 <small>最多 5 位</small>
          </legend>
          {authors.map((a) => (
            <label key={a.id}>
              <input
                type="checkbox"
                checked={ids.includes(a.id)}
                onChange={(e) => {
                  if (e.target.checked && ids.length >= 5) {
                    setError("最多同时比较 5 位作者。");
                    return;
                  }
                  setError("");
                  setIds(
                    e.target.checked
                      ? [...ids, a.id]
                      : ids.filter((id) => id !== a.id),
                  );
                }}
              />
              {a.display_name}
            </label>
          ))}
        </fieldset>
        <div className="timeline-toolbar">
          <fieldset className="mode-picker">
            <legend className="sr-only">比较方式</legend>
            {(["year", "age"] as const).map((m) => (
              <label key={m}>
                <input
                  type="radio"
                  name="mode"
                  value={m}
                  checked={mode === m}
                  onChange={() => setMode(m)}
                />
                {m === "year" ? "同一年" : "同年龄"}
              </label>
            ))}
          </fieldset>
          {mode === "year" ? (
            <label>
              年份{" "}
              <input
                type="number"
                aria-label="年份"
                value={year}
                onChange={(e) => setYear(Number(e.target.value))}
                min={-1000}
                max={3000}
                required
              />
            </label>
          ) : (
            <label>
              年龄{" "}
              <input
                type="number"
                aria-label="年龄"
                value={age}
                onChange={(e) => setAge(Number(e.target.value))}
                min={0}
                max={120}
                required
              />
            </label>
          )}
          <button className="primary" disabled={busy}>
            {busy ? "正在对照…" : "查看对照"}
          </button>
        </div>
      </form>
      <div className="timeline-summary">
        <span className="eyebrow">
          {data.mode === "year"
            ? `同一年 · ${yearLabel(data.year)}`
            : `同年龄 · ${data.age} 岁`}
        </span>
        <p>{data.age_policy}</p>
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      {data.items.length > 0 ? (
        <>
          <div
            className="timeline-viewport"
            tabIndex={0}
            role="region"
            aria-label="作者生平比较图，可横向滚动"
          >
            <div className="timeline-chart">
              <div className="timeline-axis">
                <span>作者</span>
                <svg viewBox="0 0 600 36" aria-hidden>
                  {ticks.map((t) => (
                    <text key={t} x={x(t)} y={24} textAnchor="middle">
                      {yearLabel(t)}
                    </text>
                  ))}
                </svg>
                <span>年龄与状态</span>
              </div>
              {data.items.map((p) => (
                <div className="timeline-row" key={p.id}>
                  <Link className="timeline-name" href={`/authors/${p.id}`}>
                    {p.name}
                  </Link>
                  <svg
                    viewBox="0 0 600 80"
                    role="img"
                    aria-label={`${p.name}：${p.year_label}，${p.label}`}
                  >
                    <line
                      x1={25}
                      y1={40}
                      x2={575}
                      y2={40}
                      className="timeline-track"
                    />
                    {p.birth?.year_min != null && p.death?.year_max != null && (
                      <>
                        <line
                          x1={x(p.birth.year_min)}
                          y1={40}
                          x2={x(p.death.year_max)}
                          y2={40}
                          className={`lifespan ${p.date_uncertain ? "uncertain" : ""}`}
                        />
                        <text
                          x={x(p.birth.year_min)}
                          y={65}
                          textAnchor="middle"
                        >
                          {yearLabel(p.birth.year_min)}
                        </text>
                        <text
                          x={x(p.death.year_max)}
                          y={65}
                          textAnchor="middle"
                        >
                          {yearLabel(p.death.year_max)}
                        </text>
                      </>
                    )}
                    {p.year != null && (
                      <>
                        <line
                          className="year-cursor"
                          x1={x(p.year)}
                          y1={0}
                          x2={x(p.year)}
                          y2={80}
                        />
                        <circle
                          className="year-dot"
                          cx={x(p.year)}
                          cy={40}
                          r={5}
                        />
                        <text x={x(p.year)} y={18} textAnchor="middle">
                          {data.mode === "age" ? p.year_label : ""}
                        </text>
                      </>
                    )}
                  </svg>
                  <div className="timeline-state">
                    <strong>{p.label}</strong>
                    {p.date_uncertain && <small>采用年份 · 存异说</small>}
                  </div>
                </div>
              ))}
            </div>
          </div>
          <p className="timeline-help">
            线段为采用的生卒年区间，圆点为当前比较位置；虚线表示年代存疑，未知生卒者不补画人生线。
          </p>
          <div className="timeline-results" aria-live="polite">
            {data.items.map((p) => (
              <article key={p.id}>
                <div className="eyebrow">{p.year_label}</div>
                <h2>
                  <Link href={`/authors/${p.id}`}>{p.name}</Link>
                  <span>{p.label}</span>
                </h2>
                {p.events.length ? (
                  p.events.map((e) => (
                    <div key={e.id}>
                      <p>{e.title}</p>
                      <RelatedWorks works={e.works} />
                      <details>
                        <summary>事件依据</summary>
                        <Sources items={e.sources} />
                      </details>
                    </div>
                  ))
                ) : !p.creations.length ? (
                  <p className="quiet">本批资料未收录该年的事件。</p>
                ) : null}
                {p.creations.map((c) => (
                  <Creation key={c.work_id} context={c} />
                ))}
              </article>
            ))}
          </div>
        </>
      ) : (
        <p className="empty">选择作者后点击“查看对照”。</p>
      )}
    </section>
  );
}
