"""Compare two CFR Rec.709 SDR videos (same raster, one preserved audio stream).
Needs FFmpeg 6+ with framehash, Python 3.9+ and numpy. No files written.
"""
import argparse, json, os, subprocess as sp
from fractions import Fraction
from pathlib import Path
import re
import numpy as np

def ff(*args):
    return [os.environ.get('FF','ffmpeg'),'-hide_banner','-nostdin','-loglevel','error','-xerror',*map(str,args)]

def check_input(path,silent,allow_unknown):
    cmd=ff('-loglevel','info','-threads','2','-i',path,'-map','0:v:0','-an',
           '-frames:v','1','-vf','showinfo','-f','null','-')
    text=sp.run(cmd,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.PIPE,
                text=True,errors='replace',check=True).stderr
    audio=len(re.findall(r'^\s*Stream #0:\d+[^:\n]*:\s*Audio:',text.split('Stream mapping:')[0],re.M))
    if audio!=(0 if silent else 1):
        raise ValueError(f'{path}: expected {"no audio" if silent else "one audio stream"}, found {audio}')
    row=next((s for s in text.splitlines() if 'showinfo' in s and 'color_range:' in s),'')
    tags=dict(re.findall(r'(color_\w+):\s*(\S+)',row))
    for field,expected in [('color_range','tv'),('color_space','bt709'),('color_trc','bt709'),('color_primaries','bt709')]:
        tag=tags.get(field,'missing')
        if tag==expected or (allow_unknown and tag in ('unknown','unspecified','missing')):continue
        raise ValueError(f'{path}: {field}={tag}, require {expected}')
    return tags

def packets(p,kind):
    raw=sp.check_output(ff('-copyts','-i',p,'-map','0:'+kind+':0','-c','copy','-f','framehash','-hash','sha256','-'),text=True)
    rows=[]; tb=None; dims=None
    for line in raw.splitlines():
        if line.startswith('#tb '):tb=Fraction(line.split(':')[-1].strip())
        if line.startswith('#dimensions '):dims=line.split(':')[-1].strip()
        if line.startswith('0,'):
            f=[e.strip()for e in line.split(',')]
            rows.append((int(f[2])*tb,int(f[3])*tb,f[5]))
    if not rows:raise ValueError(f'{p}: no {kind} packets')
    return dims,sorted(rows)

def check_clock(rows,hz):
    if any(t!=i/hz or d!=1/hz for i,(t,d,_) in enumerate(rows)):
        raise ValueError('Require CFR from 0 at the stated fps. Check timestamps before comparing.')

def samples(path,count):
    # Fixed thumbnails for global temporal outliers, not for inspecting text/halos.
    args=ff('-threads','2','-i',path,'-map','0:v:0','-an','-filter_threads','2',
           '-vf','scale=160:90:flags=area:in_color_matrix=bt709:in_range=limited:out_range=full,format=rgb24',
           '-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-')
    stats=[]; duplicates=[]; prev=None
    with sp.Popen(args,stdout=sp.PIPE) as proc:
        for i in range(count):
            b=proc.stdout.read(160*90*3)
            if len(b)!=160*90*3:raise ValueError('short decode')
            if b==prev:duplicates.append(i)
            prev=b
            p=np.frombuffer(b,dtype=np.uint8).reshape(-1,3).astype(np.float32)
            y=p[:,0]*.2126+p[:,1]*.7152+p[:,2]*.0722
            stats.append([float(y.mean()),float(y.std()),float((p.max(1)-p.min(1)).mean()),
                          100*float((y<=3).mean()),100*float((p.max(1)>=254).mean())])
        if proc.stdout.read(1):raise ValueError('frame count differs from packets')
        if proc.wait():raise ValueError('decode error')
    return np.asarray(stats),duplicates

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original',type=Path)
    p.add_argument('versions',nargs='+',type=Path)
    p.add_argument('--fps',type=Fraction,required=True)
    p.add_argument('--silent',action='store_true',help='require all inputs to have no audio')
    p.add_argument('--assume-bt709',action='store_true',help='allow missing tags only for verified limited-range Rec.709 inputs')
    a=p.parse_args()
    if a.fps<=0:p.error('fps must be positive')
    headers=[check_input(path,a.silent,a.assume_bt709) for path in [a.original]+a.versions]
    dims,v=packets(a.original,'v')
    check_clock(v,a.fps)
    audio=packets(a.original,'a')[1] if not a.silent else None
    info={'fps':str(a.fps),'frames':len(v),'size':dims,'audio_packets':len(audio) if audio else None,
          'metrics_160x90':['luma','luma_sd','mean_rgb_span','black_pct','channel_top_pct'],'sources':[]}
    for i,path in enumerate([a.original]+a.versions):
        if i:
            shape,rows=packets(path,'v')
            if shape!=dims or len(rows)!=len(v):raise ValueError('resolution or frame count changed')
            check_clock(rows,a.fps)
            if audio and packets(path,'a')[1]!=audio:raise ValueError('audio timing or packet content changed')
        s,dups=samples(path,len(v))
        row=dict(index=i,name=path.name,first_frame_tags=headers[i],mean=s.mean(axis=0).round(4).tolist(),duplicate_thumbnails=dups[:12],
                 duplicate_count=len(dups))
        if not i:base=s
        else:
            diff=np.diff(s[:,0]-base[:,0])
            row['inspect_changes']=[{'frame':int(j+1),'delta_luma':round(float(diff[j]),3)}
                                    for j in np.argsort(-np.abs(diff))[:6]]
        info['sources'].append(row)
    print(json.dumps(info,ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except ValueError as e:raise SystemExit(str(e))
