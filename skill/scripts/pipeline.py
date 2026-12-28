#!/usr/bin/env python3
"""Local ad evidence, reviewed edit plans, rendering and release. Python stdlib only."""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[1]
WORKSPACE = SKILL.parent
VIDEO = {'.mp4', '.mov', '.mkv', '.m4v', '.webm'}
AREAS = ['speech', 'visuals', 'captions', 'product_claims', 'platform_rules', 'creative_quality']


def now():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat()


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def write(p, data):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(p)


def digest(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def run(cmd, logfile=None, timeout=1800):
    r = subprocess.run([str(x) for x in cmd], capture_output=True, text=True, timeout=timeout)
    if logfile:
        Path(logfile).write_text(r.stdout + '\n' + r.stderr, encoding='utf-8')
    if r.returncode:
        raise RuntimeError(f'{cmd[0]} failed ({r.returncode}): {r.stderr[-2000:]}')
    return r


def probe(p):
    data = json.loads(run(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', p]).stdout)
    v = next((s for s in data['streams'] if s['codec_type'] == 'video'), None)
    if not v:
        raise ValueError(f'No video stream: {p}')
    return {'duration': float(data['format']['duration']), 'width': v['width'], 'height': v['height'],
            'fps': v.get('avg_frame_rate'), 'audio': any(s['codec_type'] == 'audio' for s in data['streams']),
            'probe': data}


def context(job):
    # Include filenames and bytes of all product documents/title/script inputs.
    paths = [job / '任务.json'] + sorted((job / '商品资料').rglob('*')) + sorted((job / '文案').rglob('*'))
    return hashlib.sha256('\n'.join(str(p.relative_to(job)) + ':' + digest(p)
                                    for p in paths if p.is_file()).encode()).hexdigest()


def scan_text(text):
    p = SKILL / 'vendor/content-compliance-review/scripts/scan_banned_words.py'
    spec = importlib.util.spec_from_file_location('ad_word_scan', p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    terms, _ = mod.load_json_library(SKILL / 'vendor/content-compliance-review/data/word-library.json')
    return [{'line': h[0], 'category': h[1], 'level': h[2], 'layer': h[3], 'term': h[4], 'context': h[5]}
            for h in mod.scan(text, terms)]


def config():
    p = WORKSPACE / '本机配置.json'
    return read(p) if p.exists() else {}


def doctor():
    c = config()
    result = {'python': sys.executable, 'ffmpeg': shutil.which('ffmpeg'), 'ffprobe': shutil.which('ffprobe'),
              'whisper': shutil.which('whisper-cli'), 'asr_model': c.get('asr_model'),
              'model_exists': Path(c.get('asr_model', '')).is_file(),
              'jianying': Path('/Applications/剪映专业版.app').is_dir()}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result['ffmpeg'] or not result['ffprobe']:
        raise ValueError('FFmpeg / FFprobe missing')


def init_job(root, name):
    if not re.fullmatch(r'[\w\-\u4e00-\u9fff ]{1,80}', name):
        raise ValueError('任务名称只使用文字、数字、空格、下划线或连字符')
    job = root / name
    job.mkdir(parents=True, exist_ok=False)
    for folder in ['素材/开头', '素材/卖点', '素材/证明', '素材/结尾', '参考视频', '商品资料', '文案', '审核', '待复审', '成片']:
        (job / folder).mkdir(parents=True, exist_ok=True)
    write(job / '任务.json', {'platform': '抖音千川/巨量引擎', 'industry': '待填写', 'product': '待填写',
                           'audience': '待填写', 'count': 3, 'width': 1080, 'height': 1920, 'fps': 30,
                           'duration_min': 15, 'duration_max': 60, 'audio_mode': '原素材口播',
                           'rights_confirmed': False, 'product_facts_confirmed': False,
                           'title': '', 'hashtags': [], 'comment': '', 'landing_page': '',
                           'note': '先完善商品资料与任务信息；未知项不会被当作审核通过。'})
    print(job)
    return job


def evidence(video, folder, asr=True, interval=2):
    folder.mkdir(parents=True, exist_ok=True)
    meta = probe(video)
    sha = digest(video)
    write(folder / 'media.json', {'source': str(video), 'sha256': sha, **meta})
    # Sample all the way through, then add scene changes and the last frame.
    # These are samples, not a claim of exhaustive frame inspection.
    frames = folder / 'frames'
    frames.mkdir(exist_ok=True)
    samples = run(['ffmpeg', '-hide_banner', '-y', '-i', video, '-an',
                   '-vf', f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{interval})',showinfo,scale=480:-2,format=yuvj420p",
                   '-fps_mode', 'vfr', '-q:v', '3', frames / 'sample-%05d.jpg'], folder / 'sample.log')
    scene = run(['ffmpeg', '-hide_banner', '-y', '-i', video, '-an', '-vf',
                 "select='eq(n,0)+gt(scene,0.3)',showinfo,scale=480:-2,format=yuvj420p", '-fps_mode', 'vfr',
                 '-q:v', '3', frames / 'scene-%05d.jpg'], folder / 'scene.log')
    times = sorted(set([0.0] + [float(x) for x in re.findall(r'pts_time:([\d.]+)', scene.stderr)] + [meta['duration']]))
    index = []
    for prefix, log in [('sample', samples.stderr), ('scene', scene.stderr)]:
        for i, t in enumerate(re.findall(r'pts_time:([\d.]+)', log), 1):
            index.append({'frame': f'{prefix}-{i:05d}.jpg', 'time_seconds': float(t)})
    index.append({'frame': 'last.jpg', 'time_seconds': max(0, meta['duration'] - .12)})
    write(folder / 'frame-index.json', index)
    write(folder / 'shots.json', [{'start': a, 'end': b, 'duration': b - a} for a, b in zip(times, times[1:]) if b - a > 0.08])
    run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', str(max(0, meta['duration'] - .12)),
         '-i', video, '-frames:v', '1', '-vf', 'scale=480:-2', frames / 'last.jpg'])
    transcript = ''
    status = 'no_audio'
    if meta['audio']:
        run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', video, '-vn', '-ac', '1', '-ar', '16000', folder / 'audio.wav'])
        c = config()
        model = Path(c.get('asr_model', ''))
        if asr and model.is_file() and shutil.which('whisper-cli'):
            run(['whisper-cli', '-m', model, '-f', folder / 'audio.wav', '-l', 'zh', '-otxt', '-osrt', '-oj',
                 '-of', folder / 'transcript', '-ng', '-t', '4'], folder / 'asr.log')
            transcript = (folder / 'transcript.txt').read_text(encoding='utf-8')
            status = 'generated_needs_proofreading'
        else:
            status = 'not_transcribed'
    write(folder / 'word-hits.json', scan_text(transcript))
    write(folder / 'coverage.json', {'sha256': sha, 'speech': status, 'frame_interval_seconds': interval,
                                   'frames': len(list(frames.glob('*.jpg'))), 'visual_review': 'pending',
                                   'notice': '抽帧可能漏掉短暂画面；检测到的切点也需复核。词库命中不是违规定论。'})
    return {'sha256': sha, 'duration': meta['duration'], 'audio': meta['audio'], 'evidence': str(folder), 'asr': status}


def prepare(job, asr=True):
    if not (job / '任务.json').is_file():
        raise ValueError('任务文件不存在，请先 new')
    stamp = dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    out = job / '审核' / ('证据-' + stamp)
    out.mkdir(parents=True)
    assets = {}
    for area in ['素材', '参考视频']:
        for video in sorted((job / area).rglob('*')):
            if video.suffix.lower() not in VIDEO or not video.is_file():
                continue
            rel = str(video.relative_to(job))
            key = hashlib.sha256(rel.encode()).hexdigest()[:12]
            print('分析：', rel, flush=True)
            assets[key] = {'path': rel, 'kind': area, **evidence(video, out / key, asr)}
    if not any(x['kind'] == '素材' for x in assets.values()):
        raise ValueError('没有素材：请将视频放入任务的 素材/ 文件夹。')
    manifest = {'created': now(), 'context_sha256': context(job), 'assets': assets}
    write(job / '审核/素材清单.json', manifest)
    review = {'status': 'pending', 'reviewer': '', 'context_sha256': manifest['context_sha256'],
              'policy_sources': [], 'context_checks': {'product_facts': 'pending', 'title_tags_comment': 'pending', 'landing_page': 'pending'},
              'assets': {k: {'sha256': v['sha256'], 'decision': 'pending', 'checks': {a: 'pending' for a in AREAS},
                              'findings': [], 'notes': ''} for k, v in assets.items() if v['kind'] == '素材'}}
    write(out / '预审模板.json', review)
    (job / '审核/下一步.txt').write_text('在 Codex 中说：\n使用 $ad-video-workflow 继续处理这个任务：' + str(job) + '\n先阅读证据和任务信息，完成预审、编排、出片、复审。\n', encoding='utf-8')
    print('证据已生成，审核尚未完成：', out)


def reviewed(job):
    m = read(job / '审核/素材清单.json')
    r = read(job / '审核/预审.json')
    if r.get('status') != 'reviewed' or not r.get('reviewer'):
        raise ValueError('预审尚未完成')
    if context(job) != m['context_sha256'] or r.get('context_sha256') != context(job):
        raise ValueError('任务/商品资料/文案发生变化，请重新 prepare 并预审')
    for k, v in m['assets'].items():
        if digest(job / v['path']) != v['sha256']:
            raise ValueError(f'素材变化，请重新预审：{v["path"]}')
    return m, r


def checked(entry, sha):
    if entry.get('sha256') != sha or entry.get('decision') != 'pass':
        raise ValueError('所选内容未通过预审/复审，或文件摘要不符')
    if any(entry.get('checks', {}).get(a) not in ['checked', 'not_applicable'] for a in AREAS):
        raise ValueError('有审核维度尚未检查')
    if any(f.get('severity') == 'high' and not f.get('resolved', False) for f in entry.get('findings', [])):
        raise ValueError('存在尚未处理的高风险项')


def validate_plan(job):
    m, r = reviewed(job)
    p = read(job / '剪辑方案.json')
    cfg = read(job / '任务.json')
    if p.get('context_sha256') != context(job):
        raise ValueError('剪辑方案不匹配当前任务信息')
    variants = p.get('variants', [])
    if not variants or len(variants) != cfg['count']:
        raise ValueError('方案条数与任务 count 不符')
    sequences, ids = set(), set()
    for v in variants:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,60}', v.get('id', '')) or v['id'] in ids:
            raise ValueError('视频 id 需唯一且仅包含英文数字、下划线或连字符')
        ids.add(v['id'])
        if not v.get('rationale') or not v.get('clips'):
            raise ValueError('每条视频需要编排理由及片段')
        total, sequence = 0, []
        for clip in v['clips']:
            a = m['assets'][clip['asset']]
            if a['kind'] != '素材':
                raise ValueError('参考视频不能作为出片素材')
            checked(r.get('assets', {}).get(clip['asset'], {}), a['sha256'])
            start, duration = float(clip['start']), float(clip['duration'])
            if not all(math.isfinite(x) for x in [start, duration]) or start < 0 or duration < .2 or start + duration > a['duration'] + .03:
                raise ValueError('片段时长/范围不合法')
            if not clip.get('role'):
                raise ValueError('每个片段需注明广告作用 role')
            total += duration
            sequence.append((clip['asset'], start, duration))
        signature = tuple(sequence)
        if signature in sequences:
            raise ValueError('存在完全重复的混剪组合')
        sequences.add(signature)
        if not cfg['duration_min'] <= total <= cfg['duration_max']:
            raise ValueError(f'{v["id"]} 时长 {total} 超出任务范围')
    return m, r, p, cfg


