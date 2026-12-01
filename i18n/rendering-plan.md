# Brogue CE 1.15.1 汉化 — 渲染方案

> 阶段 4 调研文档。只做调研与方案设计，不改源码、不编译。
> 调研日期：2026-12-01。源码版本：BrogueCE v1.15.1（`src/`）。
> 目标平台：Windows SDL2 构建（`build-windows.sh` + mingw-w64 交叉编译）。

## 结论先行

**推荐方案 B：接入 SDL_ttf + CJK TTF 字体（Noto Sans CJK 子集化），中文走 TTF 渲染；ASCII 与地图贴图保持现有 tileset 管线不动。**

- 方案 A（位图字库嵌进 tileset）在纸面上可行，但要把 tileset 从 24 行扩到 **241 行**、PNG 高度从 5,568 px 扩到 **55,912 px**，会撞上 GPU 纹理尺寸上限（大窗口/全屏下无法渲染），且每次加字都要重跑约 20 分钟的 `optimizeTiles` 并重做整张大图。
- 方案 B 只新增一个库（SDL2_ttf，mingw 包现成，与现有 SDL2/SDL2_image 同款获取方式）+ 一个字体文件，中文渲染与现有管线解耦，回归风险最小，扩展新字只需重新子集化字体。
- 无论选 A 还是 B，**文本层的改造是共用的、躲不掉的**：UTF-8 解码 + 显示宽度（中文 2 格）必须做，约占总工作量的一半以上。

---

## 1. 渲染管线实测：字符串到屏幕的完整路径

### 1.1 文本层（游戏逻辑，平台无关）

```
char* 字符串（UTF-8 字节流，含 COLOR_ESCAPE 颜色转义）
→ printString() src/brogue/IO.c:3914
→ plotCharToBuffer() src/brogue/IO.c:1808
→ plotCharWithColor() src/brogue/IO.c:1746
→ displayBuffer.cells[x][y] screenDisplayBuffer，见 Rogue.h:1310
→ commitDraws() / refreshScreen() src/brogue/IO.c:857 / 890
→ brogueConsole.plotChar 指针 src/platform/platform.h:57（SDL2 下指向 _plotChar）
```

关键实测细节：

- **`printString`（IO.c:3914）是按字节循环的**：`for (i=0; theString[i]!= '\0' && x < COLS; i++, x++)`，每字节调一次 `plotCharToBuffer(theString[i], …)`，`x` 每字节 +1。中文 UTF-8 是 3 字节/字，今天一个汉字会被当成 3 个独立的“字符”画出 3 格乱码（`char` 是有符号的，高位字节还会变成负值进 `displayGlyph`）。
- **`plotCharWithColor`（IO.c:1746）**：只做一件事——把 `character`（`enum displayGlyph`）+ 前景/背景色（0–100）写进 `displayBuffer.cells[loc]`。它不画画，只写缓冲。另有随机颜色抖动（`redRand` 等）和“前景色==背景色则画空格”的逻辑，与汉化无关。
- **`cellDisplayBuffer`（Rogue.h:1303）**：`{ enum displayGlyph character; char foreColorComponents[3]; char backColorComponents[3]; char opacity;}`。**一个格子只能存一个 glyph**，这是全角 2 格设计必须绕过的核心约束（见 §3.3）。
- **`commitDraws`（IO.c:857）**：逐格对比 `displayBuffer` 与 `previouslyPlottedCells`，只把变化的格子经 `plotChar()` 交给平台层。`refreshScreen`（IO.c:890）是全量重画。两者都是按格子调 `plotChar`，**平台层看不到“字符串”，只能看到一个个格子**——所以中文的“一个字占两格”必须在文本层就拆成两格写入，平台层只负责认出“这是中文左半 / 右半”。
- **换行/定宽逻辑全是按字节算的**，必须一起改（见 §4）：
- `strLenWithoutEscapes`（Combat.c:1276）：数 `char` 个数，跳过 4 字节颜色转义。调用点：Buttons.c:49/226（按钮宽）、Combat.c:713/861（物品名/怪物名短名分支）、IO.c 多处（居中、消息截断）。
- `breakUpLongWordsIn`（IO.c:3933）+ `wrapText`（IO.c:3973）+ `printStringWithWrapping`（IO.c:4020）：按字节数词宽、按空格断行。
- **没有任何现成的 UTF-8 / 宽字符处理**：全源码 grep `utf8|UTF-8|wchar|mbtowc|mbrtowc|wcwidth`（`.c/.h`）**零命中**。`glyphToUnicode`（platformdependent.c:44）只是把 `G_xxx` 枚举映射回一个 ASCII/Unicode 码点（供 curses/web 平台用），与中文无关；SDL2 平台只在 `fontIndex` 的非贴图分支里调用它（见 §1.2）。
- **中文输入目前是被显式丢掉的**：sdl2-platform.c:187，`SDL_TEXTINPUT` 事件只接受首字节 `< 0x80` 的输入。MVP 不做中文输入（见 §7），但种子/存档名想打中文是后续工作。

### 1.2 平台层（SDL2，Windows 构建走这条）

```
_plotChar() src/platform/sdl2-platform.c:389
→ fontIndex(glyph) src/platform/sdl2-platform.c:343
→ updateTile(row, col, tileIndex, …) src/platform/tiles.c（updateTile）
→ screenTiles[ROWS][COLS] tiles.c 内部缓冲
→ updateScreen() tiles.c：createTextures() + 5 步绘制
```

