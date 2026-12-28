#!/usr/bin/env python3
"""Create new editable Jianying drafts from reviewed, normalized render segments."""
import argparse
import datetime
import os
from pathlib import Path
import shutil
import sys

SKILL = Path(__file__).resolve().parents[1]
runtime = SKILL.parent / '.venv/bin/python'
if runtime.is_file() and Path(sys.prefix).resolve() != runtime.parent.parent.resolve():
    os.execv(str(runtime), [str(runtime), str(Path(__file__).resolve()), *sys.argv[1:]])
sys.path.insert(0, str(SKILL / 'vendor/pyJianYingDraft'))
import pyJianYingDraft as draft
from pipeline import read, write, digest, validate_plan, probe


def export(job, batch, register=False):
    _, _, plan, cfg = validate_plan(job)
    manifest = read(batch / 'render.json')
    if manifest['plan_sha256'] != digest(job / '剪辑方案.json'):
        raise ValueError('方案已改变，请重新渲染')
    if manifest['pre_review_sha256'] != digest(job / '审核/预审.json'):
        raise ValueError('预审已改变，请重新渲染')
    user = Path.home() / 'Movies/JianyingPro/User Data'
    root = user / 'Projects/com.lveditor.draft' if register else job / '剪映草稿'
    root.mkdir(parents=True, exist_ok=True)
    if register:
        backup = batch / ('剪映注册前备份-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        backup.mkdir()
        for rel in ['Projects/com.lveditor.draft/root_meta_info.json', 'Config/LocalDraftFolder']:
            source = user / rel
            if source.is_file():
                shutil.copy2(source, backup / source.name)
            elif source.is_dir():
                shutil.copytree(source, backup / source.name)
    # Registration is opt-in; ordinary export does not touch existing app metadata.
    manager = draft.DraftFolder(str(root), user_data_path=str(user) if register else None)
    results = []
    for variant in plan['variants']:
        name = f'信息流-{job.name}-{variant["id"]}-{batch.name}'
        if manager.has_draft(name):
            raise FileExistsError('草稿已存在，不覆盖：' + name)
        video = job / manifest['videos'][variant['id']]['path']
        if digest(video) != manifest['videos'][variant['id']]['sha256']:
            raise ValueError('已渲染视频发生变化')
        script = manager.create_draft(name, cfg['width'], cfg['height'], cfg['fps'], allow_replace=False)
        script.append_track(draft.TrackSpec(draft.TrackType.video, name='主视频'))
        cursor = 0
        records = manifest['videos'][variant['id']].get('parts', [])
        if len(records) != len(variant['clips']):
            raise ValueError('缺少规范化片段摘要，请用当前脚本重新渲染')
        for i, clip in enumerate(variant['clips']):
            part = batch / (variant['id'] + '-parts') / f'{i:03d}.mp4'
            if digest(part) != records[i]['sha256']:
                raise ValueError('规范化片段已变更，请重新渲染')
            # Each shot remains independently editable; preserve original-speed audio.
            duration = round(float(clip['duration']) * 1_000_000)
            segment = draft.VideoSegment(str(part.resolve()), draft.Timerange(cursor, duration),
                                         source_timerange=draft.Timerange(0, duration))
            script.add_segment(segment)
            cursor += duration
        script.save()
        # Deterministic structural checks are separate from app compatibility verification.
        info = read(root / name / 'draft_info.json')
        meta = read(root / name / 'draft_meta_info.json')
        if info['id'] != meta['draft_id']:
            raise ValueError('剪映草稿ID不一致')
        if len(info['tracks'][0]['segments']) != len(variant['clips']):
            raise ValueError('剪映草稿片段数不符')
        results.append({'name': name, 'path': str(root / name), 'id': info['id'],
                        'segments': len(variant['clips']), 'app_open_verified': False})
    write(batch / ('剪映注册记录.json' if register else '剪映草稿记录.json'), results)
    for r in results:
        print(r['path'])
    return results


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='创建新剪映草稿，不覆盖已有项目')
    p.add_argument('job', type=Path)
    p.add_argument('batch', type=Path)
    p.add_argument('--register', action='store_true', help='注册到剪映首页，而非仅在任务下输出草稿')
    a = p.parse_args()
    try:
        job, batch = a.job.resolve(), a.batch.resolve()
        if not batch.is_relative_to(job / '待复审'):
            raise ValueError('批次不在任务待复审目录')
        export(job, batch, a.register)
    except (ValueError, OSError, KeyError) as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)
