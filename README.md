# 马拉松赛事日历（学习项目）

## 文件说明
- index.html  前端页面：双击即可用浏览器打开（内置示例数据，可直接看效果）
- collect.py  采集器骨架：抓取真实数据并生成 data.json（需要自己按网站实际情况填写）
- data.json   采集结果（运行 collect.py 后生成）

## 怎么看网页
直接双击 index.html 即可。页面上有：
- 今天日期（自动）
- 赛事卡片：名称、地点、开赛时间（含倒计时）、报名时间、报名费、宣传图（没有图时自动生成渐变图）、距离宁波大学的直线距离
- 筛选：关键词、报名状态、距离范围；排序：开赛时间 / 距离 / 报名截止
- 实时定位按钮（本地文件可能不支持定位，部署到 https 网站后可用）

## 怎么换成真实数据
1. 安装 Python 3（python.org 下载，安装时勾选 Add Python to PATH）
2. 命令行执行：pip install requests beautifulsoup4
3. 在浏览器打开目标网站，按 F12 -> Network -> Fetch/XHR，找返回赛事列表的 JSON 接口
4. 把接口地址和字段填进 collect.py 里对应的 fetch_xxx() 函数
5. 运行：python collect.py，会生成 data.json
6. 在本文件夹里开一个本地服务器（不要直接双击，因为浏览器禁止 file:// 读取 data.json）：
   python -m http.server 8000
   然后浏览器访问 http://localhost:8000
7. 想发布到网上：把整个文件夹推到 GitHub 仓库，开启 GitHub Pages

## 合规提醒
- 只抓公开赛事信息，不抓个人信息
- 不绕过登录、验证码、签名
- 先看目标网站的 robots.txt 和用户协议
- 低频访问，标注来源，报名信息以官方为准