- **`fontIndex`（sdl2-platform.c:343）**：ASCII（<128）直接当 tile 号 0–127；`G_xxx`（128–258）在贴图模式下映射到 tile `glyph + 128 - 2`（256+）；非贴图模式走 `glyphToUnicode` 再查一张 0x80–0xFF 的小表。**tile 号就是一切**：`updateScreen` 里 `tileRow = charIndex / 16`、`tileColumn = charIndex % 16`，从 4 张预渲染纹理里抠一块 `SDL_RenderCopy` 出来。
- **`updateTile`** 只写 `screenTiles` 缓冲（含前后景色 + `charIndex` + `needsRefresh`），不立即画。
- **`updateScreen`**：先画背景色（step -1），再分 4 遍按纹理画前景（因为窗口宽通常不是 COLS=100 的倍数，相邻格子的 tile 会差 1 px，所以备了 W/H、W+1/H、W/H+1、W+1/H+1 四张纹理）。前景用 `SDL_SetTextureColorMod` 把白色字形染成前景色——**这个“白字形 + 颜色调制”的机制，SDL_ttf 渲染的白色字形可以原样复用**（见 §3.2）。
- **tileset（`src/bin/assets/tiles.png`）**：实测 2048×5568 px、16 列 × 24 行 = 384 个 tile，每个 128×232 px。`tiles.bin` 实测 147,456 字节 = `tileShifts[24][16][2][64][3]`（int8_t），即每 tile 在 64 种可能尺寸下的亚像素偏移优化表。
- **`optimizeTiles`（tiles.c:352）**：注释自述“约 2 分钟”。`initTiles`（tiles.c:446）启动时若找不到 `tiles.bin` 就现场跑优化并写盘。也就是说 tiles.bin **可以预生成、随游戏分发**，玩家机器上不需要跑优化——但开发期每次改 PNG 都要重跑。
- **屏幕网格**：`COLS=100`、`ROWS=31+MESSAGE_LINES`（MESSAGE_LINES=3，即 34 行），`DCOLS=79`（地图区宽 = COLS − 侧边栏 20 − 1），`STAT_BAR_WIDTH=20`（Rogue.h:127–128、168、174）。

### 1.3 结论：改造的分层

| 层 | 现状 | 汉化要改什么 | 与 A/B 选择是否有关 |
|---|---|---|---|
| 文本层（IO.c、Combat.c 等） | 按字节遍历、1 字节 = 1 格 | UTF-8 解码、显示宽度、双格写入、换行/宽度函数 | **无关，两方案共用** |
| displayBuffer（Rogue.h） | 每格一个 `enum displayGlyph` | 编码中文 glyph（见 §3.3 的槽位方案） | 无关，共用 |
| 平台层 SDL2 | tile 号 → 纹理抠图 | A：扩 tileset；B：TTF 字形缓存 + 一次额外绘制 pass | **有关，分水岭** |
| 输入层 | 只收 ASCII | 暂不动（§7） | 无关 |

---

## 2. 方案 A 评估：CJK 位图字库嵌进 tileset

### 2.1 要多少个汉字（实测统计）

对 `i18n/*.tsv` 的 `zh` 列去重统计（Python，`U+4E00–U+9FFF`、`U+3400–U+4DBF`、`U+F900–U+FAFF`）：

| 表 | 去重汉字 |
|---|---|
| strings.tsv（总表） | 1,726 |
| data.tsv | 1,619 |
| message.tsv | 724 |
| ui.tsv | 386 |
| platform.tsv | 189 |
| **全部去重后合计** | **1,726** |

另有全角标点 7 个：`！（），：；？`（其余中文标点如 `。、…—「」` 在现有翻译里没出现，但后续翻译可能引入，须预留）。

- **共 1,733 个字形。**注意这是“翻译表里实际用到的”，不是 GB2312 的 6,763 字、也不是 GBK 的 2 万字。后续翻译新增生僻字会超出这个集合——方案 A 下每加一个字都要重做 tileset（见 §2.4）。
- 建议在 1,733 之外再加约 200 个高频字/标点做缓冲（`。、…—「」『』《》〈〉〔〕·～` 等 + 常用人名/地名用字），按 **~1,950 字**规划。

### 2.2 tileset 要扩到多大

