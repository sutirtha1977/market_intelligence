"""Leading-indicator study on the exported daily bars. python study.py EXPORT_DIR OUT_DIR [prep|run]"""
import sys,os,glob,warnings,time
import numpy as np,pandas as pd
from scipy.stats import norm
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import features as F
warnings.filterwarnings('ignore'); EX,OUT=sys.argv[1:3]; os.makedirs(OUT,exist_ok=True); T0=time.time()
say=lambda *a:print(*a,flush=True)
PER={'disc':('2007-01-01','2015-12-31'),'vali':('2016-01-01','2020-12-31'),'test':('2021-01-01','2099-12-31')}

def load():
    files=sorted(glob.glob(f'{EX}/nse_daily_*.parquet')); L=[]
    for f in files:
        d=pd.read_parquet(f); d['symbol']=d.symbol.astype(str); d['date']=pd.to_datetime(d.date); L.append(d)
    keys=sorted(set().union(*[set(d.symbol.unique()) for d in L])); dates=np.sort(np.unique(np.concatenate([d.date.unique() for d in L])))
    ki=pd.Index(keys); di=pd.DatetimeIndex(dates); src={'open':'open','high':'high','low':'low','close':'close','volume':'volume','dq':'deliv_qty','tq':'ttl_trd_qnty','trades':'no_of_trades'}
    p={k:np.full((len(di),len(ki)),np.nan,'float64' if k in('open','high','low','close','volume') else 'float32') for k in src}
    for d in L:
        i,j=di.get_indexer(d.date),ki.get_indexer(d.symbol)
        for k,c in src.items(): p[k][i,j]=d[c].astype('float64')
    del L
    bad=~(p['volume']>0)|~(np.minimum(p['low'],p['open'])>0)|~(p['close']>0)
    for k in p: p[k][bad]=np.nan
    n=np.isfinite(p['close']).sum(1); usual=pd.Series(np.where(n>50,n,np.nan)).rolling(41,center=True,min_periods=5).median().to_numpy(); keep=n>=.5*usual
    say('dates',len(di),'dropped as non-sessions',int((~keep).sum())); p={k:v[keep] for k,v in p.items()}; di=di[keep]
    O,H,L_,C=[p[k] for k in('open','high','low','close')]; top,bot=np.maximum(O,C),np.minimum(O,C)
    wrong=(H<top*.99)|(L_>bot*1.01); say('bars removed for bad high/low',int(wrong.sum()))
    p['high']=np.fmax(H,top); p['low']=np.fmin(L_,bot)
    for k in p: p[k][wrong]=np.nan
    pc=pd.DataFrame(p['close']).ffill().shift(1).to_numpy(); g=p['open']/pc-1; hit=np.where(g<-.25); fa=np.ones_like(g); fa[hit]=1+g[hit]
    cf=np.cumprod(fa[::-1],0)[::-1]; cf=np.vstack([cf[1:],np.ones(cf.shape[1])])
    for k in('open','high','low','close'): p[k]=p[k]*cf
    p['volume']=p['volume']/cf; say('gaps neutralised',len(hit[0]))
    pc=pd.DataFrame(p['close']).ffill().shift(1).to_numpy(); r=p['close']/pc-1; brk=(r>.6)|(r<-.45); say('data breaks',int(brk.sum()),'in stocks',int(brk.any(0).sum()))
    b=pd.DataFrame(brk.astype('float32')); near=(b.rolling(252,min_periods=1).max().to_numpy()>0)|(b[::-1].rolling(22,min_periods=1).max()[::-1].to_numpy()>0)
    with np.errstate(all='ignore'): dp=np.where((p['tq']>0)&(p['dq']>0),p['dq']/p['tq'],np.nan)
    p['deliv_qty']=np.clip(dp,0,1)*p['volume']; p['trades']=np.where(p['trades']>0,p['trades'],np.nan)
    p={k:pd.DataFrame(p[k],index=di,columns=ki) for k in('open','high','low','close','volume','deliv_qty','trades')}
    to=p['close']*p['volume']; M=to.rolling(60,min_periods=54).median(); h=p['close'].notna().rolling(252,min_periods=1).sum()
    E=(M>=1e7)&(h>=240)&p['close'].notna()&~pd.DataFrame(near,index=di,columns=ki); U=M.where(E).rank(axis=1,ascending=False)<=500
    c=np.asarray(U.any()); return {k:v.loc[:,c] for k,v in p.items()},U.loc[:,c],M.loc[:,c]