def render(job):
    m, r, p, cfg = validate_plan(job)
    for key in ['width', 'height', 'fps']:
        if not isinstance(cfg[key], int) or cfg[key] < 1:
            raise ValueError('画幅和帧率需为正整数')
    if cfg['width'] % 2 or cfg['height'] % 2 or cfg['width'] > 3840 or cfg['height'] > 3840:
        raise ValueError('画幅需为偶数且不超过3840')
    batch = job / '待复审' / dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    batch.mkdir(parents=True)
    results = {}
    for v in p['variants']:
        print('渲染：', v['id'], flush=True)
        parts = batch / (v['id'] + '-parts')
        parts.mkdir()
        part_records = []
        for i, clip in enumerate(v['clips']):
            a = m['assets'][clip['asset']]
            src = job / a['path']
            dur = float(clip['duration'])
            cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-n', '-ss', str(clip['start']), '-i', src]
            if not a['audio']:
                cmd += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo']
            vf = (f'scale={cfg["width"]}:{cfg["height"]}:force_original_aspect_ratio=decrease,'
                  f'pad={cfg["width"]}:{cfg["height"]}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={cfg["fps"]}')
            cmd += ['-t', str(dur), '-map', '0:v:0', '-map', '0:a:0' if a['audio'] else '1:a:0',
                    '-vf', vf, '-af', f'apad,atrim=duration={dur},asetpts=PTS-STARTPTS',
                    '-c:v', 'libx264', '-preset', 'fast', '-crf', '20', '-pix_fmt', 'yuv420p',
                    '-c:a', 'aac', '-ar', '48000', '-ac', '2', '-map_metadata', '-1', parts / f'{i:03d}.mp4']
            run(cmd, parts / f'{i:03d}.log')
            part_records.append({'path': str((parts / f'{i:03d}.mp4').relative_to(job)),
                                 'sha256': digest(parts / f'{i:03d}.mp4')})
        # Relative filenames generated above have no escaping ambiguity.
        (parts / 'concat.txt').write_text(''.join(f"file '{i:03d}.mp4'\n" for i in range(len(v['clips']))))
        target = batch / (v['id'] + '.mp4')
        run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-n', '-f', 'concat', '-safe', '1',
             '-i', parts / 'concat.txt', '-c', 'copy', '-movflags', '+faststart', target], batch / (v['id'] + '-concat.log'))
        details = evidence(target, batch / (v['id'] + '-evidence'))
        run(['ffmpeg', '-v', 'error', '-i', target, '-f', 'null', '-'], batch / (v['id'] + '-decode.log'))
        expected = sum(float(c['duration']) for c in v['clips'])
        actual = probe(target)
        if abs(actual['duration'] - expected) > max(.3, len(v['clips']) * .06):
            raise ValueError('成片时长与计划偏差超限')
        if actual['width'] != cfg['width'] or actual['height'] != cfg['height']:
            raise ValueError('成片画幅不符')
        detect = run(['ffmpeg', '-hide_banner', '-i', target, '-vf', 'blackdetect=d=0.15:pix_th=0.10',
                      '-af', 'silencedetect=n=-45dB:d=0.5', '-f', 'null', '-'], batch / (v['id'] + '-black-silence.log'))
        write(batch / (v['id'] + '-technical.json'), {'decode': 'pass', 'dimensions': 'pass', 'expected_duration': expected,
                                                     'actual_duration': actual['duration'], 'black_silence_requires_review': True})
        results[v['id']] = {'path': str(target.relative_to(job)), 'parts': part_records, **details}
    write(batch / 'render.json', {'created': now(), 'context_sha256': context(job), 'plan_sha256': digest(job / '剪辑方案.json'),
                                 'pre_review_sha256': digest(job / '审核/预审.json'), 'videos': results})
    for src, dest in [('剪辑方案.json', '剪辑方案快照.json'), ('审核/预审.json', '预审快照.json'),
                      ('审核/素材清单.json', '素材清单快照.json'), ('任务.json', '任务快照.json')]:
        shutil.copy2(job / src, batch / dest)
    write(batch / '复审.json', {'status': 'pending', 'reviewer': '', 'context_sha256': context(job),
                              'context_checks': {'product_facts': 'pending', 'title_tags_comment': 'pending', 'landing_page': 'pending'},
                              'videos': {k: {'sha256': v['sha256'], 'decision': 'pending', 'checks': {a: 'pending' for a in AREAS},
                                             'findings': [], 'notes': ''} for k, v in results.items()}})
    print('成片待复审：', batch)