- 每个汉字是全角，占 2 格 → 在 tile 体系里必须画成 **左右两个半 tile**（见 §2.3）。1,733 字 × 2 = **3,466 个 tile**，占 217 行（3,466 / 16 = 216.6 → 217）。
- `TILE_ROWS`：24 → **241 行**；`tiles.png`：2048×5,568 → **2048×55,912 px**（高 10 倍）；PNG 文件约从 405 KB 膨胀到 **4–6 MB**（汉字笔画密，不可压性高）。
- `tiles.bin`：147,456 字节 → **1,480,704 字节**（241×16×2×64×3），约 1.4 MB。
- `TileProcessing`（tiles.c:25）是写死的 `char[24][17]` 字面量表，要扩到 241 行并逐 tile 标处理方式（汉字半 tile 应标 `t` 文本类，见 §2.3）；`tilePadding`、`tileEmpty`、`tileShifts` 等静态数组同步变大。
- `optimizeTiles` 耗时与 tile 数基本成正比：384 tile 约 2 分钟 → 3,850 tile 约 **20 分钟**。可以预生成（随游戏分发 tiles.bin，玩家机器不跑优化），但**开发期每次改字/改图都要重跑 20 分钟**，且优化过程会弹一个 400×300 的 SDL 窗口逐 tile 展示，不能静默跑在 CI 里。
- **致命问题——纹理尺寸上限**：`createTextures` 里纹理高度是 2 的幂，需 ≥ `tileHeight × TILE_ROWS`。当前 24 行时无压力；241 行时：
- 常规窗口（tile 约 13×24 px）：241×24 = 5,784 → 8,192 纹理，勉强可行；
- 大窗口（tile 64 px，上限 `MAX_TILE_SIZE`）：241×64 = 15,424 → 需 16,384 高纹理，**超过大量老显卡/核显的 8,192 上限**；
- 全屏大显示器走“单张大纹理 + 线性插值”分支时 tile 高可达 232 px：241×232 = 55,912 → 需 65,536 高纹理，**没有任何消费级 GPU 支持**。

也就是说，**直接扩展主 tileset 会在大窗口/全屏下直接画不出字**。绕法是把 CJK 做成独立的第二张 tileset、第二套纹理（`cjk.png` + 独立的 `initCjkTiles` / `updateCjkTile` / 绘制 pass），主 tileset 完全不动。但那样一来，方案 A 也要新写一套并行管线，省下的只是“不用接新库”，代价是自研一套位图字体生成 + 管理流程。

### 2.3 全角 2 格在 tile 体系里怎么做

tile 是 128×232 px、宽高比约 0.55（瘦高）；汉字字形接近正方形。唯一自然的做法：

- **左右半 tile 法**：把汉字按 256×232 px 渲染（两个 tile 宽、一个 tile 高，接近正方形），再沿中线切成左/右两个 128×232 的 tile。左半 tile 画在第 x 格，右半 tile 画在第 x+1 格。
- 绘制时文本层一次写两格：左格 glyph = 该字左半的 tile 号，右格 glyph = 右半的 tile 号。右格必须能被认出来是“续格”（鼠标悬停、重画、消息滚动时不能把它当独立字符），做法见 §3.3。
- **字形质量**：汉字在 256×232 的源分辨率下渲染再缩到屏幕上的约 26×24 px，笔画会糊。`downscaleTile` 对 `t` 类 tile 有 x-height/基线对齐和“减淡加粗”处理，是为拉丁字母调的，对汉字笔画（横细竖粗、大量 1 px 笔画）不友好；汉字半 tile 应标 `f`（fit，保持长宽比）或新增一类处理，效果需实测。亚像素优化（`tileShifts`）对汉字这种高频笔画图的收益有限，20 分钟优化费大半是白花的。
- **字库来源**：仍需一个 CJK TTF（如 Noto Sans CJK）做“母版”，用脚本（Python + fontTools/Pillow）在离线时把 1,733 字逐个渲染成位图、切半、拼进 `cjk.png`。即方案 A 也要引入字体文件和一套生成脚本，只是不随游戏分发。

### 2.4 方案 A 小结

| 维度 | 结论 |
|---|---|
| 可行性 | 可行，但主 tileset 直扩不可行，必须独立第二 tileset |
| 工作量 | 大：字体渲染脚本 + 拼图 + TileProcessing/常量全改 + 第二套纹理管线 + 20 分钟优化流程 |
| 质量 | 中：小尺寸下汉字笔画糊，依赖 `downscaleTile` 的拉丁调校 |
| 扩展性 | 差：每加一个新字 → 改脚本 → 重拼图 → 重跑 20 分钟优化 → 重发 tiles.bin |
| 回归风险 | 中高：动 `TILE_ROWS` 等全局常量和 `createTextures`，影响全部现有贴图 |
| 运行时成本 | 纹理内存 +1 张大图；帧率无影响（仍是 RenderCopy） |

---

## 3. 方案 B 评估：SDL_ttf + CJK TTF

### 3.1 库好不好拿

**好拿，与现有依赖同款路子。**

- 项目现用 mingw 交叉编译，`deps/` 里已有 `SDL2-2.32.10`、`SDL2_image-2.8.12` 的 mingw 开发包（`SDL2_ttf` 官方同样提供 `SDL2_ttf-devel-*-mingw.tar.gz`，目录结构与 SDL2_image 一致，解压进 `deps/` 即可）。
- MSYS2 也有现成包：`mingw-w64-x86_64-sdl2-ttf` 2.24.0（2026-11-09 构建，packages.msys2.org 可查）。两种来源二选一，推荐与现有 `deps/` 保持一致的官方 tarball。
- 构建改动极小：`src/Makefile:44` 现有 `libs += $(shell $(SDL_CONFIG) --libs) -lSDL2_image`，后面加 `-lSDL2_ttf` 即可；`build-windows.sh` 里加一行解压/校验 SDL2_ttf 前缀（与 SDL2_image 同款写法）。
- 运行时多带几个 DLL：`SDL2_ttf.dll` + `libfreetype-6.dll` + `libharfbuzz-0.dll`（SDL2_ttf 2.24 的依赖，另有 freetype 自身的 bz2/png/zlib，视版本而定）。**必须在 `build-windows.sh` 里加一步校验**（`x86_64-w64-mingw32-objdump -p` 或 ldd 式检查），缺 DLL 游戏启动即失败，且 Windows 上报错信息不明显。

