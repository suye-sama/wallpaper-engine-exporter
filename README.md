# Wallpaper 原图导出工具

[下载 Windows 单文件版（WallpaperExporter.exe）](https://github.com/suye-sama/wallpaper-engine-exporter/releases/latest/download/WallpaperExporter.exe) · [查看已发布版本](https://github.com/suye-sama/wallpaper-engine-exporter/releases)

这是一个本机 Wallpaper Engine 壁纸浏览和原图导出工具。当前是 Python + PySide6 开发版窗口程序。

它会扫描本机 Steam Workshop 里的 Wallpaper Engine 壁纸，尽量用最直接的方式导出图片：

1. 普通图片/视频壁纸：直接复制原始媒体文件。
2. `scene.pkg` 壁纸：用 RePKG 解包。
3. 可静态还原的场景：合成 `scene.json` 里的图片图层。
4. 静态合不了的动态/模型场景：先询问你，再用 Wallpaper Engine 打开临时窗口抓图。

## 目录结构

```text
.
├─ wallpaper_exporter/                  # 桌面应用代码
│  ├─ ui.py                              # PySide6 窗口（页签）
│  ├─ video_page.py                      # 视频帧截图页面
│  ├─ frame_extractor.py                 # 视频帧提取核心
│  ├─ indexer.py                         # Workshop 扫描
│  ├─ exporter.py                        # 导出流程
│  └─ wallpaper_engine/                  # Wallpaper Engine 合成/抓图工具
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

## 导出图片

1. 在主界面的缩略图网格中搜索或浏览壁纸。
2. 每张卡片都会显示预览、标题、导出方式和 `导出` 按钮。
3. 点击目标壁纸卡片上的 `导出`，不需要先在列表中选中它。
4. 如果有无法静态绘制的图层，卡片上方会显示原因。点击「后台抓图」后，工具会在独立的 Windows 桌面中打开渲染窗口，默认等待约 20 秒再连拍。等待期间可以搜索、切换页签、操作其他应用或点击「取消抓图」。
5. 完成后点击「打开输出」查看结果。每次处理一项壁纸。解包使用临时目录，每次读取当前订阅的场景包。

窗口在常见桌面宽度下一行显示 5 至 6 张预览卡片；窗口变窄时会自动减少列数。
预览图缺失不会阻止可导出的壁纸执行导出，无法读取 `project.json` 的条目则会显示为不可导出。

导出结果会放到：

```text
图片\Wallpaper Engine Exports\导出原图\<壁纸标题> [<Workshop ID>]\
```

可能生成的文件：

```text
original.png / original.jpg      # 直接图片壁纸
original.mp4 / original.webm     # 直接视频壁纸
composite.png                    # 静态合成结果
render.png                       # Wallpaper Engine 抓图结果，第 1 张
render_02.png ... render_05.png  # 动态壁纸抓图候选帧
preview.jpg / preview.png        # 预览图
info.json                        # 导出信息
```

## 视频帧截图

主界面顶部页签可以在「壁纸导出」和「视频帧截图」之间切换。

1. 左侧列表只显示视频格式的壁纸，支持按标题或 ID 搜索。
2. 选中视频后，右侧预览播放器可以播放/暂停，拖动进度条可以定位到指定位置。
3. 在「提取参数」中设定采样间隔、帧总数和图片大小（原始尺寸或自定义宽度等比缩放）。
4. 点击「提取视频帧」，从当前播放进度开始，按采样间隔依次截取指定数量的帧；
   超出视频时长的帧会自动丢弃。

导出结果会放到：

```text
图片\Wallpaper Engine Exports\视频帧\<壁纸标题> [<Workshop ID>]\<提取时间>\
```

可能生成的文件：

```text
frame_001.png frame_002.png ...   # 按采样顺序命名的帧图片
```

每次提取都保存为独立批次。取消或失败会清理本次临时文件，保留已有截图。工具按照解码帧的时间戳匹配采样点，单个采样点等待超过 4 秒会跳过，结束时显示实际保存和跳过的数量。可预览和提取的视频格式取决于本机 Qt 多媒体后端。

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
