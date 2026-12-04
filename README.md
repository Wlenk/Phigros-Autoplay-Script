# Phigros Autoplay Script

基于 [Phisap](https://github.com/kvarenzn/phisap) 修改的 Phigros 自动触控工具。桌面程序读取本地谱面，规划音符触控轨迹，并通过 ADB 和 scrcpy 服务端向 Android 设备发送触控事件。项目仍在实验和开发中，实际效果会受设备、系统、谱面及同步误差影响。

## 功能

- 使用 ttkbootstrap 构建桌面界面，提供 `algo1`、`algo2`、`algo3` 规划算法。
- 从 Phigros APK 提取本地谱面和所需资源，并加载本地谱面库。
- 支持设备分辨率映射、镜像模式、延时微调，以及 `algo3` 的 VNF 路径重规划选项。
- 通过 scrcpy 2.7 服务端和 ADB 注入触控，不需要开启画面镜像窗口。
- 提供 DS AT 与 RPE 谱面转换、自动更新检查和独立的 ADB 日志诊断工具。

## 环境要求

- Python 3.10 或更高版本。
- Android SDK Platform-Tools（提供 `adb`），并将 `adb` 加入 `PATH`。
- Android 设备开启 USB 调试并授权当前电脑。无线连接需要先通过 ADB TCP/IP 配对或连接设备。
- 主程序需要桌面图形环境。macOS、Windows 和 Linux 的 Tkinter 安装方式可能不同；Linux 桌面环境还需安装 Tk 系统组件。

## 安装与启动

在仓库根目录运行：

```bash
git clone https://github.com/ClankySun10936/Phigros-Autoplay-Script.git
cd Phigros-Autoplay-Script
python -m venv .venv
```

激活虚拟环境后安装依赖并启动：

```bash
# macOS / Linux
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Windows PowerShell 激活命令为：

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

如果系统找不到 Tkinter，请先安装对应 Python 发行版提供的 Tk 组件。仓库包含与 scrcpy 2.7 配套的 `scrcpy-server-v2.7` 文件，程序启动时会将服务端推送到设备。

## 使用流程

1. 连接并授权 Android 设备，在终端运行 `adb devices` 确认设备状态为 `device`。
2. 启动程序。首次使用或谱面库为空时，在弹出的文件选择框中选择 Phigros APK；程序会提取谱面到 `Assets/Tracks/`。
3. 在界面选择曲目、难度和算法，连接设备后按界面提示开始游戏并暂停。
4. 调整同步方式和延时后启动触控。手动同步模式下，根据首个音符接近判定线的时机按空格开始；谱面不包含曲目前奏时长，因此通常需要自行校准。

规划结果会暂存到谱面旁的 `.ans.json` 文件；启动新一轮规划时程序会先清除该文件并重新计算。镜像模式不使用该缓存。程序还会在仓库根目录写入 `cache`、`sender.log` 和 `performance.log` 等运行状态或诊断文件。

## 其他工具

- `convert_ds_at_to_rpe.py`：将本地 DS AT v3 数据转换为 RPE 格式。运行 `python convert_ds_at_to_rpe.py --help` 查看参数。
- `convert_rpe_to_org.py`：将 RPE 谱面转换为 Phigros 使用的谱面格式。运行 `python convert_rpe_to_org.py --help` 查看参数。
- `phigros_diagnostic/`：独立的 ADB Logcat 诊断 GUI，依赖 PySide6；按目录内的 README 安装并启动，不属于主程序依赖。
- `tests/`：主项目测试。运行 `python -m unittest discover -s tests`。

## 说明

`Assets/` 用于存放从游戏安装包提取的谱面和资源，默认不纳入版本控制；运行前按需从 APK 提取。请仅在你有权使用的设备和数据上操作。自动触控存在时序误差，也可能不符合游戏服务条款；请自行评估使用风险。

本项目修改自 [Phisap](https://github.com/kvarenzn/phisap)。许可信息见 [LICENSE](LICENSE)。

  