### 3.2 字体：选型、体积、子集化

- **字体选 Noto Sans CJK SC（思源黑体简体中文），OFL 开源协议，可随游戏分发**，与 Brogue 现有的无衬线像素风在观感上接近（都是几何感较强的无衬线；中文没有像素字体可用，思源是稳妥选择）。
- 完整 `NotoSansCJKsc-Regular.otf` 约 16 MB，含 4 万多字。**必须子集化**：用 `fontTools` 的 `pyftsubset`，只保留 1,733 个已用字 + 约 200 个预留字 + ASCII（TTF 路径也可顺带接管 ASCII，但不建议——ASCII 留在 tileset 里，零回归），子集化后约 **0.5–1 MB**。
- 子集化是离线一步：翻译表新增汉字时重新跑 `pyftsubset`（秒级），不需要改代码、不需要重跑优化。**要在 i18n 流程里加一条校验**：构建时扫描全部 `zh` 文本，若有字不在子集里就报错（或启动时 `TTF_HasGlyph()` 逐字检查并记日志），避免缺字变方框/空白。
- 也可以直接带完整 16 MB 字体，省掉子集化流程。建议先带子集化字体（体积小、分发轻），完整字体做兜底。

### 3.3 要改哪些渲染入口（核心设计）

**原则：ASCII 与地图贴图 100% 走老路，只有中文码点进 TTF 路径。**

1. **字形编码（文本层与平台层之间的契约）**：`cellDisplayBuffer.character` 是 `enum displayGlyph`（int），现有最大值 258（`G_xxx` 共 131 个，128–258）。中文不进枚举，改用**槽位编码**：
- 定义 `CJK_GLYPH_BASE = 0x10000`。启动时（或首次出现时）为每个中文码点分配一个槽位 `slot`，建两张表：`codepoint → slot`、`slot → codepoint`。
- 左格写入 `CJK_GLYPH_BASE + 2*slot`，右格写入 `CJK_GLYPH_BASE + 2*slot + 1`（续格标记）。
- 好处：`cellDisplayBuffer` 结构体**一个字节都不用改** → 存档格式（`pcell.rememberedAppearance` 也嵌这个结构体）完全兼容；地图格子永远不会产生中文 glyph，老逻辑不受影响；`commitDraws` 的逐格变化检测天然适用（左右格一起写、一起变）。
- 槽位上限：1,733 字 → 3,466 个 glyph 值，int 绰绰有余。
2. **`_plotChar`（sdl2-platform.c:389）拦截**：入口先判断 `inputChar >= CJK_GLYPH_BASE`：
- 是中文：不调 `updateTile`（避免 `fontIndex` 把大数值当 tile 号算出越界行列），改为写并行缓冲 `cjkTiles[y][x] = { codepoint, fore, back}`；同时把左右两格的 tile 缓冲写成空格（背景色照常画，见下一点）。
- 是续格（奇数槽位）：只更新 `cjkTiles` 的续格标记，不重复画。
- 其余：一字不改走老路。
3. **`updateScreen`（tiles.c）加一个 CJK 绘制 pass**：在现有 5 步（背景 + 4 张纹理）之后加第 6 步，遍历 `cjkTiles`，对每个左格：
- 从**字形纹理缓存**取该码点的 `SDL_Texture`（见下一点），`SDL_SetTextureColorMod` 染成前景色；
- 目标矩形 = 左格 + 右格拼起来的矩形：`x = col * outputWidth / COLS`，宽 = 两格宽之和，高 = 一格高。汉字字形按正方形 fit 进这个矩形（格子是瘦高的，两格拼起来约 25.6×23.5 px @1280×800，接近正方形，天然合适）。
- 背景色已由 tile pass 画好（左右格都是空格 tile），TTF 纹理只需画前景字形，blend 模式与现有 tile 一致（`SDL_BLENDMODE_BLEND`）。
4. **字形纹理缓存**：`TTF_RenderGlyph_Blended(font, codepoint, white)` 渲染白色带 alpha 字形 → `SDL_CreateTextureFromSurface`，按码点缓存。首次出现时约 1 ms/字，之后 0 成本；1,733 字全缓存约 5–15 MB（按渲染尺寸 48 px 计，单个纹理约 9 KB），可接受。**窗口尺寸变化时**（`createTextures` 检测到 tile 尺寸变了）清空缓存重建，或固定用 2 倍显示尺寸渲染、绘制时缩放（轻微模糊但实现简单，二选一，MVP 用后者，见 §5）。
5. **初始化/清理**：SDL2 平台启动时 `TTF_Init()` + `TTF_OpenFont("assets/NotoSansCJKsc-subset.otf", …)`；字体缺失时降级：中文画成 `?` 并记日志，不崩溃（总比启动失败强）。

### 3.4 对齐与性能

