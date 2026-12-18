# -*- coding: utf-8 -*-
"""
collect.py - 马拉松赛事采集器骨架（学习用）

作用：从各赛事网站/接口抓取赛事信息 -> 统一字段 -> 去重 -> 生成 data.json
前端 index.html 通过 http 访问时，会自动读取同目录的 data.json。

运行前：
    pip install requests beautifulsoup4
    （如果某些页面是 JS 渲染的，再装：pip install playwright && playwright install chromium）

重要：
    1. 下面每个 fetch_xxx() 目前都是空壳，需要你按 F12 看到的真实接口/页面结构来填。
    2. 只抓公开的赛事信息（名称、日期、地点、报名时间、费用、宣传图链接），不抓个人信息。
    3. 不绕过登录、验证码、签名；先看目标网站的 robots.txt 和用户协议。
    4. 低频访问（每个请求间隔 1~2 秒），只取自己需要的页数。
"""
import json
import re
import time
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MarathonCalendar/0.1 (personal learning project)"
}
HERE = Path(__file__).resolve().parent
OUT = HERE / "data.json"

# 你列出的参考站点（仅作记录；具体请求地址要以 F12 看到的为准）
SOURCES = {
    "runchina": "https://www.runchina.org.cn",
    "chinamarathon": "https://chinamarathon.com",
    "zuicool": "https://reg.zuicool.com",
    "pbrun": "https://www.pbrun.run",
    "zjim": "https://wap.zjim.org",
    "athletics": "https://athletics.org.cn",
}


def get(url, **kw):
    """带低频等待的 GET。"""
    r = requests.get(url, headers=HEADERS, timeout=20, **kw)
    r.raise_for_status()
    time.sleep(1.5)
    return r


def get_json(url, **kw):
    return get(url, **kw).json()


