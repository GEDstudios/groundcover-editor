"""Product Page version: the clip alone (no intro, music or outro), from the compositor chunks plus a head and tail
rendered here, with the template's cleaned voice (build/clean_voice.wav, made by `template.py cleanvoice` when
missing, so it always follows this project's voice cuts).   python3 pp.py"""
import sys
sys.argv = [sys.argv[0], 'noop']
from render_seg import *

def part(path, frames, clip0):
    s_ = Sources(e2a((frames[0] - clip0) / FPS)); enc = encoder(path)
    for F in frames: enc.stdin.write(comp_frame(s_, F - clip0).tobytes())
    enc.stdin.close(); enc.wait(); s_.close()

bd = bounds(); c0 = bd['clip0']; n = int(round(PJ['segments'][-1][1] * FPS)); a, b = bd['tpl_a'], bd['tpl_b']
part(B('pp_head.mp4'), range(c0, a), c0)
part(B('pp_tail.mp4'), range(b, c0 + n), c0)
lst = ["file 'pp_head.mp4'"] + [f"file 'segs/seg_{c:03d}.mp4'" for c in range(a // SEG, b // SEG)] + ["file 'pp_tail.mp4'"]
open(B('pp_list.txt'), 'w').write('\n'.join(lst) + '\n')
voice = B('clean_voice.wav')
if not os.path.exists(voice) or os.path.getmtime(voice) < os.path.getmtime(B('voice.wav')):
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'template.py'), 'cleanvoice'], check=True)
out = os.path.join(PROJECT_DIR, PJ.get('output_name', 'groundcover.mp4').replace('Youtube', 'Product Page'))
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', B('pp_list.txt'), '-i', voice,
                '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-shortest', '-movflags', '+faststart', out], check=True)
print('built', out)
