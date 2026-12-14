"""分析知乎高赞短篇的句段节奏与用词特征。仅做统计，不改动语料。"""
import json
import pathlib
import re
import statistics
from collections import Counter

CORPUS = pathlib.Path('/Users/feidu/Desktop/demo2/style-corpus')
HAN = re.compile(r'[一-鿿]')
SENT_SPLIT = re.compile(r'(?<=[。！？!?…])')
PARA_SPLIT = re.compile(r'\n+')

# 常见 AI 味词/句式，用于对比检测
AI_MARKERS = [
    '总而言之', '综上所述', '值得注意的是', '不仅如此', '与此同时', '然而',
    '仿佛', '似乎', '不禁', '不由得', '深吸一口气', '嘴角勾起', '眼中闪过',
    '心中一紧', '空气仿佛凝固', '这一刻', '某种意义上', '无声地', '缓缓地',
    '一丝', '一抹', '一缕', '一股', '顿时', '瞬间', '微微', '淡淡',
]


def strip_meta(raw):
    lines = raw.split('\n')
    body = [ln for ln in lines if not ln.startswith(('标题：', '字数：'))]
    return '\n'.join(body).strip()


def main():
    report = {}
    all_text = []
    for path in sorted(CORPUS.glob('*.txt')):
        text = strip_meta(path.read_text(encoding='utf-8'))
        all_text.append(text)
        paras = [p.strip() for p in PARA_SPLIT.split(text) if p.strip()]
        para_lens = [len(HAN.findall(p)) for p in paras]
        sentences = []
        for p in paras:
            sentences.extend([s.strip() for s in SENT_SPLIT.split(p) if s.strip()])
        sent_lens = [len(HAN.findall(s)) for s in sentences]
        sent_lens = [n for n in sent_lens if n > 0]
        dialogue = [p for p in paras if p.lstrip().startswith(('“', '「'))]
        dialogue_chars = sum(len(HAN.findall(p)) for p in dialogue)
        total_chars = sum(para_lens) or 1
        short_paras = sum(1 for n in para_lens if n <= 20)
        report[path.name] = {
            'han_chars': total_chars,
            'paras': len(paras),
            'para_median': statistics.median(para_lens),
            'para_mean': round(statistics.mean(para_lens), 1),
            'para_p90': sorted(para_lens)[int(len(para_lens) * 0.9)],
            'short_para_ratio': round(short_paras / len(paras), 3),
            'sent_median': statistics.median(sent_lens),
            'sent_mean': round(statistics.mean(sent_lens), 1),
            'sent_max': max(sent_lens),
            'dialogue_para_ratio': round(len(dialogue) / len(paras), 3),
            'dialogue_char_ratio': round(dialogue_chars / total_chars, 3),
        }

    joined = '\n'.join(all_text)
    han_chars = len(HAN.findall(joined))
    marker_counts = {m: joined.count(m) for m in AI_MARKERS}
    marker_counts = {k: v for k, v in marker_counts.items() if v > 0}

    # 段落开头高频两字
    paras = [p.strip() for p in PARA_SPLIT.split(joined) if p.strip()]
    starts = Counter(p[:2] for p in paras if len(p) >= 2)

    out = {
        'per_file': report,
        'total_han_chars': han_chars,
        'ai_marker_counts': marker_counts,
        'top_para_starts': starts.most_common(20),
    }
    target = CORPUS / 'stats.json'
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
