"use client";
export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <div className="empty">
      <h1>诗文暂未送达</h1>
      <p>内容服务连接失败，请稍后重试。</p>
      <button className="primary" onClick={reset}>
        重新加载
      </button>
    </div>
  );
}
