# 示例风格档案：Stylized PBR Fantasy

> 这是 `prompts/catalog.json` 当前引用的**示例**风格档案，仅用于演示“风格锁定”怎么写。正式项目请复制为自己的风格版本（升级 `styleId`，重跑 3 张风格锁定样张）后再批量生产。
>
> 风格代号：`stylized-pbr-fantasy-v1`

## 1. 一句话定义

**写意半写实的风格化奇幻：轮廓清晰、材质分层、光照中性，形体比例接近写实但纹样与块面经过设计提炼。**

- 不是：日式动漫赛璐璐、Q 版大头、纯写实摄影扫描、低模平涂、满屏霓虹发光。
- 是：中等预算主机游戏的中高模质感——有材质区分和可读剪影，同时保留手作感。

## 2. 五条视觉原则

| 原则 | 要求 | 反例 |
| --- | --- | --- |
| 剪影优先 | 64px 缩略图仍能凭外轮廓辨认主体 | 轮廓碎成发丝与飘带，只能靠颜色区分 |
| 材质分层 | 哑光布料、髹漆深木、带铜绿的古青铜、凿痕石材、青瓷、半透晶体、克制的自发光纹路 | 全物体同一种塑料感，或滥用高镜面金属 |
| 留白与克制 | 自发光只出现在纹路、缝隙、核心三处；发光面积不超过物体表面积约 8% | 整件发光、满身粒子或五颜六色跑马灯 |
| 结构可信 | 斗拱承重、瓦垄顺坡、护手合理、器足落地、衣褶顺重力 | 悬浮碎块无支撑、纹样漂浮、反重力乱翘 |
| 原创语汇 | 设计自己的文化/材质词汇与纹样库，明确禁止现有 IP 角色、标志、服饰符号 | 参考受版权保护的角色、游戏截图或他人画作 |

## 3. 色彩系统

### 3.1 基础材质色板

| 名称 | Hex | 用途 |
| --- | --- | --- |
| 墨黑 | `#14161c` | 深色衣料主色、金属暗部 |
| 靛青 | `#1f2a3a` | 夜行衣、远山、釉色暗部 |
| 青灰 | `#4a5560` | 青石、瓦面、暗铁 |
| 骨白 | `#d8d2c4` | 石栏、碑面、台基 |
| 宣纸 | `#e9dcc0` | 布幔、灯笼纸、旗面 |
| 朱砂 | `#b8382a` | 漆柱、印章、暖色点缀 |
| 赤金 | `#d8a84e` | 鎏金饰件、剑格、符纹 |
| 青铜 | `#5b6b4f`（铜绿 `#3f8a72`） | 古钟、礼器、旧金属 |
| 青瓷 | `#7fb3a3` | 玉饰、竹青、琉璃瓦 |
| 黛瓦 | `#2b3038` | 筒瓦、板瓦、屋脊 |
| 原木 | `#7a5638` | 梁柱、栈道、农具 |

### 3.2 自发光点缀色

| 名称 | Hex | 说明 |
| --- | --- | --- |
| 琥珀暖光 | `#ffb347` | 灯火、炉芯、窗光 |
| 青蓝微光 | `#4fd8ff` | 晶石、符文、冷色点缀 |
| 翠绿微光 | `#5be08a` | 药草、嫩芽、自然灵光 |
| 朱红烬光 | `#ff7a4a` | 火焰、余烬、警示纹 |
| 紫晶微光 | `#b06bff` | 稀有条纹、魔法核心 |

> 单个资产最多使用 **1 个主点缀色 + 1 个金属辅色**；不要把全部发光色堆在一个物体上。

## 4. 资产分类与预算

| 类别 | 尺度参考 | 三角面预算 | 贴图 | 备注 |
| --- | --- | --- | --- | --- |
| `character` | 高 1.6–1.9 m | 40k（示例） | 1024 / 2048 | 完整人形、A-pose、单张参考图不指望保留背后信息 |
| `architecture` | 高 4–8 m | 30k | 1024 | 垂直地标；底面中心为原点，正面 +Z |
| `prop` | 高 0.4–3 m | 12k | 1024 | 单主体、明确落地承托面 |
| `weapon` | 高 0.8–1.5 m | 8k | 512 | 竖直放置，剑尖朝上更利于图生 3D |

