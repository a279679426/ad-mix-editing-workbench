#!/usr/bin/env python3
"""Integration/negative tests with synthetic footage, never user advertising assets."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from pipeline import init_job, read, write, prepare, context, validate_plan, render, release, digest, probe, AREAS, scan_text


def denied(fn, label):
    try:
        fn()
    except (ValueError, KeyError, FileNotFoundError):
        print('PASS 拦截：' + label, flush=True)
        return
    raise AssertionError('未拦截：' + label)


def main(root):
    job = init_job(root, '合成测试-不可投放')
    cfg = read(job / '任务.json')
    cfg.update(product='合成色卡测试，不是真实广告', industry='测试', audience='测试', count=3,
               duration_min=5, duration_max=12, rights_confirmed=True, product_facts_confirmed=True)
    write(job / '任务.json', cfg)
    for i, color in enumerate(['#6e56cf', '#167c80', '#d77724']):
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'color=c={color}:s=360x640:d=2:r=30',
                        '-vf', f'drawbox=x={40+i*20}:y=120:w=160:h=240:color=white:t=5',
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(job / '素材/卖点' / f'色卡{i}.mp4')], check=True)
    prepare(job, asr=False)
    m = read(job / '审核/素材清单.json')
    keys = list(m['assets'])
    template = next((job / '审核').glob('证据-*/预审模板.json'))
    r = read(template)
    write(job / '审核/预审.json', r)
    plan = {'context_sha256': context(job), 'variants': []}
    for i in range(3):
        order = keys[i:] + keys[:i]
        plan['variants'].append({'id': f'test-{i+1:02d}', 'rationale': '合成测试：验证独立组合及原速渲染，不代表广告创意',
                                 'clips': [{'asset': key, 'start': 0, 'duration': 2, 'role': ['hook', 'benefit', 'cta'][j]}
                                           for j, key in enumerate(order)]})
    write(job / '剪辑方案.json', plan)
    denied(lambda: validate_plan(job), '未审核素材')
    r['status'], r['reviewer'] = 'reviewed', '集成测试夹具；非真实广告审核'
    r['context_checks'] = {k: 'not_applicable' for k in r['context_checks']}
    for item in r['assets'].values():
        item['decision'] = 'pass'
        item['checks'] = {a: 'not_applicable' for a in AREAS}
        item['checks']['visuals'] = 'pending'
    write(job / '审核/预审.json', r)
    denied(lambda: validate_plan(job), '画面尚未检查')
    for item in r['assets'].values(): item['checks']['visuals'] = 'checked'
    write(job / '审核/预审.json', r)
    validate_plan(job)
    original = read(job / '剪辑方案.json')
    duplicate = read(job / '剪辑方案.json'); duplicate['variants'][1]['clips'] = duplicate['variants'][0]['clips']
    write(job / '剪辑方案.json', duplicate)
    denied(lambda: validate_plan(job), '完全重复方案')
    write(job / '剪辑方案.json', original)
    changed = dict(cfg, product='改变商品信息'); write(job / '任务.json', changed)
    denied(lambda: validate_plan(job), '商品变化沿用旧审核')
    write(job / '任务.json', cfg)
    asset = job / m['assets'][keys[0]]['path']; old = asset.read_bytes(); asset.write_bytes(old + b'changed')
    denied(lambda: validate_plan(job), '素材变化沿用旧审核')
    asset.write_bytes(old)
    assert scan_text('全网最低价，包过，保证收益'), '词库未命中测试词'
    render(job)
    batch = next((job / '待复审').iterdir())
    denied(lambda: release(job, batch), '成片未复审')
    post = read(batch / '复审.json')
    post['status'], post['reviewer'] = 'reviewed', '集成测试夹具；仅验证交付门禁'
    post['context_checks'] = {k: 'not_applicable' for k in post['context_checks']}
    for item in post['videos'].values():
        item['decision'] = 'pass'; item['checks'] = {a: 'not_applicable' for a in AREAS}
        item['checks']['visuals'] = 'checked'
    write(batch / '复审.json', post)
    movie = batch / 'test-01.mp4'; old_movie = movie.read_bytes(); movie.write_bytes(old_movie + b'changed')
    denied(lambda: release(job, batch), '成片变化沿用旧审核')
    movie.write_bytes(old_movie)
    cfg['rights_confirmed'] = False; write(job / '任务.json', cfg)
    denied(lambda: release(job, batch), '缺少授权或上下文失效')
    cfg['rights_confirmed'] = True; write(job / '任务.json', cfg)
    release(job, batch)
    delivered = list((job / '成片').rglob('*.mp4'))
    assert len(delivered) == 3
    for video in delivered:
        p = probe(video)
        assert p['width'] == 1080 and p['height'] == 1920 and abs(p['duration'] - 6) < .3
    report = {'result': 'pass', 'job': str(job), 'batch': str(batch), 'delivered': len(delivered),
              'notice': '合成集成测试，仅证明工具链与门禁；非真实广告审核结果。'}
    write(root / '测试结果.json', report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix='ad-workflow-test-'))
    root.mkdir(parents=True, exist_ok=True)
    main(root)
