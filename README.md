# Brogue CE 1.16 中文版（Windows）

Brogue CE 1.16 的 Windows 中文版。地牢探险 Roguelike，中文界面，物品、怪物名中英对照，边玩边学英文单词。

> Brogue CE 是经典 Roguelike 游戏 Brogue 的社区续作（Community Edition）。本项目在 Brogue CE 1.16 基础上做了完整中文翻译与中文显示支持。

## 下载

直接玩，不用安装：去 [Releases](../../releases) 下载 `BrogueCE-1.16-zh-Windows.zip`（Windows 64 位），解压后双击 `brogue.exe` 即可。

压缩包里有：`brogue.exe`、三个 SDL 运行库（`SDL2.dll`、`SDL2_image.dll`、`SDL2_ttf.dll`）、字体与贴图资源（`assets/`）、按键说明（`keymap.txt`）和安装说明（`README-安装说明.txt`）。

如果杀毒软件报毒：这是自己编译的开源游戏，没有病毒，加白名单即可。

## 中英对照：边玩边学英文

物品、怪物、药水卷轴这些关键名字显示为“中文 (English)”格式，例如：

- `阔剑 (broadsword)`、`老鼠 (rat)`、`生命药水 (Potion of Life)`

玩中文版的同时就记住了英文词，之后在手机上玩英文原版也能认出来。长句子和描述只显示中文，保持可读性。

## 玩法速览

Brogue 是一款回合制地牢探险游戏：每层地牢随机生成，探索、战斗、收集装备，目标是拿到护符（Amulet of Yendor）并逃出地牢。死亡即删档，每局都是全新体验。

- 方向键 / 小键盘移动，`z` 喝药水，`a` 使用法杖，`i` 背包，`?` 帮助
- 完整按键说明见压缩包里的 `keymap.txt`
- 中文新手攻略（190 条中英对照表）：见本仓库 `i18n/glossary.tsv`

## 自己构建（Windows 64 位）

需要一台 Linux 机器（或 WSL），交叉编译：

```bash
# 1. 装 mingw 交叉编译器
sudo apt install gcc-mingw-w64-x86-64

# 2. 下载 SDL2 / SDL2_image / SDL2_ttf 的 mingw 开发包，解压到 deps/
#    https://github.com/libsdl-org/SDL/releases （2.32.10）
#    https://github.com/libsdl-org/SDL_image/releases （2.8.12）
#    https://github.com/libsdl-org/SDL_ttf/releases （2.24.0）

# 3. 生成子集字体（需要系统装有 Noto Sans CJK 字体，如 fonts-noto-cjk）
python3 tools/subset-font.py

# 4. 构建（自动跑翻译应用、字体校验、交叉编译）
./build-windows.sh
# 产物：src-zh/bin/brogue.exe
```

`--english` 参数可构建英文原版（用于回归测试）。

## 翻译是怎么做的（参与翻译 / 跟进新版本）

翻译与源码分离，翻译表就是 `i18n/` 下的 TSV 文件，翻译应用走可重复跑的脚本，新版本出来只需重新提取、只翻新增/改动的部分：

| 文件 | 内容 |
|---|---|
| `i18n/strings.tsv` | 全部字符串（英文原文 `source` → 中文 `zh`），共 2,700+ 条 |
| `i18n/data.tsv` / `message.tsv` / `ui.tsv` / `platform.tsv` | 按类别拆分的翻译表（数据、消息、界面、平台） |
| `i18n/overrides.tsv` | 一词多义时按文件拆分的覆盖（如 `up`、`on`、`st`） |
| `i18n/skip.tsv` | 不翻译的条目（品牌名、代码常量等） |
| `i18n/glossary.tsv` | 术语表（190 条中英对照） |
| `i18n/README.md` | 翻译说明与新版本跟进流程（7 步） |
| `i18n/rendering-plan.md` | 中文渲染方案（SDL_ttf + Noto Sans CJK） |

关键脚本（`tools/`）：

```bash
python3 tools/extract-strings.py   # 从源码提取字符串，生成翻译表
python3 tools/apply-translation.py # 按翻译表生成汉化后源码 src-zh/
python3 tools/update-strings.py    # 新版本：对齐新旧表，旧翻译自动带过去，只翻 diff
python3 tools/subset-font.py       # 按翻译用字生成子集字体
```

新版本跟进流程（详见 `i18n/README.md`）：拉新版源码 → 重新提取 → `update-strings.py` 对齐 → 只翻新增/改动 → 重新构建。

想帮忙翻译：直接改 `i18n/*.tsv` 里的 `zh` 列提 PR 即可，不用碰 C 代码。

## 已知小问题

- 药水等复合名由片段拼成，双语显示为“生命 (life)药水”，完整英文名进括号需要改名字组合代码，暂未做
- 旧存档的胜场统计（Mastered/Escaped）汉化后不再匹配，旧胜场不计入连胜（一次性影响）
- 中文输入仍只支持 ASCII（打字、存档名等只能输英文）
- 按钮文字、死亡结算屏提示等在 v1.15.1-zh1 中已修复

## 致谢

- [Brogue CE](https://github.com/tmewett/BrogueCE) 团队（tmewett 等）：原游戏与社区续作，AGPL-3.0 开源
- [jagt/brogue-chs-translate](https://github.com/jagt/brogue-chs-translate)：2013 年 Brogue 1.7.2 中文版，术语参考
- 字体：[Noto Sans CJK](https://github.com/notofonts/noto-cjk)（SIL OFL 授权），本项目只打包按翻译用字生成的子集

## 许可证

本项目遵循 [AGPL-3.0](src/LICENSE.txt)，与上游 Brogue CE 一致。

## 赞赏

如果这个中文版对你有帮助，欢迎赞赏支持维护：

- EVM 钱包（ETH / USDT 等）：`0x207e3b7a462ecb8dffaed546e0e7795b8885d249`
