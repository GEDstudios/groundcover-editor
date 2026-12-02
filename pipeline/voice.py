"""Voice track for the main clip: the kept segments with 12 ms fades at every cut and a plain gain. Nothing else.
The editor template already cleans every clip once (80 Hz high-pass, a little less mud and more clarity, 2.5:1 on the
loudest words, up to 6 dB less hiss between words, -14 LUFS, limiter). Processing here as well (denoise, gate,
compressor) doubles it and makes the voice sound watery and pumped, so don't.
The gain brings the voice near -22 LUFS without passing -1.5 dBFS peaks, so the template's levelling stays inside
its +24 dB range. The file is exactly the clip's length. Writes build/voice.wav.
  python3 voice.py"""
import os, subprocess, json
import numpy as np, soundfile as sf
from plan import SEGS, VOICE_END, a2e, src, PROJECT_DIR, CLIP_LEN
B = lambda *a: os.path.join(PROJECT_DIR, 'build', *a)

def measure(path):
    o = subprocess.run(['ffmpeg', '-hide_banner', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    I = float([l for l in o.splitlines() if l.strip().startswith('I:')][-1].split()[1])
    P = float([l for l in o.splitlines() if l.strip().startswith('Peak:')][-1].split()[1])
    return I, P

parts, labels = [], []
for i, (a, b) in enumerate(SEGS):
    d = b - a
    parts.append(f'[0:a]atrim={a:.4f}:{b:.4f},asetpts=PTS-STARTPTS,afade=t=in:d=0.012,afade=t=out:st={d - 0.012:.4f}:d=0.012[s{i}]'); labels.append(f'[s{i}]')
fe = a2e(VOICE_END)
fg = ';'.join(parts) + ';' + ''.join(labels) + f'concat=n={len(SEGS)}:v=0:a=1,afade=t=out:st={fe:.3f}:d=0.15[v]'
os.makedirs(B(), exist_ok=True)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src('mic'), '-filter_complex', fg, '-map', '[v]', '-ar', '48000', '-ac', '1', '-c:a', 'pcm_f32le', B('voice_cut.wav')], check=True)
I, P = measure(B('voice_cut.wav'))
gain = min(-22 - I, -1.5 - P)
a, sr = sf.read(B('voice_cut.wav')); a = a * 10 ** (gain / 20)
n = int(round(CLIP_LEN * sr)); a = a[:n] if len(a) >= n else np.concatenate([a, np.zeros(n - len(a))])
sf.write(B('voice.wav'), a, sr, subtype='PCM_24')
print(f'voice.wav: input {I:.1f} LUFS / peak {P:.1f} dBFS, gain {gain:+.1f} dB -> {I + gain:.1f} LUFS, {len(a) / sr:.4f} s (template levels it to -14)')
