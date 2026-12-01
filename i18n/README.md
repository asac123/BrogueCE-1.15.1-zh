# Brogue CE 1.15.1 汉化 — 翻译表说明

## 文件

| 文件 | 内容 | 条数 |
|---|---|---|
| `strings.tsv` | 全部唯一字符串（总表） | 2731 |
| `data.tsv` | 游戏数据表（物品/怪物名、描述、特性说明） | 1577 |
| `message.tsv` | 游戏内消息（战斗、事件、提示） | 575 |
| `ui.tsv` | 菜单/界面文字 | 264 |
| `platform.tsv` | 平台相关（命令行帮助、错误信息） | 86 |
| `skip.tsv` | 不翻译（常量名、CLI 标志、ASCII 画、纯格式串等） | 229 |

另有 `tools/apply-translation.py`（翻译应用脚本，阶段 4）与
`i18n/overrides.tsv`（按文件拆分译文，阶段 4）。

**需翻译合计：2502 条**（其中 2487 条在 Windows SDL2 构建里）。

## 表格列

- `id`：稳定编号（S0001…），分类内按文件+原文排序
- `source`：英文原文（已还原 C 转义，如 `\n` 是真换行）
- `files`：出现位置（文件:行号，前 5 个）
- `category`：data / message / ui / platform / skip
- `reason`：分类原因
- `in_windows_build`：是否在 Windows SDL2 构建里（yes/no）
- `occurrences`：在源码里出现次数
- `zh`：中文翻译（阶段 3 填写）
- `notes`：译者备注

## 提取方式

`../tools/extract-strings.py`：用 C 分词器（不是正则）扫描全部 32 个 `.c` 文件，
只提取正常代码里的双引号字符串；相邻拼接的 `"a" "b"` 已合并成一条逻辑字符串。
转义已还原；`%%` 在原文里是字面 `%`，翻译时保留 `%%`。

## 翻译规则（阶段 3 必读）

1. **保留格式符**：`%s`、`%d`、`%i`、`%c`、`%%` 等必须原样保留，顺序一般也保留
   （C 的 printf 不支持位置参数，调换顺序会错位）。如原文有 2 个 `%s`，译文也要有 2 个。
2. **保留换行**：原文里的 `\n` 是真换行，译文在同样语义位置换行。
3. **术语一致**：物品/怪物名以 `~/workspace/your_files/Brogue中文新手攻略.md` 的 190 条对照表为准；
   其次参考 1.7.2 老中文版（jagt/brogue-chs-translate）的术语。同一英文名在全表只译一次。
4. **长度意识**：游戏是固定网格 UI，中文全角占 2 格。译文尽量简短，别比原文长太多；
   实在长的可以意译、删冗余词。物品名尤其要短。
5. **语气**：Brogue 文风偏古雅简洁，译文用书面、克制的中文，别用网络梗。
6. **不翻译**：`skip.tsv` 里的不译；`%s` 这类纯格式串不译；ASCII 画不译。
7. **存疑的**：在 `notes` 列写清楚（比如“原文疑似笔误”“两个译法待定”），不要猜着填。
8. **不要改其他列**：只填 `zh` 和 `notes`，不要动 id/source/files。
9. **代词占位符 `$HESHE` / `$HIMHER` / `$HISHER` / `$HIMSELFHERSELF` 一律删掉，不译。** 这是 Brogue 的运行时占位符（见 `src/brogue/Monsters.c` 的 `resolvePronounEscapes`，按主语替换成 you/he/she/it 等）。中文不需要性属代词，且同一占位符运行时可能是“你”（主语是玩家）也可能是“它”（主语是怪物），静态译成“它”是错的；中文省略主语很自然。删掉是安全的（替换函数只做原地收缩，找不到占位符就什么都不做）。
10. **空译文的两种含义（阶段 4 应用时靠 notes 区分，务必写清）：**
    - notes 含“**不译**”（品牌名、ANSI 转义、纯格式串、占位标记等）→ 保留英文原样，不替换。
    - notes 含“**留空**”或“**删**”（英文冠词 the/a、中文无对应的虚词等）→ 替换为空字符串，即删掉该片段。
    - 空 zh 又没有 notes 说明的，合并脚本会报错。译者留空时必须在 notes 写清是哪一种。

