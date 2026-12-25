"""A real subprocess with a controlled stand-in for KLayout's output behavior."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from openeda.gds import StreamoutConfig, run_streamout


class StreamoutOutputTests(unittest.TestCase):
    def test_stale_output_preserved_but_never_marked_success(self):
        for mode in ('skip', 'empty', 'error'):
            with self.subTest(mode=mode):
                result, contents = self.run_fixture(mode)
                self.assertFalse(result['success'])
                self.assertEqual(contents, b'prior output')

    def test_fresh_output_replaces_previous(self):
        result, contents = self.run_fixture('new')
        self.assertTrue(result['success'])
        self.assertEqual(contents, b'new output')

    def run_fixture(self, mode):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exe = root / 'klayout'
            exe.write_text(f'#!{sys.executable}\nimport ast, pathlib, sys\n'
                           f'mode = {mode!r}\n'
                           'tree = ast.parse(pathlib.Path(sys.argv[-1]).read_text())\n'
                           'for node in ast.walk(tree):\n'
                           '    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "write":\n'
                           '        if mode != "skip":\n'
                           '            pathlib.Path(ast.literal_eval(node.args[0])).write_bytes(b"" if mode == "empty" else b"new output")\n'
                           'sys.exit(1 if mode == "error" else 0)\n')
            exe.chmod(0o755)
            previous = root / 'final.gds'
            previous.write_bytes(b'prior output')
            cfg = StreamoutConfig('unused.def', [], str(previous), [], str(root/'build'))
            with patch.dict(os.environ, {'PATH': str(root)}):
                result = run_streamout(cfg)
            return result, previous.read_bytes()


if __name__ == '__main__':
    unittest.main()
