# 角色绑定与验收

图生 3D 模型只输出静态网格；这个目录把静态 GLB 绑定到人形骨架，并在 Blender 后台模式里完成自动验收。核心思路：

- 复用已验证的 CC0 66 骨人形骨架（随仓库附带的 `KinemIQ_Mannequin.glb`）；
- 用**确定性的距离包络权重**代替 Blender 自动权重（Bone Heat 在带大量 UV 岛/裂缝的 AI 网格上经常失败且返回零权重）；
- 每次构建都输出独立报告、预览和姿态形变测试；
- 失败时保留旧资产回退，不把“残留 GLB”当作成功产物。

> 说明：这里的 `robe` profile 是针对随仓库附带的 KinemIQ 人体与长袍造型标定的示例配置（包含袖口、衣摆、背部突出物等分区规则），用于展示方法。换体型、服装或骨架时，请重新标定 landmark 与掩码阈值，不要直接照搬。

## 1. 输入约定

`rig_ai_character.py` / `build_character.py` 接受：

- 未绑定的静态三角网格 GLB；
- 无地台/背景板（如 raw 结果带地面，可先用 `strip_ground.py` 在副本上尝试，并复核鞋底）；
- 地面在 Z=0 附近、正面朝 Blender -Y / glTF +Z、Y 向上（Blender 中 Z 向上）、大致居中的完整人形；
- 一个预先存在的目标骨架 GLB（与归一化后的网格同坐标、同米制身高、脚底为零）；
- 一个姿态测试 JSON，例如 `sample-pose.json`：

```json
[
  ["spine_02", "X", 18],
  ["Head", "Z", 25],
  ["upperarm_l", "X", 60],
  ["lowerarm_r", "X", -45],
  ["thigh_l", "X", -35],
  ["calf_l", "X", 45],
  ["foot_r", "X", 15]
]
```

每项为 `[骨名, 局部轴 "X"/"Y"/"Z", 角度]`。覆盖每条关键链；需要验证手指时请逐一列到指节。

## 2. 环境

- Python 3.10+
- Blender 5.3（通过 `BLENDER_BIN` 指定，默认 `blender`）
- 无需额外 Python 包：Blender 脚本只在 Blender 自带 Python 内运行；`build_character.py` 使用标准库调度 Blender。

```bash
export BLENDER_BIN=/Applications/Blender.app/Contents/MacOS/Blender
```

## 3. 快速检查 raw GLB

```bash
blender -b --factory-startup -P character/render_raw_glb.py -- \
  work/sample_wayfarer/sample_wayfarer-raw.glb 0 work/sample_wayfarer/raw-preview/sample_wayfarer
```

会生成 `.inspect.json` 与正面 0°、55°、背面 180° 的 clay/color 预览（有贴图或顶点色时输出 color）。先目检：

- 是否有地台、背景片、粘肢、指缝/腋下融合、背面缺失；
- 轮廓与比例是否适合目标体型；
- 贴图是否清晰、是否烘进强色光。

需要尝试去除地面片时：

```bash
blender -b --factory-startup -P character/strip_ground.py -- \
  work/sample_wayfarer/sample_wayfarer-raw.glb \
  work/sample_wayfarer/sample_wayfarer-raw-noground.glb
```

只对副本执行并复核鞋底/底部。

## 4. 构建一个用于评审的候选角色

```bash
python3 character/build_character.py work/sample_wayfarer/sample_wayfarer-raw.glb review/wayfarer-01 \
  --rig character/rigs/kinemiq/KinemIQ_Mannequin.glb \
  --pose character/sample-pose.json \
  --profile robe --arm-deg 76 \
  --height 1.82 --joints 66 --max-tris 40000 --max-tex 1024 \
  --render
```

约束：

- 输出目录必须**不存在**，每次用新目录；脚本不会写入 `library/` 或覆盖已有资产。
- `--height` 目标身高（米）；`--joints` 必须等于目标骨架骨数（KinemIQ 为 66）；`--max-tris` / `--max-tex` 为面数与贴图上限。
- `--profile generic`（默认）：假设骨架 rest pose 已经和网格匹配；此时不要传 `--arm-deg`（非 0 会直接报错）。
- `--profile robe`：复用仓库内示例分区规则；`--arm-deg 76` 会把手臂骨链绕全局 Y 轴旋转到放松 A-pose 以匹配参考姿势（默认 `robe` 为 76°）。
- `--split-hands`（仅 `robe`）：在腕甲内部裁掉粘连的双手，并输出两个袖口中心自定义属性 `robe_cuff_l` / `robe_cuff_r`，供引擎侧独立手部网格使用。它只适用于该造型，不要当成通用功能。

流程：

