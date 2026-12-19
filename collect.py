# -*- coding: utf-8 -*-
"""
collect.py - 马拉松赛事采集器（仅使用 Python 标准库，无需 pip 安装任何依赖）

数据源：
  1. 中国马拉松（田协官方）搜索接口：赛事名称/日期/省市区/项目/等级
  2. 最酷赛事大全（服务端渲染 HTML）：海报/报名截止/场地/链接，并抓详情页补充报名费与报名开始时间
  3. manual_races.json：人工补充清单（社团共建）

输出：
  data.json 和 data.js（window.RACE_DATA = [...]），index.html 直接读取 data.js
"""
import json
import re
import time
import html as html_lib
import urllib.request
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT_JSON = HERE / "data.json"
OUT_JS = HERE / "data.js"
MANUAL = HERE / "manual_races.json"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36 Edg/159.0.0.0"
HEADERS = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
TODAY = date.today().isoformat()

RUNCHINA_URL = "https://api-changzheng.chinaath.com/changzheng-content-center-api/api/homePage/official/searchCompetitionMls"
ZUICOOL_BASE = "https://zuicool.com/events"
SKIP_ZUICOOL = re.compile(r"越野|登高|垂直|骑跑|骑行|徒步|定向|线上|训练营")


def http_get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="ignore")


def http_post_json(url, payload, headers=None, timeout=30):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    h = {"Content-Type": "application/json", "Accept": "application/json, text/plain, */*", "User-Agent": UA}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def norm_date(s):
    if not s:
        return None
    m = re.search(r"(20\d{2})\D+(\d{1,2})\D+(\d{1,2})", str(s))
    if not m:
        return None
    return "%04d-%02d-%02d" % (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def normalize(item, source):
    return {
        "name": (item.get("name") or "").strip(),
        "province": item.get("province") or "",
        "city": item.get("city") or "",
        "venue": item.get("venue") or "",
        "race_date": norm_date(item.get("race_date")),
        "reg_open": norm_date(item.get("reg_open")),
        "reg_close": norm_date(item.get("reg_close")),
        "fee": item.get("fee"),
        "distances": list(item.get("distances") or []),
        "ballot": bool(item.get("ballot")),
        "poster": item.get("poster") or "",
        "grade": item.get("grade") or "",
        "summary": item.get("summary") or "",
        "official_url": item.get("official_url") or "",
        "source": source,
        "updated_at": TODAY,
        "detail_checked": item.get("detail_checked") or "",
        "demo": False,
    }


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


def clean_text(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html_lib.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


# =====================================================================
# 数据源 1：中国马拉松（田协官方）
# =====================================================================
def fetch_runchina():
    """中国马拉松（田协官方）赛事列表接口，公开数据，无需登录。"""
    out = []
    page = 1
    page_size = 100
    while True:
        payload = {
            "provinceId": "", "cityId": "", "districtId": "",
            "raceName": "", "raceGrade": "", "raceStartTime": "",
            "pageNo": page, "pageSize": page_size,
        }
        data = http_post_json(RUNCHINA_URL, payload, headers={"Origin": "https://www.runchina.org.cn", "Referer": "https://www.runchina.org.cn/"})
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
            if race_time < TODAY:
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


# =====================================================================
# 数据源 2：最酷赛事大全（服务端渲染 HTML）
# =====================================================================
def fetch_zuicool():
    out = []
    seen_ids = set()
    for page in range(1, 16):
        url = "%s?type=run&per-page=100&page=%d" % (ZUICOOL_BASE, page)
        page_html = http_get(url, timeout=35)
        blocks = re.split(r'<div class="event"', page_html)[1:]
        if not blocks:
            break
        future_in_page = 0
        for b in blocks:
            lm = re.search(r'href="(https://zuicool\.com/event/(\d+))"', b)
            if not lm:
                continue
            link, eid = lm.group(1), lm.group(2)
            if eid in seen_ids:
                continue
            nm = re.search(r'class="event-a"[^>]*>\s*(.*?)\s*</a>', b, re.S)
            if not nm:
                continue
            name = clean_text(nm.group(1))
            im = re.search(r'<div class="info">\s*<p>\s*(.*?)\s*</p>', b, re.S)
            if not im:
                continue
            info = clean_text(im.group(1))
            dm = re.search(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", info)
            if not dm:
                continue
            y, mo, da = int(dm.group(1)), int(dm.group(2)), int(dm.group(3))
            race_date = "%04d-%02d-%02d" % (y, mo, da)
            if race_date < TODAY or SKIP_ZUICOOL.search(name):
                continue
            future_in_page += 1
            seen_ids.add(eid)
            pm = re.search(r'<img src="([^"]+)" class="logo">', b)
            poster = pm.group(1).split("?")[0] if pm else ""
            sm = re.search(r'<p style="font-size: 12px; color: #ec4940;[^"]*">\s*(.*?)\s*</p>', b, re.S)
            summary = clean_text(sm.group(1)) if sm else ""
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
            dl = re.search(r"报名截止[：:]\s*(\d{1,2})-(\d{1,2})", html_lib.unescape(re.sub(r"<[^>]+>", " ", b)))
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
                "summary": summary, "distances": infer_distances(name), "official_url": link,
            }, "最酷"))
        if future_in_page == 0:
            break
        time.sleep(1.5)
    return out