def release(job, batch):
    m, pre, p, cfg = validate_plan(job)
    b = batch.resolve()
    if not b.is_relative_to((job / '待复审').resolve()):
        raise ValueError('batch 必须位于此任务的待复审目录')
    manifest, review = read(b / 'render.json'), read(b / '复审.json')
    if manifest['plan_sha256'] != digest(job / '剪辑方案.json') or manifest['pre_review_sha256'] != digest(job / '审核/预审.json'):
        raise ValueError('方案或预审发生变化，需要重新渲染')
    if review.get('status') != 'reviewed' or not review.get('reviewer') or review.get('context_sha256') != context(job):
        raise ValueError('成片复审未完成或已过期')
    if manifest.get('context_sha256') != context(job):
        raise ValueError('成片上下文已过期')
    if not cfg.get('rights_confirmed') or not cfg.get('product_facts_confirmed'):
        raise ValueError('素材权利/商品事实尚未由用户确认，不能移入成片目录')
    for report in [pre, review]:
        if any(report.get('context_checks', {}).get(k) not in ['checked', 'not_applicable']
               for k in ['product_facts', 'title_tags_comment', 'landing_page']):
            raise ValueError('商品/发布文案/落地页审核仍有未检查项')
    targets = []
    for key, v in manifest['videos'].items():
        src = job / v['path']
        if digest(src) != v['sha256']:
            raise ValueError('成片已修改，请重新准备证据并复审')
        checked(review.get('videos', {}).get(key, {}), v['sha256'])
        targets.append(src)
    dst = job / '成片' / b.name
    dst.mkdir(parents=True, exist_ok=False)
    for src in targets:
        shutil.copy2(src, dst / src.name)
    for f in ['render.json', '复审.json']:
        shutil.copy2(b / f, dst / f)
    shutil.copy2(job / '审核/预审.json', dst / '预审.json')
    shutil.copy2(job / '剪辑方案.json', dst / '剪辑方案.json')
    shutil.copy2(job / '任务.json', dst / '任务.json')
    write(dst / '交付记录.json', {'released': now(), 'destination': str(dst), 'notice': 'AI预审完成；平台最终审核与投放效果需实际验证。'})
    print('已交付：', dst)


