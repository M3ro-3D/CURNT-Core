"""Regression contracts for the rc8 scope and timezone changes."""
import ast
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'curnt' / 'web_post_system.py'
TEXT = SOURCE.read_text(encoding='utf-8')

class ScopeAndTimezoneContracts(unittest.TestCase):
    def test_syntax(self):
        ast.parse(TEXT)

    def test_global_config_requires_system_scope(self):
        self.assertIn('global_write_authorized = "system" in save_scopes', TEXT)
        self.assertIn('global_text = prepare_global_text(', TEXT)
        self.assertIn('system_scope=global_write_authorized', TEXT)
        self.assertIn('existing_global_text = CONFIG_PATH.read_text(encoding="utf-8")', TEXT)

    def test_timezone_is_after_global_write(self):
        self.assertLess(TEXT.index('write_if_changed(CONFIG_PATH, global_text)'),
                        TEXT.index('request_system_timezone(requested_timezone)'))

    def test_gpio_validation_is_before_display_save(self):
        self.assertLess(TEXT.index('conflicts = node_hardware_gpio_conflicts(candidate_hardware)'),
                        TEXT.index('canonical_display_cfg = save_display_config('))

if __name__ == '__main__':
    unittest.main(verbosity=2)
