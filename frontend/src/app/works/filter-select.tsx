"use client";

import { useEffect, useId, useRef, useState } from "react";
import Link from "next/link";
import { Check, ChevronDown, Search } from "lucide-react";
import styles from "./filter-select.module.css";

type Option = { value: string; label: string; href: string };

export default function FilterSelect({
  label,
  value,
  options,
  searchable = false,
}: {
  label: string;
  value: string;
  options: Option[];
  searchable?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const id = useId();
  const visible = options.filter(
    (option) => !option.value || option.label.includes(query.trim()),
  );

  useEffect(() => {
    if (!open) return;
    const dismiss = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", dismiss);
    const focusTarget = panel.current?.querySelector<HTMLElement>(
      searchable ? "input" : '[aria-current="true"], a',
    );
    focusTarget?.focus();
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open, searchable]);

  return (
    <div
      className={styles.root}
      ref={root}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          setOpen(false);
          trigger.current?.focus();
        }
        if (open && ["ArrowDown", "ArrowUp"].includes(event.key)) {
          event.preventDefault();
          const links = Array.from(
            panel.current?.querySelectorAll<HTMLAnchorElement>("a") || [],
          );
          const current = links.indexOf(
            document.activeElement as HTMLAnchorElement,
          );
          const next =
            event.key === "ArrowDown"
              ? current + 1
              : current < 0
                ? links.length - 1
                : current - 1;
          links[(next + links.length) % links.length]?.focus();
        }
      }}
    >
      <button
        ref={trigger}
        type="button"
        className={styles.trigger}
        aria-label={`${label}：${options.find((option) => option.value === value)?.label}`}
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        aria-haspopup="dialog"
        onClick={() => {
          setQuery("");
          setOpen(!open);
        }}
        onKeyDown={(event) => {
          if (!open && ["ArrowDown", "ArrowUp"].includes(event.key)) {
            event.preventDefault();
            setQuery("");
            setOpen(true);
          }
        }}
      >
        <span>{options.find((option) => option.value === value)?.label}</span>
        <ChevronDown size={16} aria-hidden="true" />
      </button>
      {open && (
        <div
          ref={panel}
          id={id}
          role="dialog"
          aria-label={`选择${label}`}
          className={styles.panel}
        >
          {searchable && (
            <div className={styles.search}>
              <Search size={16} aria-hidden="true" />
              <input
                aria-label={`搜索${label}`}
                placeholder={`搜索${label}姓名`}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>
          )}
          <div className={styles.options}>
            {visible.map((option) => (
              <Link
                key={option.value}
                href={option.href}
                scroll={false}
                prefetch={false}
                aria-current={option.value === value ? "true" : undefined}
                onClick={() => {
                  setOpen(false);
                  trigger.current?.focus();
                }}
              >
                <span>{option.label}</span>
                {option.value === value && (
                  <Check size={16} aria-hidden="true" />
                )}
              </Link>
            ))}
            {visible.length === 1 && query.trim() && <p>没有匹配的{label}</p>}
          </div>
        </div>
      )}
    </div>
  );
}
