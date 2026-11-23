# 食堂周菜谱

一个单文件的内网食堂菜谱展示 + 管理系统：全员浏览器看菜谱，管理员密码登录后台编辑，数据存本地 JSON，零外部依赖。

> 一个 `app.py` 走天下——不需要数据库、不需要消息队列、不需要 Docker，断网也能跑。

## 功能

**前台（全员查看）**
- 早 / 中 / 晚三餐分卡片展示，移动端自适应
- 「今天」那一列自动高亮
- 厨师名片（早餐 / 周一至周六 / 周日 三角色）

**后台（`/admin`，密码登录）**
- 表格化编辑菜品，锁定按钮防误改，斑马纹 + 粘性表头
- Excel 导入（自动识别表头），可下载导入模板
- 标题、日期范围（日历选择）、备注、厨师姓名
- 修改管理密码（PBKDF2 加盐存储），登录失败防爆破锁定

**部署**
- 源码运行：`python app.py`（仅依赖 Flask + openpyxl）
- 支持 `--port` / `--cert` / `--key` 参数，可配 HTTPS
- 可用 PyInstaller 打包为免安装 exe（Windows 服务器开箱即用）

## 快速开始

```bash
pip install flask openpyxl
python app.py
```

- 本机访问：http://127.0.0.1:8321
- 后台管理：http://127.0.0.1:8321/admin
- 初始密码：`123456`（登录后请立即修改）

局域网其他电脑访问 `http://<本机IP>:8321`，需放行防火墙 8321 端口。

## 数据与文件

| 文件 | 说明 |
|---|---|
| `app.py` | 程序本体（Flask，前后端模板全部内嵌） |
| `menu_data.json` | 菜谱数据（首次运行自动生成演示数据，直接备份此文件即可） |
| `admin_config.json` | 管理密码哈希（PBKDF2-SHA256，12 万次迭代 + 随机盐） |

忘记密码：删除 `admin_config.json` 后重启程序，密码恢复为 `123456`。

## 打包为 exe（可选）

```bash
pip install pyinstaller
pyinstaller --onefile --collect-all openpyxl --icon app.ico 食堂周菜谱.spec
```

打包产物不依赖 Python 环境，拷到任意内网 Windows 机器即可运行。

## 许可

MIT