- **对齐**：TTF 字形是按“字形边界框”渲染的，`TTF_GlyphMetrics` 可取 advance/ bearing；绘制时把字形在双格矩形内水平垂直居中即可。汉字没有基线对齐问题（方块字天然等高），比拉丁字母好对齐得多。HiDPI 下用 `SDL_GetRendererOutputSize` 的输出尺寸算格子，与现有 tile 逻辑同一套坐标。
- **性能**：每帧中文开销 = 每个中文左格一次 `SDL_RenderCopy`，与 tile 完全同量级；满屏中文（34 行 × 50 字 = 1,700 字）也只是 1,700 次 RenderCopy，现代 GPU 无压力。`TTF_RenderGlyph_*` 只发生在首次出现时，不在帧循环里。软件渲染（`--no-gpu`）下 `updateScreen` 只重画 `needsRefresh` 的格子，CJK 缓冲要同步维护 `needsRefresh` 标志（与 `ScreenTile` 同款做法），否则软件渲染下中文残影/不刷新。
- **颜色**：TTF 字形渲染成白色，`SDL_SetTextureColorMod` 染色，与 tile 前景色机制完全一致，所以彩色文本（药水名、伤害数字颜色等）天然支持。

### 3.5 方案 B 小结

| 维度 | 结论 |
|---|---|
| 可行性 | 高：库现成、字体现成、改动点集中 |
| 工作量 | 中：新库接入 + 字形缓存 + 一个绘制 pass + 文本层共用改造 |
| 质量 | 高：真实矢量字形、hinting，任意尺寸清晰 |
| 扩展性 | 好：加字 = 重新子集化字体（秒级），代码不动 |
| 回归风险 | 低：ASCII/贴图路径零改动；中文是新增分支 |
| 运行时成本 | +3 个 DLL、+约 1 MB 字体、+5–15 MB 字形缓存 |

---

## 4. 共用改造：UTF-8 解码与显示宽度（两方案都必须做）

这是汉化渲染的一半工作量，与 A/B 选择无关，建议先做、单独验证。

### 4.1 新增基础函数（建议放 `src/brogue/Utilities.c`，声明进 `Rogue.h`）

```c
// 解一个 UTF-8 码点：返回码点值，*bytesConsumed 为字节数；非法字节返回 U+FFFD、耗 1 字节
unsigned int utf8Decode(const char *s, int *bytesConsumed);
// 显示宽度：ASCII/半角=1，CJK/全角=2（U+1100–U+115F、U+2E80–U+9FFF、U+F900–U+FAFF、U+FF01–U+FF5E 等）
short charDisplayWidth(unsigned int codepoint);
// 整串显示宽度（跳过 COLOR_ESCAPE 转义）
short strDisplayWidth(const char *str);
```

- **ASCII 快捷路径**：`byte < 0x80` 时行为与今天完全一致，老代码零回归。
- **非法 UTF-8**：按 1 字节跳过、画 `?`，不崩溃（翻译表是人工维护的，总有手滑的时候）。

### 4.2 要改的函数清单

| 函数 | 文件:行 | 改法 |
|---|---|---|
| `printString` | IO.c:3914 | 循环改按码点：解 UTF-8 → `plotCharToBuffer` 写左格（中文 glyph），`x++` 再写右格（续格），`x` 共进 2；行尾 `x < COLS` 检查要按“剩余格数 ≥ 字宽”算，中文在行尾只剩 1 格时不拆字、整字移到下一行（由 `wrapText` 保证，见 §6.3） |
| `printStringWithWrapping` | IO.c:4020 | 同上，按码点循环；`px` 按显示宽度推进 |
| `wrapText` | IO.c:3973 | 词宽按 `strDisplayWidth` 算；断行点只在空格/换行；**双语名词视为不可拆原子**（见 §6.3） |
| `breakUpLongWordsIn` | IO.c:3933 | 词宽按显示宽度算；超长词不断字、不断中文词，整词换行 |
| `strLenWithoutEscapes` | Combat.c:1276 | 改为显示宽度版（名字保留，语义从“字符数”变“格数”）；所有调用点（Buttons.c:49/226、Combat.c:713/861、IO.c）复核一遍——它们要的都是显示宽度，改后语义反而更对 |
| `plotCharWithColor` / `plotCharToBuffer` | IO.c:1746/1808 | 本体不用改（只写缓冲）；但调用方要保证中文一次写两格，见 §4.3 |
| `commitDraws` / `refreshScreen` | IO.c:857/890 | 不用改（逐格调 `plotChar`，中文左右格各自触发） |
| `fontIndex` / `_plotChar` | sdl2-platform.c:343/389 | **方案 B**：加中文拦截（§3.3）；**方案 A**：改映射到 CJK tileset |
| `updateScreen` / `createTextures` | tiles.c | **方案 B**：加 CJK pass；**方案 A**：第二套纹理管线 |
| `glyphToUnicode` | platformdependent.c:44 | 不用改（curses/web 平台不在本次目标内；中文 glyph 走不到这里，因为 Windows 构建只用 SDL2 平台） |
| 文本输入 | sdl2-platform.c:187 | 暂不动（§7）；中文输入是后续工作 |

### 4.3 双格写入的约定

- 中文码点在 `printString` 里产生两个 `plotCharToBuffer` 调用：左格 glyph = `CJK_GLYPH_BASE + 2*slot`，右格 = `+1`。前景/背景色两格相同。
- **续格是“哑格”**：鼠标悬停查格、消息滚动、存档重画等读到续格时，应把它当作左格的一部分（读左格的 glyph）。所有读 `displayBuffer.cells[x][y].character` 的地方要顺带检查“是不是续格”——目前已知的读点是 `commitDraws`、`refreshScreen`、`saveDisplayBuffer`/`restoreDisplayBuffer`（IO.c:1963–1992 附近）以及地图重绘。逐个核查，续格一律按左格处理或跳过。
- 地图格子（`displayLevel` 等）永远只写 ASCII/`G_xxx`，不受影响。

