# Wallpaper 原图导出工具

[下载 Windows 单文件版（WallpaperExporter.exe）](https://github.com/suye-sama/wallpaper-engine-exporter/releases/latest/download/WallpaperExporter.exe) · [查看已发布版本](https://github.com/suye-sama/wallpaper-engine-exporter/releases)

这是一个本机 Wallpaper Engine 壁纸浏览与原图导出工具（Python + PySide6），会自动扫描本机 Steam Workshop 里的 Wallpaper Engine 壁纸，并按壁纸类型自动选择最合适的导出或取图方式。

## 界面预览

### 壁纸导出库

![壁纸导出界面预览](docs/images/gallery-preview.png)

### 视频帧截图

![视频帧截图界面预览](docs/images/video-frame-preview.png)

## 导出方式与支持类型

工具针对不同壁纸类型提供 **4 种导出/取图方式**：

| 导出方式 | 适用壁纸类型 | 触发入口 | 输出位置与命名 |
|---|---|---|---|
| **直接复制原文件**（`direct`） | 普通图片壁纸（`png` / `jpg` / `webp` / `gif` 等）<br>直接视频壁纸（`mp4` / `webm` / `mkv` 等） | 「壁纸导出」页点击卡片 `导出` | 图片 → `导出原图\<标题> [<ID>].<后缀>`<br>视频 → `导出视频\<标题> [<ID>].<后缀>` |
| **RePKG 解包 + 静态图层合成**（`static`） | 纯静态图片图层组成的 `scene` 场景壁纸（无骨骼/粒子/文字/旋转/其他可见特效，且非全透明） | 「壁纸导出」页点击卡片 `导出`（自动判定） | `导出原图\<标题> [<ID>] - 合成.png` |
| **Wallpaper Engine 后台私有桌面抓图**（`render`） | 含 puppet 骨骼模型、粒子、3D 模型、文字、非透明度可见特效、旋转图层、缺失静态贴图或静态合成全透明的 `scene` 壁纸 | 「壁纸导出」页点击 `导出` → 顶部内联提示原因 → 点 `后台抓图` | `导出原图\<标题> [<ID>] - 抓图.png` 及 `_02` ~ `_05.png`（默认等约 20 秒连拍 5 张候选帧） |
| **视频预览定位 + 保存当前帧** | 需要从视频壁纸中截取静态画面的场景 | 「视频帧截图」页播放/拖进度条暂停 → 点 `保存当前帧` | `导出原图\<标题> [<ID>] - <时间戳> - 当前帧.png`（支持原始尺寸或自定义宽度等比缩放） |

- **自动分流与临时解包**：前 3 种方式在「壁纸导出」页自动分流，导出时附带 `- 预览.*` 与 `- 信息.json`；`scene.pkg` 使用内置 `RePKG.exe` 解包到临时目录，不会污染原始 Steam Workshop 目录。
- **暂不支持直接导出的类型**：
  - **Web（网页型） / Application（程序型）壁纸**：点击导出会提示找不到可导出的媒体或场景，可右键「打开所在文件夹」手动查看原文件。
  - **缺少或损坏 `project.json` 的目录**（例如退订残留目录）：卡片会标红显示「无法读取」，可直接点击「打开目录」或右键打开文件夹手动清理。

## 目录结构

```text
.
├─ docs/
│  └─ images/                            # 界面预览截图
├─ wallpaper_exporter/                  # 桌面应用代码
│  ├─ ui.py                              # PySide6 主窗口与壁纸库页签
│  ├─ video_page.py                      # 视频帧截图页签
│  ├─ theme.py                           # Material 主题、图标与右键菜单
│  ├─ frame_extractor.py                 # 视频帧保存与缩放辅助
│  ├─ indexer.py                         # Workshop 扫描
│  ├─ exporter.py                        # 导出流程
│  └─ wallpaper_engine/                  # Wallpaper Engine 合成/抓图工具
│     ├─ capture_desktop.py              # 独立 Windows 私有桌面后台渲染
│     ├─ compose_we_auto.py
│     ├─ compose_we_static.py
│     └─ render_we_scene.py
├─ tools/RePKG/RePKG.exe                 # RePKG 可执行文件
├─ tests/                                # 自动测试
└─ requirements.txt
```

## 首次准备

在项目根目录运行：

```powershell
cd D:\code_Date\codex_projects\explore
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

如果你已经让我创建过 `.venv`，可以跳过这一步。

## 启动桌面程序

```powershell
cd D:\code_Date\codex_projects\explore
.\.venv\Scripts\python.exe -m wallpaper_exporter
```

## 自动识别路径

每次打开程序，以及每次点击 `重新扫描`，都会从 Steam 注册表、Steam 库配置和
常见 Steam 安装位置重新查找 Wallpaper Engine 的 Workshop 目录与
`wallpaper64.exe`。

`RePKG.exe` 已内置在程序包中，不需要选择路径。导出根目录固定为：

```text
图片\Wallpaper Engine Exports
```

首次导出时会自动创建该目录。程序不保存 Workshop、Wallpaper Engine、RePKG 或
导出目录路径；旧版本遗留的 `wallpaper_exporter_settings.json` 会在启动时清除。

## 导出壁纸

1. 在主界面的缩略图网格中搜索或浏览壁纸。
2. 每张卡片都会显示预览、标题、导出方式和 `导出` 按钮。
3. 点击目标壁纸卡片上的 `导出`，不需要先在列表中选中它。
4. 如果有无法静态绘制的图层，卡片上方会显示原因。点击「后台抓图」后，工具会在独立的 Windows 桌面中打开渲染窗口，默认等待约 20 秒再连拍。等待期间可以搜索、切换页签、操作其他应用或点击「取消抓图」。
5. 完成后点击「打开输出」查看结果。每次处理一项壁纸。解包使用临时目录，每次读取当前订阅的场景包。

默认窗口一行显示 4 张大封面卡片，随窗口宽度自动调整封面大小和列数，最多显示 6 列。
预览图缺失不会阻止可导出的壁纸执行导出；无法读取 `project.json` 的条目会显示「打开目录」按钮，右键任意壁纸卡片或视频列表项也可「打开所在文件夹」或「复制 Workshop ID」，方便检查或手动清理残留目录。

导出的图片、合成图和截图保存在 `导出原图`，复制的原视频保存在 `导出视频`。
导出文件直接放在对应目录里，文件名包含壁纸标题和 Workshop ID。

```text
图片\Wallpaper Engine Exports\
├─ 导出原图\
│  ├─ <壁纸标题> [<Workshop ID>].png
│  └─ <壁纸标题> [<Workshop ID>] - 合成.png
└─ 导出视频\
   └─ <壁纸标题> [<Workshop ID>].mp4
```

壁纸导出生成的预览图和导出信息也会以相同的标题和 ID 命名。

## 视频帧截图

主界面顶部页签可以在「壁纸导出」和「视频帧截图」之间切换。

1. 左侧列表只显示视频格式的壁纸，支持按标题或 ID 搜索。
2. 选中视频后，右侧预览播放器可以播放/暂停，拖动进度条可以定位到指定位置。
3. 暂停在想要的画面，选择原始尺寸或自定义宽度后点击「保存当前帧」，即可直接保存预览画面。

截图直接保存到 `图片\Wallpaper Engine Exports\导出原图`，文件名包含提取时间：

```text
<壁纸标题> [<Workshop ID>] - <提取时间> - 当前帧.png
```

可预览和保存的视频格式取决于本机 Qt 多媒体后端。

## 单独使用合成/抓图命令

这些底层工具已经从根目录移到 `wallpaper_exporter.wallpaper_engine` 包里。

自动判断静态合成还是抓图：

```powershell
.\.venv\Scripts\python.exe -m wallpaper_exporter.wallpaper_engine.compose_we_auto "D:\base_tools\RePKG\待合成\output（示例）"
```

只做静态合成：

```powershell
.\.venv\Scripts\python.exe -m wallpaper_exporter.wallpaper_engine.compose_we_static "D:\base_tools\RePKG\待合成\output（示例）" -o "D:\base_tools\RePKG\待合成\output（示例）\composite_static.png"
```

使用 Wallpaper Engine 抓图：

```powershell
.\.venv\Scripts\python.exe -m wallpaper_exporter.wallpaper_engine.render_we_scene "D:\GAME\steam\steamapps\workshop\content\431960\2777556065\project.json" -o "D:\base_tools\RePKG\待合成\output（星之砂浜）\render.png" --width 3840 --height 2160
```

抓图默认会等待 20 秒再捕获，避免保存到 Wallpaper Engine 的 `Hold on / Compiling assets` 加载页。需要手动调整时可以加 `--wait 秒数`。

桌面程序里同意 Wallpaper Engine 抓图后，会默认连拍 5 张候选帧，间隔 0.3 秒，方便避开眨眼、特效遮挡等瞬间。命令行也可以手动指定：

```powershell
.\.venv\Scripts\python.exe -m wallpaper_exporter.wallpaper_engine.render_we_scene "D:\GAME\steam\steamapps\workshop\content\431960\2777556065\project.json" -o "D:\base_tools\RePKG\待合成\output（星之砂浜）\render.png" --width 3840 --height 2160 --captures 5 --capture-interval 0.3
```

如果抓图输出接近全黑，脚本会报错，不会默默保存坏图。遇到这种情况，优先传原始 Workshop 目录里的 `project.json` 或 `scene.pkg`。

## 运行测试

```powershell
cd D:\code_Date\codex_projects\explore
.\.venv\Scripts\python.exe -m pytest
```

## 打包 EXE

打包为内置 RePKG 的便携单文件 exe：

```powershell
cd D:\code_Date\codex_projects\explore
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1 -OneFile
```

输出到：

```text
dist\WallpaperExporter.exe
```

打包脚本会安装 `requirements.txt` 和 `requirements-build.txt` 里的依赖，并把 `tools\RePKG\RePKG.exe` 一起放进程序包。便携单文件版可以直接移动到别的目录运行，不会在 exe 旁边写入设置文件。生成的 `build/`、`dist/` 和 `.spec` 文件不会提交到 git。

## 当前限制

- 可以打包成 exe，但还没有安装器和自动更新。
- Workshop 扫描和缩略图布局在界面线程执行，大型库重新扫描时可能短暂等待。
- 动态壁纸不存在真正意义上的“原始静态图”时，只能通过 Wallpaper Engine 抓取当前画面。

## License

MIT
