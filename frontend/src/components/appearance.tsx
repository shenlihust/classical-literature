"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Monitor, Moon, Sun, Palette, Check } from "lucide-react";
import { APPEARANCE_KEY as KEY } from "@/lib/appearance";
import styles from "./appearance.module.css";

const modes = [
  ["light", "亮色", Sun],
  ["dark", "暗色", Moon],
  ["system", "跟随系统", Monitor],
] as const;
const palettes = [
  ["jade", "青山"],
  ["ocean", "沧海"],
  ["berry", "暖笺"],
  ["graphite", "松墨"],
] as const;

function snapshot() {
  const { mode = "system", palette = "jade" } =
    document.documentElement.dataset;
  return `${mode}:${palette}`;
}
function subscribe(callback: () => void) {
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  function syncSystem() {
    const root = document.documentElement;
    if (root.dataset.mode === "system")
      root.dataset.theme = media.matches ? "dark" : "light";
    callback();
  }
  function syncStorage(event: StorageEvent) {
    if (event.key === KEY || event.key === null) {
      // Validate preferences again when another tab changes them.
      let data: { mode?: string; palette?: string } = {};
      try {
        data = JSON.parse(event.newValue || "{}");
      } catch {
        /* use defaults */
      }
      apply(
        modes.some(([id]) => id === data?.mode) ? data.mode! : "system",
        palettes.some(([id]) => id === data?.palette) ? data.palette! : "jade",
      );
      callback();
    }
  }
  window.addEventListener("appearance-changed", callback);
  window.addEventListener("storage", syncStorage);
  media.addEventListener("change", syncSystem);
  return () => {
    window.removeEventListener("appearance-changed", callback);
    window.removeEventListener("storage", syncStorage);
    media.removeEventListener("change", syncSystem);
  };
}
function apply(mode: string, palette: string) {
  const root = document.documentElement;
  root.dataset.mode = mode;
  root.dataset.palette = palette;
  root.dataset.theme =
    mode === "system"
      ? window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light"
      : mode;
}

export function Appearance() {
  const value = useSyncExternalStore(subscribe, snapshot, () => "system:jade");
  const [mode, palette] = value.split(":");
  const [error, setError] = useState(false);
  const popup = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    function outside(event: PointerEvent) {
      if (
        event.target instanceof Node &&
        !popup.current?.contains(event.target)
      )
        popup.current?.removeAttribute("open");
    }
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, []);
  function close() {
    popup.current?.removeAttribute("open");
    popup.current?.querySelector("summary")?.focus();
  }
  function choose(nextMode: string, nextPalette: string) {
    apply(nextMode, nextPalette);
    try {
      localStorage.setItem(
        KEY,
        JSON.stringify({ mode: nextMode, palette: nextPalette }),
      );
      setError(false);
    } catch {
      setError(true);
    }
    window.dispatchEvent(new Event("appearance-changed"));
  }
  return (
    <details
      className={styles.appearance}
      ref={popup}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          close();
        }
      }}
    >
      <summary aria-label="外观设置">
        <Palette size={18} aria-hidden="true" />
        <span>外观</span>
      </summary>
      <div className={styles.panel}>
        <div className={styles.panelHeading}>
          <strong>阅读，随你喜欢</strong>
          <button type="button" onClick={close}>
            完成
          </button>
        </div>
        <fieldset>
          <legend>显示模式</legend>
          <div className={styles.modes}>
            {modes.map(([id, label, Icon]) => (
              <label key={id}>
                <input
                  type="radio"
                  name="appearance-mode"
                  value={id}
                  checked={mode === id}
                  onChange={() => choose(id, palette)}
                />
                <Icon size={18} aria-hidden="true" />
                <span>{label}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend>阅读主题 · 整站配色</legend>
          <div className={styles.palettes}>
            {palettes.map(([id, label]) => (
              <label key={id}>
                <input
                  type="radio"
                  name="appearance-palette"
                  value={id}
                  checked={palette === id}
                  onChange={() => choose(mode, id)}
                />
                <span
                  className={styles.swatch}
                  data-palette={id}
                  aria-hidden="true"
                />
                <span>{label}</span>
                {palette === id && <Check size={15} aria-hidden="true" />}
              </label>
            ))}
          </div>
        </fieldset>
        <p role="status">
          {error
            ? "已应用；浏览器存储受限，刷新后可能无法保留。"
            : "选择会保存在当前浏览器。"}
        </p>
      </div>
    </details>
  );
}