## 提取统计（阶段 2）

- 扫描 32 个 `.c` 文件，共 4709 条合并后字符串字面量，唯一 2731 条。
- 分类：data 1577 / message 575 / ui 264 / platform 86 / skip 229。
- 可翻译 2502 条（Windows 构建内 2487 条）。

## 阶段 3 完成（翻译，2026-12-01）

- 总表 `strings.tsv`：2731 行，zh 已填 **2383 条**。
- 分类：data 1577（填 1555）、message 579（填 536，含 4 条从 skip 移入的英文形态标记）、ui 264（填 254）、platform 86（填 38）、skip 225（填 0）。
- 可翻译 2506 条（原 2502 + 4 条形态标记）。空 zh 共 123 条，全部有 notes 说明：108 条“不译”（保留英文）、15 条“留空/空串”（替换为空串）。
- 校验：`python3 tools/merge-stage3.py --check-only` → problems: 0（格式符、空 zh、行数均通过）。
- 术语：全部按 glossary.tsv（190 条）+ 各块新定术语；唯一冲突 portcullis（吊闸/铁闸）已统一为铁闸。
- 代词占位符 `$HESHE/$HIMHER/$HISHER/$HIMSELFHERSELF`：译文一律删掉（data-a 的 54 条已批量修正）；4 个代词表查找键（S1623/S1715/S1718/S1721）标记“不译”，必须保留英文。
- 英文形态标记（复数 s、不定冠词 n、大小写 R/r）：译为空串（S2509/S2525/S2534/S2535），运行时由 `pluralization` 等变量填入，模板里的 `%s` 保留、值为空，故中文无残留。
- 合并工具：`tools/merge-stage3.py`（分类感知，支持跨分类移动）；跟进更新工具：`tools/update-strings.py`（按 source 对齐，见下文“新版本跟进流程”）。

### 遗留给阶段 4（字体/集成）的事项——阶段 4 处理结果（2026-12-01）

- **代码层填入英文的 `%s`：决定是不改代码，脚本替换。** 核查发现，每一个代码填入的英文词本身就是表里的一条独立条目，按 `source` 匹配时连同模板一起被替换，运行时不再出现英文：
  - Mastered/Escaped（S2409/S2410 → 精通/逃脱）：RogueMain.c:1327 的 `victoryVerb` 与 MainMenu.c:905/911 的 `strcmp` 比较常量、995/998 的统计屏标签是同一字面量，脚本四处一起替换，新存档自洽。唯一代价：旧存档里的英文 result（`"Mastered"`/`"Escaped"`）将不再匹配比较，旧胜场不计入连胜统计（一次性影响，可接受，不值得为此改代码）。
  - see/sense（S1830/S1831 → 看到/察觉到）：Time.c:2493 与 Movement.c:391 的三元表达式字面量，直接替换。
  - feel/looks（S1168/S1169 → 感到/看起来）：Time.c:392 与 Items.c:4581，直接替换。
  - are/is（S1617/S1618 → 空串）：Combat.c:1148 等 6 处系动词填空，模板中文已去掉系动词位置，填空串干净。
  - mango/ration of food（S0401/S0399 → 芒果/干粮，另见“中英对照规则”）：Time.c:830 的食物名与 Globals.c:1578–1579 的食物表名是同一字面量，一起替换。
  - 冠词 n（S2525 → 空串）：S1978/S2084 的不定冠词填空；三单后缀 s（S2509 → 空串）：S2097/S2103/S2113；复数/大小写 R/r（S2509/S2534/S2535 → 空串）：S1209/S1257/S1315。
  - 脚本每次运行都会报警：凡是替换后仍落在 `strcmp`/`strncmp` 行上的字面量都会列出（`--check-only` 可见）。目前仅 MainMenu.c:905/911 两处，属上述已确认的自洽情况。
  - 复核建议（阶段 5，不由脚本决定）：S2409 Mastered → 精通，在高分描述 `%s the Dungeons of Doom!` 里读作“精通末日地牢！”略生硬，建议改为“征服”（动词用法与统计屏标签“征服/逃脱”都通顺）。改表即可，不用改代码。
