import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))

import export_recomplauncher_trophies as exporter  # noqa: E402


def build_fake_trp(entries):
    """Create a minimal PS3 TROPHY.TRP archive with the given (name, data_bytes) files."""
    names = []
    offset = 0x40 + 64 * len(entries)
    blobs = []
    header_entries = bytearray()
    for name, data in entries:
        raw_name = name.encode('ascii')[:32].ljust(32, b'\x00')
        header_entries += raw_name + struct.pack('>QQI12x', offset, len(data), 0)
        blobs.append(data)
        offset += len(data)
        names.append(name)
    header = struct.pack('>IIQII40x', 0xDCA24D00, 1, 0x40 + 0x40 * len(entries), len(entries), 0x40)
    return header + bytes(header_entries) + b''.join(blobs)


class ExportRecompLauncherTrophiesTests(unittest.TestCase):
    def test_exports_ps3_native_json_omitting_platinum_and_marking_dlc_bonus(self):
        sfm = (
            b'<trophyconf version="1.1">'
            b'<trophy id="000" ttype="P" pid="-1"><name>Plat</name><detail>All done</detail></trophy>'
            b'<trophy id="001" ttype="B" pid="000"><name>First Step</name><detail>Clear map 1</detail></trophy>'
            b'<trophy id="002" ttype="S" pid="000"><name>Halfway</name><detail>Reach level 100</detail></trophy>'
            b'<trophy id="003" ttype="G" pid="000"><name>Overlord</name><detail>Beat story</detail></trophy>'
            b'<trophy id="056" ttype="B" gid="001" pid="-1"><name>Extra</name><detail>DLC stage</detail></trophy>'
            b'</trophyconf>'
        )
        png = b'\x89PNG\r\n\x1a\nfake'
        trp_bytes = build_fake_trp([('TROP_01.SFM', sfm), ('TROP001.PNG', png), ('TROP056.PNG', png)])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            trp = root / 'TROPHY.TRP'
            out = root / 'disgaea-d2-recomp-windows.json'
            icons = root / 'icons'
            trp.write_bytes(trp_bytes)
            payload = exporter.export_trophies(trp, out, icons_dir=icons)
            saved = json.loads(out.read_text(encoding='utf-8'))
            self.assertEqual(saved, payload)
            self.assertEqual(saved['format'], 1)
            self.assertEqual(saved['game'], 'disgaea-d2-recomp-windows')
            self.assertEqual(saved['source'], 'native')
            self.assertEqual(saved['console'], 'ps3')
            ids = [a['id'] for a in saved['achievements']]
            self.assertEqual(ids, [1, 2, 3, 56])
            self.assertEqual([a['points'] for a in saved['achievements'][:3]], [10, 25, 50])
            self.assertNotIn('bonus', saved['achievements'][0])
            self.assertTrue(saved['achievements'][3]['bonus'])
            self.assertEqual((icons / '1.png').read_bytes(), png)
            self.assertEqual((icons / '56.png').read_bytes(), png)
            self.assertFalse((icons / '0.png').exists())


if __name__ == '__main__':
    unittest.main()
