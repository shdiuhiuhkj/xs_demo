"""对小说正文做句段与用语体检。只报告，不改写；不使用任何外部服务。

用法:
    python3 style_check.py runs/xxx/novel.md
    python3 style_check.py runs/xxx/novel.md --strict

判定口径来自 ../fiction-generation-handbook/知乎高赞短篇文风与造句经验.md。
阈值先用同一批语料（4 篇、约 9.7 万汉字）自身校准过：正常作者也会用“原来”“更是”，
因此硬禁只收高精度陈词，其余按每千字密度预警。这是体检，不是文学质量评分。
"""
import argparse
import json
import re
import statistics
import sys
from pathlib import Path

HAN = re.compile(r'[一-鿿]')
SENT_SPLIT = re.compile(r'(?<=[。！？!?…])')
PARA_SPLIT = re.compile(r'\n+')

# 高精度陈词：出现一次就值得改，正常小说里基本不会这样写
HARD_ANY = [
    '眼中闪过一丝', '眼神闪过一丝', '眼里闪过一丝',
    '空气仿佛凝固', '空气凝固', '时间仿佛静止', '时间静止',
    '嘴角勾起一抹', '眸色暗了暗', '倒吸一口凉气', '倒吸了一口凉气',
]

# 论述腔与总结句：只在叙述层检查。人物台词里出现可能是有意为之
HARD_NARRATION = [
    '众所周知', '毋庸置疑', '由此可见', '综上所述', '总而言之',
    '她终于明白', '他终于明白', '我终于明白',
]

# 低精度但容易堆叠的词：按每千字设上限
WATCH = {
    '深吸一口气': 0.5,
    '深吸了一口气': 0.5,
    '突然': 1.0,
    '瞬间': 1.0,
    '一下子': 1.0,
    '缓缓': 0.8,
    '微微': 0.8,
    '淡淡': 0.5,
    '一丝': 0.8,
    '一抹': 0.8,
    '一缕': 0.5,
    '一股': 1.2,
}

SIMILE = ['仿佛', '似乎', '像']
EMOTION_ABSTRACT = ['感到恐惧', '感到复杂', '感到释然', '心情复杂', '五味杂陈', '说不出话来']

# 统计区间：下界与上界都覆盖语料自身的实测值，仅作提示
SOFT_TARGETS = {
    'para_median': (15, 28, '段落汉字中位数'),
    'para_mean': (18, 36, '段落汉字均值'),
    'short_para_ratio': (0.35, 0.65, '≤20字段落占比'),
    'sent_median': (15, 28, '句长中位数'),
    'dialogue_char_ratio': (0.13, 0.20, '对白字数占比'),
    'de_per_k': (0, 45.0, '“的”每千字'),
    'simile_per_k': (0, 3.0, '比喻词每千字'),
}

# 硬阈值
HARD_TARGETS = {
    'max_para': (0, 300, '最长段落汉字数'),
}


def analyze(text):
    paras = [p.strip() for p in PARA_SPLIT.split(text) if p.strip()]
    if not paras:
        raise ValueError('没有可分析的正文')
    para_lens = [len(HAN.findall(p)) for p in paras]
    para_lens_nz = [n for n in para_lens if n > 0] or [0]

    sentences = []
    for p in paras:
        sentences.extend([s.strip() for s in SENT_SPLIT.split(p) if s.strip()])
    sent_lens = [len(HAN.findall(s)) for s in sentences]
    sent_lens = [n for n in sent_lens if n > 0] or [0]

    dialogue = [p for p in paras if p.lstrip().startswith(('“', '「'))]
    total = sum(para_lens) or 1
    dialogue_chars = sum(len(HAN.findall(p)) for p in dialogue)

    narration = re.sub(r'“[^”]*”', '', text)
    narration = re.sub(r'「[^」]*」', '', narration)

    hard_hits = [{'phrase': p, 'count': text.count(p), 'layer': '全文'} for p in HARD_ANY if text.count(p)]
    hard_hits += [{'phrase': p, 'count': narration.count(p), 'layer': '叙述'} for p in HARD_NARRATION if narration.count(p)]
    watch_hits = []
    for word, limit in WATCH.items():
        count = text.count(word)
        if count and count / total * 1000 > limit:
            watch_hits.append({'phrase': word, 'count': count,
                               'per_k': round(count / total * 1000, 2), 'limit': limit})

    simile = sum(text.count(w) for w in SIMILE)
    de = text.count('的')
    abstract = [{'phrase': w, 'count': text.count(w)} for w in EMOTION_ABSTRACT if text.count(w)]

    return {
        'han_chars': total,
        'paras': len(paras),
        'para_median': statistics.median(para_lens_nz),
        'para_mean': round(statistics.mean(para_lens_nz), 1),
        'para_p90': sorted(para_lens_nz)[min(len(para_lens_nz) - 1, int(len(para_lens_nz) * 0.9))],
        'max_para': max(para_lens_nz),
        'short_para_ratio': round(sum(1 for n in para_lens_nz if n <= 20) / len(para_lens_nz), 3),
        'sent_median': statistics.median(sent_lens),
        'sent_max': max(sent_lens),
        'dialogue_para_ratio': round(len(dialogue) / len(paras), 3),
        'dialogue_char_ratio': round(dialogue_chars / total, 3),
        'simile_per_k': round(simile / total * 1000, 2),
        'de_per_k': round(de / total * 1000, 1),
        'hard_hits': hard_hits,
        'watch_hits': watch_hits,
        'abstract_emotion_hits': abstract,
    }


def judge(stats):
    hard, soft = [], []
    for key, (low, high, label) in HARD_TARGETS.items():
        if not low <= stats[key] <= high:
            hard.append({'metric': key, 'label': label, 'value': stats[key], 'target': [low, high]})
    for hit in stats['hard_hits']:
        hard.append({'metric': 'banned_phrase', 'label': hit['phrase'],
                     'value': hit['count'], 'target': [0, 0]})
    for hit in stats['abstract_emotion_hits']:
        hard.append({'metric': 'abstract_emotion', 'label': hit['phrase'],
                     'value': hit['count'], 'target': [0, 0]})
    for key, (low, high, label) in SOFT_TARGETS.items():
        if not low <= stats[key] <= high:
            soft.append({'metric': key, 'label': label, 'value': stats[key], 'target': [low, high]})
    for hit in stats['watch_hits']:
        soft.append({'metric': 'word_density', 'label': hit['phrase'],
                     'value': hit['per_k'], 'target': [0, hit['limit']]})
    return hard, soft


def main(argv=None):
    parser = argparse.ArgumentParser(description='小说正文句段与用语体检')
    parser.add_argument('path', type=Path, help='正文文件，支持 .md/.txt')
    parser.add_argument('--strict', action='store_true', help='存在硬性问题时以退出码 1 结束')
    args = parser.parse_args(argv)

    text = args.path.read_text(encoding='utf-8')
    stats = analyze(text)
    hard, soft = judge(stats)
    report = {
        'file': str(args.path),
        'stats': stats,
        'hard_issues': hard,
        'soft_warnings': soft,
        'clean': not hard,
        'note': '阈值用单一作者4篇高赞短篇校准，只提示不评分；软指标越界不等于必须修改。',
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict and hard:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