- **`up` 一词两用**（S1683）：**用 `i18n/overrides.tsv` 按文件拆分，已解决。** Monsters.c:1882（`"%s burns %s."` 的 `"up"`，与 `"to death"` 配对）→ 总表译文“光了”（“烧光了”）；Recordings.c:1382（录像按键名 `descList`）→ overrides 指定“上”。其余按键名 down/left/right/up arrow 等只在 `descList` 出现，无冲突。机制见“应用翻译到构建”一节：按文件 basename 匹配，不依赖行号；override 输出 zh 原样（不加双语后缀）。
- **空 zh 的两种含义**：应用翻译时，notes 含“不译/不可译/保留英文”→保留英文原样；含“留空/删/空串”→替换为空字符串。切勿把“不译”的当成空串替换（尤其 4 个代词表查找键）。**判定顺序（脚本已实现）：先看“不译/不可译/保留英文”，再看“留空/空串/删”。** 顺序重要：4 个代词键的 notes 里出现“空串”二字只是警告（“替换为空串会破坏 …”），不是留空指令；按此顺序它们正确判为保留英文。空 zh 又无 notes 说明的，脚本报错退出。
- **复数 `%s` 模板**：模板（如 `mango%s`→`芒果%s`）保留了 `%s`，运行时填入的值是形态标记字面量（已译为空串），故显示干净；不要误删模板里的 `%s`。脚本有格式符校验：zh 与 source 的格式符不一致会报错退出。另：复数 `s` 字面量本身被译为空串，所以双语名词后不会多出 `s`（不会出现 `阔剑 (broadsword)s`）。
- **`a `（S2508）**：保留英文未译，因 Time.c:184 用它作比较常量（剥离冠词）；Combat.c:679 的冠词前缀偶尔显示 “a ”，属已知小瑕疵。**确认：S2508 在 skip 类，脚本不碰它。** Time.c:184 的 `strncmp(s, "a ", 2)` 照常工作；`an `（S2060）同理，notes 含“不可译”，脚本保留英文。
- **4 个代词表查找键（S1623/S1715/S1718/S1721）：必须保留英文，确认脚本不会误替换。** 机制有三层：① 空 zh + notes 含“不译” → 脚本判定保留英文（见上条判定顺序）；② 脚本只做整字面量匹配，模板里的 `$HESHE` 等占位符是长字面量的一部分，不会被单独触碰；③ 译文里已无 `$` 占位符（阶段 3 已删），`resolvePronounEscapes` 在汉化版里无事可做。代词表的值（you/he/she/it → 你/他/她/它）按表替换，无害；`you`/`your` 等代词已列入双语排除名单，不会变成“你 (you)”。
- **新增：序数后缀 `st` 碰撞（S2009）——应用脚本的 `strcmp` 报警发现的阶段 3 表内问题，已用 override 解决。** `st` 有两个含义：RogueMain.c:147 的序数后缀（1st，译为空串，正确）与 `src/platform/term.c:166` 的终端名比较常量（`strncmp(term, "st", 2)`，st 终端）。若按总表一律译为空串，st 终端将无法识别。已加 overrides.tsv：term.c 的 `st` 保留英文 `"st"`；RogueMain.c 的仍译为空串。`nd`/`rd`/`th` 只有序数后缀一处用法，无此问题。教训：同一英文多义时，应用脚本的比较函数报警是最后一道防线。

## 阶段 4 完成（翻译应用脚本，2026-12-01）

