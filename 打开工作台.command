#!/bin/zsh
cd "${0:A:h}"
export PATH="/Users/root1/homebrew2/bin:/Users/root1/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
echo "信息流审核混剪工作台"
python3 skill/scripts/pipeline.py doctor
echo ""
echo "把视频放入：任务/我的第一批/素材/"
echo "在 Codex 中说：使用信息流审核混剪流程，处理我的第一批素材。"
open "先看这里.md"
open "任务/我的第一批"
echo "按回车关闭此窗口。"
read
