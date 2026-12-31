"""Offline regression for known matching uncompressed XISF copies. No processing."""
import argparse
import struct
import xml.etree.ElementTree as ET
from metrics import np, fine, validate

def reference(path):
    with open(path,'rb') as f:
        magic,size,_=struct.unpack('<8sII',f.read(16))
        if magic!=b'XISF0100' or size>2**22: raise ValueError('Header XISF non supportato')
        header=ET.fromstring(f.read(size))
        images=header.findall('{*}Image')
        if len(images)!=1: raise ValueError('Serve una sola immagine')
        info=images[0].attrib
        w,h,c=map(int,info['geometry'].split(':'))
        mode,offset,length=info['location'].split(':')
        if (mode!='attachment' or c!=3 or int(length)!=w*h*12 or 'compression' in info
            or info.get('colorSpace')!='RGB' or info.get('sampleFormat')!='Float32'
            or info.get('pixelStorage','Planar')!='Planar' or info.get('byteOrder','little')!='little'):
            raise ValueError('Servono copie RGB Float32 planari non compresse')
        return np.memmap(path,mode='r',dtype='<f4',offset=int(offset),shape=(3,h,w))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original')
    p.add_argument('comparison')
    p.add_argument('xy',nargs='+',help='x,y per ogni quadrato di lato 320')
    args=p.parse_args()
    a,b=map(reference,[args.original,args.comparison])
    if a.shape!=b.shape or not np.array_equal(a[1:],b[1:]):
        p.error('Dimensioni o G/B diversi. Coppia non accettata.')
    print('G/B identici. Nuovi campioni saturi',int(((b>=1)&(a<1)).sum()))
    for xy in args.xy:
        x,y=map(int,xy.split(','))
        sl=validate((x,y,320,320),a.shape[2],a.shape[1])
        u,v=[im[(slice(None),)+sl].astype(float) for im in (a,b)]
        print(xy,round(fine(u[0]),6),round(fine(v[0]),6),'max |dRGB|',np.max(abs(u-v),axis=(1,2)))
        for im in [u,v]:
            print('  mediane',np.median(im,(1,2)),'P90-10',np.ptp(np.percentile(im,[10,90],axis=(1,2)),axis=0))