通用要求：

- **单主体**：一张参考图只生成一个完整物体；不要组合套件或散落多物件。
- **结构可网格化**：避免极细发丝、镂空蕾丝、薄纱透明片、超过 3 层的细碎悬挂物；这些交给引擎粒子/布料/晶片补充。
- **可落地**：底部有明确承托面（台基/三足/柱脚/底座），主体与底座连为一体，不要悬空小碎块。
- **纹样清晰**：浮雕/刻线/镶嵌线宽要够，低于约 2 mm 等效像素宽度的细节图生 3D 很难还原。
- **贴图光照中性**：参考图用柔和漫射光，避免强烈彩色轮廓光或重阴影烘进底色。

## 5. 角色规范（示例）

- 比例 7–7.5 头身，轮廓干净，四肢修长但不过度夸张。
- 参考图站姿：自然站立、双臂微离身体（放松 A-pose 或 T-pose），双脚与肩同宽；不要双手合十、抱胸或宽大配件遮住躯干。
- 需要分离手指时，确保参考图中五指分开、指缝可见。
- 服装分层控制在可网格化范围；宽大披风、长飘带、背后挂件与主体重叠会增加图生 3D 歧义，必要时拆件单独生成。
- 面部细节可依赖贴图，但不要让发型或配饰大面积遮脸。
- 预算：最终角色 GLB 40k 三角面、1024–2048 贴图，1–2 个材质；glTF 朝前 +Z、Y 向上、脚底中心为原点。

## 6. 固定提示词骨架

`prompts/catalog.json` 中每条资产的完整提示词由下面两部分组装：

```text
[主体描述：身份 / 轮廓 / 服装或结构 / 材质 / 主色与点缀 / 少量发光点缀].
Art style: stylized semi-realistic fantasy, hand-painted PBR material detail, clean readable silhouette,
tactile cloth, carved stone, aged bronze and matte lacquer, restrained emissive accents,
soft ink-wash-inspired color harmony.
Presentation: single centered object, entire object visible with 12% margin, three-quarter front-left view
at eye level, neutral seamless light-gray studio background (#d9d9d9), soft diffused key light from upper left,
subtle cool rim light, no cast shadow on background, 85mm orthographic-like lens, 1024x1024 square.
No text, no watermark, no border, no multiple views, no extra props, no pedestal unless specified.
```

### 负向约束（每次都要带）

当前示例：

```text
anime cel-shading, chibi, cartoon, photorealistic photograph, existing copyrighted characters,
franchise logos, trademarked emblems, text, letters, watermark, logo, signature, multiple objects,
split panel, turnaround sheet, character sheet, cropped, cut off, blurry, lowpoly, flat shading,
heavy vignette, harsh colored lighting, neon background, complex scenery background, ground clutter
```

正式项目请把不希望出现的风格、服饰、场景符号与侵权风险项显式写入 `negativePrompt`。

## 7. 出图与验图清单

1. 同一资产至少抽 2–3 张，选轮廓完整、左右无裁切、材质清晰、背景干净的一张。
2. 进入图生 3D 前逐项检查：
   - [ ] 单主体、完整入框、四周留白 ≥ 10%
   - [ ] 中性背景，主体与背景明度差足够（方便 BiRefNet / rembg 抠图）
   - [ ] 无大面积透明溢出或强烈发光溢出
   - [ ] 无复杂地面投影/环境反射
   - [ ] 正面或四分之三视角，非正侧/正背
   - [ ] 附件没有完全挡住躯干或关键轮廓
   - [ ] 轴向符合预期（正面朝镜头，后续可在 Blender 精修里旋转校正）
3. 通过后保存参考图与最终提示词；如用参考图做风格锁定，先让 3 张代表性样张通过人工复核，再批量生产。

## 8. 合规提醒

- 参考图不得包含受版权保护的角色、Logo、既有游戏截图或他人画作。
- AI 生成图/模型仅作为制作素材；进入商业发布前必须按目标市场法规人工复核版权链、商标、肖像与 AI 生成内容标识要求。
- 工具与模型代码的许可不等于生成内容的权利；入库前完成来源登记。
