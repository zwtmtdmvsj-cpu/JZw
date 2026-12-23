# 每日 AI 协同日志说明

## 为什么记
赛道评分里「过程可复现性与演进链路」占 25%、「方法创新性与意图控制」占 20%。
截图只能证明"用过 AI"，**带 git 时间戳的文本日志能证明"如何驾驭 AI"**。
日志与代码同一次 commit 提交，git diff 就是天然的可信度证明。

## 规则
1. 一天一个文件：`docs/ai-log/YYYY-MM-DD.md`，从 `_TEMPLATE.md` 复制
2. 只记录**真实**发生的事：真实 prompt、真实的报错、真实的修复
3. **踩坑与修复比成功更重要**——评委看的是意图控制能力，不是一路顺风
4. 每天至少 commit + push 一次，提交信息 `docs(ai-log): YYYY-MM-DD`
5. 日志里不出现密钥、内网地址、未发表数据

## 自动化
- 脚本：`python scripts/daily.py` —— 自动创建当天日志、提交、推送（`--no-push` 只本地提交）
- Windows 定时任务（可选，每天 21:30）：
  ```powershell
  schtasks /Create /SC DAILY /TN "JZw-DailyLog" /TR "python D:\JZw\scripts\daily.py" /ST 21:30
  ```
- WorkBuddy 定时任务：每天 21:30 自动检查日志并提交推送（已配置则无需重复建）
