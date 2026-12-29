"""Create SDR display-domain .cube looks, or test the transform. No network, no media input."""
import argparse
from itertools import product
from pathlib import Path
from math import isfinite, exp

LOOKS = ("natural", "cinema")
def smooth(a,b,x):
    x=max(0.,min(1.,(x-a)/(b-a)))
    return x*x*(3.-2.*x)

def grade(rgb,look,strength=1.0):
    if look not in LOOKS or not 0<=strength<=1 or not all(0<=c<=1 for c in rgb):
        raise ValueError("expected SDR RGB, a valid look and normalized strength")
    r,g,b=rgb
    t=float(look=="cinema")
    y=.2126*r+.7152*g+.0722*b
    u=4*y*(1-y)
    cool=smooth(.015,.23,b-r)*smooth(0,.14,b-g)
    v=y+u*((y-.45)*(.135+.09*t)+.021+.008*t)-cool*(.015+.022*t)*u
    lift=.76*(1.-smooth(.04,.32,y))
    v=(1-lift)*v+lift*1.04*y
    sat=1+(.27+.15*t)*(1-smooth(.18,.76,max(rgb)-min(rgb)))+cool*.14
    k=smooth(.2,.78,y)
    d=[(c-y)*sat+u*((1-k)*a+k*h)*(.45+1.15*t)
       for c,a,h in zip(rgb,(-.006,.002,.010),(.018,.006,-.009))]
    # Compress the whole chroma vector together near the gamut boundary.
    q=max(max(d)/max(1.-v,.00001),-min(d)/max(v,.00001))
    m=1. if q<=.76 else (.76+.24*(1.-exp(-(q-.76)/.24)))/q
    return tuple((1-strength)*c+strength*min(1.,max(0.,v+m*x)) for c,x in zip(rgb,d))

def cube(look,size,strength):
    yield 'TITLE "Campus SDR %s %.3f"\n'% (look,strength)
    yield 'LUT_3D_SIZE %d\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n'%size
    for b,g,r in product([i/(size-1) for i in range(size)],repeat=3):
        yield '%.7f %.7f %.7f\n'%grade((r,g,b),look,strength)

def ff_filter(look):
    # Limited-range Rec.709 YUV, display-referred. LUT first, highlights then luma sharpening.
    flags='bicubic+accurate_rnd+full_chroma_int'
    return (f'scale=in_color_matrix=bt709:in_range=limited:out_range=full:flags={flags},format=gbrp16le,'
            f'lut3d=file={look}.cube:interp=tetrahedral,'
            'curves=all=0/0 .60/.60 .82/.82 .90/.90 .95/.945 1/.978,'
            f'scale=out_color_matrix=bt709:in_range=full:out_range=limited:flags={flags},format=yuv444p,'
            'unsharp=5:5:'+('0.22' if look=='natural' else '0.32')+':3:3:0')

def check():
    for look in LOOKS:
        prev=-1
        for i in range(1001):
            y=i/1000
            a=grade((y,y,y),look)
            assert min(a)>prev and max(a)-min(a)<.045
            prev=min(a)
        for c in product([0,.01,.12,.5,.72,.99,1],repeat=3):
            assert all(0<=v<=1 and isfinite(v) for v in grade(c,look))
            assert grade(c,look,0)==c
        assert grade((0,0,0),look)==(0,0,0)
        assert grade((1,1,1),look)==(1,1,1)
        lines=list(cube(look,3,0))[2:]
        assert len(lines)==27 and lines[1].startswith("0.5000000 0.0000000 0.0000000")
    print('OK: monotone neutral ramp, range, endpoints, identity, red-fastest order')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',nargs='?',type=Path)
    p.add_argument('--size',type=int,choices=(17,33,65),default=33)
    p.add_argument('--strength',type=float,default=1.)
    p.add_argument('--filter',choices=LOOKS,help='print the video filter for an existing LUT in the current directory')
    p.add_argument('--check',action='store_true')
    a=p.parse_args()
    if a.filter:
        if a.check or a.out or a.strength!=1 or a.size!=33:p.error('--filter is a separate action')
        if not Path(a.filter+'.cube').is_file():p.error('generate the LUT first and run in the output directory')
        print(ff_filter(a.filter))
        raise SystemExit()
    if a.check:check()
    if a.out:
        if not 0<=a.strength<=1:p.error('strength must be in [0,1]')
        a.out.mkdir(exist_ok=True,parents=True)
        paths=[a.out/(look+'.cube') for look in LOOKS]
        if any(f.exists() for f in paths):p.error('refusing to overwrite LUTs; use a new directory')
        for look,path in zip(LOOKS,paths):
            with path.open('x',encoding='ascii',newline='\n') as f:f.writelines(cube(look,a.size,a.strength))
    elif not a.check:p.error('provide an output directory or --check')
