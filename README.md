# 决赛计分台

面向线下理论知识竞赛的 8 学院累加计分网页，使用 **Streamlit** 构建。

- 8 个学院（资源与环境、公共管理、动物科学技术学院/动物医学院、文法、园艺林学、生命科学、经济管理、化学）
- 可先设置每个学院的初始分
- 每次输入一个数字即可累加，支持负数扣分
- 自动计算总分、实时排名，并记录每一笔加减分
- 支持撤销单个学院的上一笔、导出 CSV / JSON 备份
- 计分数据保存在应用服务器的 `data/scores.json`

## 计分规则

```text
当前总分 = 初始分 + 该学院所有累加数字之和
```

修改初始分不会清除已经录入的加减分记录。

## 本地运行

在 Windows 的 `D:\自动累加` 目录打开终端：

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

浏览器会自动打开 <http://localhost:8501>。

## 公网部署（GitHub + Streamlit Community Cloud）

1. 代码已推送到 GitHub 仓库：<https://github.com/zyd0920/college-scoreboard>
2. 打开下面的 Streamlit Cloud 部署页（已预填仓库和入口文件）：

   <https://share.streamlit.io/deploy?repository=zyd0920/college-scoreboard&branch=main&mainModule=app.py>

3. 使用 GitHub 账号登录并授权 Streamlit
4. 确认：
   - Repository：`zyd0920/college-scoreboard`
   - Branch：`main`
   - Main file path：`app.py`
   - App URL：可自定义，例如 `college-scoreboard-2026`
5. 点击 **Deploy**，等待构建完成即可获得公网地址（通常是 `https://你的应用名.streamlit.app`）。

之后每次修改 GitHub 仓库，Streamlit Cloud 会自动重新部署。

## 可选：访问密码

Streamlit 应用默认是公开的，任何拿到链接的人都能修改分数。建议在 Streamlit Cloud 中设置访问密码：

1. 打开 Streamlit Cloud 的 **App settings → Secrets**
2. 填入：

```toml
APP_PASSWORD = "你的访问密码"
```

3. 保存后重新加载应用，进入计分台前会要求输入密码。

本地调试时也可以创建 `.streamlit/secrets.toml`，内容同上；该文件已被 `.gitignore` 忽略，不会提交到 GitHub。

## 数据说明

- 应用运行期间，分数自动保存到服务器上的 `data/scores.json`。
- Streamlit Community Cloud 的免费应用在重启、重新部署或长期无访问后可能重建容器，本地文件不保证跨重启保留。
- 比赛前建议在侧边栏下载一次 JSON 备份；比赛结束后下载 CSV 成绩表留档。
- 免费公网应用建议由一名计分员统一操作，避免多人同时修改造成覆盖。

## 文件结构

```text
自动累加/
├── app.py                  # Streamlit 主程序
├── requirements.txt        # Python 依赖
├── README.md
├── .streamlit/
│   └── config.toml         # 主题配置
└── data/
    └── scores.json         # 运行时自动生成，已忽略提交
```
