import { Heading } from "@/components/shared";
import { SavedList } from "@/components/bookmark";
export const metadata = { title: "我的书签" };
export default function Saved() {
  return (
    <>
      <Heading
        eyebrow="留一页，待重读"
        title="我的书签"
        description="保存在当前浏览器中，换设备不会自动同步。"
      />
      <SavedList />
    </>
  );
}
