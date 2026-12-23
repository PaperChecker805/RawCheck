"""Read one data file into {sheet: {num: {col: (rows, values)}, txt: [(row, col, text)]}}."""
import os, re, zipfile
import numpy as np
from lxml import etree
N='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RID='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
def colnum(s):
    n=0
    for ch in s: n=n*26+ord(ch)-64
    return n
def pack(cells):
    return {c:(np.array(r,np.int32),np.array(v,float)) for c,(r,v) in cells.items()}
def xlsx(path):
    z=zipfile.ZipFile(path); names=set(z.namelist()); ss=[]; out={}
    P=dict(resolve_entities=False,no_network=True,huge_tree=True)
    if 'xl/sharedStrings.xml' in names:
        for _,e in etree.iterparse(z.open('xl/sharedStrings.xml'),tag=N+'si',**P): ss.append(''.join(t.text or '' for t in e.iter(N+'t'))); e.clear()
    rel={r.get('Id'):r.get('Target') for r in etree.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
    for s in etree.fromstring(z.read('xl/workbook.xml')).iter(N+'sheet'):
        t=rel.get(s.get(RID),'').lstrip('/'); t=t if t.startswith('xl/') else 'xl/'+t
        if t not in names or 'worksheet' not in t: continue
        num={}; txt=[]; frm=0
        for _,row in etree.iterparse(z.open(t),tag=N+'row',**P):
            rr=int(row.get('r') or 0); ci=0
            for c in row:
                ref=c.get('r')
                if ref: m=re.match(r'([A-Z]+)(\d+)',ref); ci=colnum(m[1]); rr=int(m[2])
                else: ci+=1
                ty=c.get('t'); v=c.find(N+'v')
                if c.find(N+'f') is not None: frm+=1
                if ty=='inlineStr': txt.append((rr,ci,''.join(x.text or '' for x in c.iter(N+'t')))); continue
                if v is None or v.text is None: continue
                if ty=='s': txt.append((rr,ci,ss[int(v.text)])); val=None
                elif ty in('str','b','e'): val=None; txt.append((rr,ci,v.text))
                else:
                    try: val=float(v.text)
                    except ValueError: continue
                if val is None:
                    try: val=float(txt[-1][2]); txt.pop()
                    except ValueError: continue
                a=num.setdefault(ci,([],[])); a[0].append(rr); a[1].append(val)
            row.clear()
            while row.getprevious() is not None: del row.getparent()[0]
        out[s.get('name')]=dict(num=pack(num),txt=txt[:20000],formulas=frm,hidden=s.get('state'))
    return out
def text(path):
    raw=open(path,'rb').read(); 
    if raw[:4] in(b'\x89PNG',b'%PDF') or b'\x00' in raw[:2000] and raw[:2] not in(b'\xff\xfe',b'\xfe\xff'): return None
    s=raw.decode('utf-16' if raw[:2] in(b'\xff\xfe',b'\xfe\xff') else 'utf-8','replace'); num={}; txt=[]
    for i,l in enumerate(s.splitlines(),1):
        for j,x in enumerate(re.split(r'[\t,;]' if re.search(r'[\t,;]',l) else r'\s+',l.strip()),1):
            x=x.strip().strip('"')
            if not x: continue
            try: a=num.setdefault(j,([],[])); f=float(x); a[0].append(i); a[1].append(f)
            except ValueError: 
                if len(txt)<20000: txt.append((i,j,x))
    return {'(text)':dict(num=pack({k:v for k,v in num.items() if v[0]}),txt=txt,formulas=0,hidden=None)}
def arr(name,A):
    A=np.asarray(A)
    if A.dtype.kind not in 'fiu' or A.size<12 or A.size>4e7: return {}
    A=np.squeeze(A).astype(float)
    if A.ndim==0: return {}
    if A.ndim==1: A=A[:,None]
    if A.ndim>2: A=A.reshape(A.shape[0],-1) if A.shape[0]>=A.size//A.shape[0] else A.reshape(-1,A.shape[-1])
    if A.shape[1]>A.shape[0]: A=A.T
    A=A[:300000,:600]; r=np.arange(1,A.shape[0]+1,dtype=np.int32); num={}
    for j in range(A.shape[1]):
        k=np.isfinite(A[:,j])
        if k.sum()>=12: num[j+1]=(r[k],A[k,j])
    return {name[:80]:dict(num=num,txt=[(1,1,name)],formulas=0,hidden=None)} if num else {}
def other(path,e):
    if e=='xls':
        import xlrd; b=xlrd.open_workbook(path); out={}
        for s in b.sheets():
            num={};txt=[]
            for r in range(s.nrows):
                for c in range(s.ncols):
                    v=s.cell(r,c)
                    if v.ctype==2: a=num.setdefault(c+1,([],[])); a[0].append(r+1); a[1].append(v.value)
                    elif v.ctype==1: txt.append((r+1,c+1,v.value))
            out[s.name]=dict(num=pack(num),txt=txt[:20000],formulas=0,hidden=None)
        return out
    if e=='npy': return arr('array',np.load(path,allow_pickle=False))
    if e=='npz':
        z=np.load(path,allow_pickle=False); o={}
        for k in z.files:
            try: o.update(arr(k,z[k]))
            except ValueError: pass
        return o
    out={}
    def h5(path):
        import h5py
        with h5py.File(path,'r') as f:
            f.visititems(lambda n,d: out.update(arr(n,d[()])) if isinstance(d,h5py.Dataset) and d.size<4e7 and d.dtype.kind in 'fiu' and len(out)<400 else None)
    if e in('h5','hdf5'): h5(path); return out
    if e=='mat':
        from scipy.io import loadmat
        try: M=loadmat(path,squeeze_me=True,struct_as_record=False)
        except NotImplementedError: h5(path); return out
        def rec(n,v,d=0):
            if len(out)>400: return
            if isinstance(v,np.ndarray) and v.dtype.kind in 'fiu': out.update(arr(n,v))
            elif isinstance(v,np.ndarray) and v.dtype==object and d<4: [rec(f'{n}[{i}]',q,d+1) for i,q in enumerate(v.ravel()[:60])]
            elif hasattr(v,'_fieldnames') and d<4: [rec(n+'.'+k,getattr(v,k),d+1) for k in v._fieldnames]
        for k,v in M.items():
            if not k.startswith('__'): rec(k,v)
        return out