def plain_text(raw):
    t = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", " ", raw)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html_lib.unescape(t)
    return re.sub(r"\s+", " ", t).strip()


def parse_detail(raw, race_date, expected_close=None):
    """从最酷详情页文字中提取 报名费、报名开始/截止时间、是否抽签。"""
    text = plain_text(raw)
    out = {"fee": None, "reg_open": None, "reg_close_detail": None, "ballot": False}
    m = re.search(r"报名费(?:用)?[^0-9]{0,12}(\d+(?:\.\d+)?)\s*元", text)
    if m:
        v = float(m.group(1))
        if 0 < v <= 5000:
            out["fee"] = int(v) if v.is_integer() else v
    pat = re.compile(r"(?:(\d{4})年)?(\d{1,2})月(\d{1,2})日(?:\s*\d{1,2}[:：]\d{2})?\s*[-—~～至到]+\s*(?:(\d{4})年)?(\d{1,2})月(\d{1,2})日")
    ry = int(race_date[:4])
    cands = []
    for mm in pat.finditer(text):
        ctx = text[max(0, mm.start() - 40): mm.end() + 40]
        if "报名" not in ctx and "缴费" not in ctx:
            continue
        sy = int(mm.group(1)) if mm.group(1) else ry
        sm, sd = int(mm.group(2)), int(mm.group(3))
        ey = int(mm.group(4)) if mm.group(4) else sy
        em, ed = int(mm.group(5)), int(mm.group(6))
        if not (ry - 2 <= sy <= ry):
            sy = ry
        s = "%04d-%02d-%02d" % (sy, sm, sd)
        if s > race_date:
            s = "%04d-%02d-%02d" % (sy - 1, sm, sd)
        e = "%04d-%02d-%02d" % (ey, em, ed)
        if e > race_date:
            e = "%04d-%02d-%02d" % (ey - 1, em, ed)
        try:
            sd_obj = date(int(s[:4]), int(s[5:7]), int(s[8:10]))
            ed_obj = date(int(e[:4]), int(e[5:7]), int(e[8:10]))
        except Exception:
            continue
        if s <= e and s >= "%04d-01-01" % (ry - 2) and (ed_obj - sd_obj).days <= 180:
            cands.append((s, e))
    chosen = None
    if expected_close:
        for s, e in cands:
            if e == expected_close:
                chosen = (s, e)
                break
    if chosen is None and cands:
        chosen = cands[0]
    if chosen:
        out["reg_open"], out["reg_close_detail"] = chosen
    if re.search(r"(?:采取|采用|进行|通过|组织|公开)抽签|抽签(?:方式|办法|结果|确定)|需抽签|抽签决定", text) and "无需抽签" not in text:
        out["ballot"] = True
    return out

def enrich_zuicool(rows, old_by_url):
    """抓取最酷详情页补报名费/报名开始时间；7 天内抓过的直接复用缓存。"""
    need = []
    for r in rows:
        if "zuicool.com/event/" not in (r.get("official_url") or ""):
            continue
        old = old_by_url.get(r["official_url"])
        fresh = False
        if old and old.get("detail_checked"):
            try:
                d0 = datetime.strptime(old["detail_checked"], "%Y-%m-%d").date()
                fresh = (date.today() - d0).days < 7
            except Exception:
                fresh = False
        if fresh:
            r["fee"] = old.get("fee")
            r["reg_open"] = r.get("reg_open") or old.get("reg_open")
            r["detail_checked"] = old.get("detail_checked")
            if old.get("ballot") and not r.get("grade"):
                r["ballot"] = True
            continue
        need.append(r)
    print("[info] 需抓取详情页的赛事: %d 场（其余复用 7 天内缓存）" % len(need))
    for r in need:
        try:
            raw = http_get(r["official_url"], timeout=25)
            d = parse_detail(raw, r["race_date"], r.get("reg_close"))
            if d["fee"] is not None:
                r["fee"] = d["fee"]
            if d["reg_open"]:
                r["reg_open"] = d["reg_open"]
            if d["reg_close_detail"] and not r.get("reg_close"):
                r["reg_close"] = d["reg_close_detail"]
            if d["ballot"]:
                r["ballot"] = True
            r["detail_checked"] = TODAY
        except Exception as e:
            print("[warn] 详情页失败 %s: %s" % (r.get("official_url"), e))
        time.sleep(0.8)
    return rows


