"""Convert zero-based CFR picture cues to exact sample positions and nearest beats."""
import argparse,csv,json,sys
from fractions import Fraction as F
from pathlib import Path
def grid(spec):
    hz=spec['sample_rate']
    fps,bpm=map(lambda k:F(str(spec[k])),('fps','bpm'))
    n,r=spec['frames'],spec['reveal']
    if fps<=0 or bpm<=0 or not all(type(v)==int for v in (hz,n,r)) or hz<=0 or not 0<r<n:
        raise ValueError('Check fps, frame count, sample rate, BPM and reveal')
    cuts=[row[0] for row in spec['shots']]
    if not cuts or sorted(set(cuts))!=cuts or cuts[0]!=0:
        raise ValueError('Shots must start at zero and increase')
    events=spec['shots']+spec.get('accents',[])
    if r not in [row[0] for row in events]:raise ValueError('Missing reveal cue')
    beat=fps*60/bpm
    yield ['label','frame0','blender','end_exclusive','seconds','sample','nearest_beat','offset_ms','role']
    for i,(frame,name) in sorted(enumerate(events),key=lambda p:p[1][0]):
        if type(frame)!=int or not 0<=frame<n:raise ValueError(f'Bad frame {frame}')
        near=round((frame-r)/beat)
        diff=(frame-r-near*beat)*1000/fps
        yield [name,frame,frame+1,(cuts+[n])[i+1] if i<len(cuts) else '',
               f'{float(frame/fps):.6f}',round(frame*hz/fps),near,f'{float(diff):.3f}',
               'reveal' if frame==r else ('cut' if i<len(cuts) else 'accent')]
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec',type=Path)
    args=parser.parse_args()
    rows=list(grid(json.loads(args.spec.read_text(encoding='utf-8'))))
    csv.writer(sys.stdout).writerows(rows)
