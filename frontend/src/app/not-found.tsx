import Link from "next/link";
export default function NotFound() {
  return (
    <div className="empty">
      <div className="eyebrow">此页未收录</div>
      <h1>内容不存在或尚未发布。</h1>
      <Link href="/works">返回诗文库 →</Link>
    </div>
  );
}