def status(job):
    print('任务：', job)
    print('素材：', sum(p.is_file() and p.suffix.lower() in VIDEO for p in (job / '素材').rglob('*')))
    for path in ['审核/素材清单.json', '审核/预审.json', '剪辑方案.json']:
        p = job / path
        print(path, '存在' if p.exists() else '待生成')
    for root in ['待复审', '成片']:
        print(root + '：', [p.name for p in (job / root).iterdir() if p.is_dir()])


def main():
    parser = argparse.ArgumentParser(description='信息流视频：证据→AI预审→混剪→AI复审→交付')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('doctor')
    new = sub.add_parser('new'); new.add_argument('name'); new.add_argument('--root', type=Path, default=WORKSPACE / '任务')
    for cmd in ['prepare', 'validate', 'render', 'status', 'release']:
        p = sub.add_parser(cmd); p.add_argument('job', type=Path)
        if cmd == 'prepare': p.add_argument('--skip-asr', action='store_true', help='仅准备视觉证据，口播审核仍会保持未完成')
        if cmd == 'release': p.add_argument('batch', type=Path)
    args = parser.parse_args()
    if args.command == 'doctor': doctor()
    elif args.command == 'new': init_job(args.root.resolve(), args.name)
    else:
        job = args.job.resolve()
        if args.command == 'prepare': prepare(job, not args.skip_asr)
        elif args.command == 'validate': validate_plan(job); print('方案与预审校验通过')
        elif args.command == 'render': render(job)
        elif args.command == 'status': status(job)
        elif args.command == 'release': release(job, args.batch)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.TimeoutExpired) as e:
        print('未完成：' + str(e), file=sys.stderr)
        sys.exit(2)