---

## 5. 最小可行验证（MVP）

目标：**先让几个中文字符能显示、不乱码**，再逐步接全量翻译。按顺序做，每步可独立验证。

### MVP-1：TTF 通路打通（不碰文本层）

1. `deps/` 放入 SDL2_ttf mingw 包；`src/Makefile:44` 加 `-lSDL2_ttf`；`build-windows.sh` 加 DLL 校验。
2. `sdl2-platform.c` 启动时 `TTF_Init()`，加载 `bin/assets/NotoSansCJKsc-subset.otf`（先用完整版字体验证，子集化后补）。
3. 在 `_plotChar` 里对 `CJK_GLYPH_BASE` 编码做拦截 + 字形缓存 + `updateScreen` 加 CJK pass（§3.3）。
4. **验证方法**：主菜单标题处写死一串测试 glyph（直接调 `plotCharWithColor` 写 `CJK_GLYPH_BASE` 编码的“你好世界”四个字，不走 `printString`）。跑 `bin/brogue.exe`，截图（游戏内截图功能 `_takeScreenshot`，或系统截图），确认 4 个字清晰、无乱码、每字占 2 格、颜色正确。
- 通过标准：字形正确、位置正确、改窗口大小后仍正确、切全屏后仍正确。

### MVP-2：UTF-8 解码 + 单条中文消息

1. 加 `utf8Decode` / `charDisplayWidth` / `strDisplayWidth`（§4.1）。
2. `printString` 改按码点循环（§4.2），其余函数暂不动。
3. **验证方法**：把开场欢迎消息临时换成一句中文（如“欢迎来到地牢。”），进游戏看消息行：不乱码、不断字、行尾不溢出。再把一句战斗消息换成中文，确认颜色转义（`COLOR_ESCAPE`）与中文混排正常。

### MVP-3：换行与宽度函数

1. `wrapText` / `breakUpLongWordsIn` / `strLenWithoutEscapes` 改显示宽度版。
2. **验证方法**：放一段超长中文描述进物品说明框，确认按词换行、中文词不断开、框内不溢出；背包里放一个最长双语名词（§6），确认一行放得下或按 §6.4 规则缩短。

### MVP-4：全量接入 + 验收

1. 翻译表全量接入；字体重新子集化（覆盖全部 1,733 字）；构建时加缺字校验。
2. **验收清单**：主菜单、背包、地面物品、物品描述、怪物名、战斗消息、死亡结算、帮助屏，逐屏截图核对；窗口 1280×800、1920×1080、全屏、`--no-gpu` 软件渲染各跑一遍；中文输入仍不可用是已知缺口（§7），不列入验收。

> 注意：MVP 各步都要能用现有 `build-windows.sh` 交叉编译出 `bin/brogue.exe` 后在 Windows 上跑通验证；不要在 Linux 下用 SDL2 原生构建代替验证（纹理/字体路径与 Windows 构建有差异）。

---

## 6. 中英对照：混合宽度字符串的排版（新增需求）

> Eric 要求：名词类字符串（物品名、怪物名、药水/卷轴/魔杖/法杖/戒指/护符名等，`data.tsv` 里的名词）显示为 **“中文 (English)”**，例如“生命药水 (Potion of Life)”。消息、描述、界面文案等长文本只显示中文。

### 6.1 宽度计算：基本公式

显示宽度按格算（§4.1 的 `strDisplayWidth`）：

```
宽度 = Σ 每个字符的宽度
ASCII（含半角括号、空格、数字）= 1 格
汉字 / 全角标点 = 2 格
COLOR_ESCAPE 颜色转义 = 0 格
```

示例（括号统一用**半角 `()`**，比全角 `（）` 每对省 2 格，且与英文部分观感一致）：

| 字符串 | 算式 | 宽度 |
|---|---|---|
| 生命药水 (Potion of Life) | 4×2 + 1 + 16×1 | **25 格** |
| 镜像图腾 (mirrored totem) | 4×2 + 1 + 16×1 | **25 格** |
| 龙 (dragon) | 1×2 + 1 + 8×1 | **11 格** |
| 致幻药水 (Potion of Hallucination) | 4×2 + 1 + 24×1 | **33 格** |

实测统计（`data.tsv` 名词启发式筛选：英文无句号、≤45 字符、中文 ≤15 字，共 890 条）：

- 双语名词宽度：**中位数 19 格，p90 42 格，最大约 74 格**（最大值那几条其实是混入的短句片段，真名词一般 ≤ 45 格）。
- 对比：纯中文名词中位数 6 格、最大 28 格；纯英文原名中位数 11 格、最大 45 格。
- 结论：**中英对照约等于中文宽度 + 英文宽度 + 3 格**（空格 + 一对括号），比纯中文长约 2–3 倍。排版上必须按“混合宽度”算，任何按字节数或按字符数算长度的老逻辑都会算错。

### 6.2 能放得下的地方 vs 放不下的地方

屏幕硬约束：整行 `COLS = 100` 格，地图区 `DCOLS = 79` 格，侧边栏 `STAT_BAR_WIDTH = 20` 格，消息区 3 行 × 100 格。

