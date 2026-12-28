# 文件与命令

脚本只用Python标准库；外部依赖ffmpeg、ffprobe，中文ASR使用本机whisper-cli和`本机配置.json`里的模型路径。

```sh
python3 /绝对路径/skill/scripts/pipeline.py new 商品名
python3 /绝对路径/skill/scripts/pipeline.py prepare /绝对路径/任务/商品名
python3 /绝对路径/skill/scripts/pipeline.py validate /绝对路径/任务/商品名
python3 /绝对路径/skill/scripts/pipeline.py render /绝对路径/任务/商品名
python3 /绝对路径/skill/scripts/pipeline.py release /绝对路径/任务/商品名 /绝对路径/任务/商品名/待复审/批次
```

## 预审

prepare每次创建新的证据目录，内含`预审模板.json`。复制当前模板到`审核/预审.json`后，依据实际检查填入结论。不要改动sha256/context_sha256字段。主要字段：

```json
{
  "status": "reviewed",
  "reviewer": "Codex，检查范围及日期写在报告",
  "context_sha256": "来自模板",
  "policy_sources": [{"url":"官方规则URL", "title":"规则标题", "checked_at":"实际查阅日期"}],
  "context_checks": {"product_facts":"checked", "title_tags_comment":"checked", "landing_page":"not_applicable"},
  "assets": {
    "素材ID": {
      "sha256":"来自素材清单", "decision":"pass",
      "checks":{"speech":"checked", "visuals":"checked", "captions":"checked", "product_claims":"checked", "platform_rules":"checked", "creative_quality":"checked"},
      "findings":[], "notes":"具体检查范围、无关项目原因和语境说明"
    }
  }
}
```

checks值：`pending` / `checked` / `not_applicable`。decision值：`pending` / `pass` / `revise` / `reject`。脚本只接收pass且所有维度已检查的素材。

## 剪辑方案

```json
{
  "context_sha256": "来自当前素材清单",
  "variants": [{
    "id":"ad-01",
    "rationale":"测试问题式开头，接产品展示与证据，再收束到CTA",
    "clips":[
      {"asset":"素材ID", "start":0.0, "duration":5.0, "role":"hook"},
      {"asset":"另一素材ID", "start":2.0, "duration":10.0, "role":"benefit"}
    ]
  }]
}
```

clip时间单位为秒，role可用hook/benefit/proof/cta等易读名称。画面与音频原速，同一段音视频一起裁切。每条总时长须符合任务范围；完整组合不可重复。脚本不提供“自动随机方案”来替代真实的语义匹配。

## 剪映草稿

`python3 skill/scripts/export_draft.py 任务路径 批次路径` 使用本地依赖创建各片段独立可编辑的剪映稿，素材路径指向工作台保留的规范化片段。先输出到任务目录`剪映草稿/`，不直接修改剪映已有项目。`--register` 明确注册新稿到本机剪映首页，操作前关闭剪映或确认处于首页，记录创建路径。草稿依赖片段文件，不能删除/移动批次的parts目录。剪映导出后须重新走成片复审。

## 成片复审

渲染目录内自动创建`复审.json`模板。与预审字段相同，但素材键为`videos`，ID使用ad-01等。根据实际成片证据写结论，保留文件摘要。release校验素材/商品资料/方案/预审/成片摘要，拒绝过期审核。

## 状态

- `审核/素材清单.json`：真实原素材摘要、时长、证据目录。
- `审核/预审.json`：AI预审决定，尚未完成的项不强行通过。
- `待复审/批次/render.json`：实际成片、证据、方案和预审摘要。
- `成片/批次/`：完整通过预审及复审后才生成的交付包。

“文件存在”只意味着该步骤产生了文件，不等于通过审核。以JSON中的状态与摘要匹配结果为准。