- 脚本：`tools/apply-translation.py`（读总表、按 `source` 匹配、生成 `src-zh/`，不改 `src/`、不编译）；拆分表：`i18n/overrides.tsv`（`up`、`st` 两条，见上节）。
- 测试运行（`python3 tools/apply-translation.py`，输出 `src-zh/`）：2731 行总表，2383 条有译文（含双语名词 492 条），15 条空串、108 条保留英文、225 条 skip；扫描 32 个 `.c` 文件，22 个文件有替换，共 3546 处字面量被替换（其中双语 791 处、空串 76 处、override 2 处）；有替换项但源码里未找到的条目 0 条；比较函数报警 2 处（MainMenu.c:905/911 的 Mastered/Escaped，已确认自洽，见上节）。
- 幂等已验证：在 `src-zh/` 上再跑一遍，0 个文件改动，输出与上一遍逐字节相同。
- 遗留四点全部有决定（见上节），均不改 C 代码；字体/集成阶段只需按脚本输出编译，另见“中英对照规则”与“应用翻译到构建”。

## 阶段 4 完成（中文渲染，2026-12-01）

方案定为 **B：SDL_ttf + Noto Sans CJK 子集化字体**（方案文档 `i18n/rendering-plan.md`）。方案 A（位图字库嵌 tileset）已证不可行：1,733 字形需 3,466 个 tile，tileset 要扩到 241 行、PNG 高 55,912 px，超 GPU 纹理上限，大窗口/全屏画不出字。

- **文本层**（`src/brogue/Utilities.c`、`Rogue.h`、`IO.c`、`Combat.c`）：新增 `utf8Decode`、`charDisplayWidth`（ASCII=1，CJK/全角=2）、`strDisplayWidth`（跳 COLOR_ESCAPE）；`printString`、`printStringWithWrapping`、`wrapText`、`breakUpLongWordsIn` 按码点迭代、按显示宽度换行；`strLenWithoutEscapes` 改为显示宽度版；双语名词内部空格转 U+00A0、换行不拆散；含中文的词整词换行、不加连字符。ASCII 快捷路径：字节 <0x80 时行为与原版逐字节一致。
- **中文 glyph 槽位编码**：`CJK_GLYPH_BASE = 0x10000`，左格 `+2*slot`、右格（续格）`+1`；`cellDisplayBuffer` 结构体未动，存档格式兼容。
- **平台层**（`src/platform/sdl2-platform.c`、`tiles.{c,h}`）：`initCjkFont` 加载 `bin/assets/NotoSansCJKsc-subset.otf`（48px，`TTF_RenderGlyph32_Blended`，按码点缓存，缺字画 `?` 并记日志）；`_plotChar` 拦截中文写并行缓冲；`updateScreen` 第 6 步 CJK 绘制 pass（双格矩形、按长宽比 fit）；软件渲染同步 `needsRefresh`。ASCII 与地图贴图管线 100% 不动。
- **字体**：`src/bin/assets/NotoSansCJKsc-subset.otf`（435,352 字节，1,846 字，含全部翻译用字 + 预留标点）。生成/校验工具 `tools/subset-font.py`（`--check-only`：翻译新增汉字不在子集里即报错；另覆盖 overrides.tsv 的 zh）。构建时 `build-windows.sh` 自动校验。
- **构建**：`src/Makefile` 加 `-lSDL2_ttf`；`build-windows.sh` 默认构建汉化版（先跑应用脚本生成 `src-zh/`、校验字体、再交叉编译），`--english` 构建英文原版。SDL2_ttf.dll 只依赖 SDL2.dll + 系统 DLL（FreeType 已静态链接），三个 SDL DLL 随 exe 分发并校验。
- **提交**：`src/` commit `9e1e567`（9 个文件，+712/−49）。
- **MVP 验证**（Linux + Xvfb，2026-12-01）：主菜单“你好世界”清晰、每字 2 格、缩放后仍正确；中文消息行无乱码、不断字、不溢出，颜色转义混排正常；60 格文本框 3 行，双语名词不断开；`--no-gpu` 软件渲染一致、无残影；ASCII 随机对照 3000 例与原版 0 差异。修复两个 bug：`wrapText` 多字节首字符扫描错误（曾损坏 UTF-8）、CJK 残影（分隔列死格）。
- **Windows 构建**：`./build-windows.sh` 成功，`src-zh/bin/brogue.exe`（PE32+，1,983,983 字节），三个 DLL 已复制并校验，exe 导入表确认含 TTF 函数。**Windows 实机运行未验证，待阶段 6**；全屏行为待 Windows 实测。
- **已知缺口**：中文输入仍保留 ASCII 限制（MVP 外）；复合名（如药水名由片段拼成）双语显示为“生命 (life)药水”而非整段英文进括号，完整英文名进括号需改名字组合代码，见“中英对照规则”。

