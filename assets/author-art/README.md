# 作者画像试样

## 高清交付规则

作者头像和详情插画均从 `selected/` 原图生成全尺寸无损 WebP，不缩小分辨率、不放大、不重复有损压缩。运行 `node scripts/build_author_art_hd.mjs` 生成带内容哈希的高清文件及 `hd-manifest.json`，脚本逐像素核对解码结果与原图一致；再运行 `uv run python scripts/apply_author_art_hd.py`，核对数据库、作者身份和文件哈希后，在事务内切换媒体首选文件并回读验证。旧文件和媒体记录保留供回退。

日常页面使用分用途版本：作者列表（84px）和人物详情头像（108px）加载 384×384 高清缩略图，足够覆盖这些尺寸的 3 倍像素密度；详情插画继续加载全尺寸无损大图。运行 `node scripts/build_author_art_hd.mjs --thumbnails` 从选定 PNG 原图单次缩放并无损编码，生成 `thumbnail-manifest.json`；再运行 `uv run python scripts/apply_author_art_hd.py --thumbnails`，仅切换头像，详情插画保持不变。缩略图逐像素校验的是缩放后的像素，不宣称与全尺寸原图相同。

所有页面图片使用 `Image unoptimized`，直接请求各用途文件，不经过 Next.js 图片优化器。新版本通过文件名中的内容哈希避开旧缓存。完整原图及全尺寸无损头像继续保存，禁止从旧压缩副本生成新图，也不将头像缩略图用作详情插画。新环境导入顺序为原始关联、全尺寸高清版本、头像缩略图；重新执行无参数高清切换会恢复全尺寸头像，应最后执行 `--thumbnails`。

`selected/` 保存作者头像（`*-avatar.png`）和详情页配图（`*-hero.png`）原图。均为 AI 生成的文学意境图，属于艺术想象，不是历史人物真实相貌或历史场景复原。李白、杜甫、苏轼采用用户选定的版本；其余由用户要求用于项目，仍可逐张调整。网页压缩副本位于 `frontend/public/art/authors/`。执行 `uv run python scripts/apply_author_art.py --apply` 为已有作者导入媒体记录；脚本不创建作者、不修改作者发布状态，若已导入会停止以避免覆盖。

| 作者 | 文件前缀 | 意境作品 |
| --- | --- | --- |
| 李白 | li-bai | 将进酒 |
| 杜甫 | du-fu | 春望（头像为人物肖像） |
| 苏轼 | su-shi | 念奴娇·赤壁怀古 |
| 李清照 | li-qingzhao | 如梦令·常记溪亭日暮 |
| 白居易 | bai-juyi | 钱塘湖春行 |
| 王维 | wang-wei | 山居秋暝 |
| 辛弃疾 | xin-qiji | 破阵子·为陈同甫赋壮词以寄之 |
| 陆游 | lu-you | 游山西村 |
| 陶渊明 | tao-yuanming | 饮酒·其五 |
| 屈原 | qu-yuan | 离骚 |
| 杜牧 | du-mu | 山行 |
| 李商隐 | li-shangyin | 夜雨寄北 |
| 刘禹锡 | liu-yuxi | 乌衣巷 |
| 孟浩然 | meng-haoran | 春晓 |
| 王安石 | wang-anshi | 泊船瓜洲 |
| 欧阳修 | ouyang-xiu | 醉翁亭记 |
| 范仲淹 | fan-zhongyan | 岳阳楼记 |
| 韩愈 | han-yu | 早春呈水部张十八员外 |
| 李煜 | li-yu | 虞美人·春花秋月何时了 |
| 纳兰性德 | nalan-xingde | 长相思·山一程 |