def crank(x,U):
    y=pd.DataFrame(np.where(np.asarray(U),np.asarray(x),np.nan)).rank(axis=1).to_numpy('float32'); n=np.isfinite(y).sum(1,keepdims=True)
    with np.errstate(all='ignore'): return ((y-(n+1)/2)/np.where(n>20,np.sqrt((n**2-1)/12),np.nan)).astype('float32')
def ic(a,b):
    m=np.isfinite(a)&np.isfinite(b); n=m.sum(1); a=np.where(m,a,0); b=np.where(m,b,0)
    with np.errstate(all='ignore'):
        ma,mb=a.sum(1)/n,b.sum(1)/n; v=((a*a).sum(1)/n-ma**2)*((b*b).sum(1)/n-mb**2)
        return np.where(n>=50,((a*b).sum(1)/n-ma*mb)/np.sqrt(v),np.nan)
def nw(x,lag):
    x=np.asarray(x,'float64'); x=x[np.isfinite(x)]; n=len(x)
    if n<50: return np.nan,np.nan
    e=x-x.mean(); s=e@e/n+sum(2*(1-l/(lag+1))*(e[l:]@e[:-l])/n for l in range(1,min(lag,n-1)+1)); return x.mean(),x.mean()/np.sqrt(max(s,1e-18)/n)
def pm(d,q,h):
    a,b=PER[q]; m=np.asarray((d>=a)&(d<=b)).copy(); i=np.where(m)[0]; m[i[-h:]]=False; return m
class Sink(dict):
    """ranks each indicator as it is produced, so all 50 are never in memory together"""
    KEEP=('ROC 10','RS 12-1 month')
    def __init__(s,U): s.U=U; s.names=[]; s.parts=[]
    def __setitem__(s,k,x):
        s.names.append(k); f=f'{OUT}/f_{len(s.names)-1}.npy'; np.save(f,crank(x.to_numpy('float32'),s.U)); s.parts.append(f)
        if k in s.KEEP: dict.__setitem__(s,k,x)

def prep():
    p,U,M=load(); d=U.index; say('stocks ever in universe',U.shape[1],'median size by year',U.sum(axis=1).groupby(d.year).median().astype(int).to_dict())
    r=p['close']/p['close'].ffill().shift(1)-1; mk=(1+r.where(U.shift(1,fill_value=False)).clip(-.5,.5).mean(axis=1).fillna(0)).cumprod()
    b=F.base(p); s=Sink(U.to_numpy()); F.features(p,b,f=s); say('indicators',len(s.names),round(time.time()-T0),'s')
    A=np.lib.format.open_memmap(f'{OUT}/feat.npy','w+','float32',(len(s.names),)+U.shape)
    for i,f in enumerate(s.parts): A[i]=np.load(f); os.remove(f)
    A.flush(); pd.Series(s.names).to_csv(f'{OUT}/names.csv',index=False)
    e=F.events(p,b,mk); pd.DataFrame([(n,v[0]) for n,v in e.items()],columns=['name','dir']).to_csv(f'{OUT}/evn.csv',index=False)
    np.savez_compressed(f'{OUT}/ev.npz',**{str(i):(v[1]&U).to_numpy() for i,v in enumerate(e.values())})
    # look-ahead check: recompute on data cut 400 sessions early, on a sample of stocks
    k=U.columns[::15]; q={c:v[k] for c,v in p.items()}; T=len(d)-400; bad=[]
    f1=F.features(q,F.base(q)); q2={c:v.iloc[:T] for c,v in q.items()}; f2=F.features(q2,F.base(q2))
    for n in f1:
        if not np.allclose(f1[n].iloc[T-300:T].to_numpy('float64'),f2[n].iloc[-300:].to_numpy('float64'),rtol=1e-6,atol=1e-7,equal_nan=True): bad.append(n)
    say('look-ahead failures',bad)
    cl=p['close'].ffill(); fw={f'f{h}':(cl.shift(-h)/p['open'].shift(-1)-1).to_numpy('float32') for h in(1,5,10,20,60)}
    np.savez(f'{OUT}/fwd.npz',U=U.to_numpy(),mk=mk.to_numpy(),dates=d.values,close=cl.to_numpy(),open=p['open'].to_numpy(),high252=p['high'].rolling(252,min_periods=202).max().to_numpy(),vol60=b['vol60'].to_numpy(),to=M.to_numpy(),keys=np.array(U.columns,dtype=str),**fw)
    del b,e,s
    g=lambda x:x.resample('W-FRI'); w={'open':g(p['open']).first(),'high':g(p['high']).max(),'low':g(p['low']).min(),'close':g(p['close']).last()}
    for c in('volume','deliv_qty','trades'): w[c]=g(p[c]).sum(min_count=1)
    Uw=g(U).last().fillna(False).astype(bool); ok=w['close'].notna().any(axis=1); w={a:x[ok] for a,x in w.items()}; Uw=Uw[ok]; dw=Uw.index
    Rw=crank(w['close'].ffill().shift(-4)/w['open'].shift(-1)-1,Uw); o={}
    for n,x in F.features(w,yr=52).items():
        y=ic(crank(x,Uw),Rw); o[n]={a+c:v for a in PER for c,v in zip(('_ic','_t'),nw(y[pm(dw,a,4)],6))}
    pd.DataFrame(o).T.round(3).to_csv(f'{OUT}/weekly.csv'); say('prep done',round(time.time()-T0),'s')

