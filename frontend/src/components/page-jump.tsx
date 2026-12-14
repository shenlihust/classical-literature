import Form from "next/form";
import styles from "./page-jump.module.css";

export default function PageJump({
  action,
  page,
  pages,
  filters,
}: {
  action: string;
  page: number;
  pages: number;
  filters: Record<string, string>;
}) {
  return (
    <Form
      key={`${page}:${JSON.stringify(filters)}`}
      action={action}
      className={styles.jump}
    >
      {Object.entries(filters)
        .filter(([, value]) => value)
        .map(([name, value]) => (
          <input key={name} type="hidden" name={name} value={value} />
        ))}
      <label>
        跳至
        <input
          aria-label="跳转页码"
          name="page"
          type="number"
          inputMode="numeric"
          min={1}
          max={pages}
          step={1}
          required
          defaultValue={page}
        />
        页
      </label>
      <span>共 {pages} 页</span>
      <button type="submit">跳转</button>
    </Form>
  );
}
