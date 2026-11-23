# -*- coding: utf-8 -*-
"""
安徽九州通食堂周菜谱系统
- 前台：全员访问查看每周菜谱
- 后台：大厨密码登录编辑菜谱
数据保存在同目录 menu_data.json，配置保存在 admin_config.json。
启动: python app.py  （局域网内同事用 http://<本机IP>:8321 访问）
"""
import hashlib
import json
import os
import time
import re
import secrets
import sys
from datetime import date, datetime, timedelta

from flask import Flask, redirect, render_template_string, request, send_file, session, url_for

# 无窗口（--noconsole）打包时 stdout/stderr 为 None，直接 print 会崩，兜到空设备
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _resolve_base_dir():
    """打包成 exe 后数据放 exe 同目录；该目录不可写时退到用户目录，避免权限问题。"""
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        try:
            probe = os.path.join(exe_dir, ".writable")
            with open(probe, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(probe)
            return exe_dir
        except Exception:
            fb = os.path.join(
                os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                "CanteenMenu",
            )
            os.makedirs(fb, exist_ok=True)
            return fb
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = _resolve_base_dir()
DATA_FILE = os.path.join(BASE_DIR, "menu_data.json")
CONFIG_FILE = os.path.join(BASE_DIR, "admin_config.json")
PORT = int(os.environ.get("PORT", "8321"))

app = Flask(__name__)
app.secret_key = secrets.token_hex(16)

# ---------------------------------------------------------------- 数据读写

DEFAULT_MENU = {
    "title": "食堂周菜谱计划",
    "dateRange": "2026年11月2日 - 11月8日",
    "startDate": "2026-11-02",
    "note": "当餐菜品不够时会用其它菜品替代，敬请谅解！",
    "chefs": "早餐厨师：李师傅\n周一至周六中晚餐厨师：王师傅\n周日厨师：赵师傅",
    "chefBreakfast": "李师傅",
    "chefWeek": "王师傅",
    "chefSunday": "赵师傅",
    "meals": [
        {"name": "早餐", "tone": "amber", "rows": [
            {"cat": "主食", "items": ["炒饭", "炒面", "糯米鸡", "豆腐粉丝包", "炸酱米粉", "慈糕", "面条"]},
            {"cat": "主食", "items": ["鸡蛋", "红薯", "鸡蛋", "油条", "鸡蛋", "萝卜卷", "炒饭"]},
            {"cat": "主食", "items": ["青椒蛋饼", "芝麻饼", "红豆发糕", "玉米棒", "烧饼", "", ""]},
            {"cat": "稀食", "items": ["白米稀饭", "绿豆稀饭", "黑米稀饭", "花生米稀饭", "小米稀饭", "胡辣汤", ""]},
        ]},
        {"name": "中餐", "tone": "blue", "rows": [
            {"cat": "主荤", "items": ["青椒香干回锅肉", "冬瓜烧排骨", "豆豉炒鸡", "椒盐香鱼片", "红烧鸡翅根", "三鲜肉丸", "青椒炒鸡"]},
            {"cat": "半荤", "items": ["蒜黄炒蛋", "小米糖条", "干锅花菜", "西红柿炒蛋", "豆角肉丝", "青豆炒肉", "腊肉炒萝卜"]},
            {"cat": "蔬菜", "items": ["酸菜炒粉丝", "大白菜豆腐泡", "炒上海青", "青椒土豆片", "清炒娃娃菜", "酸辣海带丝", "韭菜炒千张"]},
            {"cat": "汤", "items": ["海带大骨汤", "蘑菇老鸡汤", "香菜豆腐羹", "紫菜蛋汤", "金针菇木耳肉丝汤", "菠菜猪肝汤", "西红柿蛋汤"]},
        ]},
        {"name": "晚餐", "tone": "orange", "rows": [
            {"cat": "主荤", "items": ["红烧仔鸡", "香辣鸭块", "鹌鹑蛋烧肉", "黄豆牛肉粒", "糯米蒸排骨", "虎皮凤爪", "杭椒炒肉柳"]},
            {"cat": "半荤", "items": ["土豆肉片", "青椒炒蛋", "莴笋炒肉", "鱼香茄子", "土豆肉丝", "腊肉炒黄豆芽", "小葱蒸蛋"]},
            {"cat": "蔬菜", "items": ["清炒奶白菜", "清炒黄心菜", "青椒炒蛋白肉", "手撕包菜", "麻辣豆腐", "蚝油生菜", "芹菜拌花生米"]},
            {"cat": "汤", "items": ["紫菜蛋汤", "西红柿蛋汤", "萝卜肉片汤", "冬瓜肉沫汤", "银耳红枣汤", "紫菜蛋汤", "海带蛋汤"]},
        ]},
    ],
}


def load_menu():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                menu = json.load(f)
        except Exception:
            menu = None
    else:
        menu = None
    if menu is None:
        menu = json.loads(json.dumps(DEFAULT_MENU, ensure_ascii=False))
    # 兼容旧数据：从 chefs 文本里解析出三个固定角色
    if "chefBreakfast" not in menu:
        roles = parse_chefs(menu.get("chefs", ""))
        menu["chefBreakfast"] = roles["breakfast"]
        menu["chefWeek"] = roles["week"]
        menu["chefSunday"] = roles["sunday"]
    # 兼容旧数据：从 dateRange 文本解析出结束日期
    if "endDate" not in menu:
        menu["endDate"] = parse_range_end(menu.get("dateRange", ""), menu.get("startDate", ""))
    return menu


def parse_range_end(text, fallback_start):
    m = re.search(
        r"(\d{4})年(\d{1,2})月(\d{1,2})日\s*[-–—至~]+\s*(\d{4})年(\d{1,2})月(\d{1,2})日",
        text or "",
    )
    if m:
        y, mo, d = m.group(4), int(m.group(5)), int(m.group(6))
        return f"{y}-{mo:02d}-{d:02d}"
    # 解析不出就按开始日期 + 6 天估算
    try:
        start = datetime.strptime(fallback_start, "%Y-%m-%d").date()
        return (start + timedelta(days=6)).strftime("%Y-%m-%d")
    except ValueError:
        return ""


def parse_chefs(chefs_str):
    """从旧的自由文本里解析 早餐/周一至周六/周日 三个厨师姓名"""
    roles = {"breakfast": "", "week": "", "sunday": ""}
    for line in chefs_str.replace("\r", "").split("\n"):
        line = line.strip()
        if not line:
            continue
        name = line.replace("：", ":").split(":")[-1].strip()
        if "早餐" in line:
            roles["breakfast"] = name
        elif "周日" in line:
            roles["sunday"] = name
        else:
            roles["week"] = name
    return roles


def compose_chefs(menu):
    """把三个角色拼回展示文本"""
    lines = []
    if menu.get("chefBreakfast"):
        lines.append(f"早餐厨师：{menu['chefBreakfast']}")
    if menu.get("chefWeek"):
        lines.append(f"周一至周六中晚餐厨师：{menu['chefWeek']}")
    if menu.get("chefSunday"):
        lines.append(f"周日厨师：{menu['chefSunday']}")
    return "\n".join(lines)


def save_menu(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    cfg = {
        # 默认密码 123456，首次登录后台后请尽快修改；
        # 修改后会以 PBKDF2 加盐格式存储，默认值也直接用新格式
        "password_pbkdf2": _pbkdf2("123456"),
        "secret_key": secrets.token_hex(16),
    }
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return cfg


PBKDF2_ITER = 120000


def _pbkdf2(pw, salt=None):
    """PBKDF2-SHA256 加盐迭代哈希，返回 'salt$hash' 形式的存储串"""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), PBKDF2_ITER).hex()
    return f"{salt}${digest}"


