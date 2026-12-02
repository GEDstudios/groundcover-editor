"""Word-level transcript of the mic track, with pauses, using the Parakeet model (sherpa-onnx; downloaded from GitHub
releases once, ~600 MB, because Hugging Face is often unreachable). Writes build/words.json and prints the script.
  python3 transcribe.py                 (reads sources.mic from project.json)
  python3 transcribe.py some.wav out.json"""
import os, sys, json, subprocess, numpy as np
MODEL_URL = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8.tar.bz2'
MDIR = os.path.expanduser('~/.cache/gc-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8/')

def ensure_model():
    if os.path.exists(MDIR + 'tokens.txt'): return
    os.makedirs(os.path.dirname(MDIR.rstrip('/')), exist_ok=True)
    subprocess.run(f'cd {os.path.dirname(MDIR.rstrip("/"))} && curl -sSL {MODEL_URL} | tar xj', shell=True, check=True)

def transcribe(wav, out_json):
    import sherpa_onnx, soundfile as sf
    ensure_model()
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=MDIR + 'encoder.int8.onnx', decoder=MDIR + 'decoder.int8.onnx',
        joiner=MDIR + 'joiner.int8.onnx', tokens=MDIR + 'tokens.txt', model_type='nemo_transducer', num_threads=os.cpu_count() or 2)
    audio, sr = sf.read(wav, dtype='float32')
    CH = 20 * sr; words = []; start = 0
    while start < len(audio):
        end = min(len(audio), start + CH)
        if end < len(audio):   # cut at the quietest 50 ms of the last 4 s
            seg = audio[end - 4 * sr:end]; w = int(0.05 * sr)
            end = end - 4 * sr + int(np.argmin(np.convolve(seg ** 2, np.ones(w), 'valid'))) + w // 2
        s = rec.create_stream(); s.accept_waveform(sr, audio[start:end]); rec.decode_stream(s)
        off = start / sr; cur = None
        for tok, t in zip(s.result.tokens, s.result.timestamps):
            if tok.startswith(' ') or cur is None:
                if cur: words.append(cur)
                cur = {'w': tok.strip(), 't0': round(off + t, 3), 't1': round(off + t + 0.08, 3)}
            else: cur['w'] += tok; cur['t1'] = round(off + t + 0.08, 3)
        if cur: words.append(cur)
        start = end
    json.dump(words, open(out_json, 'w'), indent=0)
    return words, audio, sr

def silences(audio, sr, min_len=0.18):
    """real pauses from the audio energy (token end times run short): [(t0, t1)]"""
    h = int(0.01 * sr); n = len(audio) // h
    db = 20 * np.log10(np.sqrt((audio[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-12)
    thr = np.percentile(db, 10) + 12; q = db < thr; out = []; i = 0
    while i < n:
        if q[i]:
            j = i
            while j < n and q[j]: j += 1
            if (j - i) * 0.01 >= min_len: out.append((round(i * 0.01, 2), round(j * 0.01, 2)))
            i = j
        else: i += 1
    return out

if __name__ == '__main__':
    if len(sys.argv) > 2: wav, out = sys.argv[1], sys.argv[2]
    else:
        from plan import src, PROJECT_DIR
        os.makedirs(os.path.join(PROJECT_DIR, 'build'), exist_ok=True)
        wav = os.path.join(PROJECT_DIR, 'build', 'mic16k.wav'); out = os.path.join(PROJECT_DIR, 'build', 'words.json')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src('mic'), '-ar', '16000', '-ac', '1', wav], check=True)
    words, audio, sr = transcribe(wav, out)
    sil = silences(audio, sr)
    json.dump(sil, open(out.replace('words.json', 'silences.json') if 'words.json' in out else out + '.silences.json', 'w'))
    line, prev = '', None
    for w in words:
        if prev is not None and w['t0'] - prev > 0.5: line += f' [{w["t0"] - prev:.1f}s]'
        if not line or (prev and w['t0'] - prev > 0.5): line += f'\n{w["t0"]:6.2f}  '
        line += w['w'] + ' '; prev = w['t1']
    print(line)
    print('\nreal silences >= 0.18 s:', ' '.join(f'{a:.2f}-{b:.2f}' for a, b in sil))