| 显示位置 | 宽度上限 | 双语名词放不放得下 | 处理 |
|---|---|---|---|
| 消息行（拾取/战斗/事件消息） | 100 格/行，可换行 | 绝大多数放得下；消息本身还会 wrap | 名词作原子换行（§6.3）；超长消息整体换行 |
| 物品描述框、帮助框 | 框宽（通常 60–79 格） | 放得下，wrap 即可 | 同上 |
| 背包列表、地面物品列表 | 每行一个物品，行宽 ≈ 79 格 | **全部放得下**（真名词最大约 45 格，加上数量/装备标记约 50 格） | 不用缩短；但要逐项核查列表行的实际可用宽（有无前缀字母/数量后缀占格） |
| 侧边栏（20 格） | 20 格 | **放不下** | 侧边栏不显示完整双语名词（只显示状态数字与装备位图标/短名）；如未来要在侧边栏显示装备名，只显示中文部分 |
| 战斗短消息（Combat.c:713 的 `<= 8` 分支） | 语义是“名字够短才用某种简写句式” | 阈值必须从“8 字节”改成“8 格显示宽度”再复核 | 改后中文短名（如“龙 (dragon)”11 格）会走长名分支，句式变化需逐条看英文原文、确认中文读起来通顺 |

### 6.3 核心规则：双语名词是不可拆分的原子

`wrapText`（IO.c:3973）今天按空格断行。如果直接对“生命药水 (Potion of Life)”断行，可能在中文和英文之间断开：

```
…拾取了生命药水
(Potion of Life)。
```

这是不可接受的。规则：

- **换行时把整个“中文 (English)”当作一个词**：`wrapText` / `breakUpLongWordsIn` 在算词宽、找断行点时，括号内的空格不视为断行点。实现上最简单的办法是在**拼接双语名词时**、或在进入 `wrapText` 之前，把名词内部的空格临时替换成不断行空格（U+00A0，宽度仍为 1 格），`wrapText` 遇到 U+00A0 不断行；显示时 U+00A0 与普通空格同宽同形，视觉上无差别。
- **行尾只剩 1 格时中文不拆字**：`printString` 在行尾遇到中文、剩余格数 < 2 时，整字移到下一行（`wrapText` 已保证不断词，这里是最后一道防线）。
- **中文词内部不拆**：`breakUpLongWordsIn` 对超长“词”加连字符断词的逻辑，只对纯 ASCII 长词生效；含中文的词整词换行，不加连字符（中文没有连字符概念）。

### 6.4 超长时的处理：中文优先完整，英文可缩短、不可砍掉

优先级（Eric 定）：**中文完整 > 英文完整 > 不溢出**。只有在上面 §6.2 的“放不下”的位置（主要是侧边栏和极窄对话框）才触发缩短，且按以下顺序逐级缩短英文，**任何一级够放就停**：

1. **去冠词**：`a sacred glyph` → `sacred glyph`，`Potion of Life` 本来就没有冠词，不动。
2. **去弱修饰词**：从左往右删非核心形容词，保留最后一个实词（通常是 head noun）和最能区分的那个词。例如 `ring of silent passage`（23 格）→ `silent passage`（14 格）→ 兜底 `passage`。
3. **兜底只留核心词**：至少保留 1 个英文词（通常是最后一个实词），**绝不整段删掉英文**。
4. 禁止的操作：直接截断加 `…`（会把英文砍成半截，比缩短更难懂）；把英文移到下一行单独显示（破坏“名词原子”规则）。

缩短只发生在**显示层**（拼字符串的地方），翻译表里的英文原文不动；缩短函数签名建议为 `shortenEnglishForDisplay(const char *en, short budgetCells)`，budget = 可用格数 − 中文宽度 − 3（空格 + 括号）。缩短是纯显示逻辑，不影响存档/记录（记录里存的是物品 ID，不是名字）。

### 6.5 实现位置

- **双语拼接**：翻译接入层（把 `data.tsv` 名词拼成 `zh (en)` 的地方，阶段 3 的工作）负责拼字符串 + 内部空格转 U+00A0；渲染层只认“这是一串普通文本”。
- **宽度**：`strDisplayWidth`（§4.1）天然支持混合串，不用为双语单开函数。
- **缩短**：只在侧边栏/窄框等已知放不下的调用点用，普通消息/列表不用。
- **核查清单**（实现时逐项过）：背包列表行宽、地面物品列表行宽、物品描述框宽、怪物图鉴/帮助框宽、战斗短消息分支（Combat.c:713/861）、按钮文字（Buttons.c:49/226，按钮按 `strDisplayWidth` 自动变宽，要确认按钮排布不超出屏幕）。

---

## 7. 风险点

