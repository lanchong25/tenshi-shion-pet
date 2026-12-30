# 天紫苑桌宠

新增「强运与不幸」和「悄悄靠近」双人互动，可随机触发或通过控制面板点播。调整天子与紫苑的台词，修正吃桃后感谢台词的说话角色。


比那名居天子和依神紫苑住进了你的 Windows 桌面。平时她们沿着任务栏散步，偶尔从屏幕边探头。想看两人一起兜风？打开控制面板，点一下「同乘要石飞一圈」。

![天紫苑桌宠，天子与紫苑同乘要石](docs/cover.png)

## 下载与启动

**[下载天子与紫苑双人桌宠 · Windows 10 / 11 x64 免安装版](https://github.com/lanchong25/tenshi-shion-pet/releases/latest/download/Tenshi-and-Shion-Duo-Desktop-Pets-Win64.zip)**

1. 点击上方链接下载 **Tenshi-and-Shion-Duo-Desktop-Pets-Win64.zip**。选择这一项可以直接使用内置运行库。
2. 右键压缩包，选「全部解压」。保留整个文件夹，无需安装 Python。
3. 双击 **双人桌宠.exe**（破碗与要石）唤醒两人。双击 **双人桌宠控制面板.exe**（黑猫玩偶与绯想之剑）调整设置或点播互动。

## 一起飞一圈

![同乘要石时的表情和发梢动画](docs/flight.gif)

给两人都勾上「允许飞行」，再打开「双人互动（凭依华）」里的「同乘要石飞一圈」。天子持剑掌舵，紫苑坐在旁边，两个人会错开眨眼，发梢随风摆动。单独出发时，天子乘要石，紫苑像幽灵一样飘起来。

| 想做什么 | 操作 |
| --- | --- |
| 移动和缩放 | 按住左键拖动，滚轮调整大小 |
| 手动飞行 | 点击一只桌宠，按 M，再用 WASD 移动。再按 M 退出手动控制 |
| 留在地面 | 关闭「允许飞行」，保留散步和探头 |
| 睡觉或唤醒 | 双击桌宠 |
| 一起休息 | 在控制面板里点播喝茶、打盹，或开启专注计时 |
| 退出 | 面板点「全部退出」。单独退出可选中一只按 Esc |

## 这版还改了什么

- 重绘天子的桃子帽、长发、裙边纹样和彩带，绯想之剑改为带火焰的尖刃。
- 统一站立和走路的比例、光影及两人的台词字体。天子踩着要石探头，紫苑沿用原来的探头动作。
- 拎起天子时，她会抬手、眨眼、露出笑容。修正了双人飞行时天子张嘴的位置。
- 加入两枚专属图标，控制面板可浏览立绘图鉴。

## 从源码运行

在 Windows x64 下使用 Python 3.13，进入仓库根目录后执行以下命令。控制面板打开后点击「启动双人桌宠」。

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r app/tenshi-pet/requirements.txt -r app/shion-pet/requirements.txt
.\.venv\Scripts\python.exe app/tenshi-pet/pet_control_panel.py
~~~

桌宠支持离线运行，通过本机通信互动。存档位置和常见问题见 [使用说明](README.txt)。

## 致谢与许可

本项目由 lanchong25 基于 star-plucking 的 [tenshi-pet](https://github.com/star-plucking/tenshi-pet) 和 [shion-pet](https://github.com/star-plucking/shion-pet) 修改，是《东方 Project》的非官方二次创作。角色权利归原权利人所有。

代码遵循 [GPL-3.0](LICENSE)。美术素材仅供个人学习与非商业自用，详见 [天子素材声明](app/tenshi-pet/assets/NOTICE.md) 和 [紫苑素材声明](app/shion-pet/assets/NOTICE.md)。