# =====================================================================
# 合并、人工补充、去重、输出
# =====================================================================
def merge_sources(rows):
    """把最酷的赛事与田协官方的同名赛事合并成一条：官方提供名称/等级/项目，最酷提供海报/截止时间/链接/费用。"""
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
            z["ballot"] = bool(z.get("ballot")) or bool(o.get("ballot"))
            z["source"] = "最酷 + 中国马拉松（田协官方）"
    rest_official = [o for i, o in enumerate(official) if i not in used]
    return zui + rest_official + others


def apply_manual(rows):
    """把 manual_races.json 里人工补充/修正的赛事合并进来。"""
    if not MANUAL.exists():
        return rows
    try:
        manual = json.loads(MANUAL.read_text(encoding="utf-8"))
    except Exception as e:
        print("[warn] manual_races.json 解析失败: %s" % e)
        return rows
    for m in manual or []:
        mm = normalize(m, "社团补充")
        if not mm["name"] or not mm["race_date"]:
            continue
        mcn = chinese_only(mm["name"])
        target = None
        for r in rows:
            if r.get("race_date") != mm["race_date"]:
                continue
            rcn = chinese_only(r["name"])
            if rcn == mcn or (mcn and rcn and (mcn in rcn or rcn in mcn)):
                target = r
                break
        if target:
            for k in ("province", "city", "venue", "reg_open", "reg_close", "fee", "poster", "grade", "summary", "official_url"):
                if mm.get(k):
                    target[k] = mm[k]
            if mm.get("distances"):
                target["distances"] = mm["distances"]
            if mm.get("ballot"):
                target["ballot"] = True
            if "社团补充" not in target.get("source", ""):
                target["source"] = (target.get("source", "") + " · 社团补充").strip(" ·")
        else:
            rows.append(mm)
    return rows


def row_score(r):
    s = 0
    for k in ("poster", "reg_close", "fee", "reg_open", "grade", "summary", "official_url"):
        if r.get(k):
            s += 1
    if r.get("city"):
        s += 1
    if r.get("venue") and r.get("venue") != "具体地点以官方为准":
        s += 1
    return s


def dedupe(rows):
    """同一天、名称互相包含（>=5 个汉字）视为同一场比赛：保留信息更全的一条，并把另一条里缺的字段并进来。"""
    rows = sorted(rows, key=row_score, reverse=True)
    kept = []
    for r in rows:
        if not r.get("name"):
            continue
        cn = chinese_only(r["name"])
        target = None
        for k in kept:
            if k.get("race_date") != r.get("race_date"):
                continue
            kcn = chinese_only(k["name"])
            short, long_ = (kcn, cn) if len(kcn) <= len(cn) else (cn, kcn)
            if short and len(short) >= 5 and short in long_:
                target = k
                break
        if target is None:
            kept.append(r)
            continue
        base, other = target, r
        for key in ("province", "city", "reg_open", "reg_close", "fee", "poster", "grade", "summary", "official_url"):
            if not base.get(key) and other.get(key):
                base[key] = other[key]
        if not base.get("distances") and other.get("distances"):
            base["distances"] = other["distances"]
        if other.get("ballot"):
            base["ballot"] = True
        base_official = "中国马拉松（田协官方）" in (base.get("source") or "")
        other_official = "中国马拉松（田协官方）" in (other.get("source") or "")
        if other_official and not base_official:
            base["name"] = other.get("name") or base["name"]
            if other.get("grade"):
                base["grade"] = other["grade"]
            base["source"] = (base.get("source") or "") + " + 中国马拉松（田协官方）"
    return kept

def main():
    old_by_url = {}
    if OUT_JSON.exists():
        try:
            for r in json.loads(OUT_JSON.read_text(encoding="utf-8")):
                if r.get("official_url"):
                    old_by_url[r["official_url"]] = r
        except Exception:
            pass
    all_rows = []
    for name, fn in [("中国马拉松", fetch_runchina), ("最酷", fetch_zuicool)]:
        try:
            rows = fn() or []
            print("[ok] %s: %d 条" % (name, len(rows)))
            all_rows.extend(rows)
        except Exception as e:
            print("[skip] %s: %s" % (name, e))
    all_rows = enrich_zuicool(all_rows, old_by_url)
    rows = merge_sources(all_rows)
    rows = apply_manual(rows)
    rows = dedupe(rows)
    rows.sort(key=lambda r: (r.get("race_date") or "9999", r.get("name") or ""))
    text = json.dumps(rows, ensure_ascii=False, indent=2)
    OUT_JSON.write_text(text, encoding="utf-8")
    OUT_JS.write_text("window.RACE_DATA = " + text + ";\n", encoding="utf-8")
    print("写入 %s 和 data.js，共 %d 条" % (OUT_JSON, len(rows)))


if __name__ == "__main__":
    main()