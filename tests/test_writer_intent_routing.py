"""Everyday request phrases as a fallback for automatic routing."""
import unittest

from writehub.kernel.registry import route_task


class WriterIntentRoutingTests(unittest.TestCase):
    def test_recipient_and_requested_action(self):
        prompts = {
            "给妈妈发条消息，说我今晚晚点回去，别等我吃饭。": "发条消息",
            "帮我给同事回一句，明天下午再对一次稿。": "回一句",
            "请给邻居发一条短信，问问快递是否送到了。": "发一条短信",
            "请帮我给小林回复一句话，告诉他我到门口了。": "回复一句话",
        }
        for prompt, action in prompts.items():
            with self.subTest(prompt=prompt):
                result = route_task(prompt)
                self.assertEqual(result["domain_id"], "everyday_writing")
                self.assertEqual(result["matched_terms"], [action])

    def test_genre_channel_and_explicit_domain_still_win(self):
        prompt = "给妈妈发条消息，说我晚点回家。"
        self.assertEqual(route_task("写一段小说对白，主角说：“" + prompt + "”")["domain_id"], "novel_male")
        self.assertEqual(route_task(prompt, channel="patent_ip_spec")["domain_id"], "patent_ip_spec")
        result = route_task(prompt, explicit_domain="screenplay_stage", channel="patent_ip_spec")
        self.assertEqual((result["domain_id"], result["matched_by"]), ("screenplay_stage", "explicit"))

    def test_description_or_interface_label_is_not_a_message_request(self):
        for text in ("她在门边站了一会儿，给妈妈发条消息。", "给用户发消息按钮配一个图标。", "准备明天下午的内容。"):
            with self.subTest(text=text):
                self.assertEqual(route_task(text)["matched_by"], "default_fallback")

    def test_offer_and_closing_purchase_instruction_select_product_review(self):
        for pitch in ("省下 80% 的整理时间，赶紧下单吧。", "今天直发，到手价 39 元。立即购买！"):
            with self.subTest(pitch=pitch):
                result = route_task(pitch)
                self.assertEqual(result["domain_id"], "ecommerce_listing")
                self.assertIn("ad_law_cn", result["profile"]["default_packs"])

    def test_purchase_mention_preserves_the_requested_form(self):
        reminder = "给妈妈发条消息，省下 80% 的整理时间，赶紧下单吧。"
        self.assertEqual(route_task(reminder)["domain_id"], "everyday_writing")
        fiction = "续写小说对白：“省下 80% 的整理时间，赶紧下单吧。”"
        self.assertEqual(route_task(fiction)["domain_id"], "novel_male")
        for draft in ("我昨天就下单了，怎么还没发货？", "客服一直催我赶紧下单。", "省下 80% 的整理时间。"):
            with self.subTest(draft=draft):
                self.assertEqual(route_task(draft)["matched_by"], "default_fallback")