1. `rig_ai_character.py`：
   - 合并 raw 的所有网格、应用变换；超预算先 Decimate，超限贴图缩放；
   - 归一化到目标身高，脚底落到 Z=0，水平居中；归一化后尺寸为 `--height`；
   - 导入目标骨架（只保留 armature 与 body），清理动画与多余对象；
   - `robe` profile 会调整手臂 rest 姿态并按区域规则分配权重；
   - 距离包络权重：每个顶点对候选骨段按距离幂函数 `1/(d+eps)^4.5` 取前 4 个，支持同坐标跨 UV 裂缝的平滑与裁剪，最终归一化并限制为 1–4 个影响；
   - 保存 `character.blend`（如指定）并导出 `character.glb`。
2. `pose_test.py`：
   - 检查三角面数、骨数、最大贴图边长；
   - 检查每个顶点 1–4 个非零权重、所引用的骨存在、权重和为 1（误差 0.001）；
   - 检查静止姿态高度与脚底 Z 是否在容差（0.002 m）内；
   - 逐项应用 `pose.json`，测每个单骨姿态的最大顶点位移，再测组合姿态位移；位移必须在 `0.001 × height` 与 `2 × height` 之间且有限。
3. `render_final.py`（仅 `--render`）：输出 0° / 55° / 180° 三视角渲染与 `.report.json`。
4. `render_raw_glb.py` 同款三视角用于绑定前对比。
5. 只有前面全部成功才会写入 `candidate.json`，包含：
   - Blender 版本、输入文件 SHA-256、全部参数；
   - 每个姿态的最大位移与综合结果；
   - 最终 `character.glb` 的 SHA-256；
   - `status: "needs-art-and-engine-review"`。

输出目录示例：

```text
review/wayfarer-01/
├── character.blend
├── character.glb
├── candidate.json
├── rig_ai_character.py.log
├── pose_test.py.log
├── test.pose.json
├── test-rest.png / test-posed.png      # 含 --render 时
└── views.report.json / views-0.png / views-55.png / views-180.png
```

## 5. 如何解读验收结果

- **位移只证明“有顶点随骨骼移动”**，不证明“正确区域的顶点按合理方式移动”。必须结合三视角与姿态图检查肩、肘、腕、髋、膝、踝、衣摆、披风与背挂。
- 背剑、长飘带等背面突出物在大幅抬臂/抬腿时被拉飞时，应像 `rig_ai_character.py` 一样加入区域掩码或手工刷权重，而不是放宽检查阈值。
- 大网格先减面：临时权重矩阵内存随“顶点数 × 骨数”增长。
- 手指融合的网格无法跟随独立指节，需要重拓扑或引擎侧独立手部网格。
- `KinemIQ_Mannequin.glb` 的静止姿态与体格是固定前提；不同身高/比例通过 `--height` 等比缩放，不同体型应换骨架/母版。

## 6. 原地动作辅助脚本

如果目标引擎由控制器负责位移，而动作片段是单动画、无网格、独立浮点平移轨的 GLB，可用 `in_place.py` 消除指定关节某个局部轴的前进位移（复制到新文件，其余方向与旋转不变）：

```bash
python3 character/in_place.py path/to/run.glb review/run-inplace.glb --joint pelvis --axis y
```

它不处理根运动驱动的游戏，也不是通用重定向工具。施加前先确认目标骨架的局部前进轴。

## 7. 目标引擎验收清单

拿到 `candidate.json` 与渲染图后，仍需在目标引擎中实际验证：

1. 用目标引擎导入器加载 `character.glb`：材质、UV、贴图解码、骨骼绑定矩阵与动作轨道名称是否命中；
2. 显式映射所有动作槽位（名称含多个关键词时尤其注意），确认待机、走、跑、停、转身、抬臂、屈膝、施法/攻击、受击与视角切换；
3. 记录整个循环的脚底高度、根位移、左右串权、衣物穿插与帧耗；
4. 对照静止、侧面、背面截图；大世界移动时检查朝向（glTF +Z、Y-up）并在控制器中设置正确的 yaw；
5. 超预算、缺贴图、绑定失败或形变异常时保留旧角色回退，不要直接发布；
6. 验收后按项目流程登记来源、许可与资产哈希。

## 8. 骨架许可

`rigs/kinemiq/KinemIQ_Mannequin.glb` 来自 **KinemIQ Free Animation Pack**，采用 **CC0 1.0**。原始说明见 [rigs/kinemiq/README.txt](rigs/kinemiq/README.txt)。更多动作可从 [KinemIQ](https://kinemiq.app/free-game-animations/) 获取。

本目录脚本只提供绑定、检查与预览工具，不自动授予模型权重、生成内容或第三方骨架/动作的额外许可。
