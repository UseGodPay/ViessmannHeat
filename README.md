# ViessmannHeat

菲斯曼互联（国产菲斯曼壁挂炉 `api.viessmann.cn`）Home Assistant 自定义集成。

## 支持功能
- 账号密码登录与 JWT Token 自动续期（同时支持自有家庭设备与共享设备）
- **供暖与生活热水控制 (`climate`)**：支持供暖与生活热水开启/关闭、目标水温调节及燃烧/空闲状态显示
- **工作模式 (`select`) / 开关 (`switch`)**：夏季模式（仅热水）/ 冬季模式（供暖+热水）切换、供暖开关、生活热水开关
- **实时传感器 (`sensor` / `binary_sensor`)**：供暖热水实际温度、生活热水实际温度、系统水压、火焰状态、燃烧器状态、在线状态、故障代码、地暖模式控制、节能模式等
- **云端慢同步保护（选项可配置）**：下发控制指令后采用基准值比对锁定（默认 30 分钟，设 0 可关闭）并缓存设备列表，避免云端长延迟期间轮询用旧值覆盖状态，同时兼容壁挂炉面板/官方 App 的外部新改动

## 安装方式

### 方式一：通过 HACS / Marketplace 自定义存储库安装（推荐）
1. 在 Home Assistant 中打开 **HACS**（或 **设置 -> Marketplace**）。
2. 添加自定义存储库（Custom repository）：
   - 仓库地址：`https://github.com/UseGodPay/ViessmannHeat`
   - 类别选择：**集成 (Integration)**
3. 搜索 **ViessmannHeat** 并下载，重启 Home Assistant。
4. 进入 **设置 -> 设备与服务 -> 添加集成**，搜索 **ViessmannHeat**，输入菲斯曼互联 App 手机号和密码即可。

### 方式二：手动安装
将 `custom_components/viessmann_heat` 文件夹复制到 Home Assistant 的 `/config/custom_components/` 目录下并重启。
