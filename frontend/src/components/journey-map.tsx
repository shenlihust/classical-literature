"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { type Journey, type JourneyStop, yearLabel } from "@/lib/types";
import land from "@/lib/journey-land.json";
import { RelatedWorks } from "./life-context";
import { Sources } from "./shared";

const point = (s: JourneyStop) => [
  (s.longitude - 98) * 24,
  (42 - s.latitude) * 25,
];
const labelOffsets: Record<string, [number, number]> = {
  杭州: [12, 24],
  湖州: [-42, -12],
  常州: [16, 4],
  扬州: [-40, -14],
  庐山: [12, 19],
  黄州: [-46, -10],
};

export function JourneyMap({ journey }: { journey: Journey }) {
  const stops = journey.stops;
  const sites = [...new Map(stops.map((s) => [s.id, s])).values()];
  const [active, setActive] = useState(stops.findIndex((s) => s.id === "黄州"));
  const [zoom, setZoom] = useState(1);
  const [playing, setPlaying] = useState(false);
  const [intervalMs, setIntervalMs] = useState(3000);
  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => {
      if (active < stops.length - 1) setActive(active + 1);
      if (active >= stops.length - 2) setPlaying(false);
    }, intervalMs);
    return () => window.clearTimeout(timer);
  }, [playing, active, intervalMs, stops.length]);
  useEffect(() => {
    const pauseWhenHidden = () => {
      if (document.hidden) setPlaying(false);
    };
    document.addEventListener("visibilitychange", pauseWhenHidden);
    return () =>
      document.removeEventListener("visibilitychange", pauseWhenHidden);
  }, []);
  const visitList = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const container = visitList.current;
    const selected = container?.querySelector<HTMLElement>(".active-visit");
    if (container && selected) {
      container.scrollTop +=
        selected.getBoundingClientRect().top -
        container.getBoundingClientRect().top;
    }
  }, [active]);
  const current = stops[Math.max(0, active)];
  const visits = stops.filter((s) => s.id === current.id);
  const [cx, cy] = point(current);
  const width = 696 / zoom,
    height = 625 / zoom;
  const left =
    zoom === 1 ? 0 : Math.max(0, Math.min(696 - width, cx - width / 2));
  const top =
    zoom === 1 ? 0 : Math.max(0, Math.min(625 - height, cy - height / 2));
  const select = (index: number) => {
    setPlaying(false);
    setActive(index);
  };
  return (
    <section className="journey-section" id="journey">
      <div className="section-heading">
        <div>
          <div className="section-kicker">东坡行旅 · 山川之间</div>
          <h2>一生辗转，落笔成章</h2>
        </div>
        <span className="quiet">
          {sites.length} 地 · {stops.length} 条地点记录
        </span>
      </div>
      <p className="quiet">
        点击地点，读这一站的经历与作品。虚线只表示已收录行迹的先后，不代表真实道路；点位为今地近似位置。
      </p>
      <div className="journey-playback" aria-label="行迹播放控制">
        <button
          className="outline-button"
          type="button"
          onClick={() => {
            if (!playing && active === stops.length - 1) setActive(0);
            setPlaying(!playing);
          }}
        >
          {playing
            ? "暂停"
            : active === stops.length - 1
              ? "重新播放"
              : "播放行迹"}
        </button>
        <button
          className="outline-button"
          type="button"
          onClick={() => {
            setActive(0);
            setPlaying(true);
          }}
        >
          从头播放
        </button>
        <label>
          播放速度{" "}
          <select
            aria-label="播放速度"
            value={intervalMs}
            onChange={(e) => setIntervalMs(Number(e.target.value))}
          >
            <option value={6000}>慢速 · 6 秒 / 条</option>
            <option value={3000}>标准 · 3 秒 / 条</option>
            <option value={1500}>快速 · 1.5 秒 / 条</option>
          </select>
        </label>
        <span role="status">
          {playing
            ? "播放中"
            : active === stops.length - 1
              ? "已到终点"
              : "已暂停"}{" "}
          · {active + 1} / {stops.length} · {current.year}年 {current.name}
        </span>
      </div>
      <div className="journey-layout">
        <div className="journey-canvas">
          <div className="journey-tools">
            <span>苏轼 · 1048—1101</span>
            <div>
              <button
                type="button"
                aria-label="缩小地图"
                disabled={zoom === 1}
                onClick={() => setZoom(Math.max(1, zoom - 0.5))}
              >
                −
              </button>
              <button
                type="button"
                aria-label="放大地图"
                disabled={zoom === 3}
                onClick={() => setZoom(Math.min(3, zoom + 0.5))}
              >
                ＋
              </button>
              <button type="button" onClick={() => setZoom(1)}>
                全览
              </button>
            </div>
          </div>
          <svg
            className="journey-svg"
            viewBox={`${left} ${top} ${width} ${height}`}
            aria-label="苏轼行迹地图，地点可点击或使用键盘选择"
          >
            <g className="journey-land">
              {land.map((d, i) => (
                <path key={i} d={d} />
              ))}
            </g>
            <g className="journey-grid">
              {[105, 110, 115, 120, 125].map((x) => (
                <path key={x} d={`M${(x - 98) * 24},0 V625`} />
              ))}
              {[20, 25, 30, 35, 40].map((y) => (
                <path key={y} d={`M0,${(42 - y) * 25} H696`} />
              ))}
            </g>
            <polyline
              className="journey-route"
              points={stops.map((s) => point(s).join(",")).join(" ")}
            />
            <polyline
              className="journey-travelled"
              points={stops
                .slice(0, active + 1)
                .map((s) => point(s).join(","))
                .join(" ")}
            />
            {active > 0 && (
              <path
                key={active}
                className={`journey-leg ${playing ? "journey-leg-playing" : ""}`}
                pathLength={1}
                d={`M${point(stops[active - 1]).join(",")} L${point(current).join(",")}`}
              />
            )}
            {sites.map((s) => {
              const [x, y] = point(s);
              const [dx, dy] = labelOffsets[s.id] || [12, -12];
              return (
                <g
                  key={s.id}
                  role="button"
                  tabIndex={0}
                  aria-label={`查看${s.name}的经历和作品`}
                  aria-pressed={current.id === s.id}
                  onClick={() => select(stops.findIndex((v) => v.id === s.id))}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      select(stops.findIndex((v) => v.id === s.id));
                    }
                  }}
                  className={`journey-marker ${current.id === s.id ? "selected" : ""}`}
                >
                  <circle cx={x} cy={y} r={17} className="marker-hit" />
                  <circle cx={x} cy={y} r={current.id === s.id ? 8 : 5} />
                  <text x={x + dx} y={y + dy}>
                    {s.name}
                  </text>
                </g>
              );
            })}
          </svg>
          <div className="journey-credit">
            地理底图：
            <a
              href="https://www.naturalearthdata.com/about/terms-of-use/"
              target="_blank"
              rel="noreferrer"
            >
              Natural Earth
            </a>{" "}
            · 仅陆地与海岸，不表示历史疆界
          </div>
        </div>
        <div className="journey-detail" aria-live="polite">
          <div className="section-kicker">
            第 {active + 1} 条地点记录 · {yearLabel(current.year)}
          </div>
          <h3>
            {current.name}
            <span>{current.modern_label}</span>
          </h3>
          <p className="quiet">此地收录 {visits.length} 条经历与创作记录</p>
          <div className="journey-visits" ref={visitList}>
            {visits.map((s) => (
              <article
                className={
                  s.sequence === current.sequence ? "active-visit" : ""
                }
                key={s.sequence}
              >
                {s.event ? (
                  <>
                    <div className="event-year">
                      {yearLabel(s.event.year_min)}
                    </div>
                    <h4>{s.event.title}</h4>
                    <p>{s.event.description}</p>
                    <RelatedWorks works={s.event.works} />
                    <Link href={`#event-${s.event.id}`}>
                      在生平年表中查看 ↗
                    </Link>
                    <details>
                      <summary>事件依据</summary>
                      <Sources items={s.event.sources} />
                    </details>
                  </>
                ) : (
                  s.creation && (
                    <>
                      <div className="event-year">{s.creation.date_label}</div>
                      <h4>
                        <Link
                          href={`/works/${s.creation.work_id}#life-context`}
                        >
                          {s.creation.display_title} ↗
                        </Link>
                      </h4>
                      <p>{s.creation.summary}</p>
                      <details>
                        <summary>创作依据</summary>
                        <Sources items={s.creation.sources} />
                      </details>
                    </>
                  )
                )}
              </article>
            ))}
          </div>
          <details>
            <summary>地点说明与依据</summary>
            <p>{current.location_note}</p>
            <a href={current.source_url} target="_blank" rel="noreferrer">
              查看今地资料 ↗
            </a>
          </details>
        </div>
      </div>
      <div className="journey-navigation">
        <button
          className="outline-button"
          disabled={active <= 0}
          onClick={() => select(active - 1)}
        >
          ← 上一条
        </button>
        <label>
          沿年表行走
          <select
            aria-label="选择行迹记录"
            value={active}
            onChange={(e) => select(Number(e.target.value))}
          >
            {stops.map((s, i) => (
              <option key={s.sequence} value={i}>
                {s.year} · {s.name} ·{" "}
                {s.event?.title || s.creation?.display_title}
              </option>
            ))}
          </select>
        </label>
        <button
          className="outline-button"
          disabled={active === stops.length - 1}
          onClick={() => select(active + 1)}
        >
          下一条 →
        </button>
      </div>
      {!!journey.unmapped_events.length && (
        <details className="journey-unmapped">
          <summary>{journey.unmapped_events.length} 条年表事件尚未标点</summary>
          <p className="quiet">保留原年表，未确定到访地点的事件不强行落点。</p>
          {journey.unmapped_events.map((e) => (
            <p key={e.id}>
              <Link href={`#event-${e.id}`}>
                {e.year_min} · {e.title} ↗
              </Link>
            </p>
          ))}
        </details>
      )}
    </section>
  );
}
