# Keil µVision 5.43.1.0 中文增强版 RC8（本地补包）

本仓库是 [LINboss666/keil-uvision-cn](https://github.com/LINboss666/keil-uvision-cn) 公开汉化工作的本地增强分支，记录 RC8 的补丁工具、翻译数据、启动器源码、验证截图和发布说明。

> 本仓库公开分享 RC8 的补丁源码、翻译数据与构建记录。上游 LICENSE 的附加声明指出其仓库只包含本地化脚本和翻译数据，不应提交 Keil/Arm 二进制；因此本仓库 Git 树也不提交任何 Arm 二进制，用户本地构建的完整 ZIP 仅作为 Release 附件提供，供持有相应 Keil 安装与许可的用户测试、备份。Arm、Keil、µVision 等商标与官方二进制归其权利人所有。

## RC8 改进

- 翻译库共 **1541 条 DONE**：STRING 644、MENU 259、DIALOG 638。
- 资源重建中间版 `UV4_CN_RC8_RES.exe` SHA-256：`40ea75156fe78e1d77007774a734755eda96956cd2aa80e83db1a67cfa9154ca`。
- 配置对话框六页、底部标准按钮、截断标签与快捷键按钮像素级修正。
- 对程序直接显示的 60 处 ANSI 界面文本做原位显示补丁（含“ANSI 编码”等）。
- 原生 C# 启动器 `UV4_ZH_Launcher.cs`：自动把常见 MFC 对话框的 OK/Cancel/Help 改为 确定/取消/帮助，不改系统文件、不注入其他进程。
- 最终主程序 SHA-256：`178466e5a82fb78bb23eb1d41ec406bcb69154ba4eaf3290f31b8c922b0e4a2f`。

## Release 附件

- Release 标签：`rc8`
- 附件：`Keil-uVision-CN-RC8.zip`（约 5.7 MB）
- ZIP SHA-256：`603b90e251e43661f5c38d07e12deeef46b7dcc399c4412dfcd81898b5d2fd40`

ZIP 内容：最终汉化主程序、已编译的原生启动器及源码、翻译表、最终补丁清单、两张实机验证截图、修复说明和 SHA256SUMS。正式发布说明见仓库中的 `RELEASE_NOTES.txt`。

## 复现思路（需要自己合法安装的 Keil 5.43.1.0）

本仓库不分发官方原始程序。完整构建需以本机备份的官方 `UV4.exe`（SHA-256 `428baf13d15e6760af1618def9c9815c97f0321cc5e459ec7adc4dde41c42f89`）为输入，结合上游资源构建脚本及本仓库 `tools/` 中追加的补丁脚本、`translations/keil_translation.csv`。最终可执行文件清单见 `manifests/`；脚本补丁地址只适用于该确切版本，请勿用于其他版本。

## 已知边界

RC8 不是 100% 全量汉化：颜色和字体等页面中部分运行时动态专有名词、Smart/None 等设置值、品牌及技术缩写仍为英文；个别较长的中文标签可能显示省略号。详见 `RELEASE_NOTES.txt`。

## 验证截图

- [配置编辑器页](docs/config-editor.webp)
- [颜色和字体页](docs/config-colors.webp)

## 授权

上游代码与翻译数据遵循仓库 `LICENSE` 中的 MIT 许可及附加声明；Arm、Keil、µVision 等商标与官方二进制归其权利人所有。
