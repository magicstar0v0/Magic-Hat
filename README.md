# Magic hat

Magic hat 是一个 Windows 桌面宠物引擎，以下为详细介绍：

![应用图标](docs/appicon.png)

## 软件内容

- **帧动画桌宠**：市面上普遍的桌宠功能已具备。
- **模型自由**：导入 / 导出模型包，新建占位模型，模型校验；程序与模型完全解耦。
- **动作系统**：主要分为点击和主动动作：点击动作按用户鼠标交互触发；主动动作按时间、状态、冷却与概率自动触发。
- **状态系统**：等级、好感度、饱腹度、精力等，后续可自定义状态并且加入触发条件。
- **自定义外观**：深色 / 浅色主题、自定义强调色、动态几何背景、界面缩放（100%–200%）等。
- **动作编辑器**：完善的动作编辑功能，自由搭配心仪动作。
- **帧特效与音效**：在动画中可以自由添加 6 种发射方式 × 6 种粒子形状，支持自定义粒子形状、帧音效与音量。
- **卸载简单**：卸载软件可以直接在应用内部清除数据，之后直接删除应用程序即可卸载干净。

## 软件截图

| ![初次打开选择模型](docs/chose_model.png) |
| ![动作编辑器](docs/behavior_editor.png) |
| ![动画编辑器](docs/animation_editor.png) |
| ![粒子特效编辑器](docs/particle_editor.png) |

## 使用说明

首次启动、导入 / 新建模型、动作绑定、外观设置、卸载等操作说明见
[Wiki](https://github.com/magicstar0v0/Magic-Hat/wiki)。

## 运行环境

- Windows 10 / 11（64 位）
- 发布版为免安装单文件程序，无需安装 Python

## 参考与致谢

- [Shimeji-ee](https://github.com/Shimeji-ee/Shimeji-ee)——桌面精灵（desktop mascot）的交互形式
- [Desktop Goose](https://samperson.itch.io/desktop-goose)——桌面宠物式互动的设计启发
- Minecraft 基岩版的 particle_effect 思路——帧特效的发射方式与参数设计
- [Qt for Python (PyQt6)](https://www.qt.io/qt-for-python)、[Pillow](https://python-pillow.org/)、[py7zr](https://github.com/miurahr/py7zr)

## 许可证

版权所有 (c) 2026 Magic Star，保留所有权利。使用、复制或修改前请阅读 [LICENSE](LICENSE)。
