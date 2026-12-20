import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".agents/skills/tinydu"))
import wiki


class Navigation(unittest.TestCase):
    def test_duplicate(self):
        with self.assertRaises(RuntimeError):
            wiki.unique([{"title": "A"}] * 2, "title", "A")

    @patch.dict(os.environ, {}, clear=True)
    @patch.object(wiki, "listing", return_value=[{"name": "TinyDu", "visibility": "public"}])
    def test_public(self, listing):
        with self.assertRaises(RuntimeError):
            wiki.space_id()

    @patch.object(wiki, "call", return_value={"has_more": True})
    def test_partial(self, call):
        with self.assertRaises(RuntimeError):
            wiki.listing("node")

    def test_shortcut(self):
        with self.assertRaises(RuntimeError):
            wiki.children("1", {"node_type": "shortcut"})

    @patch.object(wiki, "space_id", return_value="1")
    @patch.object(wiki, "call")
    @patch.object(sys, "argv", ["wiki.py", "outline", "论文", "模板"])
    def test_outline(self, call, space):
        node = dict(space_id="1", node_type="origin", obj_type="docx", has_child=True)
        call.side_effect = [
            {"nodes": [dict(node, title="论文", node_token="parent")]},
            {"nodes": [dict(node, title="模板", obj_token="doc")]},
            {"document": {"content": "摘要"}},
        ]
        with patch("builtins.print") as output:
            wiki.main()
        output.assert_called_once_with("摘要")
        self.assertIn("parent", call.call_args_list[1].args)
        self.assertEqual(call.call_args.args[-2:], ("--scope", "outline"))
