from __future__ import annotations

import unittest

from weme_assistant.risk import assess_risk, decide_action
from weme_assistant.types import ReplyRequest


class RiskTests(unittest.TestCase):
    def test_high_risk_blocks_auto_send(self) -> None:
        request = ReplyRequest(contact_name="张三", latest_inbound="帮我转账一下", source_app="wechat", window_title="张三")
        assessment = assess_risk(request, "我来保证没问题")
        decision = decide_action("hybrid", assessment)
        self.assertEqual(assessment.level, "high")
        self.assertEqual(decision.action, "block")

    def test_low_risk_auto_send(self) -> None:
        request = ReplyRequest(contact_name="张三", latest_inbound="今天见面吗", source_app="wechat", window_title="张三")
        assessment = assess_risk(request, "可以，晚点见")
        decision = decide_action("auto", assessment)
        self.assertEqual(assessment.level, "low")
        self.assertEqual(decision.action, "auto_send")


if __name__ == "__main__":
    unittest.main()