def norm_date(s):
    """把 2027年3月14日 / 2027.03.14 / 2027/3/14 / 2027-03-14 统一成 2027-03-14。"""
    if not s:
        return None
    m = re.search(r"(20\d{2})\D+(\d{1,2})\D+(\d{1,2})", str(s))
    if not m:
        return None
    return "%04d-%02d-%02d" % (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def normalize(item, source):
    """把各站点五花八门的字段名，统一成前端要的字段。"""
    return {
        "name": (item.get("name") or "").strip(),
        "province": item.get("province") or "",
        "city": item.get("city") or "",
        "venue": item.get("venue") or "",
        "race_date": norm_date(item.get("race_date")),
        "reg_open": norm_date(item.get("reg_open")),
        "reg_close": norm_date(item.get("reg_close")),
        "fee": item.get("fee"),
        "distances": item.get("distances") or [],
        "ballot": bool(item.get("ballot")),
        "poster": item.get("poster") or "",
        "official_url": item.get("official_url") or "",
        "grade": item.get("grade") or "",
        "source": source,
        "updated_at": date.today().isoformat(),
        "demo": False,
    }


# =====================================================================
# 各站点适配器（骨架）：填法见 README.md 和聊天里的 F12 步骤
# =====================================================================

def fetch_runchina():
    """中国马拉松（田协官方）赛事列表接口。公开数据，无需登录。"""
    url = "https://api-changzheng.chinaath.com/changzheng-content-center-api/api/homePage/official/searchCompetitionMls"
    headers = {
        "Content-Type": "application/json",
        "Origin": "https://www.runchina.org.cn",
        "Referer": "https://www.runchina.org.cn/",
    }
    today = date.today().isoformat()
    out = []
    page = 1
    page_size = 100
    while True:
        payload = {
            "provinceId": "", "cityId": "", "districtId": "",
            "raceName": "", "raceGrade": "", "raceStartTime": "",
            "pageNo": page, "pageSize": page_size,
        }
        data = requests.post(url, json=payload, headers=headers, timeout=30).json()
        if not data.get("success"):
            raise RuntimeError("runchina API error: %s" % data.get("msg"))
        d = data.get("data") or {}
        results = d.get("results") or []
        if not results:
            break
        stop = False
        for x in results:
            race_time = norm_date(x.get("raceTime"))
            if not race_time:
                continue
            if race_time < today:
                stop = True
                continue
            parts = [p for p in (x.get("raceAddress") or "").strip("/").split("/") if p]
            province = parts[0] if len(parts) > 0 else ""
            city = parts[1] if len(parts) > 1 else ""
            district = parts[2] if len(parts) > 2 else ""
            for suffix in ("壮族自治区", "回族自治区", "维吾尔自治区", "特别行政区", "自治区", "省", "市"):
                if province.endswith(suffix):
                    province = province[:-len(suffix)]
                    break
            for suffix in ("自治州", "地区", "市", "盟"):
                if city.endswith(suffix):
                    city = city[:-len(suffix)]
                    break
            try:
                items = json.loads(x.get("raceItem") or "[]")
            except Exception:
                items = [str(x.get("raceItem"))]
            out.append(normalize({
                "name": x.get("raceName"),
                "province": province,
                "city": city,
                "venue": district or "具体地点以官方为准",
                "race_date": race_time,
                "distances": items if isinstance(items, list) else [],
                "grade": x.get("raceGrade") or "",
                "official_url": "https://www.runchina.org.cn",
            }, "中国马拉松（田协官方）"))
        page += 1
        if stop or page > int(d.get("pageCount") or 1):
            break
        time.sleep(1.5)
    return out

def fetch_chinamarathon():
    """中国马拉松赛事大全 https://chinamarathon.com - 可能是列表页，也可能是接口。"""
    # 如果是服务端渲染的 HTML 列表页：
    # soup = BeautifulSoup(get("https://www.chinamarathon.com/xxx").text, "html.parser")
    # out = []
    # for li in soup.select("真实的选择器"):
    #     out.append(normalize({
    #         "name": li.select_one(".title").get_text(strip=True),
    #         "race_date": li.select_one(".date").get_text(strip=True),
    #     }, "中国马拉松赛事大全"))
    # return out
    return []


def infer_distances(name):
    d = []
    if re.search(r"半程|半马", name):
        d.append("半程")
    elif re.search(r"全程|全马|马拉松", name):
        d.append("全程")
    if re.search(r"10\s*公里|10\s*KM|10K|十公里", name):
        d.append("10公里")
    if not d:
        d.append("路跑")
    return d


def fetch_zuicool():
    """最酷赛事大全（服务端渲染 HTML，无 XHR 接口，直接解析页面）。"""
    base = "https://zuicool.com/events"
    today = date.today().isoformat()
    out = []
    seen_ids = set()
    for page in range(1, 16):
        r = requests.get(base, params={"type": "run", "per-page": 100, "page": page}, headers=HEADERS, timeout=30)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        events = soup.select("div.event")
        if not events:
            break
        future_in_page = 0
        for ev in events:
            a = ev.select_one("a.event-a")
            if not a:
                continue
            link = a.get("href", "")
            m = re.search(r"/event/(\d+)", link)
            if not m or m.group(1) in seen_ids:
                continue
            info_el = ev.select_one("div.info p")
            if not info_el:
                continue
            info = " ".join(info_el.get_text(" ", strip=True).split())
            dm = re.search(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", info)
            if not dm:
                continue
            y, mo, da = int(dm.group(1)), int(dm.group(2)), int(dm.group(3))
            race_date = "%04d-%02d-%02d" % (y, mo, da)
            name = " ".join(a.get_text(" ", strip=True).split())
            if race_date < today:
                continue
            if re.search(r"越野|登高|垂直|骑跑|骑行|徒步|定向|线上|训练营", name):
                continue
            future_in_page += 1
            seen_ids.add(m.group(1))
            img = ev.select_one("img.logo")
            poster = img.get("src", "").split("?")[0] if img else ""
            rest = info[dm.end():].strip().lstrip("·").strip()
            tokens = rest.split()
            province = city = venue = ""
            if tokens:
                if "不限地点" in tokens[0]:
                    city, venue = "线上", "不限地点"
                elif tokens[0] in ("北京", "上海", "天津", "重庆"):
                    province = city = tokens[0]
                    venue = " ".join(tokens[1:])
                else:
                    province = tokens[0]
                    if len(tokens) >= 2:
                        city = re.sub(r"(自治州|地区|市|盟)$", "", tokens[1])
                        venue = " ".join(tokens[2:]) if len(tokens) >= 3 else tokens[1]
            reg_close = None
            dl = re.search(r"报名截止[：:]\s*(\d{1,2})-(\d{1,2})", ev.get_text(" ", strip=True))
            if dl:
                cy = y
                cand = "%04d-%02d-%02d" % (cy, int(dl.group(1)), int(dl.group(2)))
                if cand > race_date:
                    cy -= 1
                reg_close = "%04d-%02d-%02d" % (cy, int(dl.group(1)), int(dl.group(2)))
            out.append(normalize({
                "name": name, "province": province, "city": city,
                "venue": venue or "具体地点以官方为准",
                "race_date": race_date, "reg_close": reg_close, "poster": poster,
                "distances": infer_distances(name), "official_url": link,
            }, "最酷"))
        if future_in_page == 0:
            break
        time.sleep(1.5)
    return out

def fetch_pbrun():
    """PB 马拉松赛事追踪 https://www.pbrun.run - 现代前端页面，多半有 JSON 接口。"""
    return []


def fetch_zjim():
    """浙江省马拉松及路跑协会 https://wap.zjim.org - 浙江本省赛事为主，离宁波大学近。"""
    return []


def fetch_athletics():
    """中国田径协会 https://athletics.org.cn - 赛事公告/日历，可能需要从公告正文里解析。"""
    return []


# =====================================================================
# 可选：JS 渲染页面的抓法（需要 pip install playwright 且 playwright install chromium）
# =====================================================================

def fetch_rendered_html(url, wait_ms=3000):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=HEADERS["User-Agent"])
        page.goto(url, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(wait_ms)
        html = page.content()
        browser.close()
    time.sleep(1.5)
    return html


# =====================================================================
# 合并、去重、输出
# =====================================================================

ADAPTERS = [
    ("中国马拉松", fetch_runchina),
    ("中国马拉松赛事大全", fetch_chinamarathon),
    ("最酷", fetch_zuicool),
    ("PB 马拉松", fetch_pbrun),
    ("浙江省马拉松及路跑协会", fetch_zjim),
    ("中国田径协会", fetch_athletics),
]


def chinese_only(s):
    return re.sub(r"[^\u4e00-\u9fa5]", "", s or "")


def lcs_len(a, b):
    if not a or not b:
        return 0
    dp = [0] * (len(b) + 1)
    best = 0
    for ch in a:
        prev = 0
        for j in range(1, len(b) + 1):
            cur = dp[j]
            if ch == b[j - 1]:
                dp[j] = prev + 1
                if dp[j] > best:
                    best = dp[j]
            else:
                dp[j] = 0
            prev = cur
    return best


def merge_sources(rows):
    """把最酷的赛事与田协官方的同名赛事合并成一条：官方提供名称/等级/项目，最酷提供海报/报名截止/链接。"""
    zui = [r for r in rows if r.get("source") == "最酷"]
    official = [r for r in rows if r.get("source") == "中国马拉松（田协官方）"]
    others = [r for r in rows if r.get("source") not in ("最酷", "中国马拉松（田协官方）")]
    used = set()
    for z in zui:
        zcn = chinese_only(z.get("name"))
        best, best_score = None, 0
        for i, o in enumerate(official):
            if i in used or o.get("race_date") != z.get("race_date"):
                continue
            ocn = chinese_only(o.get("name"))
            if ocn and zcn and (ocn in zcn or zcn in ocn):
                score = 100 + min(len(ocn), len(zcn))
            else:
                l = lcs_len(ocn, zcn)
                score = l if l >= 6 else 0
            if score > best_score:
                best_score, best = score, i
        if best is not None:
            o = official[best]
            used.add(best)
            z["name"] = o.get("name") or z.get("name")
            z["province"] = o.get("province") or z.get("province")
            z["city"] = z.get("city") or o.get("city")
            z["venue"] = z.get("venue") or o.get("venue")
            if o.get("distances"):
                z["distances"] = o["distances"]
            z["grade"] = o.get("grade", "")
            z["ballot"] = bool(o.get("ballot"))
            z["source"] = "最酷 + 中国马拉松（田协官方）"
    rest_official = [o for i, o in enumerate(official) if i not in used]
    return zui + rest_official + others

def dedupe(rows):
    """同名同开赛日只保留一条；优先保留字段更全的。"""
    best = {}
    for r in rows:
        if not r.get("name"):
            continue
        key = (r["name"].strip().lower(), r.get("race_date") or "")
        score = sum(1 for v in r.values() if v)
        if key not in best or score > best[key][0]:
            best[key] = (score, r)
    return [v[1] for v in best.values()]


def main():
    all_rows = []
    for name, fn in ADAPTERS:
        try:
            rows = fn() or []
            print("[ok] %s: %d 条" % (name, len(rows)))
            all_rows.extend(rows)
        except Exception as e:
            print("[skip] %s: %s" % (name, e))
    rows = dedupe(merge_sources(all_rows))
    rows.sort(key=lambda r: (r.get("race_date") or "9999"))
    text = json.dumps(rows, ensure_ascii=False, indent=2)
    OUT.write_text(text, encoding="utf-8")
    (HERE / "data.js").write_text("window.RACE_DATA = " + text + ";\n", encoding="utf-8")
    print("写入 %s 和 data.js，共 %d 条" % (OUT, len(rows)))


if __name__ == "__main__":
    main()