CFG = load_config()
app.secret_key = CFG["secret_key"]


def check_password(pw):
    """兼容旧的无盐 sha256 格式；旧格式校验通过后自动升级为 PBKDF2"""
    if "password_pbkdf2" in CFG:
        try:
            salt, digest = CFG["password_pbkdf2"].split("$", 1)
        except ValueError:
            return False
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), PBKDF2_ITER).hex()
        return secrets.compare_digest(calc, digest)
    # 旧格式（password_sha256）
    if CFG.get("password_sha256") and hashlib.sha256(pw.encode()).hexdigest() == CFG["password_sha256"]:
        set_password(pw)  # 无感升级到加盐格式
        return True
    return False


def set_password(pw):
    CFG.pop("password_sha256", None)
    CFG["password_pbkdf2"] = _pbkdf2(pw)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(CFG, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- 工具

WEEKDAYS = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]


def today_column(menu):
    """根据 startDate 计算"今天"是第几列（0-6），算不出返回 -1"""
    try:
        start = datetime.strptime(menu.get("startDate", ""), "%Y-%m-%d").date()
    except ValueError:
        return -1
    delta = (date.today() - start).days
    return delta if 0 <= delta <= 6 else -1


# ---------------------------------------------------------------- 前台页面

FRONT_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ menu.title }}</title>
<style>
  :root{
    --ink:#2b2620; --muted:#8a8078; --line:#ece5db; --paper:#faf7f2; --card:#ffffff;
    --brand:#c2410c;
  }
  *{box-sizing:border-box; margin:0; padding:0;}
  body{font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; background:var(--paper); color:var(--ink); padding:24px 16px 48px;}
  .wrap{max-width:1100px; margin:0 auto;}
  .hero{position:relative; text-align:center; color:#fff; border-radius:20px; padding:22px 24px 18px;
        background:linear-gradient(135deg,#2f8f78 0%,#43a58a 55%,#6dbd9a 100%);
        box-shadow:0 6px 18px rgba(63,148,123,.22); overflow:hidden; margin-bottom:12px;}
  .hero .deco{position:absolute; font-size:78px; opacity:.14; user-select:none; line-height:1;}
  .hero .deco.d1{left:4%; top:10px; transform:rotate(-14deg);}
  .hero .deco.d2{right:4%; bottom:4px; transform:rotate(12deg);}
  .hero h1{position:relative; font-size:27px; font-weight:800; letter-spacing:4px; text-shadow:0 2px 6px rgba(20,80,60,.2);}
  .hero .date{position:relative; display:inline-flex; align-items:center; margin-top:10px;
              background:rgba(255,255,255,.94); color:#1f6b52; font-weight:700; font-size:14px;
              border-radius:999px; padding:6px 18px; box-shadow:0 3px 8px rgba(20,80,60,.15);}
  .hero .dlabel{font-weight:800; letter-spacing:3px;}
  .hero .dsep{width:1px; height:13px; background:#bcd9cd; margin:0 12px;}
  .chef-row{position:relative; margin-top:10px; display:flex; gap:8px; justify-content:center; flex-wrap:wrap;}
  .chef{background:rgba(255,255,255,.2); border:1px solid rgba(255,255,255,.45); border-radius:999px;
        padding:3px 14px; font-size:12px; letter-spacing:1px;}
  .chef b{font-weight:700;}
  .card{background:var(--card); border:1px solid var(--line); border-radius:14px; box-shadow:0 2px 10px rgba(90,70,40,.06); overflow:hidden; margin-bottom:18px;}
  .meal-head{display:flex; align-items:center; gap:10px; padding:11px 16px; font-size:17px; font-weight:700; letter-spacing:2px;}
  .meal-head .mi{font-size:19px;}
  .t-amber  .meal-head{background:#fdf3d8; color:#8a5a06; border-bottom:2px solid #eab308;}
  .t-blue   .meal-head{background:#e3f0fb; color:#1d5e96; border-bottom:2px solid #3b82f6;}
  .t-orange .meal-head{background:#fdeee2; color:#a34a12; border-bottom:2px solid #f97316;}
  .meal-nav{display:flex; gap:8px; justify-content:center; margin-bottom:12px; flex-wrap:wrap;}
  .meal-nav a{font-size:13px; text-decoration:none; color:#6b6157; background:#fff; border:1px solid var(--line); border-radius:999px; padding:5px 14px;}
  .meal-nav a:hover{border-color:#d8cbb8;}
  .scroll{overflow-x:auto; -webkit-overflow-scrolling:touch;}
  table{border-collapse:collapse; width:100%; min-width:820px; table-layout:fixed; font-size:14px;}
  col.c-cat{width:76px;}
  th,td{border:1px solid var(--line); padding:9px 8px; text-align:center; vertical-align:middle; word-wrap:break-word;}
  thead th{background:#3f3a34; color:#fff; font-weight:600; letter-spacing:1px;}
  td.cat{font-weight:600; white-space:nowrap;}
  .t-amber .cat{background:#fdf6e0; color:#92600a;}
  .t-blue  .cat{background:#e3f0fb; color:#1d5e96;}
  .t-orange .cat{background:#fdeee2; color:#a34a12;}
  td .empty{color:#cfc8bf;}
  .today-col{background:#fff8ec !important; box-shadow:inset 0 0 0 2px #f59e0b;}
  thead .today-col{background:#b45309 !important;}
  .note{margin-top:14px; background:#fffbeb; border:1px dashed #f2d478; color:#8a6d1a; border-radius:10px; padding:10px 14px; font-size:13px;}
  .motto{margin-top:18px; text-align:center;}
  .motto .line{display:flex; align-items:center; justify-content:center; gap:16px;}
  .motto .line::before,.motto .line::after{content:""; height:1px; width:52px; background:#d8cbb2;}
  .motto .txt{font-family:"KaiTi","STKaiti","楷体",serif; font-size:14px; letter-spacing:2px; color:#7d6f55;}
  .motto .src{margin-top:5px; font-family:"KaiTi","STKaiti","楷体",serif; font-size:12px; letter-spacing:2px; color:#b7ab93;}
  @media (max-width:640px){ .motto .txt{font-size:12px; letter-spacing:1px;} .motto .line{gap:10px;} .motto .line::before,.motto .line::after{width:22px;} }
  .foot{margin-top:26px; text-align:center; color:#c6bdb2; font-size:12px;}
  .foot a{color:#b0876a; text-decoration:none;}
  @media (max-width:600px){ body{padding:14px 8px 40px;} .hero h1{font-size:19px; letter-spacing:3px;} .hero{padding:16px 14px 13px;} .hero .deco{font-size:54px;} .hero .date{font-size:12px; padding:5px 14px;} .chef{font-size:11px; padding:2px 10px;} }
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <span class="deco d1">🍳</span><span class="deco d2">🥘</span>
    <h1>{{ menu.title }}</h1>
    <div class="date"><span class="dlabel">本周菜单</span><span class="dsep"></span><span>📅 {{ menu.dateRange }}</span></div>
    {% if chef_list %}
    <div class="chef-row">
      {% for line in chef_list %}<span class="chef">👨‍🍳 {{ line }}</span>{% endfor %}
    </div>
    {% endif %}
  </div>

  <div class="meal-nav">
    {% for meal in menu.meals %}<a href="#meal{{ loop.index }}">{{ meal_icons[loop.index0] }} {{ meal.name }}</a>{% endfor %}
  </div>

  {% for meal in menu.meals %}
  <div class="card t-{{ meal.tone|default('blue') }}" id="meal{{ loop.index }}">
    <div class="meal-head"><span class="mi">{{ meal_icons[loop.index0] }}</span>{{ meal.name }}</div>
    <div class="scroll">
      <table>
        <colgroup>
          <col class="c-cat">{% for d in weekdays %}<col>{% endfor %}
        </colgroup>
        <thead>
          <tr>
            <td class="cat" style="background:#f5efe6;color:#6b6157;font-weight:600">类别</td>
            {% for d in weekdays %}<th class="{{ 'today-col' if loop.index0 == today }}">{{ d }}</th>{% endfor %}
          </tr>
        </thead>
        <tbody>
          {% for row in meal.rows %}
          <tr>
            <td class="cat">{{ row.cat }}</td>
            {% for item in row['items'] %}
              <td class="{{ 'today-col' if loop.index0 == today }}">
                {% if item %}{{ item }}{% else %}<span class="empty">—</span>{% endif %}
              </td>
            {% endfor %}
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </div>
  {% endfor %}

  {% if menu.note %}<div class="note">📝 {{ menu.note }}</div>{% endif %}

  <div class="motto">
    <div class="line"><span class="txt">一粥一饭，当思来处不易；半丝半缕，恒念物力维艰</span></div>
    <div class="src">——《朱子家训》</div>
  </div>

  <div class="foot">
    数据由食堂大厨维护 · 更新于 {{ updated }}
    · <a href="{{ url_for('admin') }}">后台管理</a>
  </div>
</div>
</body>
</html>"""


def meal_icons_for(menu):
    """按餐次名配图标：早餐 🌅 / 中餐 🍚 / 晚餐 🌙，其它名字给通用图标"""
    icons = []
    for meal in menu.get("meals", []):
        name = meal.get("name", "")
        if "早" in name:
            icons.append("🌅")
        elif "午" in name or "中" in name:
            icons.append("🍚")
        elif "晚" in name or "夜" in name:
            icons.append("🌙")
        else:
            icons.append("🍽️")
    return icons


@app.route("/")
def index():
    menu = load_menu()
    return render_template_string(
        FRONT_HTML,
        menu=menu,
        weekdays=WEEKDAYS,
        today=today_column(menu),
        chef_list=[
            f"{label}：{name}" for name, label in [
                (menu.get("chefBreakfast", ""), "早餐厨师"),
                (menu.get("chefWeek", ""), "周一至周六中晚餐厨师"),
                (menu.get("chefSunday", ""), "周日厨师"),
            ] if name.strip()
        ],
        meal_icons=meal_icons_for(menu),
        updated=datetime.now().strftime("%Y-%m-%d %H:%M"),
    )


# ---------------------------------------------------------------- 后台

LOGIN_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>后台登录</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0;}
  body{font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;background:#faf7f2;display:flex;align-items:center;justify-content:center;min-height:100vh;padding:20px;}
  .box{background:#fff;border:1px solid #ece5db;border-radius:14px;padding:36px 32px;width:340px;box-shadow:0 4px 18px rgba(90,70,40,.08);}
  h1{font-size:19px;text-align:center;margin-bottom:6px;color:#2b2620;}
  p.sub{text-align:center;color:#8a8078;font-size:13px;margin-bottom:22px;}
  input[type=password]{width:100%;padding:11px 12px;border:1px solid #ddd4c8;border-radius:9px;font-size:15px;margin-bottom:14px;outline:none;}
  input[type=password]:focus{border-color:#c2410c;}
  button{width:100%;padding:11px;border:0;border-radius:9px;background:#c2410c;color:#fff;font-size:15px;cursor:pointer;}
  button:hover{background:#a3340a;}
  .err{background:#fdecea;color:#b3261e;border-radius:8px;padding:8px 12px;font-size:13px;margin-bottom:12px;text-align:center;}
  .back{text-align:center;margin-top:14px;font-size:12px;}
  .back a{color:#b0876a;text-decoration:none;}
</style>
</head>
<body>
<div class="box">
  <h1>🍳 菜谱后台</h1>
  <p class="sub">仅限食堂厨师登录</p>
  {% if error %}<div class="err">{{ error }}</div>{% endif %}
  <form method="post">
    <input type="password" name="password" placeholder="请输入管理密码" autofocus required>
    <button type="submit">登 录</button>
  </form>
  <div class="back"><a href="{{ url_for('index') }}">← 返回菜谱首页</a></div>
</div>
</body>
</html>"""


ADMIN_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>编辑菜谱 · 后台</title>
<style>
  :root{--ink:#2b2620;--muted:#8a8078;--line:#ece5db;--paper:#faf7f2;--brand:#c2410c;}
  *{box-sizing:border-box;margin:0;padding:0;}
  body{font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;background:var(--paper);color:var(--ink);padding:22px 14px 60px;}
  .wrap{max-width:1080px;margin:0 auto;}
  header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-bottom:16px;}
  h1{font-size:20px;}
  .actions button{padding:8px 18px;border:0;border-radius:9px;font-size:14px;cursor:pointer;margin-left:8px;}
  .btn-save{background:var(--brand);color:#fff;} .btn-save:hover{background:#a3340a;}
  .btn-out{background:#fff;border:1px solid var(--line)!important;color:var(--muted);}
  .card{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px;box-shadow:0 2px 8px rgba(90,70,40,.05);}
  .card h2{font-size:15px;margin-bottom:12px;color:#6b6157;}
  label{display:block;font-size:13px;color:var(--muted);margin:10px 0 4px;}
  input[type=text],textarea{width:100%;padding:9px 11px;border:1px solid #ddd4c8;border-radius:8px;font-size:14px;font-family:inherit;outline:none;background:#fffdf9;}
  input:focus,textarea:focus{border-color:var(--brand);}
  textarea{resize:vertical;}
  .grid2{display:grid;grid-template-columns:1fr 1.4fr;gap:0 14px;}
  .grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:10px 14px;margin-bottom:4px;}
  .static-field{padding:9px 11px;border:1px dashed #d8cdbb;border-radius:8px;background:#f7f2e8;font-weight:700;font-size:14px;color:#5c5346;}
  .date-pair{display:grid;grid-template-columns:1fr 1fr;gap:0 12px;}
  .chef-box{border:1px solid var(--line);border-radius:9px;padding:8px 10px;background:#fffdf9;}
  .chef-role{display:block;font-size:12px;color:#6b6157;margin-bottom:5px;font-weight:600;}
  .chef-box input{width:100%;border:1px solid #ddd4c8;border-radius:7px;padding:7px 9px;font-size:14px;background:#fff;outline:none;font-family:inherit;}
  .chef-box input:focus{border-color:var(--brand);}
  .lock-btn{border:1px solid #d8c9a6;background:#fdf6e0;color:#8a5a06;border-radius:8px;padding:6px 16px;font-size:13px;cursor:pointer;font-family:inherit;font-weight:600;}
  .lock-btn.unlocked{background:#fdeee2;border-color:#eab98f;color:#a34a12;}
  .edit-table.locked input,.edit-table.locked textarea{color:#5c5346;cursor:not-allowed;}
  @media(max-width:760px){.grid3{grid-template-columns:1fr;}.grid2{grid-template-columns:1fr;}.date-pair{grid-template-columns:1fr 1fr;}}
  .scroll{overflow-x:auto;}
  .edit-table{border-collapse:separate;border-spacing:0;min-width:820px;width:100%;border:1px solid var(--line);}
  .edit-table th,.edit-table td{border-right:1px solid var(--line);border-bottom:1px solid var(--line);padding:4px;text-align:center;font-size:13px;}
  .edit-table tr>*:first-child{border-left:1px solid var(--line);}
  .edit-table thead{position:relative;z-index:5;}
  .edit-table thead th{background:#efe7d9;color:#5c5346;font-weight:700;padding:9px 4px;box-shadow:0 2px 0 #ddd0b8;letter-spacing:1px;}
  .edit-table tbody tr{transition:background .12s;}
  .edit-table tbody tr:nth-child(even){background:#fbf7f0;}
  .edit-table tbody tr:hover{background:#f3ecdf;}
  .edit-table tbody tr:focus-within{background:#fdf3d8 !important;box-shadow:inset 4px 0 0 #43a58a;}
  .edit-table tbody tr.meal-line td{border-top:2px solid #ddd0b8;}
  .edit-table td.num{color:#b8ac9c;font-size:12px;width:24px;padding:0;}
  .edit-table input[type=text]{border:none;border-radius:0;background:transparent;padding:8px 6px;text-align:center;}
  .edit-table textarea{width:100%;min-height:38px;resize:none;border:none;background:transparent;text-align:center;font-family:inherit;font-size:13px;line-height:1.5;overflow:hidden;word-break:break-all;padding:6px 4px;}
  .meal-head{font-weight:700;background:#f8f3ea;white-space:nowrap;}
  .cat-input{width:70px;font-weight:600;}
  .row-btn{border:1px solid var(--line);background:#faf7f2;border-radius:6px;cursor:pointer;font-size:12px;padding:3px 7px;color:#8a8078;}
  .row-btn:hover{background:#f0e8db;}
  .toast{position:fixed;left:50%;bottom:34px;transform:translateX(-50%) translateY(20px);background:#2f2b26;color:#fff;padding:11px 26px;border-radius:999px;font-size:14px;opacity:0;transition:.25s;pointer-events:none;z-index:9;}
  .toast.show{opacity:1;transform:translateX(-50%) translateY(0);}
  details{margin-top:10px;} summary{cursor:pointer;color:var(--muted);font-size:13px;}
  .pwd-row{display:flex;gap:10px;max-width:420px;}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>🍳 编辑本周菜谱</h1>
    <div class="actions">
      <button class="btn-save" onclick="save()">💾 保存</button>
      <a href="{{ url_for('index') }}" target="_blank"><button class="btn-out">预览前台</button></a>
      <form method="post" action="{{ url_for('logout') }}" style="display:inline">
        <button class="btn-out">退出</button>
      </form>
    </div>
  </header>

  <div class="card">
    <h2>基本信息</h2>
    <div class="grid2">
      <div><label>标题（固定显示，不可修改）</label><div class="static-field">{{ menu.title }}</div></div>
      <div class="date-pair">
        <div><label>📅 开始日期（星期一）</label><input type="date" id="startDate" value="{{ menu.startDate }}"></div>
        <div><label>📅 结束日期（星期日）</label><input type="date" id="endDate" value="{{ menu.get('endDate','') }}"></div>
      </div>
    </div>
    <label>👨‍🍳 厨师安排（岗位固定，填姓名即可，留空则前台不显示）</label>
    <div class="grid3">
      <div class="chef-box"><span class="chef-role">🌅 早餐厨师</span><input type="text" id="chefBreakfast" value="{{ menu.get('chefBreakfast','') }}" placeholder="姓名"></div>
      <div class="chef-box"><span class="chef-role">🍚 周一至周六中晚餐厨师</span><input type="text" id="chefWeek" value="{{ menu.get('chefWeek','') }}" placeholder="姓名"></div>
      <div class="chef-box"><span class="chef-role">🌙 周日厨师</span><input type="text" id="chefSunday" value="{{ menu.get('chefSunday','') }}" placeholder="姓名"></div>
    </div>
    <label>📝 底部备注</label><input type="text" id="note" value="{{ menu.note }}">
  </div>

  <div class="card">
    <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:12px">
      <h2 style="margin-bottom:0">菜品编辑 <span style="font-weight:400;font-size:12px;color:#b3a99c">（留空表示当天没有这道菜；每餐可加行/删行）</span></h2>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <a class="lock-btn" style="text-decoration:none;display:inline-flex;align-items:center" href="{{ url_for('api_template') }}" download>📋 下载模板</a>
        <button class="lock-btn" onclick="importExcel()" title="选择周菜谱 Excel，解析后填入下方表格，核对无误再点保存">📥 导入 Excel</button>
        <button id="lockBtn" class="lock-btn" onclick="toggleLock()">🔒 解锁编辑</button>
      </div>
    </div>
    <div class="scroll">
      <table class="edit-table" id="editTable">
        <thead><tr><th>餐次</th><th>类别</th><th style="width:24px">#</th>{% for d in weekdays %}<th>{{ d }}</th>{% endfor %}<th>操作</th></tr></thead>
        <tbody id="tbody"></tbody>
      </table>
    </div>
  </div>

  <div class="card">
    <h2>修改管理密码</h2>
    <div class="pwd-row">
      <input type="password" id="newpwd" placeholder="输入新密码">
      <button class="btn-save" style="padding:8px 16px;white-space:nowrap" onclick="changePwd()">修改密码</button>
    </div>
  </div>

  <details>
    <summary>⚠️ 清空本周菜谱（危险操作）</summary>
    <p style="font-size:13px;color:#b3261e;margin-top:8px">把所有菜品格清空，只保留餐次与类别结构，用于快速录入新一周菜单。清空前请先保存当前内容备份。</p>
    <button class="btn-out" style="margin-top:8px;padding:8px 16px;border:1px solid #e5b8b4!important;border-radius:9px;cursor:pointer;color:#b3261e" onclick="clearAll()">清空所有菜品</button>
  </details>
</div>
<div class="toast" id="toast"></div>

<script>
const DATA = {{ data|safe }};
const DAYS = {{ days|safe }};
const TONES = {"amber":"#eab308","blue":"#3b82f6","orange":"#f97316"};
const tbody = document.getElementById('tbody');

function cell(v){ return v==null?'':v; }

function render(){
  tbody.innerHTML='';
  DATA.meals.forEach((meal,mi)=>{
    meal.rows.forEach((row,ri)=>{
      const tr=document.createElement('tr');
      if(ri===0){
        tr.className='meal-line';
        const tone=TONES[meal.tone]||'#3b82f6';
        tr.innerHTML += `<td class="meal-head" rowspan="${meal.rows.length}" style="border-left:4px solid ${tone}">
          <input type="text" style="width:40px;border:none;background:none;text-align:center;font-weight:700;font-size:14px;color:${tone}" data-m="${mi}" data-k="name" value="${cell(meal.name)}"></td>`;
      }
      tr.innerHTML += `<td><input type="text" class="cat-input" data-m="${mi}" data-r="${ri}" data-k="cat" value="${cell(row.cat)}"></td>`;
      tr.innerHTML += `<td class="num">${ri+1}</td>`;
      for(let d=0;d<7;d++){
        tr.innerHTML += `<td><textarea data-m="${mi}" data-r="${ri}" data-d="${d}">${cell(row.items[d]||'')}</textarea></td>`;
      }
      tr.innerHTML += `<td>
        <button class="row-btn" onclick="addRow(${mi},${ri})" title="在此行下加一行">＋</button>
        ${meal.rows.length>1?`<button class="row-btn" onclick="delRow(${mi},${ri})" title="删除此行">－</button>`:''}
      </td>`;
      tbody.appendChild(tr);
    });
  });
  // 餐次行首颜色
  document.querySelectorAll('#editTable input[data-k=name]').forEach(inp=>{
    const m=+inp.dataset.m; inp.style.color=TONES[DATA.meals[m].tone]||'#333';
  });
  fitTextareas();
  applyLock();
}

// ===== 编辑锁定：默认锁定，点"解锁编辑"才能改，防止误删误改 =====
let locked = true;
function applyLock(){
  const table=document.getElementById('editTable');
  if(!table)return;
  table.classList.toggle('locked', locked);
  table.querySelectorAll('input, textarea, button').forEach(el=>{ el.disabled = locked; });
  const btn=document.getElementById('lockBtn');
  btn.textContent = locked ? '🔒 解锁编辑' : '🔓 锁定';
  btn.classList.toggle('unlocked', !locked);
}
function toggleLock(){
  locked=!locked;
  applyLock();
  toast(locked ? '🔒 已锁定，防止误改' : '🔓 已解锁，现在可以编辑了');
}

// ===== Excel 导入：解析结果先填入编辑区，核对后再手动保存 =====
function importExcel(){
  const inp=document.createElement('input');
  inp.type='file';
  inp.accept='.xlsx';
  inp.onchange=async()=>{
    const f=inp.files[0];
    if(!f)return;
    toast('正在解析 '+f.name+' …');
    const fd=new FormData();
    fd.append('file',f);
    try{
      const resp=await fetch('{{ url_for("api_import") }}',{method:'POST',body:fd});
      const j=await resp.json();
      if(j.ok){
        DATA.meals=j.meals;
        render();
        toast('✅ 已导入 '+j.count+' 行菜品，请核对后点"保存"才会生效');
      }else{
        toast('导入失败：'+(j.error||'未知错误'));
      }
    }catch(e){
      toast('导入失败：网络错误');
    }
  };
  inp.click();
}

function addRow(mi,ri){
  DATA.meals[mi].rows.splice(ri+1,0,{cat:'',items:['','','','','','','']});
  render();
}
function delRow(mi,ri){
  DATA.meals[mi].rows.splice(ri,1);
  render();
}
function clearAll(){
  if(!confirm('确定清空所有菜品吗？（只保留餐次与类别，类别也会清空名称）'))return;
  DATA.meals.forEach(m=>m.rows.forEach(r=>{r.cat='';r.items=['','','','','','',''];}));
  document.getElementById('startDate').value='';
  document.getElementById('endDate').value='';
  document.getElementById('note').value='';
  render();
  fitTextareas();
  toast('已清空，请录入新一周菜单，别忘了选日期');
}

// 菜品格超出自动换行加高
function fitTextareas(){
  document.querySelectorAll('.edit-table textarea').forEach(t=>{
    t.style.height='auto';
    t.style.height=t.scrollHeight+'px';
  });
}
tbody.addEventListener('input',e=>{
  if(e.target.tagName==='TEXTAREA'){
    e.target.style.height='auto';
    e.target.style.height=e.target.scrollHeight+'px';
  }
});

function cn(dstr, withYear){
  const p=(dstr||'').split('-');
  if(p.length!==3)return '';
  const md=(+p[1])+'月'+(+p[2])+'日';
  return withYear===false ? md : (+p[0])+'年'+md;
}

function collect(){
  document.querySelectorAll('#editTable input, #editTable textarea').forEach(inp=>{
    const {m,r,d,k}=inp.dataset;
    if(k==='name') DATA.meals[m].name=inp.value.trim();
    else if(k==='cat') DATA.meals[m].rows[r].cat=inp.value.trim();
    else DATA.meals[m].rows[r].items[+d]=inp.value.trim();
  });
  DATA.startDate=document.getElementById('startDate').value;
  DATA.endDate=document.getElementById('endDate').value;
  const cs=cn(DATA.startDate), ce=cn(DATA.endDate);
  if(cs&&ce){
    const sameYear=DATA.startDate.slice(0,4)===DATA.endDate.slice(0,4);
    DATA.dateRange=cs+' - '+cn(DATA.endDate, !sameYear);
  }
  DATA.chefBreakfast=document.getElementById('chefBreakfast').value.trim();
  DATA.chefWeek=document.getElementById('chefWeek').value.trim();
  DATA.chefSunday=document.getElementById('chefSunday').value.trim();
  DATA.chefs=[
    DATA.chefBreakfast?'早餐厨师：'+DATA.chefBreakfast:'',
    DATA.chefWeek?'周一至周六中晚餐厨师：'+DATA.chefWeek:'',
    DATA.chefSunday?'周日厨师：'+DATA.chefSunday:''
  ].filter(Boolean).join('\\n');
  DATA.note=document.getElementById('note').value.trim();
  return DATA;
}

async function save(){
  try{
    const resp=await fetch('{{ url_for("api_save") }}',{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(collect())
    });
    const j=await resp.json();
    if(j.ok){toast('✅ 保存成功，前台已更新');}
    else toast('保存失败：'+(j.error||'未知错误'));
  }catch(e){toast('保存失败：网络错误');}
}

async function changePwd(){
  const pw=document.getElementById('newpwd').value;
  if(!pw){toast('请输入新密码');return;}
  const resp=await fetch('{{ url_for("api_pwd") }}',{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:pw})
  });
  const j=await resp.json();
  toast(j.ok?'✅ 密码已修改，下次登录生效':'修改失败');
  if(j.ok)document.getElementById('newpwd').value='';
}

let toastTimer;
function toast(msg){
  const t=document.getElementById('toast');
  t.textContent=msg;t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>t.classList.remove('show'),2400);
}

render();
fitTextareas();

// 星期表头跟随：页面滚动时把表头平移固定在可视区内（不依赖 CSS sticky，兼容一切环境）
const wrap = document.querySelector('.card .scroll');
const thead = document.querySelector('.edit-table thead');
function fixHead(){
  if(!wrap || !thead) return;
  const r = wrap.getBoundingClientRect();
  const h = thead.offsetHeight;
  let y = 0;
  // 表格顶部滚出视口、且表格还没滚完时，把表头压在视口顶端
  if(r.top < 0 && r.bottom > h){
    y = Math.min(-r.top, wrap.offsetHeight - h);
  }
  thead.style.transform = 'translateY(' + Math.max(0, y) + 'px)';
}
window.addEventListener('scroll', fixHead, {passive:true});
window.addEventListener('resize', fixHead);
fixHead();
</script>
</body>
</html>"""


# 登录防爆破：同一 IP 连续错 5 次锁 10 分钟
_login_fails = {}
FAIL_LIMIT, LOCK_SECONDS = 5, 600


def _client_ip():
    return request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()


def _login_locked(ip):
    rec = _login_fails.get(ip)
    return bool(rec and rec[0] >= FAIL_LIMIT and time.time() < rec[1])


def _record_fail(ip):
    count, until = _login_fails.get(ip, (0, 0))
    _login_fails[ip] = (count + 1, until if until > time.time() else time.time() + LOCK_SECONDS)


@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        ip = _client_ip()
        if _login_locked(ip):
            remain = int((_login_fails[ip][1] - time.time()) / 60) + 1
            return render_template_string(LOGIN_HTML, error=f"尝试次数过多，请约 {remain} 分钟后再试")
        pw = request.form.get("password", "")
        if check_password(pw):
            _login_fails.pop(ip, None)
            session["admin"] = True
            return redirect(url_for("admin"))
        _record_fail(ip)
        left = FAIL_LIMIT - _login_fails[ip][0]
        hint = f"密码不对，再试试（还剩 {left} 次机会）" if left > 0 else "尝试次数过多，已临时锁定"
        return render_template_string(LOGIN_HTML, error=hint)
    if not session.get("admin"):
        return render_template_string(LOGIN_HTML, error=None)
    menu = load_menu()
    return render_template_string(
        ADMIN_HTML,
        menu=menu,
        data=json.dumps(menu, ensure_ascii=False),
        days=WEEKDAYS,
        weekdays=WEEKDAYS,
    )


@app.route("/admin/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/api/save", methods=["POST"])
def api_save():
    if not session.get("admin"):
        return {"ok": False, "error": "未登录或登录已过期"}
    try:
        data = request.get_json(force=True)
        # 基本校验
        if not isinstance(data.get("meals"), list) or not data["meals"]:
            return {"ok": False, "error": "菜谱结构不对"}
        # 厨师角色固定化
        data["chefBreakfast"] = str(data.get("chefBreakfast", "")).strip()
        data["chefWeek"] = str(data.get("chefWeek", "")).strip()
        data["chefSunday"] = str(data.get("chefSunday", "")).strip()
        data["chefs"] = compose_chefs(data)
        # 日期范围兜底：前端没拼出来就由服务端拼
        if not str(data.get("dateRange", "")).strip():
            try:
                s = datetime.strptime(data.get("startDate", ""), "%Y-%m-%d")
                e = datetime.strptime(data.get("endDate", ""), "%Y-%m-%d")
                end_txt = f"{e.year}年{e.month}月{e.day}日" if s.year != e.year else f"{e.month}月{e.day}日"
                data["dateRange"] = f"{s.year}年{s.month}月{s.day}日 - {end_txt}"
            except ValueError:
                pass
        for m in data["meals"]:
            for r in m.get("rows", []):
                r["items"] = (r.get("items") or [])[:7]
                while len(r["items"]) < 7:
                    r["items"].append("")
        save_menu(data)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.route("/api/pwd", methods=["POST"])
def api_pwd():
    if not session.get("admin"):
        return {"ok": False, "error": "未登录"}
    pw = (request.get_json(force=True) or {}).get("password", "")
    if len(pw) < 4:
        return {"ok": False, "error": "密码至少 4 位"}
    set_password(pw)
    return {"ok": True}


# ---------------------------------------------------------------- Excel 导入

from io import BytesIO

WEEKDAY_KEYS = ["一", "二", "三", "四", "五", "六", "日"]


@app.route("/api/template")
def api_template():
    """生成标准导入模板：表头 + 三餐 12 行骨架，格式与解析器完全对齐"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "周菜谱"

    head_fill = PatternFill("solid", fgColor="3F3A34")
    head_font = Font(name="微软雅黑", bold=True, color="FFFFFF", size=11)
    meal_fill = PatternFill("solid", fgColor="F5EFE6")
    meal_font = Font(name="微软雅黑", bold=True, size=11)
    cat_font = Font(name="微软雅黑", bold=True, size=10, color="6B6157")
    thin = Side(style="thin", color="D9CFC0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)

    headers = ["时间", "类别", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.fill, cell.font, cell.border, cell.alignment = head_fill, head_font, border, center
    ws.row_dimensions[1].height = 24

    skeleton = [
        ("早餐", ["主食", "主食", "主食", "稀食"]),
        ("中餐", ["主荤", "半荤", "蔬菜", "汤"]),
        ("晚餐", ["主荤", "半荤", "蔬菜", "汤"]),
    ]
    r = 2
    for meal_name, cats in skeleton:
        start = r
        for cat in cats:
            ws.cell(row=r, column=2, value=cat).font = cat_font
            r += 1
        ws.merge_cells(start_row=start, start_column=1, end_row=r - 1, end_column=1)
        mc = ws.cell(row=start, column=1, value=meal_name)
        mc.font, mc.fill, mc.alignment = meal_font, meal_fill, center
        for rr in range(start, r):
            ws.row_dimensions[rr].height = 26
            for c in range(1, 10):
                ws.cell(row=rr, column=c).border = border
                ws.cell(row=rr, column=c).alignment = center
        for c in range(3, 10):
            ws.cell(row=start, column=c).fill = PatternFill("solid", fgColor="FFFDF6")

    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 10
    for c in range(3, 10):
        ws.column_dimensions[get_column_letter(c)].width = 16

    # 填写说明
    info = wb.create_sheet("填写说明")
    info.column_dimensions["A"].width = 90
    notes = [
        "周菜谱导入模板 · 填写说明",
        "",
        "1. 只在「周菜谱」这个 sheet 里填菜品，蓝色底的 12 行就是填菜名的地方；",
        "2. 每列对应一天（星期一 ~ 星期日），当天没有的菜留空即可；",
        "3. 不要修改表头、不要增删行列、不要合并其它单元格；",
        "4. 类别（主食/主荤/半荤/蔬菜/汤…）可以按需修改；",
        "5. 填完保存为 .xlsx，到系统后台点「📥 导入 Excel」选择本文件；",
        "6. 导入后数据先填在编辑区，核对无误再点「💾 保存」才会生效。",
    ]
    for i, t in enumerate(notes, 1):
        cell = info.cell(row=i, column=1, value=t)
        if i == 1:
            cell.font = Font(name="微软雅黑", bold=True, size=13)
        else:
            cell.font = Font(name="微软雅黑", size=11)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name="周菜谱导入模板.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def _cell_str(v):
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def _meal_tone(name):
    if "早" in name:
        return "amber"
    if "晚" in name or "夜" in name:
        return "orange"
    return "blue"


def parse_menu_xlsx(file_storage):
    """解析周菜谱 Excel，返回 meals 列表。
    自动识别表头行（含 星期X/周X），时间列/类别列位置自适应，餐次合并单元格向下填充。"""
    from openpyxl import load_workbook

    wb = load_workbook(file_storage, data_only=True)
    ws = wb.active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    if not rows:
        raise ValueError("表格是空的")

    # 1) 找表头行：一行里至少认出 5 个星期列
    day_cols, header_i, time_col, cat_col = None, None, 0, 1
    for i, row in enumerate(rows):
        cols = {}
        for c_i, cell in enumerate(row):
            s = _cell_str(cell)
            for d_i, key in enumerate(WEEKDAY_KEYS):
                if (f"星期{key}" in s or f"周{key}" in s) and len(s) <= 4 and d_i not in cols.values():
                    cols[c_i] = d_i
        if len(cols) >= 5:
            day_cols = cols
            header_i = i
            for c_i, cell in enumerate(row):
                s = _cell_str(cell)
                if "时间" in s or "餐次" in s:
                    time_col = c_i
                if "类别" in s or "类型" in s:
                    cat_col = c_i
            break
    if day_cols is None:
        # 认不出表头就按截图版式硬解：第1列餐次、第2列类别、第3~9列周一到周日
        day_cols = {2 + d: d for d in range(7)}
        time_col, cat_col = 0, 1

    def item_at(row, d_i):
        for c_i, d in day_cols.items():
            if d == d_i:
                return _cell_str(row[c_i]) if c_i < len(row) else ""
        return ""

    # 2) 逐行解析（餐次列向下填充，支持合并单元格）
    meals, cur = [], None
    for row in rows[(header_i + 1) if header_i is not None else 0:]:
        if row is None or not any(_cell_str(v) for v in row):
            continue
        meal_txt = _cell_str(row[time_col]) if time_col is not None and time_col < len(row) else ""
        cat_txt = _cell_str(row[cat_col]) if cat_col < len(row) else ""
        first = meal_txt or cat_txt
        # 碰到备注/日期/厨师等尾部信息行就停
        if first and any(k in first for k in ("备注", "日期", "厨师", "审核")):
            break
        items = [item_at(row, d) for d in range(7)]
        if meal_txt:
            cur = {"name": meal_txt, "tone": _meal_tone(meal_txt), "rows": []}
            meals.append(cur)
        if cur is None:
            cur = {"name": "", "tone": "blue", "rows": []}
            meals.append(cur)
        if not cat_txt and not any(items):
            continue
        cur["rows"].append({"cat": cat_txt, "items": items})

    # 3) 清理：去掉整行全空的行
    for m in meals:
        m["rows"] = [r for r in m["rows"] if r["cat"] or any(r["items"])]
    meals = [m for m in meals if m["rows"]]
    if not meals:
        raise ValueError("没解析到菜品，请确认是周菜谱表格")
    return meals


@app.route("/api/import", methods=["POST"])
def api_import():
    if not session.get("admin"):
        return {"ok": False, "error": "未登录或登录已过期"}
    f = request.files.get("file")
    if f is None:
        return {"ok": False, "error": "没有收到文件"}
    if not f.filename.lower().endswith(".xlsx"):
        return {"ok": False, "error": "请选择 .xlsx 格式的 Excel 文件（旧版 .xls 请先用 Excel 另存为 .xlsx）"}
    try:
        meals = parse_menu_xlsx(f)
        count = sum(len(m["rows"]) for m in meals)
        return {"ok": True, "meals": meals, "count": count}
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    except Exception:
        return {"ok": False, "error": "文件解析失败，请确认是有效的 Excel 文件"}


def _local_ip():
    import socket

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def _port_in_use(port):
    """用真实绑定探测端口占用，而不是尝试连接——
    连接探测会把 TIME_WAIT 状态的残留连接误判为占用，
    导致"停旧换新"更新重启时被拒绝启动。"""
    import socket

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", port))
        return False
    except OSError:
        return True
    finally:
        s.close()


def _setup_logging():
    """部署用：日志写文件，方便事后排查（控制台只是实时观察）。"""
    import logging
    from logging.handlers import RotatingFileHandler

    try:
        log_dir = os.path.join(BASE_DIR, "logs")
        os.makedirs(log_dir, exist_ok=True)
    except Exception as e:  # 日志目录不可写不影响主服务
        print("[warn] 日志目录不可写:", e)
        return None
    handler = RotatingFileHandler(
        os.path.join(log_dir, "app.log"),
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    # werkzeug 的访问日志靠 propagate 冒泡到 root，不要再单独加 handler，否则日志重复两遍
    logging.getLogger("werkzeug").setLevel(logging.INFO)
    return os.path.join(log_dir, "app.log")


if __name__ == "__main__":
    import argparse
    import logging
    import threading
    import time
    import webbrowser

    ap = argparse.ArgumentParser(description="食堂周菜谱系统")
    ap.add_argument("--port", type=int, default=PORT, help=f"监听端口，默认 {PORT}（HTTPS 常用 8443 或 443）")
    ap.add_argument("--open", action="store_true", help="启动后自动打开浏览器（本机使用）")
    ap.add_argument("--auto-port", action="store_true", help="端口被占用时自动换下一个端口")
    ap.add_argument("--cert", help="HTTPS 证书（PEM 全链证书），与 --key 一起用")
    ap.add_argument("--key", help="HTTPS 私钥（PEM）")
    args = ap.parse_args()

    use_https = bool(args.cert and args.key)
    if use_https:
        for p in (args.cert, args.key):
            if not os.path.exists(p):
                print(f"找不到证书文件: {p}")
                time.sleep(8)
                sys.exit(1)
        scheme = "https"
        # HTTPS 下给会话 cookie 加 Secure，避免明文回传
        app.config["SESSION_COOKIE_SECURE"] = True
    else:
        scheme = "http"

    log_path = _setup_logging()
    port = args.port

    if _port_in_use(port):
        if args.auto_port:
            port += 1
            while _port_in_use(port) and port < args.port + 20:
                port += 1
        else:
            line = "!" * 60
            print(line)
            print(f"   端口 {args.port} 已被占用，程序可能已经在运行了。")
            print(f"   如确认要换端口启动：  食堂周菜谱.exe --port {args.port + 1}")
            print("   如要关闭已在运行的实例：在任务管理器中结束「食堂周菜谱」")
            print(line)
            if log_path:
                logging.error("端口 %s 已被占用，启动中止", args.port)
            time.sleep(8)
            sys.exit(1)

    url = f"{scheme}://127.0.0.1:{port}"
    line = "=" * 60
    print(line)
    print(f"   食堂周菜谱系统  已启动（{'HTTPS' if use_https else 'HTTP'} 模式）")
    print(line)
    print(f"   成员查看:   {scheme}://{_local_ip()}:{port}")
    print(f"   大厨后台:   {scheme}://{_local_ip()}:{port}/admin   （首次密码 123456）")
    print(f"   本机访问:   {url}")
    print(f"   数据目录:   {BASE_DIR}")
    if log_path:
        print(f"   运行日志:   {log_path}")
    print("-" * 60)
    print("   本窗口保持运行即服务在线；关闭窗口/按 Ctrl+C 停止服务")
    print(line)
    if log_path:
        logging.info("服务启动 协议=%s 端口=%s 目录=%s", scheme, port, BASE_DIR)

    if args.open:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()

    try:
        app.run(
            host="0.0.0.0",
            port=port,
            debug=False,
            use_reloader=False,
            threaded=True,
            ssl_context=(args.cert, args.key) if use_https else None,
        )
    except KeyboardInterrupt:
        print("\n服务已停止")
    except Exception as e:
        print("\n启动失败:", e)
        if log_path:
            logging.exception("启动失败")
        time.sleep(8)
