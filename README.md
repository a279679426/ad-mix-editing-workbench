# 信息流广告审核与混剪

**简体中文** · [English](README.en.md) · [项目详情](https://a279679426.github.io/ad-mix-editing-workbench.html)

## 广告混剪前，怎样核对商品卖点和素材是否匹配？

将商品资料与视频片段放进同一批次，先复核卖点依据，再安排混剪，最后逐条检查成片。

```mermaid
flowchart LR
  A["素材与规格"] --> B["卖点审核"] --> C["混剪"] --> D["成片复审"] --> E["交付"]
```

## 快速开始

使用 Python 3 和独立环境。先检查本机依赖，准备好自有素材与商品规格。

```sh
python3 -m pip install -r requirements-runtime.txt
python3 skill/scripts/pipeline.py doctor
```

在支持 Skill 的客户端打开项目，要求「先检查这批素材与商品资料，列出依据不足的卖点，再给一版 30 秒竖屏分镜」。

## 使用说明

已运行环境检查，当前环境缺少转写模型。

待复审与已通过的文件分开放置。剪映草稿还需在目标编辑器中确认能否打开。第三方组件的授权范围见工作流说明。 完整工作流还需要工作说明中列出的两个外部 Skill，当前仓库未包含其 `vendor/` 目录。

## 相关文件

[skill/SKILL.md](skill/SKILL.md) · [skill/scripts/pipeline.py](skill/scripts/pipeline.py) · [skill/scripts/export_draft.py](skill/scripts/export_draft.py) · [先看这里.md](%E5%85%88%E7%9C%8B%E8%BF%99%E9%87%8C.md)