def run():
    from sklearn.ensemble import HistGradientBoostingRegressor as G
    A=np.load(f'{OUT}/feat.npy',mmap_mode='r'); N=list(pd.read_csv(f'{OUT}/names.csv').iloc[:,0]); z=np.load(f'{OUT}/fwd.npz'); U=z['U']; d=pd.DatetimeIndex(z['dates']); cl,op,sg=z['close'],z['open'],z['vol60']; f20=z['f20']
    R={h:crank(z[f'f{h}'],U) for h in(1,5,10,20,60)}; DEL={'Delivery % 20','Abnormal delivery %','Delivery accumulation','Abnormal trade size','Near high + RSI pullback + delivery','Near high + low volatility + delivery'}
    ctl=['ROC 5','ROC 20','RS 12-1 month','Volatility 60']; X=np.stack([A[N.index(c)] for c in ctl]); dev=np.asarray((d>='2007')&(d<='2020-11-30'))
    def mix(w):
        s=np.zeros(U.shape,'float32'); n=np.zeros(U.shape,'float32')
        for k,v in w.items(): x=A[N.index(k)]; m=np.isfinite(x); s+=np.where(m,x,0)*v; n+=m
        s[n<.7*len(w)]=np.nan; return crank(s/np.where(n>0,n,np.nan),U)
    I={n:ic(A[i],R[20]) for i,n in enumerate(N)}; dt={n:nw(I[n][pm(d,'disc',20)],30)[1] for n in N}
    H,V,P,AD,DL='52-week-high proximity','Volatility 60','RSI 5-bar change','Abnormal delivery %','Delivery % 20'; pop={'RSI 14':1,'MACD histogram / ATR':1,'Stochastic %K':1,'MFI 14':1,'OBV slope 20':1}
    C={'Popular five':mix(pop),'Contraction + dry-up + near high':mix({'Contraction x dry-up':1,H:1}),'Near high + low volatility':mix({H:1,V:-1}),'Near high + RSI pullback':mix({H:1,P:-1}),
       'Near high + RSI pullback + delivery':mix({H:1,P:-1,AD:1}),'Near high + low volatility + delivery':mix({H:1,V:-1,AD:1,DL:1}),'Equal weight, discovery |t|>=3':mix({n:float(np.sign(dt[n])) for n in N if n not in DEL and abs(dt[n])>=3})}
    # delivery combinations are only valid once delivery data exists
    has=np.isfinite(A[N.index(AD)]).sum(1)>=50
    for k in list(C):
        if k in DEL: C[k][~has]=np.nan
    ml=np.full(U.shape,np.nan,'float32'); s0=np.searchsorted(d,pd.Timestamp('2007-01-01'))
    for y in range(2010,d[-1].year+1):
        ti=np.arange(s0,np.searchsorted(d,pd.Timestamp(f'{y}-01-01'))-22,10); x=np.concatenate([A[:,t,:][:,U[t]].T for t in ti]); Y=np.concatenate([R[20][t][U[t]] for t in ti]); m=np.isfinite(Y)
        g=G(max_iter=120,learning_rate=.05,max_leaf_nodes=15,min_samples_leaf=500,l2_regularization=10,random_state=0).fit(x[m],Y[m])
        iy=np.where((d.year==y)&U.any(1))[0]; pr=g.predict(np.concatenate([A[:,t,:][:,U[t]].T for t in iy])); c=0
        for t in iy: k=int(U[t].sum()); ml[t,U[t]]=pr[c:c+k]; c+=k
    C['Machine-learning blend']=crank(ml,U); say('models done',round(time.time()-T0),'s')
    for k in C: I[k]=ic(C[k],R[20])
    alln=N+list(C); get=lambda n:C[n] if n in C else A[N.index(n)]
    inc=np.full((len(d),len(alln)),np.nan); CS=np.stack(list(C.values()))
    for t in np.where(d>='2007')[0]:
        m=np.isfinite(R[20][t])&np.isfinite(X[:,t]).all(0)
        if m.sum()<60: continue
        Q,_=np.linalg.qr(np.column_stack([np.ones(m.sum()),X[:,t][:,m].T])); W=np.concatenate([A[:,t,:],CS[:,t,:]])[:,m]; ok=np.isfinite(W).mean(1); W=np.nan_to_num(W).T; E=W-Q@(Q.T@W); y=R[20][t][m]; y=y-y.mean(); s=np.sqrt((E**2).sum(0)*(y@y)); s[(ok<.6)|((E**2).mean(0)<.01)]=np.nan; inc[t]=E.T@y/s
    rows={}
    for j,n in enumerate(alln):
        q={}
        for a in PER: q[a+'_ic'],q[a+'_t']=nw(I[n][pm(d,a,20)],30)
        q['inc_t']=nw(inc[dev,j],30)[1]; new=np.asarray(d>='2026-10-27'); x=I[n][new]; q['new_ic']=np.nanmean(x) if np.isfinite(x).any() else np.nan; q['new_n']=int(np.isfinite(x).sum()); x5=ic(get(n)[new],R[5][new]); q['new_ic5']=np.nanmean(x5) if np.isfinite(x5).any() else np.nan; rows[n]=q
    S=pd.DataFrame(rows).T; S['minT']=np.where(np.sign(S.disc_t)==np.sign(S.vali_t),np.minimum(S.disc_t.abs(),S.vali_t.abs()),0); S.round(4).to_csv(f'{OUT}/ranking.csv'); say('ranking done',round(time.time()-T0),'s')
    q=S[(S.disc_t.abs()>=3)&(S.vali_t.abs()>=2)&(S.minT>0)&((S.inc_t.abs()>=2)|S.index.isin(ctl))&~S.index.isin(DEL)].sort_values('minT',ascending=False); fin=[]; tt=np.where(dev)[0][::20]
    for n in q.index:
        if len(fin)<5 and all(abs(np.nanmean(ic(get(n)[tt],get(k)[tt])))<=.7 for k in fin): fin.append(n)
    say('QUALIFIED on 2007-2020:',{n:round(v,2) for n,v in q.minT.items()}); say('FINALISTS:',fin)
    pv=np.array([norm.sf(np.sign(S.disc_t[n])*S.test_t[n]) for n in fin]); run_=0
    for i,j in enumerate(np.argsort(pv)): run_=max(run_,min(1,pv[j]*(len(fin)-i))); say(f'  {fin[j]:36s} period-3 IC {S.test_ic[fin[j]]:+.3f} t {S.test_t[fin[j]]:+.2f} Holm p {run_:.2g}', 'PASS' if run_<.05 else 'fail')
    # backtest
    opn=np.where(np.isfinite(op),op,cl); ex=np.where(U,f20,np.nan); ex=ex-np.nanmean(ex,1,keepdims=True)
    def bt(r,a,b,cost=.0025,k=20):
        ix=np.where((d>=a)&(d<=b))[0]; g=[];net=[];un=[];to=[]
        for off in(0,5,10,15):
            prev=pd.Series(dtype=float)
            for t in ix[off::k]:
                if t+1+k>ix[-1]: break
                s=np.where((r[t]>.9)&np.isfinite(op[t+1]))[0]; u=np.where(U[t]&np.isfinite(op[t+1]))[0]
                if len(s)<10: continue
                w=pd.Series(1/len(s),index=s); rt=opn[t+1+k][s]/op[t+1][s]-1; tr=w.sub(prev,fill_value=0).abs().sum(); g.append(rt.mean()); net.append(rt.mean()-cost*tr); un.append(np.nanmean(opn[t+1+k][u]/op[t+1][u]-1)); to.append(tr/2); prev=w*(1+rt); prev=prev/prev.sum()
        if len(net)<12: return {}
        net,un=np.array(net),np.array(un); e=net-un; an=lambda x:np.exp(np.log1p(x).mean()*12.6)-1; return dict(net=an(net),univ=an(un),gap=e.mean()*12.6,t=e.mean()/e.std()*np.sqrt(len(e)/4),turn=np.mean(to))
    L=list(dict.fromkeys(fin+['Machine-learning blend','Near high + RSI pullback','Near high + RSI pullback + delivery','Near high + low volatility','Near high + low volatility + delivery','Risk-adjusted 12-1 momentum',H,'RS 6-month',AD,DL,'Popular five','RSI 14','MACD histogram / ATR','Stochastic %K','MFI 14','OBV slope 20'])); BT={}; RK={}
    sgn=lambda n:1.0 if n in pop or n=='Popular five' else (float(np.sign(S.disc_t[n])) if np.isfinite(S.disc_t[n]) else 1.0)
    for n in L:
        r=pd.DataFrame(np.where(U,sgn(n)*get(n),np.nan)).rank(axis=1,pct=True).to_numpy(); q={}; m=pm(d,'test',20)[:,None]; q['top10']=100*np.nanmean(ex[m&(r>.9)]); q['bot10']=100*np.nanmean(ex[m&(r<=.1)])
        for a,(x,y) in {'v':PER['vali'],'t':PER['test']}.items(): q.update({f'{a}_{k}':v for k,v in bt(r,x,y).items()})
        BT[n]=q
    pd.DataFrame(BT).T.round(3).to_csv(f'{OUT}/backtest.csv'); say(pd.DataFrame(BT).T.round(3).to_string())
    # regimes, horizons, past v future
    mk=np.log(pd.Series(z['mk'])); r=mk.diff(); vp=r.rolling(20).std().rolling(756,min_periods=252).rank(pct=True); tr=mk.diff(60)/(r.rolling(60).std()*np.sqrt(60)); reg=np.where(vp>=.8,'volatile',np.where(tr>=1,'uptrend',np.where(tr<=-1,'downtrend','sideways'))); reg[:260]=''; a7=np.asarray(d>='2007'); say('sessions by state',pd.Series(reg[a7]).value_counts().to_dict())
    pa=np.full(cl.shape,np.nan); pa[20:]=cl[20:]/cl[:-20]-1; pa=crank(pa,U); RG={}
    big=pd.DataFrame(np.where(U,z['to'],np.nan)).rank(axis=1,ascending=False).to_numpy()<=150; Rb=crank(f20,big); f1=np.full(cl.shape,np.nan); f1[:-21]=cl[21:]/cl[1:-20]-1; R1=crank(f1,U)
    for n in L:
        x=sgn(n)*get(n); y=ic(x,R[20]); q={g:np.nanmean(np.where(a7&(reg==g),y,np.nan)) for g in('uptrend','sideways','volatile','downtrend')}
        for h in R: q[f'ic{h}']=np.nanmean(ic(x,R[h])[a7])
        q['past20']=np.nanmean(ic(x,pa)[a7]); mt=pm(d,'test',21); q['late_entry'],q['late_t']=nw(ic(x,R1)[mt],30); q['top150'],q['top150_t']=nw(ic(crank(x,big),Rb)[mt],30); w=np.full(x.shape,np.nan,'float32'); w[:-20]=R[20][20:]; q['delay20']=np.nanmean(ic(x,w)[a7]); RG[n]=q
    pd.DataFrame(RG).T.round(3).to_csv(f'{OUT}/regimes.csv')
    yr=pd.DataFrame({n:pd.Series(sgn(n)*I[n]).groupby(d.year).mean() for n in L}).loc[2007:]; yr.round(3).to_csv(f'{OUT}/by_year.csv')
    # triggers
    E=np.load(f'{OUT}/ev.npz'); nm=pd.read_csv(f'{OUT}/evn.csv'); en=np.full_like(cl,np.nan); en[:-1]=op[1:]; B=1.5*sg*np.sqrt(20); tu=np.full(cl.shape,99,'int16'); td=tu.copy(); nT=len(d)
    for h in range(1,21):
        r=np.full(cl.shape,np.nan); r[:-h]=cl[h:]/en[:-h]-1; tu=np.where((tu==99)&(r>=B),h,tu); td=np.where((td==99)&(r<=-B),h,td)
    ok=U&np.isfinite(f20)&np.isfinite(B); up=ok&(tu<td); dn=ok&(td<tu); den=np.maximum(ok.sum(1),1); mo=(d.year*12+d.month).to_numpy(); fresh=lambda x:x&~(pd.DataFrame(x.astype('float32')).rolling(10,min_periods=1).max().shift(1).fillna(0).to_numpy()>0); ev={}
    xs=np.clip(np.where(ok,f20,np.nan),-.9,2); xs=xs-np.nanmean(xs,1,keepdims=True); per={'dev':dev,'test':pm(d,'test',20)}
    pv_={}
    for s in(1,-1):
        Xs=cl if s>0 else -cl; Xp=pd.DataFrame(Xs); fut=Xp[::-1].rolling(21).min()[::-1].to_numpy(); hi=Xp[::-1].rolling(21).max()[::-1].to_numpy(); piv=(Xs<=Xp.rolling(11).min().to_numpy())&U&a7[:,None]&np.isfinite(sg); good=piv&(Xs<=fut)&((hi-Xs)/cl>=1.5*sg*np.sqrt(20)); t0,c0=np.where(good); k=(t0>10)&(t0<nT-21); t0,c0=t0[k],c0[k]; pk=np.array([np.argmax(Xs[t:t+21,c]) for t,c in zip(t0,c0)]); fl=piv&~good; fl[-21:]=False; pv_[s]=(Xs,good,fl,t0,c0,pk); say('turning points',s,len(t0))
    off=np.arange(-5,21)
    for i,(k,s) in enumerate(zip(nm.name,nm.dir)):
        e=E[str(i)]; x=fresh(e)&ok; tg=up if s>0 else dn; q={'dir':s}
        for a,mm in per.items():
            Xm=x[mm]; T=tg[mm]; bg=(up|dn)[mm]; br=T.sum(1)/den[mm]; bb=bg.sum(1)/den[mm]; w=Xm.sum(1); n=max(int(w.sum()),1); q[a+'_n']=n; q[a+'_right']=(Xm&T).sum()/n; q[a+'_base']=(w*br).sum()/n; dd=pd.Series((Xm&T).sum(1)-w*br).groupby(mo[mm]).sum(); q[a+'_t']=dd.sum()/np.sqrt((dd**2).sum()); q[a+'_fpr']=(Xm&~T).sum()/(ok[mm]&~T).sum(); q[a+'_caught']=(Xm&T).sum()/T.sum(); q[a+'_bigmoves']=(Xm&bg).sum()/(w*bb).sum(); y=pd.Series(np.nansum(np.where(Xm,xs[mm],0),1)).groupby(mo[mm]).sum(); q[a+'_ex20']=100*s*y.sum()/n; q[a+'_ex_t']=s*y.sum()/np.sqrt((y**2).sum())
        Xs,good,fl,t0,c0,pk=pv_[s]; W=np.stack([e[t0+o,c0] for o in off],1)&(off[None]<=pk[:,None]); an=W.any(1); fi=off[W.argmax(1)]; done=np.where(fi<=0,0,(Xs[t0+fi,c0]-Xs[t0,c0])/(Xs[t0+pk,c0]-Xs[t0,c0])); r5=pd.DataFrame(e.astype('float32')).rolling(6,min_periods=1).max().to_numpy()>0
        q.update(day=np.median(fi[an]),gone=np.median(done[an]),at_true=r5[good].mean(),at_false=r5[fl].mean()); ev[k]=q
    pd.DataFrame(ev).T.round(4).to_csv(f'{OUT}/triggers.csv')
    i=list(nm.name).index('Dry-up near 52-week high'); e=E[str(i)]; near=U&(cl>=.9*z['high252']); g0=np.clip(np.where(ok,f20,np.nan),-.9,2); c=np.nanmean(np.where(near&~e,g0,np.nan),1)
    for a,mm in per.items(): y=np.where(fresh(e)&ok&mm[:,None],g0-c[:,None],np.nan); g=pd.Series(np.nansum(y,1)).groupby(mo).sum(); say('dry-up near high v other near-high stocks',a,f'{100*np.nanmean(y):.2f}% t {g.sum()/np.sqrt((g**2).sum()):.2f}')
    # false-alarm check: swap stock identities in the outcome
    rng=np.random.default_rng(1); m1,m2=pm(d,'disc',20),pm(d,'vali',20); tot=hit=0
    for _ in range(4):
        Y=R[20][:,rng.permutation(U.shape[1])]
        for i in range(0,len(N),2): y=ic(A[i],Y); u,v=nw(y[m1],30)[1],nw(y[m2],30)[1]; tot+=1; hit+=abs(u)>=3 and abs(v)>=2 and u*v>0
    say(f'scrambled check: {hit} of {tot} passed'); say('done',round(time.time()-T0),'s')
if __name__=='__main__': {'prep':prep,'run':run}[sys.argv[3]]()
