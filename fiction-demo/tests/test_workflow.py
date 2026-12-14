"""Offline contract tests; every approval is for a temporary simulated run."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fiction_demo import engine


def design_fixture():
    return {
        "candidates": [
            {"id": "A", "premise": "守门人必须当众承认是自己锁错了门。",
             "difference": "误会来自所有人以为她会推给新来的守卫；她图的是让人先出来。",
             "choice": "当众认错、交出钥匙", "cost": "失去职位和周的信任", "ending": "门开了，她摘下徽章"},
            {"id": "B", "premise": "守门人先查明是锁坏了，再决定开不开。",
             "difference": "误会来自她把责任算清楚才动手；她图的是不背不属于自己的错。",
             "choice": "先查锁", "cost": "耽误时间，里面的人多关一夜", "ending": "锁修好了，人出来了，没人记得她"},
        ],
        "selected_id": "A",
        "selection_reason": "选A，同一个动作既能救人又能把她的位置交出去；风险是认错太快会显得轻。",
        "title": "开门的人",
        "premise": "守门人为了让人先出来，当众认下一个不该全由她认的错。",
        "hook": "钥匙在我手里，门外面的人在骂我。",
        "characters": [
            {"name": "林", "wants": "让里面的人先出来", "blind_spot": "以为自己认个错就能把事平了",
             "speech": "说话短，爱说“是我”“我来”"},
            {"name": "周", "wants": "弄明白门为什么锁上", "blind_spot": "以为林在找个人替她背",
             "speech": "开口先问“谁锁的”，爱重复对方的话"},
        ],
        "outline": [
            {"id": "S1", "scene": "天没亮，周带人堵在门外要钥匙，林站在门里没开门",
             "gag": "她越客气，门外越觉得她心虚，骂声一层层加码",
             "she_does": "不解释锁的事，只说“是我锁的”，把钥匙从门缝递出去",
             "they_read": "所有人以为她认了错、要跑", "turn": "门开了人往外涌，周拦住她：“你留下写清楚”"},
            {"id": "S2", "scene": "人都出来了，林当着众人摘徽章，周把纸推给她",
             "gag": "她写的不是检讨，是一行“锁是我锁的，门是我开的”；周看完没话说",
             "she_does": "把徽章用那张纸包着放桌上", "they_read": "众人以为她要辞官谢罪",
             "turn": "周把纸折起来收走，说“门还得修”，留下修门的工具"},
        ],
        "engine": "误会来自她把“是我”说得太顺，所有人都当她认罪；误会靠她不解释越滚越大；最后炸开是她写下的那行字——认的是锁，不是错。",
        "ending": "她把徽章推过去，周把修门的工具踢到她脚边：“门还得修。”",
        "sample_scene_id": "S1",
    }


def sample_fixture():
    return {"scene_id": "S1", "prose": "林把空手摊在桌上。周握着钥匙，等他把那句承认说完。", "notes": ["使用动作而非说教。"]}


def scene_fixture(number):
    prose = {
        1: "林承认是自己锁错了门。周沉默片刻，把钥匙放进他的手心。",
        2: "城门终于打开，被困的人走了出来。林摘下徽章，周拿起修门的工具。",
    }
    return {
        "scene_id": "S%d" % number,
        "prose": prose[number],
        "new_facts": ["钥匙能够打开城门。"],
        "knowledge_updates": ["周知道林愿意承担责任。"],
        "open_threads": ["城门仍需要修理。"],
        "design_deviation": "",
    }


def review_fixture():
    return {
        "issues": [{"severity": "minor", "location": "S2", "evidence": "城门终于打开", "suggestion": "补充开门的具体动作。"}],
        "strengths": ["选择产生了明确代价。"],
        "summary": "设计与人物动机一致，可以进行文字修订。",
    }


def final_fixture():
    return {
        "prose": scene_fixture(1)["prose"] + "\n\n" + scene_fixture(2)["prose"],
        "changes": ["统一标点并保留既定结局。"],
        "unresolved": ["城门的修复留给读者想象。"],
    }


class ManualWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="fiction-contract-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run = self.root / "simulated-run"
        self.response_number = 0
        # A manual fixture must never contact a model or any other network host.
        network = mock.patch("socket.create_connection", side_effect=AssertionError("offline manual test attempted network access"))
        network.start()
        self.addCleanup(network.stop)

    def create(self, **kwargs):
        options = {"provider": "manual", "model": "manual", "max_calls": 40, "max_tokens": 2000000, "max_output_tokens": 1000}
        options.update(kwargs)
        engine.create_run(self.run, {"question": "承担责任是否值得失去职位？", "scene_count": 2, "target_chars": 1000}, **options)
        return self.state()

    def state(self):
        return engine.status(self.run)

    def response_file(self, payload):
        self.response_number += 1
        path = self.root / ("fixture-response-%03d.json" % self.response_number)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def prepare(self, task):
        engine.advance(self.run)
        pending = self.state()["pending"]
        self.assertIsNotNone(pending)
        self.assertEqual(pending["task"], task)
        return pending

    def submit(self, payload, request_id=None):
        if request_id is None:
            request_id = self.state()["pending"]["request_id"]
        engine.submit(self.run, self.response_file(payload), request_id)
        return self.state()

    def task(self, task, payload):
        self.prepare(task)
        return self.submit(payload)

    def approve(self, stage):
        engine.approve(self.run, stage, self.state()["active"][stage], note="Explicit approval of temporary simulated fixture only.")
        return self.state()

    def design_gate(self):
        self.create()
        self.task("design", design_fixture())
        self.assertEqual(self.state()["phase"], "awaiting_design_review")

    def sample_gate(self):
        self.design_gate()
        self.approve("design")
        self.task("sample", sample_fixture())
        self.assertEqual(self.state()["phase"], "awaiting_sample_review")

    def drafting(self):
        self.sample_gate()
        self.approve("sample")

    def final_gate(self):
        self.drafting()
        self.task("scene", scene_fixture(1))
        self.task("scene", scene_fixture(2))
        self.task("review", review_fixture())
        self.assertEqual(self.state()["phase"], "awaiting_final_review")

    def snapshot_artifacts(self):
        return {p: p.read_bytes() for p in (self.run / "artifacts").iterdir() if p.is_file()}

    def assert_history_unchanged(self, snapshot):
        self.assertTrue(snapshot)
        for path, content in snapshot.items():
            self.assertTrue(path.exists(), str(path))
            self.assertEqual(path.read_bytes(), content, str(path))

    def assert_rejected_without_consuming(self, payload):
        before = self.state()
        with self.assertRaises(engine.WorkflowError):
            self.submit(payload)
        after = self.state()
        for field in ("phase", "active", "approvals", "scene_cursor", "budget"):
            self.assertEqual(after[field], before[field], field)
        self.assertIsNotNone(after["pending"])
        self.assertEqual(after["pending"]["request_id"], before["pending"]["request_id"])

    def test_manual_complete_two_scene_workflow(self):
        self.create()
        initial = self.state()
        self.assertEqual(initial["schema_version"], 1)
        self.assertEqual(initial["phase"], "design_ready")
        self.assertIsNone(initial["pending"])
        self.assertEqual(initial["approvals"], {})
        request = self.prepare("design")
        self.assertEqual(self.state()["phase"], "design_ready")
        self.assertEqual(request["status"], "prepared")
        for suffix in ("json", "md"):
            self.assertTrue((self.run / "requests" / (request["request_id"] + "." + suffix)).is_file())
        self.submit(design_fixture())
        self.approve("design")
        self.task("sample", sample_fixture())
        self.approve("sample")
        for number in (1, 2):
            request = self.prepare("scene")
            self.assertEqual(request["target"], "scene_%02d" % number)
            self.submit(scene_fixture(number))
        self.assertEqual(self.state()["phase"], "review_ready")
        novel = (self.run / "novel.md").read_text(encoding="utf-8")
        self.assertIn(scene_fixture(1)["prose"], novel)
        self.assertIn(scene_fixture(2)["prose"], novel)
        self.task("review", review_fixture())
        self.assertNotIn("final", self.state()["approvals"])
        before = self.state()
        self.assertEqual(before["phase"], "awaiting_final_review")
        self.assertNotIn("final", before["approvals"])
        for target in ("design", "sample", "scene_01", "scene_02", "review", "final"):
            version = before["active"][target]
            for suffix in ("json", "md"):
                self.assertTrue((self.run / "artifacts" / (version + "." + suffix)).is_file())
        self.assertTrue(any((self.run / "responses").iterdir()))
        self.approve("final")
        after = self.state()
        self.assertEqual(after["phase"], "complete")
        self.assertEqual(after["approvals"]["final"], before["active"]["final"])
        self.assertEqual(after["budget"], before["budget"])

    def test_design_and_sample_gates_block_advance(self):
        self.design_gate()
        for stage, phase in (("design", "awaiting_design_review"), ("sample", "awaiting_sample_review")):
            with self.subTest(stage=stage):
                before = self.state()
                # A gate may be a no-op or an expected error, but cannot generate work.
                try:
                    engine.advance(self.run)
                except engine.WorkflowError:
                    pass
                after = self.state()
                self.assertEqual(after["phase"], phase)
                self.assertIsNone(after["pending"])
                self.assertEqual(after["budget"], before["budget"])
                self.assertNotIn(stage, after["approvals"])
            if stage == "design":
                self.approve("design")
                self.task("sample", sample_fixture())

    def test_modified_markdown_display_cannot_be_approved(self):
        self.design_gate()
        version = self.state()['active']['design']
        (self.run / 'artifacts' / (version + '.md')).write_text('另一份设计', encoding='utf-8')
        with self.assertRaises(engine.WorkflowError):
            engine.approve(self.run, 'design', version)
        self.assertEqual(self.state()['approvals'], {})

    def test_wrong_version_approval_does_not_pass_gate(self):
        self.sample_gate()
        before = self.state()
        with self.assertRaises(engine.WorkflowError):
            engine.approve(self.run, "sample", "sample-v999")
        after = self.state()
        self.assertEqual(after["phase"], before["phase"])
        self.assertEqual(after["approvals"], before["approvals"])

    def test_approval_requires_corresponding_gate(self):
        self.sample_gate()
        with self.assertRaises(engine.WorkflowError):
            engine.approve(self.run, "design", self.state()["active"]["design"])
        self.assertEqual(self.state()["phase"], "awaiting_sample_review")

    def test_stale_request_id_cannot_consume_new_pending(self):
        self.create()
        stale = self.prepare("design")["request_id"]
        engine.cancel(self.run)
        current = self.prepare("design")["request_id"]
        self.assertNotEqual(stale, current)
        before = self.state()
        with self.assertRaises(engine.WorkflowError):
            self.submit(design_fixture(), stale)
        self.assertEqual(self.state()["pending"]["request_id"], current)
        self.assertEqual(self.state()["budget"], before["budget"])
        self.submit(design_fixture(), current)
        with self.assertRaises(engine.WorkflowError):
            self.submit(design_fixture(), current)

    def test_invalid_design_schema_and_references_keep_pending(self):
        self.create()
        self.prepare("design")
        cases = []
        invalid = design_fixture()
        del invalid["premise"]
        cases.append(("missing required field", invalid))
        invalid = design_fixture()
        invalid["hook"] = "   "
        cases.append(("empty required string", invalid))
        invalid = design_fixture()
        invalid["characters"] = []
        cases.append(("missing characters", invalid))
        invalid = design_fixture()
        invalid["selected_id"] = "unknown"
        cases.append(("unknown candidate", invalid))
        invalid = design_fixture()
        invalid["sample_scene_id"] = "S9"
        cases.append(("unknown sample scene", invalid))
        invalid = design_fixture()
        invalid["outline"][0]["she_does"] = "  "
        cases.append(("empty outline field", invalid))
        invalid = design_fixture()
        invalid["outline"][1]["id"] = "S1"
        cases.append(("duplicate scene ID", invalid))
        invalid = design_fixture()
        invalid["outline"] = invalid["outline"][:1]
        cases.append(("wrong outline count", invalid))
        cases.append(("non-object response", []))
        for label, payload in cases:
            with self.subTest(case=label):
                self.assert_rejected_without_consuming(payload)
        self.submit(design_fixture())
        self.assertEqual(self.state()["phase"], "awaiting_design_review")

    def test_malformed_json_keeps_pending(self):
        self.create()
        request = self.prepare("design")
        path = self.root / "broken-response.json"
        path.write_text('{"premise":', encoding="utf-8")
        with self.assertRaises(engine.WorkflowError):
            engine.submit(self.run, path, request["request_id"])
        self.assertEqual(self.state()["pending"]["request_id"], request["request_id"])
        self.assertEqual(self.state()["active"], {})
        self.submit(design_fixture())

    def test_sample_must_reference_selected_sample_scene(self):
        self.design_gate()
        self.approve("design")
        self.prepare("sample")
        wrong = sample_fixture()
        wrong["scene_id"] = "S2"
        self.assert_rejected_without_consuming(wrong)
        wrong = sample_fixture()
        wrong["notes"] = "not a list"
        self.assert_rejected_without_consuming(wrong)
        self.submit(sample_fixture())

    def test_scene_must_reference_requested_outline_scene(self):
        self.drafting()
        self.prepare("scene")
        self.assert_rejected_without_consuming(scene_fixture(2))
        wrong = scene_fixture(1)
        wrong["knowledge_updates"] = [12]
        self.assert_rejected_without_consuming(wrong)
        self.submit(scene_fixture(1))
        self.assertIn("scene_01", self.state()["active"])

    def test_design_deviation_requires_explicit_human_revision(self):
        self.drafting()
        self.prepare("scene")
        before = self.state()
        changed = scene_fixture(1)
        changed["design_deviation"] = "改为周开门且无人承担代价，改变了已批准的结局。"
        with self.assertRaises(engine.WorkflowError) as raised:
            self.submit(changed)
        after = self.state()
        self.assertEqual(after["scene_cursor"], before["scene_cursor"])
        self.assertEqual(after["active"], before["active"])
        self.assertEqual(after["approvals"], before["approvals"])
        # Require an actionable signal, not a particular English/Chinese sentence.
        diagnostic = str(raised.exception).lower()
        self.assertTrue(any(term in diagnostic for term in ("design", "human", "revise", "revision", "设计", "人工", "修订", "修改")))
        self.assertNotIn("scene_01", after["active"])

    def test_budget_reserves_once_and_submission_does_not_charge(self):
        self.create()
        before = self.state()["budget"]
        request = self.prepare("design")
        reserved = copy.deepcopy(self.state()["budget"])
        self.assertEqual(reserved["calls"], before["calls"] + 1)
        self.assertGreater(request["estimated_input_tokens"], 0)
        self.assertEqual(request["reservation"], request["estimated_input_tokens"] + reserved["max_output_tokens"])
        self.assertEqual(reserved["reserved_tokens"] - before["reserved_tokens"], request["reservation"])
        try:
            engine.advance(self.run)
        except engine.WorkflowError:
            pass
        self.assertEqual(self.state()["pending"]["request_id"], request["request_id"])
        self.assertEqual(self.state()["budget"], reserved)
        self.submit(design_fixture())
        self.assertEqual(self.state()["budget"]["calls"], reserved["calls"])
        self.assertEqual(self.state()["budget"]["reserved_tokens"], reserved["reserved_tokens"])

    def test_call_budget_blocks_additional_request(self):
        self.create(max_calls=1)
        self.task("design", design_fixture())
        self.approve("design")
        before = self.state()["budget"]
        with self.assertRaises(engine.WorkflowError):
            engine.advance(self.run)
        self.assertIsNone(self.state()["pending"])
        self.assertEqual(self.state()["budget"], before)
        self.assertEqual(self.state()["phase"], "sample_ready")

    def test_token_budget_blocks_oversized_reservation(self):
        self.create(max_tokens=1)
        with self.assertRaises(engine.WorkflowError):
            engine.advance(self.run)
        after = self.state()
        self.assertIsNone(after["pending"])
        self.assertLessEqual(after["budget"]["reserved_tokens"], 1)
        self.assertEqual(after["active"], {})

    def test_cancel_preserves_budget_and_allows_new_request(self):
        self.create()
        request = self.prepare("design")
        budget = copy.deepcopy(self.state()["budget"])
        engine.cancel(self.run)
        after = self.state()
        self.assertIsNone(after["pending"])
        self.assertEqual(after["phase"], "design_ready")
        self.assertEqual(after["budget"], budget)
        self.assertTrue((self.run / "requests" / (request["request_id"] + ".json")).exists())
        replacement = self.prepare("design")
        self.assertNotEqual(replacement["request_id"], request["request_id"])
        self.assertEqual(self.state()["budget"]["calls"], budget["calls"] + 1)
        self.assertGreater(self.state()["budget"]["reserved_tokens"], budget["reserved_tokens"])

    def test_design_revision_invalidates_dependencies_and_preserves_history(self):
        self.final_gate()
        original = self.state()
        history = self.snapshot_artifacts()
        engine.revise(self.run, "design", "保留人物与结局，改进开门的阻力。")
        revised = self.state()
        self.assertEqual(revised["phase"], "design_ready")
        self.assertIsNone(revised["pending"])
        for stage in ("sample", "scene_01", "scene_02", "review", "final"):
            self.assertNotIn(stage, revised["active"])
        for stage in ("design", "sample", "final"):
            self.assertNotIn(stage, revised["approvals"])
        self.assert_history_unchanged(history)
        payload = design_fixture()
        payload["outline"][1]["scene"] = "门闩锈住，同时林必须交还徽章。"
        self.task("design", payload)
        current = self.state()
        self.assertNotEqual(current["active"]["design"], original["active"]["design"])
        self.assertEqual(current["phase"], "awaiting_design_review")
        self.assert_history_unchanged(history)
        with self.assertRaises(engine.WorkflowError):
            engine.approve(self.run, "design", original["active"]["design"])

    def test_sample_revision_invalidates_downstream_but_preserves_design(self):
        self.final_gate()
        self.approve("final")
        original = self.state()
        history = self.snapshot_artifacts()
        engine.revise(self.run, "sample", "缩短句子，保留人物动机。")
        revised = self.state()
        self.assertEqual(revised["phase"], "sample_ready")
        self.assertEqual(revised["active"]["design"], original["active"]["design"])
        self.assertEqual(revised["approvals"]["design"], original["approvals"]["design"])
        for stage in ("scene_01", "scene_02", "review", "final"):
            self.assertNotIn(stage, revised["active"])
        for stage in ("sample", "final"):
            self.assertNotIn(stage, revised["approvals"])
        self.assert_history_unchanged(history)
        self.task("sample", sample_fixture())
        self.assertNotEqual(self.state()["active"]["sample"], original["active"]["sample"])
        self.assertEqual(self.state()["phase"], "awaiting_sample_review")
        self.approve("sample")
        self.assertEqual(self.prepare("scene")["target"], "scene_01")
        self.assert_history_unchanged(history)

    def test_cancel_final_revision_keeps_prior_final_artifact(self):
        self.final_gate()
        original = self.state()
        history = self.snapshot_artifacts()
        feedback = "只统一引号，不改变已批准的情节。"
        engine.revise(self.run, "final", feedback)
        request = self.prepare("final_edit")
        self.assertIn(feedback, request["prompt"])
        for paragraph in final_fixture()["prose"].split("\n\n"):
            self.assertIn(paragraph, request["prompt"])
        budget = copy.deepcopy(self.state()["budget"])
        engine.cancel(self.run)
        self.assertEqual(self.state()["active"]["final"], original["active"]["final"])
        self.assertEqual(self.state()["phase"], "final_edit_ready")
        self.assertEqual(self.state()["budget"], budget)
        self.assert_history_unchanged(history)

    def test_final_edit_requires_explicit_revision_and_fresh_optional_approval(self):
        self.final_gate()
        original = self.state()
        history = self.snapshot_artifacts()
        self.assertNotIn("final", original["approvals"])
        self.approve("final")
        engine.revise(self.run, "final", "只润色文字，不更改已批准的设计。")
        self.assertNotIn("final", self.state()["approvals"])
        self.prepare("final_edit")
        invalid = final_fixture()
        invalid["changes"] = "not a list"
        self.assert_rejected_without_consuming(invalid)
        self.submit(final_fixture())
        revised = self.state()
        self.assertEqual(revised["phase"], "awaiting_final_review")
        self.assertNotEqual(revised["active"]["final"], original["active"]["final"])
        self.assertNotIn("final", revised["approvals"])
        for stage in ("design", "sample"):
            self.assertEqual(revised["active"][stage], original["active"][stage])
            self.assertEqual(revised["approvals"][stage], original["approvals"][stage])
        self.assert_history_unchanged(history)
        with self.assertRaises(engine.WorkflowError):
            engine.approve(self.run, "final", original["active"]["final"])
        self.approve("final")
        self.assertEqual(self.state()["phase"], "complete")

    def test_review_schema_failure_does_not_consume_pending(self):
        self.drafting()
        self.task("scene", scene_fixture(1))
        self.task("scene", scene_fixture(2))
        self.prepare("review")
        invalid = review_fixture()
        invalid["issues"][0]["severity"] = "unknown"
        self.assert_rejected_without_consuming(invalid)
        self.submit(review_fixture())
        self.assertEqual(self.state()["phase"], "awaiting_final_review")
        self.assertNotIn("final", self.state()["approvals"])

    def test_explicit_upstream_revision_during_drafting_invalidates_approvals(self):
        self.drafting()
        self.assertIsNone(self.state()["pending"])
        engine.revise(self.run, "design", "发现核心动机需要人工重新裁定，暂停正文。")
        self.assertEqual(self.state()["phase"], "design_ready")
        self.assertEqual(self.state()["active"], {})
        self.assertEqual(self.state()["approvals"], {})
        self.assertEqual(self.state()["scene_cursor"], 0)

    def test_revision_is_not_allowed_with_pending_request(self):
        self.create()
        request = self.prepare("design")
        with self.assertRaises(engine.WorkflowError):
            engine.revise(self.run, "design", "尚有待处理请求。")
        self.assertEqual(self.state()["pending"]["request_id"], request["request_id"])

    def test_revision_limit_is_three_per_stage(self):
        self.design_gate()
        for number in range(3):
            engine.revise(self.run, "design", "第%d次模拟设计修订。" % (number + 1))
            self.task("design", design_fixture())
        before = self.state()
        with self.assertRaises(engine.WorkflowError):
            engine.revise(self.run, "design", "第四次修订应被拒绝。")
        self.assertEqual(self.state()["phase"], before["phase"])
        self.assertEqual(self.state()["active"], before["active"])


if __name__ == "__main__":
    unittest.main()