## 设计：翻译表与源码分离（可跟进更新，不是一次性）

- **翻译只存在 TSV 翻译表里，绝不直接把中文写死进 C 源码。** 把翻译应用到构建的那一步（阶段 4）必须走可重复跑的脚本：读 TSV、按原文匹配、生成汉化后源码或翻译资源。手工改源码是禁止的——手工改的无法在新版本上重放。
- **稳定的标识是 `source`（英文原文）本身。** `id`（S0001…）只在一次提取内稳定，新版提取会重新编号；`files`（文件:行号）是参考信息，行号会随源码改动而漂移。跨版本对齐一律按 `source` 匹配。
- 同一条英文在全表只出现一次（提取时已按原文去重），所以 `source` 是天然的唯一键。

## 新版本跟进流程（拿到新版源码后，照着做）

假设新版是 v1.16.0，旧版翻译表在 `i18n/strings.tsv`（zh 已填好）。

```bash
# 1. 拿到新版源码（放到 src-new，别覆盖正在用的 src）
git clone --branch v1.16.0 --depth 1 https://github.com/tmewett/BrogueCE.git src-new

# 2. 在新源码上重新提取（输出是全新的表，zh 全空，id 重新编号）
python3 tools/extract-strings.py src-new i18n/strings-new.tsv

# 3. 合并：按 source 对齐，旧译文自动带过来，只留新增/改动的待翻
#    （out 写到 staging 目录，别直接写正式 i18n/，审阅通过后再移入）
mkdir -p i18n/staging
python3 tools/update-strings.py i18n/strings-new.tsv i18n/strings.tsv i18n/staging/strings.tsv
# 工具会打印：带过来的条数 / 新增待翻条数 / 删除的条数 / 疑似改动的提示数
# 它还会把删除的旧条目存档到 staging/archive/removed-<日期>.tsv，
# 并在 staging/ 下刷新 data/message/ui/platform/skip 五个分类文件。

# 4. 检查合并结果（先看报告，再看表）
#    - 新增的（zh 为空）：只翻这些，不用从头重做。
#    - 疑似改动的：notes 里有提示（旧英文 + 旧译文），核对后决定是否沿用旧译文。
#    - 删除的：已存档，一般不用管；如果某条只是挪了位置，提取脚本会把它算作“仍在”，不会误删。

# 5. 确认无误后，把 staging 里的表移入正式位置（覆盖旧表）
mv i18n/staging/strings.tsv i18n/strings.tsv
mv i18n/staging/data.tsv i18n/data.tsv
mv i18n/staging/message.tsv i18n/message.tsv
mv i18n/staging/ui.tsv i18n/ui.tsv
mv i18n/staging/platform.tsv i18n/platform.tsv
mv i18n/staging/skip.tsv i18n/skip.tsv
rmdir i18n/staging 2>/dev/null; rm -f i18n/strings-new.tsv

# 6. 只翻译新增的条目（zh 为空的那些），按上文“翻译规则”填 zh/notes。

# 7. 重新构建（阶段 4 的脚本化应用 + 编译，见阶段 4 文档）
./build-windows.sh   # 先跑翻译应用脚本，再编译；不要手工改源码
```

