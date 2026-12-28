# Ad Video Review and Editing

[简体中文](README.md) · **English** · [Project details](https://a279679426.github.io/en/ad-mix-editing-workbench.html)

## How do I check product claims against source clips before editing an ad?

Review product claims alongside source footage before assembling an ad batch. Keep each render pending until a reviewer checks the finished cut.

```mermaid
flowchart LR
  A["Clips and specs"] --> B["Claim review"] --> C["Assembly"] --> D["Final review"] --> E["Delivery"]
```

## Quick start

Use an isolated Python 3 environment. Check local dependencies and prepare your footage and product specifications.

```sh
python3 -m pip install -r requirements-runtime.txt
python3 skill/scripts/pipeline.py doctor
```

Open the project in a skill-aware client. Ask it to flag unsupported claims in the supplied materials and propose a 30-second vertical storyboard.

## Usage notes

The environment check reported a missing transcription model.

Keep pending cuts separate from approved exports. Open any Jianying draft in the target editor to check compatibility. See the workflow notes for third-party terms. The full workflow expects two external skills listed in the instructions. Their `vendor/` directory is absent.

## Files and resources

[skill/SKILL.md](skill/SKILL.md) · [skill/scripts/pipeline.py](skill/scripts/pipeline.py) · [skill/scripts/export_draft.py](skill/scripts/export_draft.py) · [先看这里.md](%E5%85%88%E7%9C%8B%E8%BF%99%E9%87%8C.md)
