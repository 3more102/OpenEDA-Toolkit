import json
import tempfile
import unittest
from pathlib import Path
from openeda.provenance import build_run_manifest, write_run_manifest

class ProvenanceTests(unittest.TestCase):
    def test_run_manifest_has_hash_and_version(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'project.json'; p.write_text('{"name":"x"}\n')
            m=build_run_manifest(p)
            self.assertEqual(m['schema'],'openeda-run-manifest-v1')
            self.assertEqual(len(m['config_sha256']),64)
            out=write_run_manifest(p,Path(td)/'run.json')
            self.assertTrue(out.exists())
            self.assertEqual(json.loads(out.read_text())['config_sha256'],m['config_sha256'])

if __name__=='__main__': unittest.main()
