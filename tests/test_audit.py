import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from ma_ice_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for text in ('We validate Morocco ICE.', 'Moroccan ICE verification works.',
                     "Identifiant Commun de l'Entreprise checking works.", 'Check ICE'):
            self.assertEqual(claims(text), (True, False), text)
        self.assertEqual(claims('We do not validate ICE.'), (False, True))
        self.assertEqual(claims('No ICE checking; verify ICE.'), (True, True))
        self.assertEqual(claims(prose('```python\nvalidate ICE\n```\n~~~\ncheck ICE\n~~~')), (False, False))
        self.assertEqual(claims('Check the ice in the glass.'), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.ma.ice\nstdnum.ma.ice.validate(x)',
                       'import stdnum.ma.ice as p\np.is_valid(x)',
                       'from stdnum.ma import ice as p\np.is_valid(x)',
                       'from stdnum.ma.ice import validate as check\ncheck(x)',
                       'from custom import is_valid_ice\nis_valid_ice(x)',
                       'obj.check_ice(x)', 'verify_ice(x)', 'validate_morocco_ice(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.ma.ice import validate\nvalidate = other\nvalidate(x)',
                       'from stdnum.ma import ice\nice: object = other\nice.validate(x)',
                       'from stdnum.ma.ice import validate as validate_ice\nvalidate_ice = other\nvalidate_ice(x)',
                       'def validate(x): pass\nvalidate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate ICE.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.ma.ice import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'ma_ice_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-ice-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'app.py').write_text('from stdnum.ma.ice import is_valid\nis_valid(x)\n')
            (root / 'README.md').write_text('It does not validate ICE.\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-ice-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run([sys.executable, '-m', 'ma_ice_validation_claim_audit', 'audit', str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        result = subprocess.run([sys.executable, '-m', 'ma_ice_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_ice(self):
        from stdnum.ma import ice
        from stdnum.exceptions import InvalidChecksum, InvalidFormat, InvalidLength
        for name in ('validate', 'is_valid', 'compact', 'format'):
            self.assertTrue(callable(getattr(ice, name)))
        self.assertFalse(hasattr(ice, 'calc_check_digit'))
        for value, expected in (('001561191000066', '001561191000066'),
                                ('00 21 36 09 30 00 040', '002136093000040'),
                                ('  001561191000066  ', '001561191000066'),
                                ('000000000000000', '000000000000000'),
                                ('123456789012333', '123456789012333')):
            with self.subTest(value=value):
                self.assertEqual(ice.validate(value), expected)
                self.assertTrue(ice.is_valid(value))
                self.assertEqual(int(expected) % 97, 0)
        self.assertEqual(ice.compact('  001-561  '), '001-561')
        self.assertEqual(ice.format('123'), '000000000000123')
        self.assertEqual(ice.format(''), '000000000000000')
        for error, values in ((InvalidChecksum, ('001561191000065', '000000000000001', '123456789012345')),
                              (InvalidLength, ('12345', '', '0015611910000660', '001-561-191-000-066')),
                              (InvalidFormat, ('00156119100006A',))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        ice.validate(value)
                    self.assertFalse(ice.is_valid(value))


if __name__ == '__main__':
    unittest.main()