注意：
- `tools/update-strings.py` 写合并结果时，分类文件写在 out_tsv 所在的目录——**一律先写到 staging 或 /tmp 这类暂存目录、审阅后再移入正式 i18n/**，不要直接把 out 指向正式 i18n/ 目录，否则会覆盖正在用的表。
- 如果新版改了某条英文（哪怕只改一个词），它会被当成“删一条 + 新增一条”：旧译文不会自动沿用，但工具会在 notes 里给出相似度提示，译者按提示决定。
- 翻译表本身也要提交进版本库（git），这样每次跟进都有据可查。

## 应用翻译到构建

脚本：`tools/apply-translation.py`。读翻译表、按 `source`（英文原文）匹配源码里的字符串字面量，生成汉化后源码。原版 `src/` 绝不改动。

```bash
# 先检查（只检查不写出；用法同 merge-stage3.py 的 --check-only）
python3 tools/apply-translation.py --check-only

# 生成汉化后源码（默认输出 src-zh/）
python3 tools/apply-translation.py

# 常用选项
python3 tools/apply-translation.py --src src --tsv i18n/strings.tsv --out src-zh
python3 tools/apply-translation.py --check-only --verbose   # 另打印全部双语条目清单
python3 tools/apply-translation.py --force                  # 覆盖已有的 src-zh/
```

处理规则：

| 表里的情况 | 脚本做法 |
|---|---|
| 有 zh（非空） | 替换为 zh；名词类条目按“中英对照规则”拼成 `中文 (English)` |
| 空 zh + notes 含“不译/不可译/保留英文” | 保留英文原样，不替换 |
| 空 zh + notes 含“留空/删/空串” | 替换为空字符串 `""` |
| 空 zh 又无 notes 说明（且非 skip 类） | **报错退出**，不静默猜 |
| skip 类 | 从不替换，也从不报错（空 zh 无 notes 是正常的） |
| zh 与 source 格式符不一致（`%s`/`%d` 等） | **报错退出** |

匹配方式（与 `tools/extract-strings.py` 同一个 C 分词器）：只替换与 `source` 完全一致的**整条逻辑字符串**（转义还原后比较；相邻拼接 `"a" "b"` 按合并后的整串匹配）；注释、字符字面量、`#include` 的文件名不会被碰；`files` 列只作参考，不参与匹配。替换后重新生成 C 转义（换行→`\n` 等），输出为 UTF-8（Windows 构建用 MinGW GCC，默认按 UTF-8 读源码；字体渲染是另一阶段的事）。

输出：`src-zh/` 是 `src/` 的全树复制（除 `.git`），只改 32 个 `.c` 文件；其余文件原样复制。`--out` 已存在时拒绝写入（用 `--force` 覆盖）；`--out` 绝不能指向 `src/` 或项目根目录。

同一英文多义时用 `i18n/overrides.tsv` 按文件拆分（列：`source, file, zh, reason`；`file` 按 basename 匹配，不依赖行号；override 输出 zh 原样，不加双语后缀）。现有两条：`up` 在 Recordings.c → “上”；`st` 在 term.c → 保留 `"st"`。override 的 source 必须在总表里，否则报错。

`--check-only` 报告：替换条数（总处数 / 双语处数 / 空串处数 / override 处数）、跳过（保留英文）条数、未找到原文的条目及清单、有替换项但源码里未找到的条目、以及落在 `strcmp`/`strncmp` 行上的已替换字面量（比较常量，需人工确认；目前仅 MainMenu.c:905/911 的 Mastered/Escaped，见“遗留处理结果”）。警告不影响退出码，错误（空 zh 无说明、格式符不一致、重复 source、override 的 source 不在表里）退出码为 1。

幂等 / 可重复：同一输入跑多次结果一致；在已生成的 `src-zh/` 上再跑一遍，0 个文件改动（已验证）。构建时先跑本脚本、再在 `src-zh/` 里编译，不要手工改源码：

```bash
python3 tools/apply-translation.py && cd src-zh && make SYSTEM=WINDOWS bin/brogue.exe
```

## 中英对照规则

目的：玩中文版的同时记住英文词，以后在 iOS 英文版上也能认出来。

- **格式**：`中文 (English)`，英文取 `source` 原文（一般小写，与游戏内实际显示一致）。例：`阔剑 (broadsword)`、`老鼠 (rat)`、`生命药水`见下条。
- **范围**：只做 data 类的名词条目；message / ui / platform 一律只中文（长文本保持可读性，不逐句双语）。
- **哪些条目算名词**（脚本 `is_bilingual()` 的判定，缺一不可）：
  1. category 为 data，且 zh 非空；
  2. 单行、无 `%`（不是格式模板）、无 `$`（不是代词模板）、无句中标点 `. ! ? ; : ,`、无引号括号 `'"()[]`、无 `--`；
  3. 前后无空格（带空格的是句中填空片段，如 `some `）；
  4. 长度：zh ≤ 12 字、source ≤ 40 字符、≤ 5 个词（描述性长文本都比这长）；
  5. zh 与 source 不同；zh 里无英文括号；
  6. 不在脚本的 `NON_NOUN_SOURCES` 排除名单里——这张名单是逐条核对过的非名词：代词/虚词（`you`、`your`、`they`、`and`、`but`…）、攻击/活动动词（`bites`、`scratches`、`Studying`、`draining`…）、动词填空（`feel`、`looks`、`carries`、`die`…）、句中片段（`an additional`、`the scroll`、`once`…）；
  7. 首词不在 `SENTENCE_STARTERS` 里（`is`/`can`/`casts`/`never`…开头的都是句子，如 `is invisible`、`can steal items`、`casts a teleport spell`），且不含 ` will ` / ` when `。
  - 刻意**保留**为双语的几类（它们是标签或名字片段，不是行文）：状态名（`Burning` → 燃烧中）、怪物/物品特性词（`toxic`、`vampiric`、`agile`…）、种类词（`life`、`healing`、`detect magic`…）、颜色/木材/金属/宝石等调味词（`crimson`、`teak`、`bronze`…）、法术名（`teleportation spell`、`healing magic`…）、投射物名（`blinks`、`spark`、`arrow`…）。
- **合成名的实际效果**：药水/卷轴/魔杖/法杖/戒指/护符的名字是运行时拼成的（模板 + 种类词），所以完整英文名不会整段出现在括号里，而是拆在各片段后：鉴定过的生命药水显示为 `生命 (life)药水`（模板 `potion%s of %s` → `%s%s药水`，种类词 `life` 双语）；未鉴定药水显示为 `深红 (crimson)药水`（颜色词双语）；武器 `阔剑 (broadsword)`、怪物 `老鼠 (rat)` 是整条显示。想要整段 `生命药水 (Potion of Life)` 需要改名字组合代码，不在字面量替换的能力内——本次按片段级双语执行。
- **括号**：source 或 zh 里已有括号时只出中文，不套两层括号（如 ` (unknown runic)` 这类后缀片段本就因括号/前后空格被排除）。
- **复数**：复数 `s` 字面量本身被译为空串，所以双语名词后不会多出 `s`（不会出现 `阔剑 (broadsword)s`）。
- **长度**：双语名词比纯中文长，固定网格 UI 的排版需注意——这是渲染/排版阶段的事，脚本不管，只保证输出正确。
- **数量**：本次 492 条、791 处。
- **维护**：每次新版本跟进（`update-strings.py` 合并）后，跑 `python3 tools/apply-translation.py --check-only --verbose` 核对双语清单；新增条目里若有动词/句子被误判为名词，加进脚本的 `NON_NOUN_SOURCES` / `SENTENCE_STARTERS` 再重跑。
