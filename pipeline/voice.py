"""Voice track for the main clip: the kept segments with 12 ms fades at every cut, high-pass, denoise, a gentle expander
between words, compression, a limiter, and -14 LUFS. Faded out at voice_end. Writes build/voice.wav.
  python3 voice.py"""
import os, subprocess, re
from plan import SEGS, VOICE_END, a2e, src, PROJECT_DIR, CLIP_LEN
B = lambda *a: os.path.join(PROJECT_DIR, 'build', *a)

def lufs(path):
    o = subprocess.run(['ffmpeg', '-hide_banner', '-i', path, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float([l for l in o.splitlines() if l.strip().startswith('I:')][-1].split()[1])

parts, labels = [], []
for i, (a, b) in enumerate(SEGS):
    d = b - a
    parts.append(f'[0:a]atrim={a:.4f}:{b:.4f},asetpts=PTS-STARTPTS,afade=t=in:d=0.012,afade=t=out:st={d - 0.012:.4f}:d=0.012[s{i}]'); labels.append(f'[s{i}]')
fe = a2e(VOICE_END)
fg = ';'.join(parts) + ';' + ''.join(labels) + f'concat=n={len(SEGS)}:v=0:a=1,highpass=f=80,afftdn=nr=22:nf=-58:tn=1,afade=t=out:st={fe:.3f}:d=0.15[v]'
os.makedirs(B(), exist_ok=True)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src('mic'), '-filter_complex', fg, '-map', '[v]', '-ar', '48000', '-ac', '1', B('voice_pre.wav')], check=True)
# raise to roughly speech level first so the expander threshold sits between hiss and words
pre = lufs(B('voice_pre.wav')); g1 = -16 - pre
chain = lambda g2: (f'volume={g1:.1f}dB,agate=threshold=0.025:ratio=3:range=0.2:attack=6:release=200:knee=2.5,'
                    f'acompressor=threshold=-20dB:ratio=3:attack=5:release=120:knee=4,volume={g2:.1f}dB,alimiter=limit=0.8:attack=3:release=60:level=disabled')
g2 = 6.0
for _ in range(3):   # converge on -14 LUFS
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', B('voice_pre.wav'), '-af', chain(g2), '-ar', '48000', B('voice.wav')], check=True)
    l = lufs(B('voice.wav'))
    if abs(l + 14) < 0.4: break
    g2 += -14 - l
import soundfile as sf, numpy as np
a, sr = sf.read(B('voice.wav')); n = int(round(CLIP_LEN * sr))      # exactly the clip's length, so the template's clip duration = video duration
a = a[:n] if len(a) >= n else np.concatenate([a, np.zeros(n - len(a))]); sf.write(B('voice.wav'), a, sr, subtype='PCM_16')
print(f'voice.wav: {l:.1f} LUFS (input {pre:.1f}), {len(a) / sr:.4f} s')
