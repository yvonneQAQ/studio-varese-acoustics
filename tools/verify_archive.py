"""Offline integrity and raw-sample verification; never connects to hardware."""
from pathlib import Path
import hashlib,json
import numpy as np
from scipy.io import wavfile
ROOT=Path(__file__).resolve().parent.parent
manifest=ROOT/'CHECKSUMS.sha256'
entries=[line.split('  ',1) for line in manifest.read_text().splitlines() if line]
for expected,relative in entries:
 p=ROOT/relative
 if hashlib.sha256(p.read_bytes()).hexdigest()!=expected:raise SystemExit(f'Checksum mismatch: {relative}')
p=ROOT/'output/studio_rir_six_positions_2026-12-07'
d=json.loads((p/'analysis_data.json').read_text())
assert len(d['records'])==34 and len(d['pairs'])==12
assert sum(r['primary_latest_two'] for r in d['records'])==24
assert len({r['uuid'] for r in d['records']})==34
for r in d['records']:
 q=p/r['raw_npz']
 assert hashlib.sha256(q.read_bytes()).hexdigest()==r['npz_sha256']
 with np.load(q) as z:
  x=z['ir'];fs=int(z['sample_rate'])
  assert fs==48000 and len(x)==131072 and np.isfinite(x).all()
  assert int(np.argmax(abs(x)))==r['ir_metrics']['peak_index']
  assert len(z['frequency_hz'])==len(z['magnitude_db'])==len(z['phase_deg'])
  rate,w=wavfile.read(q.with_name(q.stem+'_ir.wav'))
  assert rate==fs and w.ndim==1 and np.array_equal(w,x.astype(np.float32))
noise=json.loads((ROOT/'output/studio_noise_four_rounds_2026-12-07/all_rounds.json').read_text())
assert len(noise['rounds'])==4 and noise['all_formal_nc_verdicts'] is None
print(f'PASS: {len(entries)} file hashes, 34 exact NPZ/WAV pairs, 12 paths, 24 primary records, four provisional noise rounds.')