| # | 风险 | 影响 | 缓解 |
|---|---|---|---|
| 1 | **打包漏 DLL**：SDL2_ttf + freetype + harfbuzz 共 3–6 个 DLL，漏一个游戏启动即失败，且 Windows 报错不明显 | 高 | `build-windows.sh` 加 DLL 存在性 + 依赖检查；发布 zip 前在干净 Windows 虚拟机跑一遍 |
| 2 | **缺字变方框**：翻译新增汉字不在子集字体里 | 中 | 构建时扫描 `zh` 列、与字体子集比对，缺字即报错；启动时 `TTF_HasGlyph` 抽查并记日志 |
| 3 | **文本层回归**：`printString` / `wrapText` / `strLenWithoutEscapes` 动的是全游戏文本，ASCII 路径一旦行为有变，全屏错乱 | 高 | ASCII 快捷路径（字节 < 0x80 时与老代码逐字节一致）；先做 MVP-2 单条消息验证，再全量；英文原版对照截图逐屏比对 |
| 4 | **续格处理遗漏**：某个读 `displayBuffer` 的地方把续格当独立字符（鼠标悬停、消息滚动、存档重画） | 中 | 全源码 grep `displayBuffer.cells`，逐个读点核查；续格统一按左格处理 |
| 5 | **软件渲染不同步**：`--no-gpu` 下 `updateScreen` 只重画 `needsRefresh` 的格子，CJK 缓冲若不同步维护标志，中文会残影或不刷新 | 中 | CJK 缓冲照抄 `ScreenTile.needsRefresh` 机制；MVP-4 验收含 `--no-gpu` 一遍 |
| 6 | **窗口缩放/全屏**：字形缓存与 tile 尺寸耦合，resize 后缓存失效逻辑漏了会糊字或错位 | 低 | MVP-1 即覆盖 resize/全屏验证；缓存键里可带 tile 尺寸，或固定 2 倍尺寸渲染 |
| 7 | **中文输入未做**：`SDL_TEXTINPUT` 只收 ASCII（sdl2-platform.c:187），种子/存档名打不了中文；`getInputLine` 一带的光标移动也是按字节 | 低（MVP 外） | 列为后续工作：放开 TEXTINPUT 的 UTF-8 接收 + 输入框按码点移动光标；不阻塞 MVP |
| 8 | **方案 A 的沉没成本诱惑**：若中途发现 B 的某个点难啃，不要回头去啃 A（A 的工作量只大不小） | 低 | 本文档已定 B 为唯一路线；A 只作为“为什么不选”的记录 |
| 9 | **curses/web 平台**：本次只做 Windows SDL2；`glyphToUnicode` 不覆盖中文，curses 下中文仍是乱码 | 低 | 明确不在本次范围；如未来要 Linux 终端版，需另做 curses 宽字符支持 |

---

## 8. 要改的文件与函数清单（总表）

| 文件 | 改动 | 方案 |
|---|---|---|
| `src/brogue/Utilities.c` + `src/brogue/Rogue.h` | 新增 `utf8Decode`、`charDisplayWidth`、`strDisplayWidth`（§4.1）；新增 `CJK_GLYPH_BASE` 常量与槽位表 | 共用 |
| `src/brogue/IO.c` | `printString`（:3914）、`printStringWithWrapping`（:4020）、`wrapText`（:3973）、`breakUpLongWordsIn`（:3933）改显示宽度/按码点循环；双语名词原子化（§6.3） | 共用 |
| `src/brogue/Combat.c` | `strLenWithoutEscapes`（:1276）改显示宽度；复核:713/:861 短名分支阈值 | 共用 |
| `src/brogue/Buttons.c` | 复核:49/:226（按钮宽自动按显示宽度算） | 共用 |
| `src/platform/sdl2-platform.c` | `_plotChar`（:389）中文拦截；启动时 `TTF_Init` + 加载字体；`fontIndex`（:343）不动 | B |
| `src/platform/tiles.c` | `updateScreen` 加 CJK 绘制 pass；新增字形纹理缓存（`TTF_RenderGlyph_Blended` + 码点 → `SDL_Texture`）；`initTiles` 旁加字体初始化 | B |
| `src/Makefile` | `:44` 加 `-lSDL2_ttf` | B |
| `build-windows.sh` | `deps/` 加 SDL2_ttf 包；加 DLL 校验步骤 | B |
| `src/bin/assets/` | 新增 `NotoSansCJKsc-subset.otf`（子集化字体，约 0.5–1 MB） | B |
| `i18n/` 流程 | 翻译表新增汉字时重新子集化字体 + 缺字校验脚本 | B |
| `src/brogue/IO.c` 等读 `displayBuffer` 处 | 续格核查（§4.3） | 共用 |
| 不动的文件 | `src/platform/tiles.c` 的 tile 管线本体、`tiles.png`、`tiles.bin`、`platformdependent.c` 的 `glyphToUnicode`、全部地图/战斗逻辑 | — |

---

## 附录：调研中确认的关键数字

- 翻译表 `zh` 列去重汉字：**1,726**；全角标点：7 个；合计 **1,733** 字形（另建议预留约 200 字）。
- `G_xxx` 枚举共 131 个，值域 128–258；`displayGlyph` 为 int，槽位编码上限无压力。
- `tiles.png` 实测 2048×5568 px、384 tile、405 KB；`tiles.bin` 实测 147,456 字节。
- 方案 A 扩表后：241 行、2048×55,912 px、tiles.bin 1,480,704 字节、`optimizeTiles` 约 20 分钟、大窗口纹理超限。
- 双语名词宽度：中位数 19 格、p90 42 格；纯中文名词中位数 6 格；纯英文原名中位数 11 格。
- SDL2_ttf：MSYS2 `mingw-w64-x86_64-sdl2-ttf` 2.24.0 现成；官方 mingw 开发包与 SDL2_image 同款获取方式。
