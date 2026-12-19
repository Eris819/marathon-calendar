# 马拉松赛事日历（从宁波大学出发）

线上地址：https://eris819.github.io/marathon-calendar/

## 功能
- 汇总「最酷」+「中国马拉松（田协官方）」的未来路跑赛事，按开赛日期排序
- 卡片：名称、地点、开赛日期与倒计时、报名截止、报名费（有则显示）、距宁波大学直线距离、项目/等级标签、真实海报
- 筛选：关键词、报名状态、项目（全程/半程/10公里/其他路跑）、距离范围；排序：开赛时间 / 距离 / 报名截止
- 点击卡片打开站内详情弹窗：大图、简介、报名起止、费用、抽签、距离、高德地图链接、官方报名按钮
- 详情可分享：地址栏带 #race=赛事名|日期，别人打开直接弹出这场比赛
- 每天北京时间 08:00 由 GitHub Actions 自动更新数据

## 文件说明
- index.html                前端页面（双击即可看，读取 data.js）
- data.json / data.js        采集结果（data.js 是给 file:// 双击方式用的）
- collect.py                采集脚本（只用 Python 标准库，不需要 pip 安装依赖）
- manual_races.json         人工补充清单（社团共建）
- .github/workflows/update.yml            每天定时采集并提交
- .github/ISSUE_TEMPLATE/race-submission.yml  社团成员上报遗漏赛事的 Issue 表单

## 本地运行
1. 安装 Python 3（python.org，勾选 Add Python to PATH）
2. 在文件夹里执行：python collect.py
   - 抓取田协接口 + 最酷列表（3 页）+ 即将开赛赛事的详情页（7 天内抓过的会复用缓存）
   - 生成 data.json 和 data.js
3. 双击 index.html 查看；或 python -m http.server 8000 后访问 http://localhost:8000

## 人工补充 / 修正赛事（manual_races.json）
在数组里加一条对象即可，字段与 data.json 相同，只需填知道的：
  {
    "name": "2027 宁波马拉松",
    "province": "浙江",
    "city": "宁波",
    "venue": "宁波三江口",
    "race_date": "2027-04-18",
    "reg_open": "2027-01-05",
    "reg_close": "2027-02-20",
    "fee": 150,
    "distances": ["全程", "半程"],
    "poster": "",
    "official_url": "https://..."
  }
- 同名同日期会与自动抓到的赛事合并（人工填的字段优先覆盖）；找不到同名的会作为新赛事追加，来源标为「社团补充」
- 也可以让社团同学在 GitHub Issues 里用「补充 / 修正赛事信息」表单提交，再用这里录入

## 合规提醒
- 只抓公开赛事信息（名称/日期/地点/报名时间/费用/海报），不抓个人信息
- 不绕过登录、验证码、签名；低频访问；详情页有 7 天缓存
- 报名时间、费用与参赛资格请以各赛事官方公告为准