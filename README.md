# Keil µVision 5.43.1.0 中文增强版 RC8.1

[下载 RC8.1 开源补丁包](https://github.com/Seredris-Liang/keil-uvision-cn-rc8/releases/download/rc8.1/Keil-uVision-CN-RC8.1.zip) · [版本说明与校验值](https://github.com/Seredris-Liang/keil-uvision-cn-rc8/releases/tag/rc8.1) · [安装与恢复](#安装与恢复)

基于 [LINboss666/keil-uvision-cn](https://github.com/LINboss666/keil-uvision-cn/tree/bc4a6a34127b3b04a3eb6ff6fac66b6be108c80d) 和 [RC8](https://github.com/Seredris-Liang/keil-uvision-cn-rc8/releases/tag/rc8) 的简体中文补丁。用自己安装的 **Windows µVision 5.43.1.0 原版**离线构建。版本号相同但文件哈希不同也会停止。仓库不包含 Arm 主程序、工具链、许可证或器件包。

RC8.1 新增 900 条、修订 156 条，调整了 33 处静态标签的水平位置或宽度。解压发布包后，打开 `docs/translation-review.html` 可离线搜索原文和新旧译文。详见[审查报告与复现记录](docs/REVIEW.md)及[修订说明](RELEASE_NOTES.txt)。

| 资源 | RC8 | 当前 | 新增 | 修订旧译 |
|---|---:|---:|---:|---:|
| 字符串 | 644 | 752 | 108 | 65 |
| 菜单 | 259 | 259 | 0 | 23 |
| 对话框标题与控件 | 638 | 1,430 | 792 | 68 |
| 合计 | 1,541 | **2,441** | **900** | **156** |

数字按资源键计数，包含 24 条有意保留原文的型号、标识符和省略号。不能据此推算所有可见界面的汉化率。

## 选择版本

- **资源版（默认）** 只改 `.rsrc` 中的字符串、菜单和对话框。优先从这个版本开始。运行时生成的部分窗口名可能保持英文。
- **增强版（可选）** 在资源版上额外替换 `.rdata` 中 60 处固定文本，包括“构建输出”“逻辑分析仪”和“ANSI 编码”。这些文本用 GBK 存储，适用于 Windows ANSI 代码页 936。其他代码页可能乱码。脚本不会更改系统区域设置。
- **启动器（可选）** 独立的 .NET Framework 4 小程序，为本次启动的子进程翻译常见标准按钮。可搭配任一版本。

> 两种汉化版都会使原厂数字签名校验失败。实测 Windows 显示 `HashMismatch`。下方哈希用于核对特定构建结果，不能证明厂商认可修改。要求有效原厂签名的环境请保留官方原版，勿关闭安全保护。

## 实机预览

增强版已在 Windows CP936 环境中完成启动验证。下图中“字体”“大小”“样式”可完整显示，部分动态生成的英文列表和设置值仍保留原文。

![RC8.1 增强版颜色和字体配置页](docs/rc8.1-colors.jpg)

## 在 PowerShell 中检查和构建

需要 Python 3.10 或更新版本，仅用标准库。在本仓库根目录运行。下方路径是示例，请用本机实际的安装位置和长期保存的备份路径替换。

```powershell
$target = 'C:\Keil_v5\UV4\UV4.exe'
$backup = 'C:\Keil_v5\UV4\backup\UV4_5.43.1.0_ORIGINAL.exe'
python tools/deploy.py status --target $target --backup $backup
```

首次使用时，若状态为“原版”，以 `$target` 为输入。**已装 RC8 或本修订版时必须用校验通过的原版备份**，把下面第一行换成 `$original = $backup`。未知哈希、备份损坏或已汉化却没有原版备份时，请先找回匹配的官方文件。

```powershell
$original = $target
python tools/build.py --original $original
python tools/build.py --original $original --verify .\output\UV4_CN_RES.exe
```

构建只写入新文件 `output/UV4_CN_RES.exe` 和同名 JSON，复核会在内存中重新构建并逐字节比对。已有文件不会被覆盖。重复构建可指定新目录，例如 `--out-dir .\output\run2`。

若需要增强版，可单独执行以下命令。第一行显示当前进程所用的 Windows ANSI 代码页。

```powershell
python -c "import ctypes; print(ctypes.windll.kernel32.GetACP())"
python tools/build.py --original $original --ansi
python tools/build.py --original $original --ansi --verify .\output\UV4_CN_ANSI.exe
```

| 文件 | SHA-256 |
|---|---|
| 官方输入 | `428baf13d15e6760af1618def9c9815c97f0321cc5e459ec7adc4dde41c42f89` |
| UV4_CN_RES.exe | `cb907724e522df34aa33a3634509e104086d59d248e66e74feb0f29462129a5b` |
| UV4_CN_ANSI.exe | `609df24f4397e485c83bf5f3c6adb7fa3c3a8da8833e6518127bf9ee4ed95f96` |

## 安装与恢复

先保存工程，关闭 µVision 及其启动器。以下操作会替换指定的 `UV4.exe`。仅在确认状态、路径、签名影响和备份后执行。安装增强版时将安装源改为 `UV4_CN_ANSI.exe`。

```powershell
python tools/deploy.py install --target $target --backup $backup --source .\output\UV4_CN_RES.exe
python tools/deploy.py status --target $target --backup $backup
```

首次从原版安装时会创建并校验备份。已有备份必须与官方输入一致。工具拒绝未知目标、错误来源、文件占用和路径混用，先在目标目录写入临时文件并校验，再替换并复核。工具只管理主程序，不改快捷方式、注册表、系统代码页或工具链。

需要恢复原版时，关闭程序，再运行以下命令。恢复后直接启动原版 `UV4.exe`。如曾自行安装启动器，还需将快捷方式指回 `UV4.exe`。

```powershell
python tools/deploy.py restore --target $target --backup $backup
```

## 可选启动器

发布附件 `Keil-uVision-CN-RC8.1.zip` 含本项目编译的未签名启动器 `launcher\bin\UV4_ZH.exe` 和源码。GitHub 自动生成的 Source code 压缩包只包含仓库文件。若要从源码构建并测试启动器，执行以下命令。

```powershell
.\launcher\build.ps1
.\launcher\test.ps1
```

自行编译需要 Windows 的 .NET Framework 4 C# 编译器。将 `launcher\bin\UV4_ZH.exe` 放到目标 `UV4.exe` 旁，保留两个文件名。若已有旧启动器，先另外备份。运行 `UV4_ZH.exe` 可翻译标准按钮，直接运行 `UV4.exe` 可跳过此步骤。已有单实例接管窗口、自绘控件和其他进程的对话框可能无效。

## 贡献与验证

- 当前构建以 [keil_translation.csv](translations/keil_translation.csv) 为准。无原版时可用 `python tools/build.py --check` 和 `python -m unittest discover -s tests -v`。
- 设置 `$env:UV4_ORIGINAL = $original` 后再运行测试可加入真实原版的只读构建验证。使用 `python tools/build.py --check --original $original --ansi` 可试算译文更改后的两份哈希，不写文件。确认变化符合预期后再更新 `tools/build.py` 中的固定哈希和文档。
- 用 `python tools/merge_translations.py --base old.csv` 预览增补。加 `--output merged.csv` 写入新表，默认保留旧表自定义译文，`--update` 才采用当前仓库的修订。旧的三个 `append_rc4_*` 入口支持相同参数并仅处理各自的资源类型。
- [RC8 编辑器截图](docs/config-editor.png)和[RC8 颜色与字体截图](docs/config-colors.png)仅作历史对照。新版本还需完成不同 DPI 下的实际界面验收。

代码和翻译数据遵循 [LICENSE](LICENSE)。Arm、Keil、µVision 及官方软件归各自权利人所有。请勿把本机构建出的主程序、官方备份或许可材料提交到仓库或放入发布包。
