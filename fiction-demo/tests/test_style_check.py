"""style_check 的口径测试：阈值、叙述/台词分层、退出码。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import style_check  # noqa: E402


AI_ISH = """夜色如墨，她缓缓地抬起头，眼中闪过一丝复杂的神色。

空气仿佛凝固了，她深吸一口气，心中五味杂陈。

她终于明白，原来这一切都是命运的考验。

不仅是背叛，更是成长。
"""

TIGHT = """她把单子推回去。

“这栏写展示样来源。谁给的，谁签。”

周岑看了她两秒。

“你只管登记。”

“我就是在登记。”

窗外有人在搬货，叉车倒车提示音响了三遍。
"""

DIALOGUE_ONLY_MARKERS = """“总而言之，事情就是这样。”

“众所周知，他不认账。”

她把杯子放下，没有接话。
"""


class StyleCheckTest(unittest.TestCase):
    def test_ai_like_text_triggers_hard_issues(self):
        stats = style_check.analyze(AI_ISH)
        hard, _ = style_check.judge(stats)
        labels = {item['label'] for item in hard}
        self.assertIn('眼中闪过一丝', labels)
        self.assertIn('空气仿佛凝固', labels)
        self.assertIn('她终于明白', labels)
        self.assertIn('五味杂陈', labels)

    def test_narration_markers_inside_dialogue_are_ignored(self):
        stats = style_check.analyze(DIALOGUE_ONLY_MARKERS)
        hard, _ = style_check.judge(stats)
        self.assertEqual([], hard)

    def test_short_paragraph_style_is_within_range(self):
        stats = style_check.analyze(TIGHT)
        self.assertLessEqual(stats['para_median'], 28)
        self.assertGreaterEqual(stats['short_para_ratio'], 0.35)
        hard, _ = style_check.judge(stats)
        self.assertEqual([], hard)

    def test_overlong_paragraph_is_hard_issue(self):
        text = '她把货单翻了三次，' * 40 + '。'
        stats = style_check.analyze(text)
        hard, _ = style_check.judge(stats)
        self.assertIn('max_para', {item['metric'] for item in hard})

    def test_graphic_emotion_words_are_flagged(self):
        stats = style_check.analyze('她感到恐惧，心情复杂，说不出话来。')
        hard, _ = style_check.judge(stats)
        self.assertIn('abstract_emotion', {item['metric'] for item in hard})

    def test_empty_text_raises(self):
        with self.assertRaises(ValueError):
            style_check.analyze('\n\n   \n')

    def test_cli_writes_json_and_strict_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bad.txt'
            path.write_text(AI_ISH, encoding='utf-8')
            result = subprocess.run(
                [sys.executable, str(ROOT / 'style_check.py'), str(path), '--strict'],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(1, result.returncode)
            report = json.loads(result.stdout)
            self.assertFalse(report['clean'])
            self.assertTrue(report['hard_issues'])

    def test_cli_clean_text_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ok.txt'
            path.write_text(TIGHT, encoding='utf-8')
            result = subprocess.run(
                [sys.executable, str(ROOT / 'style_check.py'), str(path), '--strict'],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(0, result.returncode)
            self.assertTrue(json.loads(result.stdout)['clean'])


if __name__ == '__main__':
    unittest.main()
