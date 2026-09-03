# 照片转拼豆 Skill

[English](README_EN.md) · 简体中文

[![Codex Skill](https://img.shields.io/badge/Codex-Skill-294A3A.svg)](SKILL.md)
[![MARD Palette](https://img.shields.io/badge/MARD-289%20colors-C9A227.svg)](references/mard-289.json)
[![License: MIT](https://img.shields.io/badge/License-MIT-CFAFB8.svg)](LICENSE)

一个面向 Codex 的照片转拼豆 Skill。它不只把图片像素化，还会先识别主体、动作、容器、挂点和易断结构，再选择适合真实制作与展示的拼豆方案。

它既能输出带 MARD 色号、定位线和备料清单的可施工图纸，也能生成颗颗分明、具有真实厚度、投影、挂件五金和主体互动的写实生活场景图。

## 它和普通照片转像素图有什么不同？

| 能力 | 具体表现 |
| --- | --- |
| 主体理解 | 识别人物、宠物、食物、建筑、容器、动作语义和最重要的辨识特征 |
| 可制作结构 | 检查角、耳朵、尾巴、手臂、洞口和挂点，减少现实中一提就断的结构 |
| 真实拼豆质感 | 强调统一方格、圆柱塑料豆、中心孔、轻微熨接、厚度和正确投影 |
| 互动场景 | 根据主体决定托举、手捧、挂包、钥匙扣、毛毡板、磁贴或悬挂展示 |
| 手作分享审美 | 默认使用自然纤细的女性手型，并从作品配色生成完整覆盖、克制有光泽的美甲 |
| 可施工图纸 | 使用 289 色 MARD 色卡，可输出网格、色号、定位线和每种颜色的用量 |
| 多种输入 | 支持普通照片、HEIC、手机截图、电影截图、插画、表情包、建筑与横向风景 |
| 分享成套输出 | 可生成透明拼豆母版、生活场景，以及无白边、无间隙的前后对照图 |

## 输出模式

- `chart`：MARD 色号施工图、定位线与备料清单。
- `preview`：稳定、可重复生成的拼豆预览。
- `lifestyle`：透明拼豆母版与写实互动生活场景。
- `pack`：去边原图、透明母版、1–2 张生活场景、无白边前后对照；需要时附施工图。

## 怎么使用

安装后上传一张你有权使用的图片，并直接描述目的：

```text
$photo-to-pindou 把这张照片做成可以照着拼的 MARD 图纸，最多使用 18 种颜色。
```

```text
$photo-to-pindou 把这个角色做成小尺寸拼豆钥匙扣，完全悬空，由女性手拎着金属圈展示。
```

```text
$photo-to-pindou 把这碗食物做成拼豆作品，让双手从碗底自然托住，并生成适合小红书的生活场景图。
```

```text
$photo-to-pindou 去掉这张电影截图的黑边，再生成透明拼豆母版和无白边前后对照图。
```

如果你没有指定输出模式，Skill 会根据“图纸、色号、多少颗”或“实物感、挂包、手拿、场景”等意图自动选择。

## 工作原则

- 先清理截图黑边和相册界面，再判断主体；不会为了方形输出强行拉伸横图或竖图。
- 图纸与写实场景采用不同流程，避免把“看起来像拼豆”和“现实中能照着拼”混为一谈。
- 透明拼豆主体一旦确认，就作为后续场景的母版，不随意改变五官、颜色、豆孔或像素位置。
- 场景由主体语义驱动：碗适合手托，展开姿势适合悬挂，小头像适合钥匙扣，宽大作品适合双手或毛毡板。
- 声称悬空时，作品底部必须真正离开桌面，并具有符合光向的投影和受力正确的五金。
- 原图不会被覆盖；返修保留上一版，只针对用户指出的问题迭代。

更详细的生活场景提示词和质量检查见 [写实场景生成规范](references/lifestyle-imagegen.md)。

## Before & After 案例

从饮料、花束、蛋糕，到人物、角色、建筑和横向风景，Skill 会根据主体选择不同的简化策略与展示方式。

[查看 8 个完整案例，以及每一例的变化说明与设计思路 →](examples/README.md)

| 柠檬气泡饮 | 佛罗伦萨大教堂 |
| --- | --- |
| [![柠檬气泡饮拼豆前后对照](examples/assets/01-lemon-drink-before-after.jpg)](examples/README.md#01--柠檬气泡饮) | [![佛罗伦萨大教堂拼豆前后对照](examples/assets/04-florence-cathedral-before-after.jpg)](examples/README.md#04--佛罗伦萨圣母百花大教堂) |

## 安装

### 方法一：下载 ZIP

1. 点击仓库右上方的绿色 `Code` 按钮，再选择 `Download ZIP`。
2. 解压后将文件夹重命名为 `photo-to-pindou`。
3. 把整个文件夹放进 Codex Skills 目录：
   - macOS / Linux：`~/.codex/skills/`
   - Windows：`%USERPROFILE%\.codex\skills\`
4. 完全退出并重新启动 Codex。

安装完成后，文件 `~/.codex/skills/photo-to-pindou/SKILL.md` 应当存在。

### 方法二：使用 Git

```bash
git clone https://github.com/TrinityYao54/photo-to-pindou.git ~/.codex/skills/photo-to-pindou
```

更新到最新版：

```bash
cd ~/.codex/skills/photo-to-pindou
git pull
```

### 卸载

关闭 Codex，删除 `.codex/skills/` 下的 `photo-to-pindou` 文件夹，再重新启动 Codex。卸载 Skill 不会删除原图或已经生成的作品。

## 可选的本地脚本

Skill 可以调用图像生成/编辑能力完成写实生活场景，也附带一组确定性 Python 工具：

- `normalize.py`：统一 HEIC、多帧图和普通图片格式。
- `prep.py`：去边、保留比例、按需抠图。
- `convert.py`：生成拼豆预览、MARD 色号图纸和备料清单。
- `extract_alpha.py`：从浅色中性背景中提取透明主体。
- `photo.py`：在没有图像生成工具时制作基础实物预览。
- `card.py`：按原图方向自动生成无白边前后对照图。

如需直接运行这些脚本：

```bash
python3 -m pip install -r requirements.txt
```

## 仓库结构

```text
photo-to-pindou/
├── SKILL.md
├── agents/
│   └── openai.yaml
├── evals/
│   └── evals.json
├── examples/
│   ├── assets/
│   ├── README.md
│   └── README_EN.md
├── references/
│   ├── lifestyle-imagegen.md
│   └── mard-289.json
├── scripts/
│   ├── card.py
│   ├── convert.py
│   ├── extract_alpha.py
│   ├── normalize.py
│   ├── photo.py
│   └── prep.py
├── requirements.txt
├── README.md
├── README_EN.md
├── SECURITY.md
├── CHANGELOG.md
├── LICENSE
└── .gitignore
```

## 隐私与版权

仓库的 `examples/` 仅包含仓库作者明确授权公开展示的网页尺寸案例，原始 EXIF/GPS 信息已移除；这些图片不在 MIT License 的授权范围内。除此之外，请不要把私人图片、原始元数据或未授权素材提交到公开仓库。

电影、动漫和游戏截图属于二创素材。个人制作与分享、售卖图纸和批量商用的风险不同；公开发布或商业化前，请确认相应授权。

详细说明见 [安全与隐私政策](SECURITY.md)。

## License

Skill 指令、配置、文字文档和脚本采用 [MIT License](LICENSE)。MARD 品牌名称及第三方素材的权利仍归各自权利人所有。
