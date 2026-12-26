"""Indicator library. Input: dict of DataFrames (dates x symbols): open high low close volume, optional turnover deliv_qty trades.
Every value at row t uses rows <= t only. Continuous features are raw values; the sign that predicts gains is learned on discovery data."""
import numpy as np, pandas as pd

def _mp(n): return max(2, int(np.ceil(.8*n)))
def sma(x,n): return x.rolling(n,min_periods=_mp(n)).mean()
def rsum(x,n): return x.rolling(n,min_periods=_mp(n)).sum()
def sd(x,n): return x.rolling(n,min_periods=_mp(n)).std()
def med(x,n): return x.rolling(n,min_periods=_mp(n)).median()
def hi(x,n): return x.rolling(n,min_periods=_mp(n)).max()
def lo(x,n): return x.rolling(n,min_periods=_mp(n)).min()
def ema(x,n): return x.ewm(span=n,adjust=False,min_periods=n).mean()
def wild(x,n): return x.ewm(alpha=1/n,adjust=False,min_periods=n).mean()
def div(a,b): return a/b.where(b.abs()>1e-12)
def pctl(x,n): return x.rolling(n,min_periods=_mp(n)).rank(pct=True)

def base(p, yr=252):
    """Building blocks shared by features and events."""
    O,H,L,C,V=[p[k] for k in('open','high','low','close','volume')]
    P=C.ffill().shift(1); b={}
    r=C/P-1; b['r']=r
    tr=np.maximum(H,P)-np.minimum(L,P); b['tr']=tr; b['atr14']=wild(tr,14)
    d=C-P; b['rsi']=100*div(wild(d.clip(lower=0),14),wild(d.abs(),14))
    m=ema(C,12)-ema(C,26); b['macd']=m; b['sig']=ema(m,9); b['hist']=m-b['sig']
    l14,h14=lo(L,14),hi(H,14); b['k']=sma(100*div(C-l14,h14-l14),3); b['d']=sma(b['k'],3)
    ma,s=sma(C,20),sd(C,20); b['ma20']=ma; b['bw']=4*s/ma; b['pb']=div(C-(ma-2*s),4*s)
    b['bwp']=pctl(b['bw'],yr//2)
    tp=(H+L+C)/3; mf=tp*V; up=tp>tp.shift(1); dn=tp<tp.shift(1)
    b['mfi']=100*div(rsum(mf.where(up,0),14),rsum(mf.where(up|dn,0),14))
    clv=div(2*C-H-L,H-L).fillna(0); b['clv']=clv; b['cmf']=div(rsum(clv*V,20),rsum(V,20))
    sv=np.sign(d)*V; b['obv']=sv.fillna(0).cumsum(); b['obvs20']=div(rsum(sv,20),rsum(V,20))
    vw=p['turnover']/V if 'turnover' in p else tp
    b['vwap1']=vw; b['vwap20']=div(rsum(vw*V,20),rsum(V,20))
    trp=tr/P; b['trp']=trp
    b['rr']=div(sma(trp,10),sma(trp,50).shift(10)); b['vr']=div(med(V,10),med(V,50).shift(10))
    lv=np.log(V.where(V>0)); b['vz']=div(lv-sma(lv,50).shift(1),sd(lv,50).shift(1))
    b['vol60']=sd(r,60)
    return b

def features(p,b=None,yr=252,f=None):
    O,H,L,C,V=[p[k] for k in('open','high','low','close','volume')]
    b=b or base(p,yr); r=b["r"]; P=C.ffill().shift(1); f={} if f is None else f
    q=yr//4; mth=yr//12; lr=np.log(C.ffill()).diff()
    atr=b['atr14']
    # RSI family
    f['RSI 14']=b['rsi']; f['RSI 5-bar change']=b['rsi'].diff(5)
    ret20=C/C.shift(20)-1
    f['RSI divergence']=b['rsi'].diff(20).rank(axis=1,pct=True)-ret20.rank(axis=1,pct=True)
    f['RSI 2']=100*div(wild((C-P).clip(lower=0),2),wild((C-P).abs(),2))
    # MACD, stochastic, ROC
    f['MACD line / ATR']=div(b['macd'],atr); f['MACD histogram / ATR']=div(b['hist'],atr); f['MACD histogram slope']=div(b['hist'].diff(3),atr)
    f['Stochastic %K']=b['k']; f['Stochastic %K minus %D']=b['k']-b['d']
    f['ROC 5']=C/C.shift(5)-1; f['ROC 10']=C/C.shift(10)-1; f['ROC 20']=ret20; f['ROC acceleration']=f['ROC 10']-f['ROC 10'].shift(10)
    # relative strength (cross-sectional ranks, so subtracting the index changes nothing)
    f['RS 3-month']=C/C.shift(q)-1; f['RS 6-month']=C.shift(5)/C.shift(yr//2)-1; f['RS 12-1 month']=C.shift(mth)/C.shift(yr)-1
    f['52-week-high proximity']=C/hi(H,yr)
    f['Risk-adjusted 12-1 momentum']=div(f['RS 12-1 month'],sd(r,yr).shift(mth))
    # volume
    f['Volume ratio 10/50']=b['vr']; f['Abnormal volume (z)']=b['vz']; f['Abnormal volume 5-bar']=sma(b['vz'],5)
    f['OBV slope 20']=b['obvs20']; f['OBV slope 60']=div(rsum(np.sign(C-P)*V,60),rsum(V,60))
    f['OBV divergence']=b['obvs20'].rank(axis=1,pct=True)-ret20.rank(axis=1,pct=True)
    f['Price-volume correlation 20']=r.rolling(20,min_periods=16).corr(np.log(V.where(V>0)).diff())
    f['Up/down volume ratio 50']=div(rsum(V.where(r>0,0),50),rsum(V.where(r<0,0),50))
    # VWAP
    f['Distance from 20-bar VWAP']=C/b['vwap20']-1; f['Close vs own-day VWAP']=sma(C/b['vwap1']-1,5)
    # volatility
    f['Bollinger bandwidth']=b['bw']; f['Bandwidth percentile']=b['bwp']; f['Bollinger %B']=b['pb']
    f['ATR %']=atr/C; f['ATR ratio 10/50']=b['rr']; f['Volatility 60']=b['vol60']
    f['Contraction x dry-up']=-np.log(b['rr'].where(b['rr']>0))-np.log(b['vr'].where(b['vr']>0))
    f['Downside share of volatility']=div(rsum((r.clip(upper=0))**2,60),rsum(r**2,60))
    # money flow
    f['MFI 14']=b['mfi']; f['Chaikin money flow 20']=b['cmf']
    f['MFI divergence']=b['mfi'].rank(axis=1,pct=True)-ret20.rank(axis=1,pct=True)
    # other
    f['Largest daily gain (20)']=hi(r,20); f['Return skew 60']=r.rolling(60,min_periods=48).skew()
    gap=O/P-1; f['Overnight return 60']=rsum(gap,60); f['Intraday return 60']=rsum(C/O-1,60)
    net=(C-C.shift(60)); f['Trend efficiency 60']=div(net,rsum((C-P).abs(),60))
    to=p['turnover'] if 'turnover' in p else C*V
    f['Illiquidity (Amihud) 20']=sma(r.abs()/to.where(to>0),20)
    f['Price impact asymmetry']=div(rsum(r.clip(lower=0),20),rsum(V.where(r>0,0),20)/sma(V,20))-div(rsum(-r.clip(upper=0),20),rsum(V.where(r<0,0),20)/sma(V,20))
    if 'deliv_qty' in p:
        dp=(p['deliv_qty']/V).clip(0,1); b['dp']=dp
        f['Delivery % 20']=sma(dp,20); f['Abnormal delivery %']=sma(dp,5)-sma(dp,60)
        f['Delivery accumulation']=div(rsum(np.sign(C-P)*p['deliv_qty'],20),rsum(p['deliv_qty'],20))
    if 'trades' in p:
        ts=to/p['trades'].where(p['trades']>0); f['Abnormal trade size']=np.log(sma(ts,5)/sma(ts,60))
    return f

def cross(a,b): 
    b_=b if np.isscalar(b) else b.shift(1)
    return (a>b)&(a.shift(1)<=b_)

def events(p,b,mkt,yr=252):
    """Boolean triggers -> (direction, frame). mkt = equal-weight market index (Series)."""
    O,H,L,C,V=[p[k] for k in('open','high','low','close','volume')]; r=b['r']; e={}
    A=lambda n,d,x:e.__setitem__(n,(d,x.fillna(False).astype(bool)))
    rsi=b['rsi'];h=b['hist'];k=b['k'];d_=b['d']
    A('RSI crosses above 30',1,cross(rsi,30)); A('RSI crosses above 50',1,cross(rsi,50)); A('RSI crosses above 70',1,cross(rsi,70))
    A('RSI crosses below 70',-1,cross(-rsi,-70)); A('RSI crosses below 50',-1,cross(-rsi,-50))
    # divergence: new 20-bar price extreme while RSI is at least 5 points off its own 20-bar extreme (earlier extreme required)
    A('RSI bullish divergence',1,(C<=lo(C,20))&(rsi>lo(rsi,20)+5)&(lo(rsi,20)<40)); A('RSI bearish divergence',-1,(C>=hi(C,20))&(rsi<hi(rsi,20)-5)&(hi(rsi,20)>60))
    A('MACD crosses above signal',1,cross(h,0)); A('MACD crosses below signal',-1,cross(-h,0))
    A('MACD histogram turns up below zero',1,(h<0)&(h>h.shift(1))&(h.shift(1)<h.shift(2))); A('MACD histogram turns down above zero',-1,(h>0)&(h<h.shift(1))&(h.shift(1)>h.shift(2)))
    A('Stochastic up-cross below 20',1,cross(k,d_)&(k.shift(1)<20)); A('Stochastic down-cross above 80',-1,cross(-k,-d_)&(k.shift(1)>80))
    roc=C/C.shift(10)-1; A('ROC 10 crosses above 0',1,cross(roc,0)); A('ROC 10 crosses below 0',-1,cross(-roc,0))
    rs=C.div(mkt,axis=0); A('RS line 52-week high before price',1,(rs>=hi(rs,yr))&(C<hi(C,yr))); A('RS line 52-week low',-1,rs<=lo(rs,yr))
    A('Price 52-week high',1,C>=hi(C,yr))
    A('OBV 50-bar high before price',1,(b['obv']>=hi(b['obv'],50))&(C<hi(C,50))); A('OBV bearish divergence',-1,(C>=hi(C,50))&(b['obv']<hi(b['obv'],50)))
    A('Price crosses above 20-bar VWAP',1,cross(C,b['vwap20'])); A('Price crosses below 20-bar VWAP',-1,cross(-C,-b['vwap20']))
    sq=b['bwp']<=.10; b['sq']=sq; sq10=sq.rolling(10,min_periods=1).max()>0
    up20=C>hi(H,20).shift(1); dn20=C<lo(L,20).shift(1)
    A('Bollinger squeeze (no direction)',1,sq); A('Squeeze then upside breakout',1,sq10&up20); A('Squeeze then downside breakout',-1,sq10&dn20); A('20-bar breakout, no squeeze',1,~sq10&up20)
    A('Contraction and volume dry-up',1,(b['rr']<.7)&(b['vr']<.6)); A('Dry-up near 52-week high',1,(b['rr']<.8)&(b['vr']<.7)&(C>=.9*hi(H,yr)))
    A('ATR expansion on an up day',1,(b['tr']>2*b['atr14'].shift(1))&(r>0)); A('ATR expansion on a down day',-1,(b['tr']>2*b['atr14'].shift(1))&(r<0))
    A('MFI crosses above 20',1,cross(b['mfi'],20)); A('MFI crosses below 80',-1,cross(-b['mfi'],-80)); A('CMF crosses above 0',1,cross(b['cmf'],0))
    A('Volume spike, up day',1,(b['vz']>2.5)&(r>0)); A('Volume spike, down day',-1,(b['vz']>2.5)&(r<0))
    n7=(H-L)<=lo(H-L,7); A('NR7 narrow range (no direction)',1,n7)
    if 'dp' in b: 
        dpz=(b['dp']-sma(b['dp'],60))/sd(b['dp'],60); A('Delivery and volume surge, up day',1,(dpz>1)&(b['vz']>1)&(r>0))
    A('Popular combo: RSI>50, MACD cross, volume',1,cross(h,0)&(rsi>50)&(b['vz']>1))
    return e
