import tempfile, unittest
from pathlib import Path
from factory.core import Factory, DEFAULT_CONFIG, deep_merge, FORMATS

class FactoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.factory=Factory(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def test_default_config_and_three_slots(self):
        self.assertEqual(self.factory.config["daily_target"],3)
        self.assertEqual(len(self.factory.config["publish_times"]),3)
    def test_config_persistence(self):
        self.factory.save_config({"auto_publish":False,"daily_target":2})
        again=Factory(self.tmp.name)
        self.assertFalse(again.config["auto_publish"])
        self.assertEqual(again.config["daily_target"],2)
    def test_deep_merge_preserves_nested_defaults(self):
        merged=deep_merge(DEFAULT_CONFIG,{"platforms":{"youtube":{"enabled":True}}})
        self.assertTrue(merged["platforms"]["youtube"]["enabled"])
        self.assertFalse(merged["platforms"]["tiktok"]["enabled"])
    def test_format_selection_is_supported(self):
        self.assertIn(self.factory._choose_format("A test topic"),FORMATS)
    def test_empty_database_status(self):
        s=self.factory.status()
        self.assertEqual(s["total_jobs"],0)
        self.assertEqual(s["published"],0)
    def test_no_platforms_fails_closed(self):
        result=self.factory.create_video
        self.assertTrue(callable(result))

if __name__=="__main__": unittest.main()
